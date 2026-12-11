#requires -Version 5.1
<#
.SYNOPSIS
  QNA operational watchdog for Windows (PowerShell 5.1).

.DESCRIPTION
  Read-only by default. It checks the sanctioned daemon PID, paper-state
  freshness, the kill-switch file, stale OHLCV cache, and stale PID files.

  It never signals a process, never writes kill-switch state, and never
  trades. Restart is opt-in (-EnableRestart plus -LauncherPath) and is
  refused when the kill switch is halted or when the shell is marked live.
  The child environment is forced to QNA_LIVE_TRADING=0 and
  QNA_TRADING_ENABLED=false because qna.py loads .env with override=False.

  The installed Scheduled Task is detection-only: an unset live flag does
  not prove the bound MT5 account is demo, so the watchdog must not decide
  to start a trading-capable daemon on its own.

.PARAMETER StateDir
  Directory containing state.json and daemon.pid (default: paper_state).

.PARAMETER DaemonPidFile
  Canonical daemon PID (default: data\daemons\qna_daemon.pid).

.PARAMETER KillSwitchFile
  Kill-switch state file, read-only (default: data\kill_switch_state.json).

.PARAMETER EnableRestart
  Explicit operator opt-in. Requires -LauncherPath. Refused for live env,
  an active kill switch, or more than MaxRestartsPerHour launches.

.PARAMETER DryRun
  Print findings and planned restarts; write no log, delete no PID file,
  launch no process.

.EXAMPLE
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\qna-watchdog.ps1

.EXAMPLE
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\qna-watchdog.ps1 -Loop -IntervalSeconds 300
#>
[CmdletBinding()]
param(
    [string]$ProjectRoot = '',
    [string]$StateDir = '',
    [string]$DaemonPidFile = '',
    [string]$KillSwitchFile = '',
    [string]$CacheDir = '',
    [string]$LogPath = '',
    [int]$MaxStateAgeMinutes = 15,
    [int]$StaleHours = 72,
    [string]$LauncherPath = '',
    [string[]]$LauncherArgs = @(),
    [int]$MaxRestartsPerHour = 3,
    [int]$IntervalSeconds = 300,
    [switch]$Loop,
    [switch]$EnableRestart,
    [switch]$Repair,
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if ([string]::IsNullOrWhiteSpace($ProjectRoot)) {
    $ProjectRoot = Split-Path -Parent (Split-Path -Parent $PSCommandPath)
}

if ([string]::IsNullOrWhiteSpace($StateDir)) {
    $StateDir = Join-Path $ProjectRoot 'paper_state'
}
if ([string]::IsNullOrWhiteSpace($DaemonPidFile)) {
    $DaemonPidFile = Join-Path $ProjectRoot 'data\daemons\qna_daemon.pid'
}
if ([string]::IsNullOrWhiteSpace($KillSwitchFile)) {
    $KillSwitchFile = Join-Path $ProjectRoot 'data\kill_switch_state.json'
}
if ([string]::IsNullOrWhiteSpace($CacheDir)) {
    $CacheDir = Join-Path $ProjectRoot 'data\cached_ohlcv'
}
if ([string]::IsNullOrWhiteSpace($LogPath)) {
    $LogPath = Join-Path $ProjectRoot 'logs\qna-watchdog.log'
}

$script:Findings = New-Object System.Collections.Generic.List[string]
$script:Critical = New-Object System.Collections.Generic.List[string]

function Write-WatchdogLog {
    param([string]$Line)
    if ($DryRun) { return }
    $dir = Split-Path -Parent $LogPath
    if (-not [string]::IsNullOrWhiteSpace($dir) -and -not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    $stamp = (Get-Date).ToString('o')
    Add-Content -LiteralPath $LogPath -Value ("{0} {1}" -f $stamp, $Line) -Encoding UTF8
}

function Add-Finding {
    param([string]$Level, [string]$Code, [string]$Message)
    $line = "{0} {1} {2}" -f $Level, $Code, $Message
    $script:Findings.Add($line) | Out-Null
    Write-Host $line
    Write-WatchdogLog $line
    if ($Level -eq 'CRITICAL') {
        $script:Critical.Add($Code) | Out-Null
    }
}

function Get-PidFromFile {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return 0 }
    try {
        $raw = Get-Content -LiteralPath $Path -Raw -ErrorAction Stop
    } catch {
        return -1
    }
    if ($null -eq $raw) { return -1 }
    $raw = ([string]$raw).Trim()
    if ([string]::IsNullOrWhiteSpace($raw)) { return -1 }
    $procId = 0
    if (-not [int]::TryParse($raw, [ref]$procId)) { return -1 }
    if ($procId -le 0) { return -1 }
    return $procId
}

function Test-ProcessAlive {
    param([int]$ProcessId)
    $proc = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    return ($null -ne $proc)
}

function Get-KillSwitchHalts {
    $halts = New-Object System.Collections.Generic.List[string]
    if (-not (Test-Path -LiteralPath $KillSwitchFile)) {
        return ,$halts
    }
    try {
        $snapshot = Get-Content -LiteralPath $KillSwitchFile -Raw -ErrorAction Stop | ConvertFrom-Json
    } catch {
        Add-Finding 'CRITICAL' 'kill_switch_unreadable' $_.Exception.Message
        $halts.Add('unreadable') | Out-Null
        return ,$halts
    }
    if ($null -eq $snapshot) {
        Add-Finding 'CRITICAL' 'kill_switch_unreadable' 'state file is empty or null'
        $halts.Add('unreadable') | Out-Null
        return ,$halts
    }
    $global = $null
    if ($null -ne $snapshot.PSObject.Properties['global']) {
        $global = $snapshot.PSObject.Properties['global'].Value
    } elseif ($null -ne $snapshot.PSObject.Properties['status']) {
        # Legacy flat state: the top-level object IS the global slice.
        $global = $snapshot
    }
    if ($null -eq $global -or $null -eq $global.PSObject.Properties['status']) {
        Add-Finding 'CRITICAL' 'kill_switch_unreadable' 'state has no global/legacy status'
        $halts.Add('unreadable') | Out-Null
        return ,$halts
    }
    if ($global.status -eq 'active') {
        $halts.Add('global') | Out-Null
    }
    if ($null -ne $snapshot.PSObject.Properties['accounts']) {
        $accounts = $snapshot.PSObject.Properties['accounts'].Value
        if ($null -ne $accounts) {
            foreach ($prop in $accounts.PSObject.Properties) {
                if ($null -eq $prop.Value -or $null -eq $prop.Value.PSObject.Properties['status']) {
                    Add-Finding 'CRITICAL' 'kill_switch_unreadable' ("account {0} has no status" -f $prop.Name)
                    $halts.Add('unreadable') | Out-Null
                    continue
                }
                if ($prop.Value.status -eq 'active') {
                    $halts.Add([string]$prop.Name) | Out-Null
                }
            }
        }
    }
    return ,$halts
}

function Read-RestartHistory {
    $historyPath = Join-Path (Split-Path -Parent $LogPath) 'watchdog-restarts.json'
    if (-not (Test-Path -LiteralPath $historyPath)) {
        return @{ Path = $historyPath; Times = @() }
    }
    try {
        $raw = Get-Content -LiteralPath $historyPath -Raw -ErrorAction Stop
        if ([string]::IsNullOrWhiteSpace($raw)) {
            return @{ Path = $historyPath; Times = @() }
        }
        $parsed = $raw | ConvertFrom-Json
        $times = @()
        foreach ($item in @($parsed)) {
            $times += [string]$item
        }
        return @{ Path = $historyPath; Times = $times }
    } catch {
        Add-Finding 'WARN' 'restart_history_unreadable' $_.Exception.Message
        return @{ Path = $historyPath; Times = @() }
    }
}

function Write-RestartHistory {
    param([string]$Path, [string[]]$Times)
    $dir = Split-Path -Parent $Path
    if (-not [string]::IsNullOrWhiteSpace($dir) -and -not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    $json = ConvertTo-Json -InputObject @($Times) -Compress
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Path, $json, $utf8NoBom)
}

function Invoke-WatchdogPass {
    $script:Findings.Clear()
    $script:Critical.Clear()

    $halted = $false
    $daemonDown = $false

    # 1. Daemon liveness: canonical PID first, then the paper-state PID.
    $pidFile = $DaemonPidFile
    if (-not (Test-Path -LiteralPath $pidFile)) {
        $fallback = Join-Path $StateDir 'daemon.pid'
        if (Test-Path -LiteralPath $fallback) { $pidFile = $fallback }
    }
    if (-not (Test-Path -LiteralPath $pidFile)) {
        $daemonDown = $true
        Add-Finding 'CRITICAL' 'daemon_down' "no PID file at $pidFile"
    } else {
        $procId = Get-PidFromFile -Path $pidFile
        if ($procId -le 0) {
            $daemonDown = $true
            Add-Finding 'CRITICAL' 'daemon_down' "invalid PID in $pidFile"
        } elseif (-not (Test-ProcessAlive -ProcessId $procId)) {
            $daemonDown = $true
            Add-Finding 'CRITICAL' 'daemon_down' "PID $procId from $pidFile is not running"
        } else {
            Write-WatchdogLog "OK daemon_alive pid=$procId file=$pidFile"
        }
    }

    # 2. Paper-state freshness: stale is a hang; missing is a configuration
    #    warning because daemon mode may not write this file.
    $stateFile = Join-Path $StateDir 'state.json'
    if (Test-Path -LiteralPath $stateFile) {
        $ageMinutes = ((Get-Date) - (Get-Item -LiteralPath $stateFile).LastWriteTime).TotalMinutes
        if ($ageMinutes -gt $MaxStateAgeMinutes) {
            Add-Finding 'CRITICAL' 'state_stale' ("state.json is {0:N1} min old (max {1})" -f $ageMinutes, $MaxStateAgeMinutes)
        }
    } else {
        Add-Finding 'WARN' 'state_missing' "no state.json at $stateFile"
    }

    # 3. Kill switch: report only, never reset and never restart while halted.
    $halts = Get-KillSwitchHalts
    if ($halts.Count -gt 0) {
        $halted = $true
        Add-Finding 'CRITICAL' 'kill_switch_active' ("active scopes: {0}" -f ($halts -join ','))
    }

    # 4. OHLCV cache staleness: warning only. Refreshing needs a provider key.
    if (Test-Path -LiteralPath $CacheDir) {
        $cutoff = (Get-Date).AddHours(-1 * $StaleHours)
        $stale = @(Get-ChildItem -LiteralPath $CacheDir -Filter '*.csv' -File -ErrorAction SilentlyContinue |
            Where-Object { $_.LastWriteTime -lt $cutoff })
        if ($stale.Count -gt 0) {
            Add-Finding 'WARN' 'cache_stale' ("{0} CSV file(s) older than {1}h" -f $stale.Count, $StaleHours)
        }
    }

    # 5. Stale PID files: warn; delete only with -Repair and never the daemon PID.
    if (Test-Path -LiteralPath $StateDir) {
        $daemonFull = ''
        if (Test-Path -LiteralPath $pidFile) {
            $daemonFull = (Resolve-Path -LiteralPath $pidFile).Path
        }
        foreach ($file in @(Get-ChildItem -LiteralPath $StateDir -Filter '*.pid' -File -ErrorAction SilentlyContinue)) {
            if ($file.FullName -eq $daemonFull) { continue }
            $otherId = Get-PidFromFile -Path $file.FullName
            if ($otherId -le 0 -or -not (Test-ProcessAlive -ProcessId $otherId)) {
                Add-Finding 'WARN' 'stale_pid_file' $file.FullName
                if ($Repair -and -not $DryRun) {
                    Remove-Item -LiteralPath $file.FullName -Force
                    Write-WatchdogLog "REPAIRED removed_stale_pid=$($file.FullName)"
                }
            }
        }
    }

    # 6. Restart: explicit opt-in only, and never while halted or live-marked.
    if ($daemonDown) {
        $canRestart = $true
        if (-not $EnableRestart) {
            $canRestart = $false
            Write-Host 'RESTART_SKIPPED restart-not-enabled'
        } elseif ([string]::IsNullOrWhiteSpace($LauncherPath)) {
            $canRestart = $false
            Write-Host 'RESTART_REFUSED launcher-not-configured'
        } elseif ($halted) {
            $canRestart = $false
            Write-Host 'RESTART_REFUSED kill-switch-active'
        } elseif ($env:QNA_LIVE_TRADING -eq '1' -or $env:QNA_TRADING_ENABLED -eq 'true') {
            $canRestart = $false
            Write-Host 'RESTART_REFUSED live-trading-env'
        }

        if ($canRestart) {
            $history = Read-RestartHistory
            $cutoff = (Get-Date).AddHours(-1)
            $recent = @()
            foreach ($stamp in @($history.Times)) {
                $parsed = [datetime]::MinValue
                if ([datetime]::TryParse($stamp, [ref]$parsed) -and $parsed -ge $cutoff) {
                    $recent += $parsed.ToString('o')
                }
            }
            if ($recent.Count -ge $MaxRestartsPerHour) {
                $canRestart = $false
                Write-Host ("RESTART_REFUSED rate-limit={0}/hour" -f $MaxRestartsPerHour)
            }

            if ($canRestart) {
                if ($DryRun) {
                    Write-Host ("RESTART_WOULD_LAUNCH {0} {1}" -f $LauncherPath, ($LauncherArgs -join ' '))
                } else {
                    $savedLive = $env:QNA_LIVE_TRADING
                    $savedEnabled = $env:QNA_TRADING_ENABLED
                    $env:QNA_LIVE_TRADING = '0'
                    $env:QNA_TRADING_ENABLED = 'false'
                    try {
                        $argsToUse = @()
                        foreach ($a in @($LauncherArgs)) { $argsToUse += [string]$a }
                        if ($argsToUse.Count -gt 0) {
                            $child = Start-Process -FilePath $LauncherPath -ArgumentList $argsToUse -WorkingDirectory $ProjectRoot -WindowStyle Hidden -PassThru
                        } else {
                            $child = Start-Process -FilePath $LauncherPath -WorkingDirectory $ProjectRoot -WindowStyle Hidden -PassThru
                        }
                        $recent += (Get-Date).ToString('o')
                        Write-RestartHistory -Path $history.Path -Times $recent
                        Write-Host ("RESTART_LAUNCHED pid={0} launcher={1}" -f $child.Id, $LauncherPath)
                        Write-WatchdogLog ("RESTART_LAUNCHED pid={0} launcher={1}" -f $child.Id, $LauncherPath)
                    } catch {
                        Add-Finding 'CRITICAL' 'restart_failed' $_.Exception.Message
                    } finally {
                        if ($null -eq $savedLive) { Remove-Item Env:\QNA_LIVE_TRADING -ErrorAction SilentlyContinue } else { $env:QNA_LIVE_TRADING = $savedLive }
                        if ($null -eq $savedEnabled) { Remove-Item Env:\QNA_TRADING_ENABLED -ErrorAction SilentlyContinue } else { $env:QNA_TRADING_ENABLED = $savedEnabled }
                    }
                }
            }
        }
    }

    $status = 'healthy'
    $exitCode = 0
    if ($halted) {
        $status = 'halted'
        $exitCode = 2
    } elseif ($daemonDown -or $script:Critical.Count -gt 0) {
        $status = 'degraded'
        $exitCode = 1
    }
    Write-Host ("WATCHDOG_STATUS={0}" -f $status)
    Write-WatchdogLog ("WATCHDOG_STATUS={0}" -f $status)
    return $exitCode
}

$finalCode = 0
while ($true) {
    $finalCode = Invoke-WatchdogPass
    if (-not $Loop) { break }
    Start-Sleep -Seconds $IntervalSeconds
}
exit $finalCode
