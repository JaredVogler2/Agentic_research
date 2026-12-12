<#
.SYNOPSIS
  Pull the latest repo (git pull --ff-only) and rerun the installer. Extra flags are passed through.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File installers\sync.ps1 --scope user
#>
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
& (Join-Path $here 'install.ps1') '--update' '--yes' @args
exit $LASTEXITCODE
