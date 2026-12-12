@echo off
setlocal
if not "%VAULT_SYNC%"=="" goto :check
for %%I in (vault-sync.bat) do set "VAULT_SYNC=%%~$PATH:I"
if "%VAULT_SYNC%"=="" (
    echo ERROR: vault-sync.bat not found. Set VAULT_SYNC to its full path or add it to PATH. 1>&2
    exit /b 1
)
:check
if not exist "%VAULT_SYNC%" (
    echo ERROR: VAULT_SYNC does not exist: %VAULT_SYNC% 1>&2
    exit /b 1
)
call "%VAULT_SYNC%" < nul
