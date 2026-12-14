# Build all FirstCoat release ZIP variants via build_variants.py.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\do_build.ps1 [-Runtime <dir>] [-Version x.y.z]
#   <dir> must contain python.exe (the bundled runtime).
#   Defaults to $env:FIRSTCOAT_RUNTIME when -Runtime is omitted.
#   -Version forwards the release version (tag without the leading v); omit
#   it only when building for the already-released default in build_variants.
param(
    [string]$Runtime = $env:FIRSTCOAT_RUNTIME,
    [string]$Version
)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path $PSScriptRoot -Parent
$builder = Join-Path $repoRoot 'build_variants.py'
if (-not $Runtime) {
    throw 'Runtime not specified: pass -Runtime or set $env:FIRSTCOAT_RUNTIME'
}
# Round 82: forward the release version so built ZIP names follow the tag.
# Without this, every build silently used the default version and a new tag
# would ship ZIP names mismatching the tag-derived notes links (round 45).
# Array splatting keeps each entry a single argument even with spaces.
$buildArgs = @($builder, '--runtime', $Runtime)
if ($Version) { $buildArgs += @('--version', $Version) }
& (Join-Path $Runtime 'python.exe') @buildArgs
exit $LASTEXITCODE
