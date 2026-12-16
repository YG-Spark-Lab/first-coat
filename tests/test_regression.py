# -*- coding: utf-8 -*-
"""FirstCoat regression tests.

Generates 3 representative models (holes / large contact face / diagonal edges)
via tests/models/gen_models.py, runs generate_film on each and asserts:
  - output file is produced and non-trivial
  - result mesh is watertight
  - result is a single body (boolean union on)
  - volume increased (film added) and bbox grew by ~outward offset

All paths are relative; models are generated into tests/models/_generated/.

Run:  python tests/test_regression.py
"""
import os
import sys
import json
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests', 'models'))

import gen_models  # noqa: E402
from firstcoat import generate_film, load_mesh  # noqa: E402

GEN_DIR = os.path.join(ROOT, 'tests', 'models', '_generated')
os.makedirs(GEN_DIR, exist_ok=True)

CFG = {
    'thickness': 0.1, 'layer': 0.2, 'outward': 7.0, 'mode': 'hull',
    'fill_holes': True, 'boolean_union': True,
    'skip_small': 0.0, 'skip_large': 0.0,
    'orientation': 'original', 'add_film': True, 'output_fmt': 'stl',
}

EXPECTED = {  # from the v1.0.0 format-verification run (inputs)
    'M1': {'dims': (70, 45, 18), 'volume': 22288.73},
    'M2': {'dims': (50, 32, 22), 'volume': 22853.99},
    'M3': {'dims': (51.5, 50, 33), 'volume': 19792.97},
}

failures = []


def check(name, cond, detail=''):
    status = 'PASS' if cond else 'FAIL'
    print('[%s] %s %s' % (status, name, detail))
    if not cond:
        failures.append(name)


def run_one(name):
    print('\n=== %s ===' % name)
    mesh = gen_models.largest_body(gen_models.MODELS[name]())
    mesh.merge_vertices()
    mesh.apply_translation([0, 0, -mesh.bounds[0][2]])
    inp = os.path.join(GEN_DIR, '%s.stl' % name)
    mesh.export(inp)

    exp = EXPECTED[name]
    check('%s input volume' % name,
          abs(mesh.volume - exp['volume']) / exp['volume'] < 0.02,
          'got %.2f, expect ~%.2f' % (mesh.volume, exp['volume']))

    out = os.path.join(GEN_DIR, '%s_filled.stl' % name)
    if os.path.exists(out):
        os.remove(out)
    logs = []
    generate_film(inp, out, dict(CFG), log=logs.append)

    check('%s output exists' % name, os.path.exists(out) and os.path.getsize(out) > 10000)
    res = load_mesh(out)
    check('%s watertight' % name, res.is_watertight)
    check('%s single body' % name, len(res.split()) == 1,
          'bodies=%d' % len(res.split()))
    # 膜厚 0.1mm，体积增量 = 膜外环面积 × 0.1（占比小属正常），只要求确实增加且不离谱
    check('%s volume increased' % name,
          mesh.volume < res.volume < mesh.volume * 1.5,
          'in %.2f -> out %.2f (+%.1f%%)' % (
              mesh.volume, res.volume, (res.volume / mesh.volume - 1) * 100))
    # hull mode + 7mm outward: bbox XY grows by ~14mm total
    d = res.extents - mesh.extents
    check('%s footprint expanded' % name,
          abs(d[0] - 14) < 2 and abs(d[1] - 14) < 2,
          'dxy=(%.2f, %.2f)' % (d[0], d[1]))
    check('%s zero Z penalty' % name, abs(d[2]) < 0.15,
          'dz=%.3f' % d[2])


def main():
    for name in ('M1', 'M2', 'M3'):
        try:
            run_one(name)
        except Exception as e:  # noqa: BLE001
            check('%s exception' % name, False, repr(e))
    print('\n==== %d failure(s) ====' % len(failures))
    if failures:
        print(failures)
        sys.exit(1)
    print('ALL PASS')


if __name__ == '__main__':
    main()
