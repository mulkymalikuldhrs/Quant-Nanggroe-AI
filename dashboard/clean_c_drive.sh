#!/usr/bin/env bash
# clean_c_drive.sh — Aggressive temp/cache cleanup every 3 minutes
# SAFE TARGETS ONLY — never touches venvs, Hermes, project files, or system DLLs
# Scheduled via cronjob: every 3 minutes
#
# All targets come from the environment the OS defines ($HOME, $LOCALAPPDATA,
# $WINDIR, $TEMP/$TMP). Every destructive step is guarded: an unset or empty
# variable never turns into a delete of "/" or the home directory.

set -u

DRY_RUN=0
for arg in "$@"; do
    case "$arg" in
        --dry-run|-n) DRY_RUN=1 ;;
    esac
done

LOG_DIR="${LOCALAPPDATA:-${TMPDIR:-/tmp}}/hermes/cache"
LOG="$LOG_DIR/cron_clean_c.log"
mkdir -p "$LOG_DIR" 2>/dev/null || true

log() {
    printf '[%s] %s\n' "$(date '+%Y-%m-%dT%H:%M:%S')" "$1" >> "$LOG"
}

dry_log() {
    if [ "$DRY_RUN" -eq 1 ]; then
        printf '[%s] DRY-RUN: %s\n' "$(date '+%Y-%m-%dT%H:%M:%S')" "$1"
    else
        log "$1"
    fi
}

# Refuse paths that are empty, root, or the user's home directory itself.
safe_target() {
    local dir="${1:-}"
    [ -n "$dir" ] || return 1
    [ "$dir" != "/" ] || return 1
    [ "$dir" != "${HOME:-}" ] || return 1
    [ -d "$dir" ] || return 1
    return 0
}

free_bytes() {
    local drive="${SystemDrive:-C:}"
    wmic logicaldisk where "DeviceID='$drive'" get FreeSpace 2>/dev/null \
        | grep -o '[0-9]*' | head -1
}

# Delete the *contents* of one guarded directory and log the reclaimed bytes.
clean_contents() {
    local dir="${1:-}"
    safe_target "$dir" || return 0
    local before after freed
    before=$(du -sb "$dir" 2>/dev/null | cut -f1 || echo 0)
    if [ "$DRY_RUN" -eq 0 ]; then
        find "$dir" -mindepth 1 -delete 2>/dev/null || true
    fi
    after=$(du -sb "$dir" 2>/dev/null | cut -f1 || echo 0)
    freed=$(( ${before:-0} - ${after:-0} ))
    [ "$freed" -lt 0 ] && freed=0
    FREED=$(( ${FREED:-0} + freed ))
    dry_log "  Cleaned $dir: freed $((freed / 1024 / 1024)) MB"
}

log "=== C: Drive Clean Starting ==="

BEFORE_FREE=$(free_bytes)
BEFORE_FREE=${BEFORE_FREE:-0}
log "System drive free before: $((BEFORE_FREE / 1024 / 1024)) MB"

FREED=0

# ── SAFE TARGET 1: Windows Temp (user + system) ──────────────────
# Each target is only formed when its variable is set, so an empty variable
# can never collapse into "/Temp".
if [ -n "${LOCALAPPDATA:-}" ]; then
    clean_contents "$LOCALAPPDATA/Temp"
fi
if [ -n "${WINDIR:-}" ]; then
    clean_contents "$WINDIR/Temp"
fi
[ -n "${TMPDIR:-}" ] && clean_contents "$TMPDIR"
[ -n "${TEMP:-}" ] && clean_contents "$TEMP"
[ -n "${TMP:-}" ] && clean_contents "$TMP"

# ── SAFE TARGET 2: Browser caches (Edge + Chrome) ───────────────
if [ -n "${LOCALAPPDATA:-}" ]; then
    for cache in \
        "$LOCALAPPDATA/Microsoft/Edge/User Data/Default/Cache" \
        "$LOCALAPPDATA/Microsoft/Edge/User Data/Guest/Cache" \
        "$LOCALAPPDATA/Google/Chrome/User Data/Default/Cache"; do
        safe_target "$cache" || continue
        before=$(du -sb "$cache" 2>/dev/null | cut -f1 || echo 0)
        if [ "$DRY_RUN" -eq 0 ]; then
            find "$cache" -type f -delete 2>/dev/null || true
        fi
        freed=${before:-0}
        FREED=$((FREED + freed))
        dry_log "  Cleaned $cache: freed $((freed / 1024 / 1024)) MB"
    done
fi

PREFETCH="${WINDIR:-}/Prefetch"
if [ -n "${WINDIR:-}" ] && safe_target "$PREFETCH"; then
    before=$(du -sb "$PREFETCH" 2>/dev/null | cut -f1 || echo 0)
    if [ "$DRY_RUN" -eq 0 ]; then
        find "$PREFETCH" -name "*.pf" -mtime +1 -delete 2>/dev/null || true
        find "$PREFETCH" -name "*.db" -mtime +1 -delete 2>/dev/null || true
    fi
    after=$(du -sb "$PREFETCH" 2>/dev/null | cut -f1 || echo 0)
    FREED=$((FREED + ${before:-0} - ${after:-0}))
    dry_log "  Cleaned Prefetch: freed $(( (${before:-0} - ${after:-0}) / 1024 / 1024 )) MB"
fi
# ── SAFE TARGET 4: Recycle Bin ───────────────────────────────────
if [ "$DRY_RUN" -eq 0 ]; then
    powershell -Command "Clear-RecycleBin -Force" 2>/dev/null || true
fi
dry_log "  Emptied Recycle Bin"

# ── SAFE TARGET 5: Thumbnail cache ──────────────────────────────
THUMB_CACHE="${LOCALAPPDATA:-}/Microsoft/Windows/Explorer"
if [ -n "${LOCALAPPDATA:-}" ] && safe_target "$THUMB_CACHE"; then
    if [ "$DRY_RUN" -eq 0 ]; then
        find "$THUMB_CACHE" -name "thumbcache_*" -delete 2>/dev/null || true
    fi
    dry_log "  Cleaned thumbnail cache"
fi
# ── SAFE TARGET 6: Windows Update cleanup (old versions) ────────
# Only clean download staging — never touch system integrity
UPDATE_DOWNLOADS="${WINDIR:-}/SoftwareDistribution/Download"
if [ -n "${WINDIR:-}" ] && safe_target "$UPDATE_DOWNLOADS"; then
    if [ "$DRY_RUN" -eq 0 ]; then
        find "$UPDATE_DOWNLOADS" -type f -delete 2>/dev/null || true
    fi
    dry_log "  Cleaned SoftwareDistribution download"
fi

# ── SAFE TARGET 7: developer tool caches ────────────────────────
# Everything below is a *download* cache or a rebuildable artifact: the owning
# tool re-fetches it on next use, so removing it costs time, never state. The
# guard is stricter than safe_target(): the path must sit under $HOME or
# $LOCALAPPDATA, so a variable typo can never escalate to a system directory.
under() {
    local path="${1:-}" root="${2:-}"
    [ -n "$path" ] && [ -n "$root" ] || return 1
    case "$path" in
        "$root"/*) return 0 ;;
    esac
    return 1
}

# clean_tree <dir> [unchecked]
# Default refuses anything outside $HOME/$LOCALAPPDATA. Pass `unchecked` only
# for paths whose safety is established by an exact-name match at the call
# site (test scratch at the drive root), never for a variable-derived path.
clean_tree() {
    local dir="${1:-}" mode="${2:-}"
    safe_target "$dir" || return 0
    if [ "$mode" != "unchecked" ]; then
        if ! under "$dir" "${HOME:-/nonexistent}" \
           && ! under "$dir" "${LOCALAPPDATA:-/nonexistent}"; then
            dry_log "  REFUSED $dir: outside home/localappdata"
            return 0
        fi
    fi
    local before after freed
    before=$(du -sb "$dir" 2>/dev/null | cut -f1)
    before=${before:-0}
    if [ "$DRY_RUN" -eq 0 ]; then
        rm -rf -- "$dir" 2>/dev/null || true
    fi
    after=$(du -sb "$dir" 2>/dev/null | cut -f1)
    after=${after:-0}
    freed=$(( before - after ))
    [ "$freed" -lt 0 ] && freed=0
    FREED=$(( FREED + freed ))
    dry_log "  Cleaned $dir: freed $((freed / 1024 / 1024)) MB"
}

for target in \
    "${HOME:-}/.bun/install/cache" \
    "${HOME:-}/.vscode/cli" \
    "${HOME:-}/.omp/agent/cache" \
    "${HOME:-}/.omp/browser-profiles" \
    "${LOCALAPPDATA:-}/uv/cache" \
    "${LOCALAPPDATA:-}/npm-cache" \
    "${LOCALAPPDATA:-}/pip/cache" \
    "${LOCALAPPDATA:-}/Microsoft/WinGet/Cache" \
    "${APPDATA:-}/npm/_cacache" \
    ; do
    clean_tree "$target"
done

# ── SAFE TARGET 8: browser render caches ────────────────────────
# Chrome keeps profile state in `Default` (Cookies, History, Local Storage,
# Login Data) next to these sibling cache dirs. Only the cache dirs are listed;
# deleting the profile dir would log the user out of every site.
if [ -n "${LOCALAPPDATA:-}" ]; then
    for profile in "$LOCALAPPDATA/Google/Chrome/User Data" \
                   "$LOCALAPPDATA/Chromium/User Data" \
                   "$LOCALAPPDATA/Microsoft/Edge/User Data"; do
        for rel in component_crx_cache extensions_crx_cache SODALanguagePacks \
                   Default/Cache "Default/Code Cache" Default/GPUCache \
                   Default/GrShaderCache Default/DawnCache \
                   Default/DawnGraphiteCache Default/DawnWebGPUCache \
                   "Default/Service Worker/CacheStorage" \
                   "Default/Service Worker/ScriptCache"; do
            clean_tree "$profile/$rel"
        done
    done
fi

# ── SAFE TARGET 9: stale pytest scratch ─────────────────────────
# The suite runs with --basetemp under the drive root, so an interrupted run
# leaves a tree that nothing else remembers. These live OUTSIDE $HOME, so the
# clean_tree guard would refuse them; safety comes from the basename matching an
# exact test-scratch name and nothing broader.
#
# AGE GUARD IS LOAD-BEARING. This script runs every three minutes and a full
# suite run takes ~5.5 minutes, so an unguarded sweep deletes the --basetemp of
# the run in flight and mass-fails it. Two independent guards apply: no sweep at
# all while a pytest process exists, and no tree touched inside SCRATCH_MINUTES.
SCRATCH_MINUTES=120

# A directory mtime only moves when that exact directory gains or loses an
# entry, so a run writing deep inside qna_tmp_suiteN/test_foo0/ never touches
# the top-level mtime and would look idle. The process check is therefore the
# primary guard; the age check only catches runs that died without cleaning up.
PYTEST_RUNNING=0
if pgrep -f "pytest" >/dev/null 2>&1; then
    PYTEST_RUNNING=1
    dry_log "  pytest is running: skipping stale-scratch sweep entirely"
fi

SYSROOT="${SystemDrive:-}"
if [ -n "$SYSROOT" ] && [ "$PYTEST_RUNNING" -eq 0 ]; then
    for scratch in "$SYSROOT"/qna_tmp_* "$SYSROOT"/.pytest-tmp*; do
        [ -d "$scratch" ] || continue
        # Belt and braces: never a tree written inside SCRATCH_MINUTES.
        [ -z "$(find "$scratch" -mindepth 0 -mmin -"$SCRATCH_MINUTES" -print -quit 2>/dev/null)" ] || continue
        case "$(basename "$scratch")" in
            qna_tmp_*|.pytest-tmp*) clean_tree "$scratch" unchecked ;;
        esac
    done
fi

# ── SAFE TARGET 10: Browser GPU/Shader/GPUCache (extra profiles) ──
# Additional cache dirs under Chrome/Edge/Chromium profiles that are regenerable.
# Only cache dirs listed — never the profile state dirs (Cookies, History, etc).
if [ -n "${LOCALAPPDATA:-}" ]; then
    for profile in "$LOCALAPPDATA/Google/Chrome/User Data" \
                   "$LOCALAPPDATA/Chromium/User Data" \
                   "$LOCALAPPDATA/Microsoft/Edge/User Data"; do
        for rel in Default/ShaderCache Default/DawnCache Default/GPUCache \
                   Default/GrShaderCache Default/DawnGraphiteCache \
                   Default/DawnWebGPUCache "Default/Service Worker/CacheStorage" \
                   "Default/Service Worker/ScriptCache" \
                   Default/OptimizationHints Default/optimization_guide_model_store \
                   Default/Subresource\ Filter Default/Safe\ Browsing; do
            clean_tree "$profile/$rel"
        done
        # Also clean any numbered profile directories (Profile 1, Profile 2, etc)
        for pdir in "$profile"/Profile*; do
            [ -d "$pdir" ] || continue
            for rel in Cache "Code Cache" GPUCache GrShaderCache DawnCache \
                       DawnGraphiteCache DawnWebGPUCache \
                       "Service Worker/CacheStorage" "Service Worker/ScriptCache"; do
                clean_tree "$pdir/$rel"
            done
        done
    done
fi

# ── SAFE TARGET 11: Electron app caches (various apps) ──────────
# Electron apps store cache under $LOCALAPPDATA/<app>/Cache etc. These are safe
# to delete as the apps rebuild them on launch.
if [ -n "${LOCALAPPDATA:-}" ]; then
    for app_cache in \
        "$LOCALAPPDATA/electron/Cache" \
        "$LOCALAPPDATA/electron/Code Cache" \
        "$LOCALAPPDATA/electron/GPUCache" \
        "$LOCALAPPDATA/electron/GrShaderCache" \
        "$LOCALAPPDATA/electron/DawnCache" \
        "$LOCALAPPDATA/electron/DawnGraphiteCache" \
        "$LOCALAPPDATA/electron/DawnWebGPUCache"; do
        clean_tree "$app_cache"
    done
fi

# ── SAFE TARGET 12: Node.js / npm / pnpm / yarn caches ──────────
# Additional package manager caches beyond what TARGET 7 covers.
if [ -n "${LOCALAPPDATA:-}" ]; then
    for cache in \
        "$LOCALAPPDATA/node-gyp" \
        "$LOCALAPPDATA/next-swc" \
        "$LOCALAPPDATA/ms-playwright-mcp"; do
        clean_tree "$cache"
    done
fi
if [ -n "${APPDATA:-}" ]; then
    for cache in \
        "$APPDATA/npm-cache" \
        "$APPDATA/yarn/cache" \
        "$APPDATA/pnpm/store"; do
        clean_tree "$cache"
    done
fi

# ── SAFE TARGET 13: Stale temp files older than 1 day ───────────
# Files in %TEMP%/%TMP% older than 1440 minutes (24 hours). Age-gated.
# Only touches files, not directories, to avoid races with live processes.
if [ -n "${TEMP:-}" ] && [ -d "$TEMP" ]; then
    before=$(du -sb "$TEMP" 2>/dev/null | cut -f1 || echo 0)
    if [ "$DRY_RUN" -eq 0 ]; then
        find "$TEMP" -type f -mmin +1440 -delete 2>/dev/null || true
    fi
    after=$(du -sb "$TEMP" 2>/dev/null | cut -f1 || echo 0)
    freed=$(( ${before:-0} - ${after:-0} ))
    [ "$freed" -lt 0 ] && freed=0
    FREED=$(( ${FREED:-0} + freed ))
    dry_log "  Cleaned stale TEMP files (>1d): freed $((freed / 1024 / 1024)) MB"
fi
if [ -n "${TMP:-}" ] && [ -d "$TMP" ] && [ "$TMP" != "$TEMP" ]; then
    before=$(du -sb "$TMP" 2>/dev/null | cut -f1 || echo 0)
    if [ "$DRY_RUN" -eq 0 ]; then
        find "$TMP" -type f -mmin +1440 -delete 2>/dev/null || true
    fi
    after=$(du -sb "$TMP" 2>/dev/null | cut -f1 || echo 0)
    freed=$(( ${before:-0} - ${after:-0} ))
    [ "$freed" -lt 0 ] && freed=0
    FREED=$(( ${FREED:-0} + freed ))
    dry_log "  Cleaned stale TMP files (>1d): freed $((freed / 1024 / 1024)) MB"
fi
if [ -n "${TMPDIR:-}" ] && [ -d "$TMPDIR" ] && [ "$TMPDIR" != "$TEMP" ] && [ "$TMPDIR" != "$TMP" ]; then
    before=$(du -sb "$TMPDIR" 2>/dev/null | cut -f1 || echo 0)
    if [ "$DRY_RUN" -eq 0 ]; then
        find "$TMPDIR" -type f -mmin +1440 -delete 2>/dev/null || true
    fi
    after=$(du -sb "$TMPDIR" 2>/dev/null | cut -f1 || echo 0)
    freed=$(( ${before:-0} - ${after:-0} ))
    [ "$freed" -lt 0 ] && freed=0
    FREED=$(( ${FREED:-0} + freed ))
    dry_log "  Cleaned stale TMPDIR files (>1d): freed $((freed / 1024 / 1024)) MB"
fi

# ── SAFE TARGET 14: Windows crash dumps (old) ───────────────────
# Minidumps in %LOCALAPPDATA%\CrashDumps and %TEMP% older than 7 days.
# These are regenerable (app will create new ones on next crash).
if [ -n "${LOCALAPPDATA:-}" ]; then
    for crash_dir in \
        "$LOCALAPPDATA/CrashDumps" \
        "$LOCALAPPDATA/Microsoft/Windows/WER/ReportArchive" \
        "$LOCALAPPDATA/Microsoft/Windows/WER/ReportQueue"; do
        if safe_target "$crash_dir"; then
            before=$(du -sb "$crash_dir" 2>/dev/null | cut -f1 || echo 0)
            if [ "$DRY_RUN" -eq 0 ]; then
                find "$crash_dir" -type f -name "*.dmp" -mtime +7 -delete 2>/dev/null || true
                find "$crash_dir" -type f -name "*.wer" -mtime +7 -delete 2>/dev/null || true
            fi
            after=$(du -sb "$crash_dir" 2>/dev/null | cut -f1 || echo 0)
            freed=$(( ${before:-0} - ${after:-0} ))
            [ "$freed" -lt 0 ] && freed=0
            FREED=$(( ${FREED:-0} + freed ))
            dry_log "  Cleaned $crash_dir: freed $((freed / 1024 / 1024)) MB"
        fi
    done
fi

# ── SAFE TARGET 15: Installer leftovers (WinGet packages) ───────
# WinGet downloads cached installers that are no longer needed after install.
# The Packages dir under WinGet is regenerated on next use.
if [ -n "${LOCALAPPDATA:-}" ]; then
    for winget_dir in \
        "$LOCALAPPDATA/Microsoft/WinGet/Packages" \
        "$LOCALAPPDATA/Microsoft/WinGet/Links"; do
        if safe_target "$winget_dir"; then
            before=$(du -sb "$winget_dir" 2>/dev/null | cut -f1 || echo 0)
            # Only clean files older than 30 days; keep recent for potential rollback
            if [ "$DRY_RUN" -eq 0 ]; then
                find "$winget_dir" -type f -mtime +30 -delete 2>/dev/null || true
            fi
            after=$(du -sb "$winget_dir" 2>/dev/null | cut -f1 || echo 0)
            freed=$(( ${before:-0} - ${after:-0} ))
            [ "$freed" -lt 0 ] && freed=0
            FREED=$(( ${FREED:-0} + freed ))
            dry_log "  Cleaned $winget_dir: freed $((freed / 1024 / 1024)) MB"
        fi
    done
fi

# ── SAFE TARGET 16: Browser crash dumps / metrics (old) ─────────
# Crashpad databases and metrics older than 7 days.
if [ -n "${LOCALAPPDATA:-}" ]; then
    for profile in "$LOCALAPPDATA/Google/Chrome/User Data" \
                   "$LOCALAPPDATA/Chromium/User Data" \
                   "$LOCALAPPDATA/Microsoft/Edge/User Data"; do
        for rel in Crashpad CrashpadMetrics*; do
            crash_dir="$profile/$rel"
            if safe_target "$crash_dir"; then
                before=$(du -sb "$crash_dir" 2>/dev/null | cut -f1 || echo 0)
                if [ "$DRY_RUN" -eq 0 ]; then
                    find "$crash_dir" -type f -mtime +7 -delete 2>/dev/null || true
                fi
                after=$(du -sb "$crash_dir" 2>/dev/null | cut -f1 || echo 0)
                freed=$(( ${before:-0} - ${after:-0} ))
                [ "$freed" -lt 0 ] && freed=0
                FREED=$(( ${FREED:-0} + freed ))
                dry_log "  Cleaned $crash_dir: freed $((freed / 1024 / 1024)) MB"
            fi
        done
    done
fi

# ── SAFE TARGET 17: Rust cargo registry cache (optional) ────────
# Cargo registry index/cache under ~/.cargo/registry — regenerable.
if [ -n "${HOME:-}" ]; then
    for cargo_cache in \
        "$HOME/.cargo/registry/cache" \
        "$HOME/.cargo/registry/index"; do
        clean_tree "$cargo_cache"
    done
fi

# ── SAFE TARGET 18: pnpm global store (optional) ────────────────
# pnpm store under ~/.local/share/pnpm/store — regenerable.
if [ -n "${HOME:-}" ]; then
    clean_tree "$HOME/.local/share/pnpm/store"
fi

# ── SAFE TARGET 19: pip cache (if not already in TARGET 7) ──────
# Additional pip cache locations.
if [ -n "${LOCALAPPDATA:-}" ]; then
    clean_tree "$LOCALAPPDATA/pip/cache"
fi

# ── SAFE TARGET 20: Edge user profile caches (additional) ───────
# Edge caches under non-Default profiles.
if [ -n "${LOCALAPPDATA:-}" ]; then
    for profile in "$LOCALAPPDATA/Microsoft/Edge/User Data"/Profile*; do
        [ -d "$profile" ] || continue
        for rel in Cache "Code Cache" GPUCache GrShaderCache DawnCache \
                   DawnGraphiteCache DawnWebGPUCache \
                   "Service Worker/CacheStorage" "Service Worker/ScriptCache"; do
            clean_tree "$profile/$rel"
        done
    done
fi

# Measure after
AFTER_FREE=$(free_bytes)
AFTER_FREE=${AFTER_FREE:-0}

TOTAL_FREED_MB=$((FREED / 1024 / 1024))
log "=== C: Drive Clean Done: freed ${TOTAL_FREED_MB} MB ==="

# Alert if under threshold
if [ "$TOTAL_FREED_MB" -lt 100 ]; then
    log "WARNING: Low cleanup yield — may need deeper scan"
fi

if [ -n "$AFTER_FREE" ]; then
    log "System drive free after: $((AFTER_FREE / 1024 / 1024)) MB"
fi

echo "DONE: freed ${TOTAL_FREED_MB} MB"