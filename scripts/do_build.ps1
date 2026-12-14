# Build all FirstCoat release ZIP variants via build_variants.py.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\do_build.ps1 [-Runtime <dir>]
#   <dir> must contain python.exe (the bundled runtime).
#   Defaults to $env:FIRSTCOAT_RUNTIME when -Runtime is omitted.
param([string]$Runtime = $env:FIRSTCOAT_RUNTIME)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path $PSScriptRoot -Parent
$builder = Join-Path $repoRoot 'build_variants.py'
if (-not $Runtime) {
    throw 'Runtime not specified: pass -Runtime or set $env:FIRSTCOAT_RUNTIME'
}
& (Join-Path $Runtime 'python.exe') $builder --runtime $Runtime
exit $LASTEXITCODE
