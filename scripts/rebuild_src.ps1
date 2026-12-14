# Rebuild first-coat-v<version>-source.zip and dist/SHA256SUMS.txt.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\rebuild_src.ps1 [-Runtime <dir>] [-Version x.y.z]
#   <dir> must contain python.exe (the bundled runtime).
#   Defaults to $env:FIRSTCOAT_RUNTIME when -Runtime is omitted.
param(
    [string]$Runtime = $env:FIRSTCOAT_RUNTIME,
    [string]$Version = '1.0.1'
)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path $PSScriptRoot -Parent
if (-not $Runtime) {
    throw 'Runtime not specified: pass -Runtime or set $env:FIRSTCOAT_RUNTIME'
}
$code = @'
import zipfile, hashlib, pathlib, os, sys
ROOT = pathlib.Path(os.environ['FIRSTCOAT_ROOT'])
DIST = ROOT / 'dist'
VERSION = os.environ.get('FIRSTCOAT_VERSION', '1.0.1')
src_zip = DIST / ('first-coat-v%s-source.zip' % VERSION)
if src_zip.exists():
    src_zip.unlink()
# Round 96: delegate enumeration to build_variants.iter_source_files instead of
# repeating the exclusion sets here. The private copy had drifted: it lacked the
# dist_archive entry added in round 95, so running this script today would have
# written the archived v1.0.0/v1.0.1 portable ZIPs (~396 MB) into the source zip.
# One filter, one truth - the same anchor as the round-90 anti-bypass guard.
sys.path.insert(0, str(ROOT))
import build_variants as bv
with zipfile.ZipFile(src_zip, 'w', zipfile.ZIP_DEFLATED) as z:
    for p in bv.iter_source_files(ROOT):
        z.write(p, pathlib.Path('first-coat') / p.relative_to(ROOT))
print('source zip rebuilt:', src_zip.stat().st_size / 1e6, 'MB')

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()

with open(DIST / 'SHA256SUMS.txt', 'w') as f:
    for p in sorted(DIST.glob('*.zip')):
        f.write('%s  %s\n' % (sha256_file(p), p.name))
print('SHA256SUMS updated')
'@
$env:FIRSTCOAT_ROOT = $repoRoot
$env:FIRSTCOAT_VERSION = $Version
$tempPy = [IO.Path]::Combine($env:TEMP, 'rebuild_src.py')
[IO.File]::WriteAllText($tempPy, $code, (New-Object System.Text.UTF8Encoding $false))
try {
    & (Join-Path $Runtime 'python.exe') $tempPy
}
finally {
    Remove-Item $tempPy -ErrorAction SilentlyContinue
}
exit $LASTEXITCODE
