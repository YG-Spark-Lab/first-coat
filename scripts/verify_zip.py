# -*- coding: utf-8 -*-
"""Verify built zips: structure, STL-only patches, launcher, docs."""
import zipfile
import sys
import os

DIST = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', 'dist'))

checks = [
    ('FirstCoat-v1.0.0-win64-full-zh-CN.zip', True, False),
    ('FirstCoat-v1.0.0-win64-full-en-US.zip', False, False),
    ('FirstCoat-v1.0.0-win64-STL-only-zh-CN.zip', True, True),
    ('FirstCoat-v1.0.0-win64-STL-only-en-US.zip', False, True),
]

fails = []
for name, zh, stl_only in checks:
    errs = []
    def chk(cond, msg):
        print(('  PASS ' if cond else '  FAIL ') + msg)
        if not cond:
            errs.append(msg)

    z = zipfile.ZipFile(os.path.join(DIST, name))
    entries = z.namelist()
    top = entries[0].split('/')[0]
    code_name = top + ('/firstcoat.py' if zh else '/firstcoat_en.py')
    code = z.read(code_name).decode('utf-8')
    runbat = z.read(top + '/run.bat').decode('utf-8')
    has_runtime = any(e.startswith(top + '/runtime/python.exe') for e in entries)

    print('[ZIP]', name)
    chk(top.startswith('FirstCoat-v1.0.0-'), 'top folder: ' + top)
    chk('VERSION = "1.0.0"' in code, 'VERSION 1.0.0')
    chk(has_runtime, 'runtime bundled (%d entries)' % len(entries))
    chk(top + ('/说明.txt' if zh else '/README.txt') in entries, 'one-pager present')
    chk(top + '/LICENSE' in entries, 'LICENSE present')
    chk(('firstcoat_en.py' in runbat) == (not zh), 'launcher points to right code')
    if stl_only:
        chk("INPUT_EXTS = {'.stl'}" in code, 'INPUT_EXTS narrowed')
        chk("OUTPUT_FORMATS = ['stl']" in code, 'OUTPUT_FORMATS narrowed')
        chk('STL-only Edition' in code, 'badge injected')
        chk('accept=".stl"' in code, 'file picker narrowed')
    else:
        chk('.gltf' in code and '.binvox' in code, 'full format set present')
        chk('STL-only Edition' not in code, 'no STL-only badge in full')
    if errs:
        fails.append((name, errs))
    z.close()

print('\n==== %d failed zip(s) ====' % len(fails))
for f in fails:
    print(f)
sys.exit(1 if fails else 0)
