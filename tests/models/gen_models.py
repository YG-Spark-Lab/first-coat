# -*- coding: utf-8 -*-
"""生成 3 个代表性测试模型（含孔洞 / 大接触面 / 斜棱），导出为全部输入格式。
网格格式来自 trimesh 模型；STEP 用 cadquery 实体重建同一几何后导出；binvox 手写编码器。"""
import os
import json
import trimesh
import numpy as np
from shapely.geometry import Polygon

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_generated')
os.makedirs(OUT, exist_ok=True)

def bool_union(meshes):
    return trimesh.boolean.union(meshes, engine='manifold')

def bool_diff(a, b):
    return trimesh.boolean.difference([a, b], engine='manifold')

def largest_body(mesh):
    parts = mesh.split()
    if len(parts) <= 1:
        return mesh
    biggest = max(parts, key=lambda m: m.volume)
    print('  [largest_body] %d parts, keep volume=%.1f (dropped %.1f)' % (
        len(parts), biggest.volume, sum(m.volume for m in parts) - biggest.volume))
    return biggest

def write_binvox(mesh, path, pitch=0.5):
    """工具 _load_binvox_mesh 方言：头 b=Bbox_min/B=Bbox_max/d=dims/'# N'调色板项数，
    5*N 字节调色板，RLE=(count≤255,value) 对，数据 x 最快→y→z。"""
    vox = mesh.voxelized(pitch=pitch).fill()       # subdivide 法只栅格化表面，必须 fill 填充实体
    matrix = np.asarray(vox.matrix).astype(bool)   # (nx, ny, nz)
    nx, ny, nz = matrix.shape
    # binvox 规范数据顺序：x 最快、再 y、再 z → 需转置为 (z,y,x) 再 C 序展平
    flat = matrix.transpose(2, 1, 0).reshape(-1)
    b_min = mesh.bounds[0].tolist()
    b_max = mesh.bounds[1].tolist()
    rle = bytearray()
    cur_val, cur_run = 0, 0
    for v in flat:
        v = 1 if v else 0
        if v == cur_val:
            cur_run += 1
        else:
            while cur_run > 0:
                c = min(cur_run, 255)
                rle.append(c); rle.append(cur_val); cur_run -= c
            cur_val, cur_run = v, 1
    while cur_run > 0:
        c = min(cur_run, 255)
        rle.append(c); rle.append(cur_val); cur_run -= c
    lines = ['binvox 1',
             'b %.6f %.6f %.6f' % tuple(b_min),
             'B %.6f %.6f %.6f' % tuple(b_max),
             'd %d %d %d' % (nx, ny, nz),
             '# 1']
    head = '\n'.join(lines).encode('ascii') + b'\n'
    palette = bytes([1, 255, 0, 0, 255])
    with open(path, 'wb') as f:
        f.write(head); f.write(palette); f.write(bytes(rle))

# ── M1：大底板(70×45) + 圆柱凸台 + 斜切方台凸台 + Ø6/Ø14 通孔 + 矩形槽 ──
def make_m1():
    base = trimesh.creation.box(extents=[70, 45, 6])
    base.apply_translation([0, 0, 3])
    boss_cyl = trimesh.creation.cylinder(radius=10, height=10, section=48)
    boss_cyl.apply_translation([-18, 10, 11])
    boss_box = trimesh.creation.box(extents=[16, 16, 12])
    boss_box.apply_translation([16, -8, 12])
    solid = bool_union([base, boss_cyl, boss_box])
    chop = trimesh.creation.box(extents=[30, 30, 14])
    chop.apply_transform(trimesh.transformations.rotation_matrix(np.radians(45), [0, 1, 0]))
    chop.apply_translation([5.4, -8, 22.2])
    solid = bool_diff(solid, chop)
    h6 = trimesh.creation.cylinder(radius=3, height=40, section=32)
    h6.apply_translation([24, 12, 20])
    h14 = trimesh.creation.cylinder(radius=7, height=40, section=48)
    h14.apply_translation([-8, -12, 20])
    slot = trimesh.creation.box(extents=[10, 4, 40])
    slot.apply_translation([-22, -12, 20])
    solid = bool_diff(bool_diff(solid, h6), h14)
    solid = bool_diff(solid, slot)
    return solid

# ── M2：梯形截面拉伸楔形件（全长斜棱面，高 22→8）+ 3 个 Z 向通孔 ──
def make_m2():
    prof = Polygon([(-25, 0), (25, 0), (25, 8), (-25, 22)])  # XZ 截面
    wedge = trimesh.creation.extrude_polygon(prof, 32)        # 沿 +Z 拉伸 32
    wedge.apply_transform(trimesh.transformations.rotation_matrix(np.radians(90), [1, 0, 0]))
    wedge.apply_translation([0, 16, 0])                       # 居中：y ∈ [-16,16]，底 z=0
    h8 = trimesh.creation.cylinder(radius=4, height=40, section=32)
    h8.apply_translation([-15, 0, 10])
    h3a = trimesh.creation.cylinder(radius=1.5, height=40, section=24)
    h3a.apply_translation([0, 8, 10])
    h3b = trimesh.creation.cylinder(radius=1.5, height=40, section=24)
    h3b.apply_translation([12, -8, 10])
    solid = bool_diff(bool_diff(wedge, h8), h3a)
    solid = bool_diff(solid, h3b)
    return solid

# ── M3：圆环(Ø50/Ø28×14) + 环带 4×Ø4 孔 + 斜顶矩形凸台(带Ø5孔) ──
def make_m3():
    ring = trimesh.creation.cylinder(radius=25, height=14, section=96)
    ring.apply_translation([0, 0, 7])
    bore = trimesh.creation.cylinder(radius=14, height=30, section=96)
    bore.apply_translation([0, 0, 7])
    solid = bool_diff(ring, bore)
    for ang in (45, 135, 225, 315):
        a = np.radians(ang)
        h = trimesh.creation.cylinder(radius=2, height=30, section=24)
        h.apply_translation([19.5 * np.cos(a), 19.5 * np.sin(a), 7])
        solid = bool_diff(solid, h)
    tb = trimesh.creation.box(extents=[14, 10, 22])
    tb.apply_translation([19.5, 0, 22])
    solid = bool_union([solid, tb])
    chop = trimesh.creation.box(extents=[24, 16, 16])
    chop.apply_transform(trimesh.transformations.rotation_matrix(np.radians(38), [0, 1, 0]))
    chop.apply_translation([13.3, 0, 37.5])
    solid = bool_diff(solid, chop)
    h5 = trimesh.creation.cylinder(radius=2.5, height=26, section=24)
    h5.apply_translation([19.5, 0, 24])
    solid = bool_diff(solid, h5)
    return solid

MODELS = {'M1': make_m1, 'M2': make_m2, 'M3': make_m3}
MESH_FORMATS = ['stl', 'obj', 'ply', 'gltf', 'glb', 'off', 'dae', '3mf']

# ── STEP：cadquery 实体重建同一几何（Shape 级 fuse/cut 链，绕开 Workplane.union 的 HashCode 缺陷）──
def make_step(name, path):
    import cadquery as cq
    V = lambda w: w.val()
    if name == 'M1':
        s = V(cq.Workplane("XY").box(70, 45, 6).translate((0, 0, 3)))
        s = s.fuse(V(cq.Workplane("XY").circle(10).extrude(10).translate((-18, 10, 6))))
        s = s.fuse(V(cq.Workplane("XY").rect(16, 16).extrude(12).translate((16, -8, 6))))
        s = s.cut(V(cq.Workplane("XY").box(30, 30, 14).rotate((0, 0, 0), (0, 1, 0), 45).translate((5.4, -8, 22.2))))
        s = s.cut(V(cq.Workplane("XY").circle(3).extrude(40).translate((24, 12, 0))))
        s = s.cut(V(cq.Workplane("XY").circle(7).extrude(40).translate((-8, -12, 0))))
        s = s.cut(V(cq.Workplane("XY").rect(10, 4).extrude(40).translate((-22, -12, 0))))
    elif name == 'M2':
        # 与 trimesh 版一致：XZ 梯形（x=-25 高 22 → x=+25 高 8），沿法向拉伸 32 后居中，底 z=0
        s = V(cq.Workplane("XZ").moveTo(-25, 0).lineTo(25, 0).lineTo(25, 8).lineTo(-25, 22).close()
              .extrude(32).translate((0, 16, 0)))
        s = s.cut(V(cq.Workplane("XY").circle(4).extrude(40).translate((-15, 0, 0))))
        s = s.cut(V(cq.Workplane("XY").circle(1.5).extrude(40).translate((0, 8, 0))))
        s = s.cut(V(cq.Workplane("XY").circle(1.5).extrude(40).translate((12, -8, 0))))
    elif name == 'M3':
        s = V(cq.Workplane("XY").circle(25).circle(14).extrude(14))      # z∈[0,14]
        for ang in (45, 135, 225, 315):
            a = np.radians(ang)
            s = s.cut(V(cq.Workplane("XY").circle(2).extrude(30).translate((19.5 * np.cos(a), 19.5 * np.sin(a), 0))))
        s = s.fuse(V(cq.Workplane("XY").rect(14, 10).extrude(22).translate((19.5, 0, 11))))   # z∈[11,33]
        s = s.cut(V(cq.Workplane("XY").box(24, 16, 16).rotate((0, 0, 0), (0, 1, 0), 38).translate((20.3, 0, 37.5))))
        s = s.cut(V(cq.Workplane("XY").circle(2.5).extrude(26).translate((19.5, 0, 11))))      # z∈[11,37]
    else:
        raise KeyError(name)
    cq.exporters.export(cq.Workplane(obj=s), path)

def export_all(mesh, name):
    d = os.path.join(OUT, name)
    os.makedirs(d, exist_ok=True)
    res = {}
    for fmt in MESH_FORMATS:
        p = os.path.join(d, f'{name}.{fmt}')
        try:
            mesh.export(p)
            res[fmt] = os.path.getsize(p)
        except Exception as e:
            res[fmt] = f'FAIL: {e}'
    try:
        make_step(name, os.path.join(d, f'{name}.step'))
        res['step'] = os.path.getsize(os.path.join(d, f'{name}.step'))
    except Exception as e:
        res['step'] = f'FAIL: {e}'
    try:
        write_binvox(mesh, os.path.join(d, f'{name}.binvox'))
        res['binvox'] = os.path.getsize(os.path.join(d, f'{name}.binvox'))
    except Exception as e:
        res['binvox'] = f'FAIL: {e}'
    return res

if __name__ == '__main__':
    report = {}
    for name, fn in MODELS.items():
        m = fn()
        m = largest_body(m)
        m.merge_vertices()
        m.apply_translation([0, 0, -m.bounds[0][2]])
        rep = {
            'dims': [round(float(x), 3) for x in m.extents],
            'volume': round(float(m.volume), 2),
            'faces': int(len(m.faces)),
            'watertight': bool(m.is_watertight),
            'body_count': int(len(m.split())),
        }
        rep['exports'] = export_all(m, name)
        report[name] = rep
        print(name, rep)
    with open(os.path.join(OUT, '_ref.json'), 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print('DONE')
