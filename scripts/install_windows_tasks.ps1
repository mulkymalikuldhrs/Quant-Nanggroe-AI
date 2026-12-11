#requires -Version 5.1
<#
.SYNOPSIS
  Install QNA Windows Scheduled Tasks and run the canonical journal backup.

.DESCRIPTION
  Default action: register/update exactly two tasks, idempotently.

    QNA-Backup    daily at -BackupAt, runs this script with -RunBackup
    QNA-Watchdog  every -WatchdogMinutes, runs scripts\qna-watchdog.ps1 once

  The watchdog task is detection-only. It is NOT registered with
  -EnableRestart: an unset live flag does not prove the bound MT5 account is
  demo, so Scheduled Task must not decide to start a trading-capable daemon.

  -RunBackup copies the canonical journal and state to
  backups\windows\qna-backup-<timestamp>.zip and prunes old backups.
  .env and credential files are deliberately excluded.

  -DryRun (alias -WhatIf) prints what would be registered and changes nothing.

.EXAMPLE
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\install_windows_tasks.ps1 -DryRun

.EXAMPLE
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\install_windows_tasks.ps1

.EXAMPLE
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\install_windows_tasks.ps1 -RunBackup
#>
[CmdletBinding()]
param(
    [string]$ProjectRoot = '',
    [string]$BackupAt = '02:30',
    [int]$WatchdogMinutes = 5,
    [int]$BackupKeep = 7,
    [switch]$RunBackup,
    [switch]$Uninstall,
    [Alias('WhatIf')]
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if ([string]::IsNullOrWhiteSpace($ProjectRoot)) {
    $ProjectRoot = Split-Path -Parent (Split-Path -Parent $PSCommandPath)
}

$scriptPath = $PSCommandPath
$backupRoot = Join-Path $ProjectRoot 'backups\windows'
$taskNames = @('QNA-Backup', 'QNA-Watchdog')

function Write-Step {
    param([string]$Message)
    Write-Host $Message
}

function Copy-Tree {
    param(
        [string]$Source,
        [string]$Destination,
        [string[]]$ExcludeNames = @(),
        [string[]]$ExcludePatterns = @()
    )
    if (-not (Test-Path -LiteralPath $Source)) { return 0 }
    $count = 0
    foreach ($file in @(Get-ChildItem -LiteralPath $Source -Recurse -File -ErrorAction SilentlyContinue)) {
        if ($ExcludeNames -contains $file.Name) { continue }
        $excluded = $false
        foreach ($pattern in $ExcludePatterns) {
            if ($file.Name -like $pattern) { $excluded = $true; break }
        }
        if ($excluded) { continue }
        $relative = $file.FullName.Substring($Source.Length).TrimStart('\')
        $target = Join-Path $Destination $relative
        $targetDir = Split-Path -Parent $target
        if (-not (Test-Path -LiteralPath $targetDir)) {
            New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
        }
        Copy-Item -LiteralPath $file.FullName -Destination $target -Force
        $count += 1
    }
    return $count
}

function Copy-FileIfExists {
    param([string]$Source, [string]$Destination)
    if (-not (Test-Path -LiteralPath $Source)) { return 0 }
    $dir = Split-Path -Parent $Destination
    if (-not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    Copy-Item -LiteralPath $Source -Destination $Destination -Force
    return 1
}

$repoRoot = Split-Path -Parent (Split-Path -Parent $scriptPath)
$venvPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPython)) {
    $venvPython = Join-Path $repoRoot '.venv\Scripts\python.exe'
}

function Backup-SqliteDatabase {
    param([string]$Source, [string]$Destination)
    if (-not (Test-Path -LiteralPath $venvPython)) {
        throw "SQLite backup requires the repo venv python: $venvPython"
    }
    $dir = Split-Path -Parent $Destination
    if (-not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    $code = @'
import pathlib, sqlite3, sys
src_path = pathlib.Path(sys.argv[1]).resolve()
dst_path = pathlib.Path(sys.argv[2]).resolve()
src = sqlite3.connect(src_path.as_uri() + "?mode=ro", uri=True, timeout=30)
dst = sqlite3.connect(str(dst_path))
try:
    src.backup(dst)
finally:
    dst.close()
    src.close()
check = sqlite3.connect(str(dst_path))
try:
    row = check.execute("PRAGMA integrity_check").fetchone()
finally:
    check.close()
if not row or row[0] != "ok":
    print("INTEGRITY_FAIL %s: %r" % (dst_path, row), file=sys.stderr)
    sys.exit(1)
print("SQLITE_OK")
'@
    $helper = Join-Path ([System.IO.Path]::GetTempPath()) ("qna_sqlite_backup_" + [guid]::NewGuid().ToString('N') + ".py")
    Set-Content -LiteralPath $helper -Value $code -Encoding ASCII
    try {
        $output = & $venvPython $helper $Source $Destination 2>&1
        if ($LASTEXITCODE -ne 0) {
            throw ("sqlite backup failed for {0}: {1}" -f $Source, (($output | Out-String).Trim()))
        }
    } finally {
        Remove-Item -LiteralPath $helper -Force -ErrorAction SilentlyContinue
    }
    return 1
}

function Invoke-Backup {
    if (-not (Test-Path -LiteralPath $ProjectRoot)) {
        throw "ProjectRoot does not exist: $ProjectRoot"
    }
    if (-not (Test-Path -LiteralPath $backupRoot)) {
        New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
    }

    $stamp = (Get-Date).ToString('yyyyMMdd-HHmmss')
    $staging = Join-Path $backupRoot ('.staging-' + [guid]::NewGuid().ToString('N'))
    $zipPath = Join-Path $backupRoot ("qna-backup-{0}.zip" -f $stamp)
    New-Item -ItemType Directory -Force -Path $staging | Out-Null
    $copied = 0

    try {
        # Root data: real databases, audit/state JSON. Zero-byte decoys are
        # skipped; live SQLite files are snapshotted through the backup API.
        $rootData = Join-Path $ProjectRoot 'data'
        if (Test-Path -LiteralPath $rootData) {
            foreach ($file in @(Get-ChildItem -LiteralPath $rootData -Filter '*.db' -File -ErrorAction SilentlyContinue)) {
                if ($file.Length -eq 0) { continue }
                $copied += Backup-SqliteDatabase -Source $file.FullName -Destination (Join-Path $staging ("data\{0}" -f $file.Name))
            }
            foreach ($name in @('kill_switch_state.json', 'kill_switch_audit.jsonl', 'execution_audit.jsonl', 'readiness.json', 'qna_lessons.json', 'self_eval_state.json', 'self_improvement_state.json', 'self_improvement_decisions.jsonl')) {
                $copied += Copy-FileIfExists -Source (Join-Path $rootData $name) -Destination (Join-Path $staging ("data\{0}" -f $name))
            }
        }

        # Package data: the CANONICAL journal lives here
        # (quant_nanggroe\data\qna_trade_journal.db). Root data\journal.db and
        # data\qna_trade_journal.db are 0-byte decoys.
        $pkgData = Join-Path $ProjectRoot 'quant_nanggroe\data'
        $canonicalJournal = Join-Path $pkgData 'qna_trade_journal.db'
        if (-not (Test-Path -LiteralPath $canonicalJournal)) {
            throw "Canonical journal is missing: $canonicalJournal"
        }
        if ((Get-Item -LiteralPath $canonicalJournal).Length -le 0) {
            throw "Canonical journal is empty: $canonicalJournal"
        }
        foreach ($file in @(Get-ChildItem -LiteralPath $pkgData -Filter '*.db' -File -ErrorAction SilentlyContinue)) {
            if ($file.Length -eq 0) { continue }
            $copied += Backup-SqliteDatabase -Source $file.FullName -Destination (Join-Path $staging ("quant_nanggroe\data\{0}" -f $file.Name))
        }
        foreach ($pattern in @('*.json', '*.jsonl')) {
            foreach ($file in @(Get-ChildItem -LiteralPath $pkgData -Filter $pattern -File -ErrorAction SilentlyContinue)) {
                $copied += Copy-FileIfExists -Source $file.FullName -Destination (Join-Path $staging ("quant_nanggroe\data\{0}" -f $file.Name))
            }
        }

        $copied += Copy-Tree -Source (Join-Path $ProjectRoot 'paper_state') -Destination (Join-Path $staging 'paper_state')
        $copied += Copy-Tree -Source (Join-Path $ProjectRoot 'config') -Destination (Join-Path $staging 'config') -ExcludeNames @('credentials.json', 'secrets.json', 'mt5_accounts.yaml') -ExcludePatterns @('*.key', '*.pem', '*.pfx', '*.p12', 'mt5_accounts*', '*credentials*', '*secret*')
        $copied += Copy-Tree -Source (Join-Path $ProjectRoot 'logs') -Destination (Join-Path $staging 'logs')

        Write-Step 'SKIPPED .env (manage secrets separately)'
        if ($copied -eq 0) {
            throw "No backup sources found under $ProjectRoot; refusing to write an empty archive"
        }

        Compress-Archive -Path (Join-Path $staging '*') -DestinationPath $zipPath -CompressionLevel Optimal -Force

        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $archive = [System.IO.Compression.ZipFile]::OpenRead($zipPath)
        try {
            $entries = $archive.Entries.Count
        } finally {
            $archive.Dispose()
        }
        if ($entries -le 0) {
            throw "Backup archive has zero entries: $zipPath"
        }

        $deleted = 0
        if ($BackupKeep -gt 0) {
            $old = @(Get-ChildItem -LiteralPath $backupRoot -Filter 'qna-backup-*.zip' -File |
                Sort-Object LastWriteTime -Descending |
                Select-Object -Skip $BackupKeep)
            foreach ($file in $old) {
                Remove-Item -LiteralPath $file.FullName -Force
                $deleted += 1
            }
        }
        $size = (Get-Item -LiteralPath $zipPath).Length
        $retained = @(Get-ChildItem -LiteralPath $backupRoot -Filter 'qna-backup-*.zip' -File).Count
        Write-Step ("BACKUP_OK path={0} files={1} entries={2} bytes={3} retained={4} deleted={5}" -f $zipPath, $copied, $entries, $size, $retained, $deleted)
    } finally {
        if (Test-Path -LiteralPath $staging) {
            Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

function Register-QnaTask {
    param(
        [string]$Name,
        [string]$ActionArgument,
        [object]$Trigger,
        [string]$TriggerText
    )
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $ActionArgument
    $principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)

    if ($DryRun) {
        Write-Step ("DRY RUN: would register {0} | {1} | {2}" -f $Name, $TriggerText, $ActionArgument)
        return
    }
    $existing = Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue
    $state = 'Registered'
    if ($null -ne $existing) { $state = 'Updated' }
    Register-ScheduledTask -TaskName $Name -Action $action -Trigger $Trigger -Settings $settings -Principal $principal -Force | Out-Null
    Write-Step ("TASK {0} | {1} | {2} | state={3}" -f $Name, $TriggerText, $ActionArgument, $state)
}

if ($RunBackup -and $Uninstall) {
    throw "Use either -RunBackup or -Uninstall, not both"
}

if ($RunBackup) {
    Invoke-Backup
    exit 0
}

if ($Uninstall) {
    foreach ($name in $taskNames) {
        $existing = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
        if ($null -eq $existing) {
            Write-Step ("TASK {0} | absent" -f $name)
            continue
        }
        if ($DryRun) {
            Write-Step ("DRY RUN: would unregister {0}" -f $name)
        } else {
            Unregister-ScheduledTask -TaskName $name -Confirm:$false
            Write-Step ("TASK {0} | unregistered" -f $name)
        }
    }
    exit 0
}

$backupAction = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{0}" -RunBackup -ProjectRoot "{1}" -BackupKeep {2}' -f $scriptPath, $ProjectRoot, $BackupKeep
$watchdogAction = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{0}" -ProjectRoot "{1}"' -f (Join-Path $ProjectRoot 'scripts\qna-watchdog.ps1'), $ProjectRoot

$backupTrigger = New-ScheduledTaskTrigger -Daily -At $BackupAt
$watchdogTrigger = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(1)) -RepetitionInterval (New-TimeSpan -Minutes $WatchdogMinutes) -RepetitionDuration (New-TimeSpan -Days 3650)

Register-QnaTask -Name 'QNA-Backup' -ActionArgument $backupAction -Trigger $backupTrigger -TriggerText ("daily at {0}" -f $BackupAt)
Register-QnaTask -Name 'QNA-Watchdog' -ActionArgument $watchdogAction -Trigger $watchdogTrigger -TriggerText ("every {0} minutes" -f $WatchdogMinutes)

if ($DryRun) {
    Write-Step 'DRY RUN: no scheduled task was created or changed'
} else {
    Write-Step 'DONE: QNA-Backup and QNA-Watchdog are registered (detection-only watchdog)'
}
exit 0
