# -*- coding: utf-8 -*-
"""FirstCoat v1.6.0 release builder.

Builds the 2 portable editions + source zip + SHA256SUMS:
  FirstCoat-v{V}-win64-native.zip
  FirstCoat-v{V}-win64-STL-only.zip
  first-coat-v{V}-source.zip
  SHA256SUMS.txt

The variant split keeps the native edition gating
INPUT_EXTS = 13 mesh formats (STL/3MF/OBJ/PLY/GLTF/GLB/DAE/OFF/BINVOX/STEP/STP/IGES/IGS) and
OUTPUT_FORMATS = 7 (STL/3MF/OBJ/PLY/GLTF/OFF/DAE); the STL-only edition keeps
INPUT_EXTS={'.stl'}, OUTPUT_FORMATS=['stl']. Both share one Chinese-UI
firstcoat.py differing only in gate constants; the UI is Chinese-only.
check_stl_only() validates the STL-only variant source.

Usage:
  python build_variants.py --runtime <path-to-runtime-dir>   # full build into dist/
  python build_variants.py --check-only                      # validate source, no zips
"""
import sys
import shutil
import zipfile
import hashlib
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent
DIST = ROOT / 'dist'
VERSION = '1.6.0'


def check_stl_only(src_path):
    """Validate that src_path is STL in / STL out only."""
    text = src_path.read_text(encoding='utf-8')

    m = re.search(r"INPUT_EXTS = \{([^}]*)\}", text)
    assert m, 'INPUT_EXTS anchor not found'
    exts = sorted(set(re.findall(r"""['"]([.][a-z0-9]+)['"]""", m.group(1))))
    assert exts == ['.stl'], 'INPUT_EXTS must be STL-only, got %s' % exts

    m = re.search(r"OUTPUT_FORMATS = \[([^\]]*)\]", text)
    assert m, 'OUTPUT_FORMATS anchor not found'
    fmts = re.findall(r"""['"]([a-z0-9]+)['"]""", m.group(1))
    assert fmts == ['stl'], 'OUTPUT_FORMATS must be [stl] only, got %s' % fmts

    return ['INPUT_EXTS=={.stl}', 'OUTPUT_FORMATS==[stl]']


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


LAUNCHER = (
    '@echo off\r\nchcp 65001 >nul\r\n'
    'rem Prefer system Python; fall back to the bundled runtime.\r\n'
    'where python >nul 2>&1\r\n'
    'if %errorlevel%==0 (\r\n    python "%~dp0{tgt}"\r\n) else (\r\n'
    '    "%~dp0runtime\\python.exe" "%~dp0{tgt}"\r\n)\r\n'
)


def build_edition(name, code_file, zh, runtime_src):
    """Assemble one portable edition folder and zip it."""
    stage_root = DIST / 'stage'
    stage = stage_root / name
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)

    # v1.0.0 ships a single Chinese-UI firstcoat.py in both editions
    shutil.copy2(code_file, stage / 'firstcoat.py')
    for f in ('install.bat', 'install.ps1', 'setup_env.bat',
              'uninstall.bat', 'uninstall.ps1', 'requirements.txt', 'LICENSE'):
        src = ROOT / f
        if src.exists():
            shutil.copy2(src, stage / f)
    shutil.copy2(ROOT / ('README.zh-CN.md' if zh else 'README.md'),
                 stage / ('说明.txt' if zh else 'README.txt'))
    (stage / 'run.bat').write_text(LAUNCHER.format(tgt='firstcoat.py'), encoding='utf-8')

    if runtime_src:
        print('  copying runtime (539MB)...')
        shutil.copytree(runtime_src, stage / 'runtime')

    zip_path = DIST / (name + '.zip')
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(stage.rglob('*')):
            if p.is_file():
                z.write(p, p.relative_to(stage_root))
    print('  ->', zip_path.name, '%.1f MB' % (zip_path.stat().st_size / 1e6))
    return zip_path


def main():
    args = sys.argv[1:]
    code = ROOT / 'firstcoat.py'

    if '--check-only' in args:
        checks = check_stl_only(code)
        print('[OK] v%s is natively STL-only: %s' % (VERSION, checks))
        return

    runtime_src = None
    if '--runtime' in args:
        runtime_src = pathlib.Path(args[args.index('--runtime') + 1])
        if not runtime_src.exists():
            print('runtime dir not found:', runtime_src)
            sys.exit(1)

    DIST.mkdir(exist_ok=True)
    plan = [
        ('FirstCoat-v%s-win64-native' % VERSION, True),
        ('FirstCoat-v%s-win64-STL-only' % VERSION, True),
    ]
    built = []
    for name, zh_ed in plan:
        print('[BUILD]', name)
        built.append(build_edition(name, code, zh_ed, runtime_src))

    # source zip (repo snapshot without runtime/dist/generated models/local state)
    src_zip = DIST / ('first-coat-v%s-source.zip' % VERSION)
    skip_parts = {'runtime', 'dist', '__pycache__', '.git', '_generated'}
    skip_names = {'firstcoat_settings.json', 'banner_raw.png', 'favicon_b64.txt'}
    with zipfile.ZipFile(src_zip, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in sorted(ROOT.rglob('*')):
            rel = p.relative_to(ROOT)
            if (p.is_file() and p.name not in skip_names
                    and not any(s in rel.parts for s in skip_parts)):
                z.write(p, pathlib.Path('first-coat') / rel)
    built.append(src_zip)

    with open(DIST / 'SHA256SUMS.txt', 'w') as f:
        for p in sorted(DIST.glob('*.zip')):
            f.write('%s  %s\n' % (sha256_file(p), p.name))

    print('\nDONE. dist/:')
    for p in sorted(DIST.glob('*.zip')):
        print('  %-55s %.1f MB' % (p.name, p.stat().st_size / 1e6))


if __name__ == '__main__':
    main()
