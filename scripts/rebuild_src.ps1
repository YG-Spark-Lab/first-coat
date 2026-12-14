# Rebuild first-coat-v<version>-source.zip and dist/SHA256SUMS.txt.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\rebuild_src.ps1 [-Runtime <dir>] [-Version x.y.z]
#   <dir> must contain python.exe (the bundled runtime).
#   Defaults to $env:FIRSTCOAT_RUNTIME when -Runtime is omitted.
param(
    [string]$Runtime = $env:FIRSTCOAT_RUNTIME,
    [string]$Version = '1.0.0'
)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path $PSScriptRoot -Parent
if (-not $Runtime) {
    throw 'Runtime not specified: pass -Runtime or set $env:FIRSTCOAT_RUNTIME'
}
$code = @'
import zipfile, hashlib, pathlib, os
ROOT = pathlib.Path(os.environ['FIRSTCOAT_ROOT'])
DIST = ROOT / 'dist'
VERSION = os.environ.get('FIRSTCOAT_VERSION', '1.0.0')
src_zip = DIST / ('first-coat-v%s-source.zip' % VERSION)
if src_zip.exists():
    src_zip.unlink()
skip_parts = {'runtime', 'dist', '__pycache__', '.git', '_generated'}
skip_names = {'firstcoat_settings.json', 'firstcoat_en_settings.json',
              'banner_raw.png', 'favicon_b64.txt'}
with zipfile.ZipFile(src_zip, 'w', zipfile.ZIP_DEFLATED) as z:
    for p in sorted(ROOT.rglob('*')):
        if (p.is_file() and p.name not in skip_names
                and not any(s in p.parts for s in skip_parts)):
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
