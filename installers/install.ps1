<#
.SYNOPSIS
  Launcher for install.py on Windows (PowerShell 5.1 and 7). Flags are passed through unchanged:
  --scope user|workspace  --target DIR  --components a,b  --dry-run  --uninstall
  --force  --yes  --update  --python CMD  --verbose
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File installers\install.ps1 --dry-run
.NOTES
  This file only locates Python 3 and runs install.py. Exits non-zero on failure.
#>
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$script = Join-Path $here 'install.py'

function Test-Python3 {
    param([string]$Exe, [string[]]$Prefix)
    if (-not (Get-Command $Exe -ErrorAction SilentlyContinue)) { return $false }
    try {
        $out = & $Exe @Prefix -c 'import sys; print(sys.version_info[0])' 2>$null
        return ($LASTEXITCODE -eq 0 -and "$out".Trim() -eq '3')
    } catch {
        return $false
    }
}

$exe = $null
$prefix = @()
if (Test-Python3 'py' @('-3')) { $exe = 'py'; $prefix = @('-3') }
elseif (Test-Python3 'python' @()) { $exe = 'python' }
elseif (Test-Python3 'python3' @()) { $exe = 'python3' }

if (-not $exe) {
    [Console]::Error.WriteLine('error: Python 3 not found (tried py -3, python, python3). Install Python 3.8 or newer.')
    exit 1
}

& $exe @prefix $script @args
exit $LASTEXITCODE
