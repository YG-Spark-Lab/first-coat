#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FirstCoat — 首层附着膜生成器 v1.9.0 (Web UI)
启动本地服务器，浏览器打开操作界面。

核心功能：在 STL/3MF/OBJ/PLY/GLTF/GLB/DAE/OFF/BINVOX 等模型的底面生成一层薄附着膜，替代筏层(raft)。
扩展功能：打印朝向预设、模型信息面板、批量处理、多格式输入输出。

MIT License. Copyright (c) 2026 YG-Spark-Lab
"""
import os, sys, json, threading, queue, webbrowser, time, tempfile, urllib.parse
import shutil, stat
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

# ── 依赖检测 ──────────────────────────────────────────────
_missing = []
for _m in ('numpy', 'trimesh', 'shapely', 'manifold3d'):
    try:
        __import__(_m)
    except ImportError:
        _missing.append(_m)
if _missing:
    print(f"缺少依赖: {', '.join(_missing)}")
    print("请运行 setup_env.bat 或: pip install " + " ".join(_missing))
    input("按回车退出...")
    sys.exit(1)

import numpy as np
import trimesh
import shapely
from shapely.geometry import Polygon
from shapely.ops import unary_union

APP_DIR = Path(__file__).resolve().parent
SETTINGS_FILE = APP_DIR / "firstcoat_settings.json"
# 端口可被环境变量 FF_PORT 覆盖（便于多语言版本并行运行）
try:
    PORT = int(os.environ.get('FF_PORT', 18790))
except ValueError:
    PORT = 18790
VERSION = "1.9.0"

# 支持的输入/输出格式（B 层：A 基座 + 3MF，3MF 导出依赖 lxml）
CAD_EXTS = {'.step', '.stp', '.iges', '.igs'}
INPUT_EXTS = {'.stl', '.3mf', '.obj', '.ply', '.gltf', '.glb', '.dae', '.off', '.binvox', '.step', '.stp', '.iges', '.igs'}
OUTPUT_FORMATS = ['stl', '3mf', 'obj', 'ply', 'gltf', 'off', 'dae']

# 上传体积上限：Content-Length 超限前置拒绝（413，不读包体），包体分块落盘不整包入内存
MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024   # 2 GiB：远大于常见网格模型，足以拦截异常请求
MAX_JSON_BODY_BYTES = 16 * 1024 * 1024      # 16 MiB：其余 JSON 端点请求体上限（前端参数体不足 1 KB）
UPLOAD_CHUNK = 1024 * 1024                  # 1 MiB 分块落盘步长，上传内存占用恒定
UPLOAD_TMP_PREFIX = 'firstcoat_'             # 上传临时目录前缀：mkdtemp 与启动清理共用同一常量
UPLOAD_TMP_MAX_AGE = 24 * 3600               # 遗留上传目录清理阈值：24 小时（秒）

# 打印朝向预设
ORIENTATIONS = {
    'original':   {'label': '无旋转',       'axis': None, 'angle': None},
    'flip_180':   {'label': '翻转 180°',    'axis': 'z',  'angle': 180},
    'rot_x_90':   {'label': '绕 X 轴 90°',  'axis': 'x',  'angle': 90},
    'rot_x_-90':  {'label': '绕 X 轴 -90°', 'axis': 'x',  'angle': -90},
    'rot_y_90':   {'label': '绕 Y 轴 90°',  'axis': 'y',  'angle': 90},
    'rot_y_-90':  {'label': '绕 Y 轴 -90°', 'axis': 'y',  'angle': -90},
}

# ═══════════════════════════════════════════════════════════
# 核心引擎
# ═══════════════════════════════════════════════════════════

def _voxel_grid_to_mesh(grid, voxel_size, origin):
    """bool 体素网格 → 方块网格（共面合并，水密）。
    grid[i,j,k] 对应立方体 [origin+(i,j,k)*s, origin+(i+1,j+1,k+1)*s]。
    仅输出暴露在外的面（邻居为空），最后按体积符号校正朝向。"""
    if grid.size == 0 or not grid.any():
        raise RuntimeError("体素数据为空")
    g = np.pad(grid, 1)  # False 边界，越界邻居视为空
    all_v, all_f = [], []
    vbase = 0
    inner = (slice(1, -1),) * 3
    for axis in range(3):
        for sign in (0, 1):  # 0=负侧面 1=正侧面
            sl_n = list(inner)
            sl_n[axis] = slice(2, None) if sign else slice(None, -2)
            mask = g[inner] & ~g[tuple(sl_n)]
            idx = np.argwhere(mask)  # (N,3)
            if len(idx) == 0:
                continue
            others = [i for i in range(3) if i != axis]
            b, c = others
            N = len(idx)
            p = idx[:, axis] + sign
            corners = np.zeros((N, 4, 3), dtype=np.float64)
            for ci, (bo, co) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
                corners[:, ci, b] = idx[:, b] + bo
                corners[:, ci, c] = idx[:, c] + co
            corners[:, :, axis] = p[:, None]
            verts = corners.reshape(-1, 3) * voxel_size + origin
            # 每个四边形独立 4 顶点：第 j 个四边形的顶点基址是 vbase + 4*j
            faces = np.empty((2 * N, 3), dtype=np.uint32)
            qbase = (vbase + 4 * np.arange(N))[:, None]
            faces[0::2] = qbase + np.array([0, 1, 2])
            faces[1::2] = qbase + np.array([0, 2, 3])
            all_v.append(verts)
            all_f.append(faces)
            vbase += 4 * N
    mesh = trimesh.Trimesh(vertices=np.vstack(all_v),
                           faces=np.vstack(all_f), process=True)
    # 各面绕向不一致（不同轴叉乘方向不同），用 fix_normals 按封闭体统一朝外
    try:
        trimesh.repair.fix_normals(mesh)
    except Exception:
        if mesh.volume < 0:
            mesh.invert()
    return mesh


def _load_binvox_mesh(inp):
    """标准 binvox 规范读取（patrickmin.com 规范：b/B/d/# 头 + 调色板 + RLE 数据）。
    trimesh 的加载器只认自家方言头（dim/translate/scale/data），读不了标准文件，
    这里自写解析：RLE 解码为体素网格后走 _voxel_grid_to_mesh。"""
    data = open(str(inp), 'rb').read()
    if not data.startswith(b'binvox 1'):
        raise RuntimeError("不是 binvox 1 格式文件")
    header, pos = {}, 0
    n = len(data)
    while pos < n:
        eol = data.find(b'\n', pos)
        if eol < 0:
            eol = n
        line = data[pos:eol]
        pos = eol + 1
        try:
            s = line.decode('ascii').strip()
        except UnicodeDecodeError:
            pos -= len(line) + 1  # 回退到二进制起点（调色板+RLE 数据）
            break
        if not s or s == 'binvox 1':
            continue
        parts = s.split()
        if s.startswith('#'):
            # 规范里 "# N" 既是注释语法也是调色板数量声明
            header['palette'] = int(parts[1]) if len(parts) > 1 else 0
            continue
        header[parts[0]] = parts[1:]
    if 'b' not in header or 'B' not in header or 'd' not in header:
        raise RuntimeError("binvox 头部不完整（缺 b/B/d）")
    bbox_min = np.array(header['b'], dtype=float)
    bbox_max = np.array(header['B'], dtype=float)
    dims = np.array(header['d'], dtype=np.int64)
    palette_n = header.get('palette', 0)
    # 跳过调色板（(index,R,G,B,A) × N；N=0 时按 1 项计）
    pos += 5 * (palette_n if palette_n > 0 else 1)
    rle = np.frombuffer(data[pos:], dtype=np.uint8)
    if len(rle) < 2 or len(rle) % 2:
        raise RuntimeError("binvox 数据段损坏（RLE 长度异常）")
    counts = rle[0::2].astype(np.int32)
    values = rle[1::2]
    total = int(dims[0] * dims[1] * dims[2])
    flat = np.repeat(values, counts)
    if len(flat) < total:
        raise RuntimeError("binvox RLE 数据不足以填满体素网格（文件损坏）")
    # 数据顺序 x 最快、然后 y、然后 z → 展开为完整 (x,y,z) 网格（全层）
    grid = flat[:total].reshape(int(dims[2]), int(dims[1]), int(dims[0])).transpose(2, 1, 0) > 0
    voxel_size = (bbox_max - bbox_min) / dims
    return _voxel_grid_to_mesh(grid, voxel_size, bbox_min)


def _load_cad_mesh(inp):
    """STEP/IGES CAD 读取：OCP(OCC 内核) ReadFile → TransferRoots → BRepMesh 三角化 → trimesh。
    多实体装配体遍历全部 root shapes 合并为单个 Trimesh。"""
    import importlib
    ext = os.path.splitext(str(inp))[1].lower()
    is_iges = ext in ('.iges', '.igs')
    _oc = lambda mod, name: getattr(importlib.import_module('OCP.OCP.' + mod), name)
    STEPControl_Reader = _oc('STEPControl', 'STEPControl_Reader')
    IGESControl_Reader = _oc('IGESControl', 'IGESControl_Reader')
    BRepMesh_IncrementalMesh = _oc('BRepMesh', 'BRepMesh_IncrementalMesh')
    TopExp_Explorer = _oc('TopExp', 'TopExp_Explorer')
    TopAbs_FACE = _oc('TopAbs', 'TopAbs_FACE')
    TopAbs_REVERSED = _oc('TopAbs', 'TopAbs_REVERSED')
    BRep_Tool = _oc('BRep', 'BRep_Tool')
    TopLoc_Location = _oc('TopLoc', 'TopLoc_Location')
    TopoDS_Cls = _oc('TopoDS', 'TopoDS')
    reader = (IGESControl_Reader() if is_iges else STEPControl_Reader())
    reader.ReadFile(str(inp))
    reader.TransferRoots()
    n = reader.NbShapes()
    if n == 0:
        raise RuntimeError('CAD 文件无实体')
    hi = n + 1
    verts, faces = [], []
    for si in range(1, hi):
        shape = reader.Shape(si)
        try:
            BRepMesh_IncrementalMesh(shape, 0.01, False, 0.5).Perform()
        except Exception:
            continue
        voffset = 0
        exp = TopExp_Explorer(shape, TopAbs_FACE)
        while exp.More():
            face = exp.Current()
            loc = TopLoc_Location()
            tri = BRep_Tool.Triangulation_s(TopoDS_Cls.Face(face), loc)
            if tri is not None and tri.HasGeometry():
                nn = tri.NbNodes()
                for j in range(1, nn + 1):
                    p = tri.Node(j)
                    verts.append([p.X(), p.Y(), p.Z()])
                rev = (face.Orientation() == TopAbs_REVERSED)
                nt = tri.NbTriangles()
                for j in range(1, nt + 1):
                    t = tri.Triangle(j)
                    a, b2, c = t.Value(1), t.Value(2), t.Value(3)
                    if rev:
                        b2, c = c, b2
                    faces.append([voffset + a - 1, voffset + b2 - 1, voffset + c - 1])
                voffset += nn
            exp.Next()
    if not verts or not faces:
        raise RuntimeError('CAD 三角化失败（无三角面）')
    return trimesh.Trimesh(vertices=verts, faces=faces, process=True)


def load_mesh(inp):
    """加载网格模型，统一返回 trimesh.Trimesh（各调用点共用）。
    force='mesh' 会把 GLTF 等 Scene 容器的全部几何体合并为单个 Trimesh，
    避免 Scene 无 .vertices/.faces 属性导致 'Scene' object has no attribute 'vertices'。
    BINVOX 走标准规范自解析（trimesh 只认自家方言头，读不了标准文件）。"""
    ext = os.path.splitext(str(inp))[1].lower()
    if ext == '.binvox':
        return _load_binvox_mesh(inp)
    if ext in CAD_EXTS:
        return _load_cad_mesh(inp)
    m = trimesh.load(inp, force='mesh')
    if not isinstance(m, trimesh.Trimesh):
        m = trimesh.Trimesh(vertices=m.vertices, faces=m.faces)
    return m


def _tri_polys(m):
    """向量化提取网格的 XY 投影三角形多边形（过滤退化面）。
    shapely.polygons 一次性创建全部多边形，71k 面比逐个 Polygon 快约 3 倍。"""
    tris = m.vertices[m.faces][:, :, :2]
    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    areas = 0.5 * np.abs((v1[:, 0] - v0[:, 0]) * (v2[:, 1] - v0[:, 1])
                         - (v2[:, 0] - v0[:, 0]) * (v1[:, 1] - v0[:, 1]))
    # 退化面阈值随模型尺度缩放：固定 0.001mm² 会把米制/归一化单位模型
    # 的有效三角面全部过滤导致「未找到截面」；mm 级模型保持 0.001 上限不改变既有行为
    scale = float(np.ptp(m.vertices[:, 0])) * float(np.ptp(m.vertices[:, 1]))
    thresh = max(min(0.001, scale * 1e-6), 1e-12)
    sel = tris[areas > thresh]
    if len(sel) == 0:
        return None
    return shapely.polygons(sel)


def get_cross_section_polygons(mesh, slice_z, comps=None):
    """在指定 Z 高度提取模型底面 footprint，返回 (外区域列表[含孔洞], 孔洞列表)。

    对每个在该高度存在的零件取「三角面投影并集」。相比 mesh.section 的环追踪，
    三角面并集对复杂装配体（零件在 XY 重叠、薄壁件）稳健，不会自相交丢件。
    全部零件都贴板时退化为单次并集（并集满足结合律，结果等价，省 N-1 次 union）。
    comps 可传入调用方已计算的 mesh.split() 结果，避免重复 split。
    """
    if comps is None:
        try:
            comps = mesh.split()
        except Exception:
            comps = [mesh]
    if not comps:
        # trimesh 对顶点未合并的网格 split 可能返回空列表，
        # 空列表不代表没有几何，回退为整体单部件
        comps = [mesh]
    touching = [c for c in comps if not (c.bounds[0][2] > slice_z or c.bounds[1][2] < slice_z)]
    if not touching:
        return [], []
    if len(touching) == len(comps):
        polys = _tri_polys(mesh)
        if polys is None:
            return [], []
        model_area = _union_all_parallel(polys)
    else:
        footprints = []
        for c in touching:
            polys = _tri_polys(c)
            if polys is not None:
                footprints.append(_union_all_parallel(polys))
        if not footprints:
            return [], []
        model_area = unary_union(footprints)
    geoms = model_area.geoms if model_area.geom_type == 'MultiPolygon' else [model_area]
    polys = [g for g in geoms if g.area > 0.001]
    hole_polys = [Polygon(list(i.coords)) for g in geoms for i in g.interiors]
    return polys, hole_polys


def find_plate_z(mesh, layer, comps=None):
    """平台高度 = 多数零件底面所在高度（容差内取众数）。
    避免个别零件下沉/凸起导致切片高度漏掉贴板零件。
    comps 可传入调用方已计算的 mesh.split() 结果，避免重复 split。"""
    if comps is None:
        try:
            comps = mesh.split()
        except Exception:
            return float(mesh.bounds[0][2])
    if not comps:
        return float(mesh.bounds[0][2])
    zmins = sorted(round(float(c.bounds[0][2]), 2) for c in comps)
    tol = max(float(layer), 0.1)
    # 在候选底面高度中，取容差内零件数最多的那个作为平台高度
    best = max(set(zmins), key=lambda z: sum(1 for zi in zmins if abs(zi - z) <= tol))
    return best


def apply_orientation(mesh, orientation_key):
    """按预设朝向旋转模型，返回新 mesh（不修改原始对象）"""
    if orientation_key not in ORIENTATIONS or orientation_key == 'original':
        return mesh
    o = ORIENTATIONS[orientation_key]
    if o['angle'] is None:
        return mesh
    from trimesh.transformations import rotation_matrix
    m = mesh.copy()  # 浅拷贝即可：apply_transform 生成新顶点数组，不污染原对象
    axis_vec = {'x': [1, 0, 0], 'y': [0, 1, 0], 'z': [0, 0, 1]}[o['axis']]
    T = rotation_matrix(np.radians(float(o['angle'])), axis_vec)
    m.apply_transform(T)
    return m


def _repair_with_manifold(s):
    """用 manifold3d 修复非流形/非水密的拉伸体（复杂带孔多边形拉伸常见）"""
    import manifold3d
    m3 = manifold3d.Manifold(mesh=manifold3d.Mesh(
        vert_properties=np.ascontiguousarray(s.vertices, dtype=np.float32),
        tri_verts=np.ascontiguousarray(s.faces, dtype=np.uint32)))
    mm = m3.to_mesh()
    return trimesh.Trimesh(vertices=np.array(mm.vert_properties),
                           faces=np.array(mm.tri_verts), process=False)


def _extrude_robust(poly, thickness):
    """拉伸 2D 多边形为 3D 实体（退化面过滤版）。
    earcut 三角化对带孔复杂多边形会产生零面积退化三角面，拉伸后侧壁退化为
    非流形边，manifold3d 修复直接拒绝（Not manifold）。过滤退化面后拉伸即可修复。"""
    v, f = trimesh.creation.triangulate_polygon(poly)
    a = v[f][:, :, :2]
    cross = (a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1]) \
          - (a[:, 2, 0] - a[:, 0, 0]) * (a[:, 1, 1] - a[:, 0, 1])
    f = f[np.abs(cross) > 1e-12]
    return trimesh.creation.extrude_triangulation(vertices=v, faces=f, height=thickness)


def _export_coff(mesh, path):
    """COFF 导出（带顶点法线）：trimesh 原生 OFF 输出不带法线（B3），此处自写。
    格式：COFF 头 + "顶点数 0 面数" + 每顶点 6 个浮点（法线3+位置3）+ 每面 "3 i j k"。"""
    verts = np.asarray(mesh.vertices, dtype=np.float64)
    norms = np.asarray(mesh.vertex_normals, dtype=np.float64)
    faces = np.asarray(mesh.faces)
    nv = np.column_stack([norms, verts])  # (N,6)
    with open(str(path), 'w', encoding='ascii') as f:
        f.write('COFF \n')
        # COFF 标准计数行只有两个数（顶点数 面数）；写成 OFF 的三段式 "V 0 F"
        # 会被 trimesh 等解析器误读为面数=0
        f.write(f'{len(verts)} {len(faces)}\n')
        f.write('\n'.join(' '.join(f'{x:.6f}' for x in row) for row in nv) + '\n')
        f.write('\n'.join(f'3 {a} {b} {c}' for a, b, c in faces) + '\n')


def _export_3mf_scene(out, scene_parts):
    """3MF 多 object 导出：底模与附着膜按原位分层写入场景（各自独立对象）。"""
    mesh, films = scene_parts
    scene = trimesh.Scene()
    scene.add_geometry(mesh, node_name='model')
    for i, s in enumerate(films):
        scene.add_geometry(s, node_name=f'film_{i}')
    scene.export(out)


def _export_mesh(result, out, scene_parts=None):
    """导出网格（格式由扩展名决定）。OFF 走自写 COFF（带顶点法线）。
    3MF 走多 object 场景导出（底模 + 附着膜分层）。"""
    if str(out).lower().endswith('.off'):
        _export_coff(result, out)
    elif str(out).lower().endswith('.3mf') and scene_parts:
        _export_3mf_scene(out, scene_parts)
    else:
        result.export(out)


def generate_film(inp, out, cfg, log=print):
    """
    核心生成流程：加载模型 → 截面提取 → 薄膜生成 → 布尔并集 → 导出
    
    cfg 字段:
        thickness, layer, outward, mode, fill_holes,
        boolean_union, skip_small, skip_large, orientation
    """
    log(f"加载：{inp}")
    orient = cfg.get('orientation', 'original')
    t0 = float(cfg.get('thickness', 0.1))
    # 切片高度是内部细节：按膜厚自动推导（略高于底面取轮廓）
    layer = cfg.get('layer') or max(0.2, t0)
    # 底面截面（网格加载+朝向+投影并集）走共享缓存：预览过的参数组合直接命中
    fp = get_footprint(inp, orient, layer, log)
    mesh = fp['mesh']
    log(f"  顶点 {fp['n_verts']}，面 {fp['n_faces']}")
    if orient != 'original':
        log(f"  朝向：{ORIENTATIONS.get(orient, {}).get('label', '?')}")

    plate_z = fp['plate_z']
    z_min = mesh.bounds[0][2]
    if abs(plate_z - z_min) > 1e-6:
        log(f"  平台高度 {plate_z:.2f}（模型最低点 {z_min:.2f}，已避开下沉件）")

    model_area = fp['model_area']
    hole_polys = fp['hole_polys']
    # 底面接触截面（manifold 水平切片，含真实孔洞；为 None 时回退投影外廓）
    contact_region = fp.get('contact_region')
    contact_ext = fp.get('contact_ext_polys')
    contact_holes = fp.get('contact_holes')
    ma_geoms = model_area.geoms if model_area.geom_type == 'MultiPolygon' else [model_area]
    log(f"  {len(ma_geoms)} 区域，{len(hole_polys)} 孔洞，面积 {model_area.area:.1f} mm²")

    # 外扩边界
    exteriors = [Polygon(g.exterior.coords) for g in ma_geoms]
    solid = unary_union(exteriors)
    if cfg['mode'] == 'hull':
        film_boundary = solid.convex_hull.buffer(cfg['outward'], join_style=1)
        log(f"  凸包+外扩 {cfg['outward']}mm")
    else:
        film_boundary = solid.buffer(cfg['outward'], join_style=2, mitre_limit=5.0)
        log(f"  沿边缘外扩 {cfg['outward']}mm")

    # 薄膜区域
    if cfg['fill_holes']:
        # 填充孔洞：整片覆盖（含模型正下方），输出连续整片薄膜。
        # 切片时只需绕整片轮廓一圈再填充内部，避免环形膜与模型底面分开起笔落笔。
        film_2d = film_boundary
        # 跳过指定大小的孔洞（用接触截面真实孔洞；只处理与薄膜区域实际相交的孔：
        # 模型实心区内部的孔不在薄膜内，盲目做差会产生自相交碎片导致拉伸非流形）
        holes_src = contact_holes if contact_holes is not None else hole_polys
        skip = []
        if cfg['skip_small'] > 0:
            skip += [h for h in holes_src if h.area < cfg['skip_small'] and h.intersects(film_2d)]
        if cfg['skip_large'] > 0:
            skip += [h for h in holes_src if h.area > cfg['skip_large'] and h.intersects(film_2d)]
        if skip:
            film_2d = film_2d.difference(unary_union(skip))
            log(f"  填充孔洞，保留 {len(skip)} 孔洞")
        log("  模式：填充孔洞（首层整片覆膜，切片更快速）")
    else:
        cut = unary_union(contact_ext) if contact_ext else solid
        film_2d = film_boundary.difference(cut)

    if film_2d.is_empty or film_2d.area < 1.0:
        raise RuntimeError("薄膜面积为 0，请检查参数")

    # 拉伸为 3D 薄膜（过滤 buffer 噪声碎片，manifold3d 修复非水密拉伸体）
    films = []
    film_area = 0.0
    film_h = t0  # 膜厚 = 用户设定值
    geoms = list(film_2d.geoms) if film_2d.geom_type == 'MultiPolygon' else [film_2d]
    for g in geoms:
        if g.area < 1.0:
            continue
        try:
            s = trimesh.creation.extrude_polygon(g, film_h)
            s.apply_translation([0, 0, plate_z])
            if not s.is_watertight:
                try:
                    s = _repair_with_manifold(s)
                except Exception:
                    # 退化三角面导致的非流形，过滤后重试
                    s = _extrude_robust(g, film_h)
                    s.apply_translation([0, 0, plate_z])
                    if not s.is_watertight:
                        s = _repair_with_manifold(s)
            films.append(s)
            film_area += g.area
        except Exception as e:
            log(f"  警告：拉伸失败 {e}")
    if not films:
        raise RuntimeError("未生成薄膜")

    # 布尔并集（单 Body）：先合并薄膜再与模型并集，避免多网格并集失败
    if cfg['boolean_union']:
        try:
            films_merged = trimesh.util.concatenate(films)
            result = trimesh.boolean.union([mesh, films_merged], engine='manifold')
            # 清理布尔产生的内部空腔残壳（负体积独立壳，如膜封顶模型底孔后封闭的空气腔），
            # 保证输出为纯净实体；同时报告最终实体数供融合校验
            comps = result.split()
            keep = [c for c in comps if c.volume >= 0]
            dropped = len(comps) - len(keep)
            if dropped:
                result = trimesh.util.concatenate(keep) if len(keep) > 1 else keep[0]
            if len(keep) == 1:
                log(f"  布尔并集完成：已融合为单一整体（{len(result.faces)} 面）" + (f"，清除 {dropped} 个空腔残壳" if dropped else ""))
            else:
                log(f"  布尔并集完成：{len(keep)} 个实体（含互不接触的独立部件属正常）" + (f"，清除 {dropped} 个空腔残壳" if dropped else ""))
        except Exception as e:
            result = trimesh.util.concatenate([mesh] + films)
            log(f"  布尔并集失败（{e}），回退多 Body")
    else:
        result = trimesh.util.concatenate([mesh] + films)

    # 导出（格式由输出文件扩展名决定；OFF 走 COFF 带法线；3MF 走底模+膜分层场景）
    _export_mesh(result, out, scene_parts=(mesh, films))
    log(f"  完成！{out}")
    log(f"  薄膜 {film_area:.0f} mm²，{len(films)} 块，{cfg['thickness']}mm")


def convert_only(inp, out, cfg, log=print):
    """仅格式转换（可选朝向旋转），不生成附着膜"""
    log(f"加载：{inp}")
    mesh = load_mesh_cached(inp)
    log(f"  顶点 {len(mesh.vertices)}，面 {len(mesh.faces)}")

    orient = cfg.get('orientation', 'original')
    if orient != 'original':
        label = ORIENTATIONS.get(orient, {}).get('label', '?')
        mesh = apply_orientation(mesh, orient)
        log(f"  朝向：{label}")

    _export_mesh(mesh, out)
    log(f"  完成！{out}")





def _contact_section_loops(mesh, plate_z, layer, log=print):
    """底面接触实体截面：在平台高度切水平截面（manifold3d），保留真实孔洞。
    只包含与平台实际接触的实体部分（悬空部件自然不出现）。
    返回环坐标列表 [[ [x,y],... ], ...]（绕向：外环 CCW、孔 CW，供 nonzero 填充）。
    失败返回 None（调用方回退投影外廓）。"""
    try:
        import manifold3d
        m3 = manifold3d.Manifold(mesh=manifold3d.Mesh(
            vert_properties=np.ascontiguousarray(mesh.vertices, dtype=np.float32),
            tri_verts=np.ascontiguousarray(mesh.faces, dtype=np.uint32)))
        eps = max(0.005, float(layer) * 0.02)
        loops = m3.slice(height=plate_z + eps).to_polygons()
        out = []
        for lp in loops:
            a = np.asarray(lp)
            if len(a) >= 3:
                out.append([[round(float(x), 2), round(float(y), 2)] for x, y in a])
        return out or None
    except Exception as e:
        log(f"  警告：接触截面计算失败（{e}），回退投影外廓")
        return None


# ── 性能缓存 ──────────────────────────────────────────────
_MESH_CACHE = {}       # path -> 原始网格（未旋转），省去重复解析（31MB STL 约 0.8s）
_FOOTPRINT_CACHE = {}  # (path, orient, layer) -> 底面截面全套数据，预览/生成/检测共用
_MESH_LOCKS = {}       # path -> Lock：同一文件并发加载只解析一次
_FOOTPRINT_LOCKS = {}  # cache_key -> Lock：预热与预览/生成互不重复计算
_LOCKS_GUARD = threading.Lock()
_WARM_SEM = threading.Semaphore(1)  # 上传预热串行执行，避免批量上传抢占交互


def _get_lock(dict_, key):
    with _LOCKS_GUARD:
        lk = dict_.get(key)
        if lk is None:
            lk = threading.Lock()
            dict_[key] = lk
        return lk


def load_mesh_cached(inp):
    """按路径缓存原始网格；朝向旋转走 copy，不污染缓存对象。
    每键锁：上传预热与 model_info 并发时同一文件只解析一次。"""
    key = str(inp)
    m = _MESH_CACHE.get(key)
    if m is None:
        with _get_lock(_MESH_LOCKS, key):
            m = _MESH_CACHE.get(key)
            if m is None:
                _MESH_CACHE.clear()
                m = load_mesh(inp)
                _MESH_CACHE[key] = m
    return m


def _union_all_parallel(polys):
    """大输入并行并集：按质心 X 分桶（每个三角面恰好入一个桶，并集结合律
    保证结果等价），线程池并行桶内并集（shapely 2.x GEOS 释放 GIL），
    桶结果再并集。实测 7.1 万三角面 1.92s → 0.64s（2.99x，面积严格一致）。
    小输入直接走原路径，避免线程池开销。"""
    n = len(polys)
    if n < 20000:
        return unary_union(polys)
    from concurrent.futures import ThreadPoolExecutor
    import shapely
    _cx = np.array([g.x for g in shapely.centroid(polys)])
    order = np.argsort(_cx, kind='stable')
    arr = np.asarray(polys)
    buckets = np.array_split(order, 4)
    with ThreadPoolExecutor(max_workers=4) as ex:
        parts = list(ex.map(lambda b: unary_union(arr[b]), buckets))
    return unary_union(parts)


def _warm_footprint(inp_path, orient='original', layer=0.2):
    """上传后后台预热底面截面缓存（默认朝向+默认层高），用户预览/生成时直接命中"""
    with _WARM_SEM:
        try:
            get_footprint(inp_path, orient, layer, log=lambda *a: None)
        except Exception:
            pass


def get_footprint(inp_path, orient, layer, log=print):
    """底面截面（网格加载+朝向+投影并集）共享缓存：预览/生成/检测共用。
    命中时跳过网格解析与并集（71k 面约省 2.4s）。
    每键锁 + 双重检查：上传预热线程计算期间，预览/生成等待并复用结果。"""
    cache_key = (str(inp_path), orient, round(float(layer), 2))
    cached = _FOOTPRINT_CACHE.get(cache_key)
    if cached:
        log("  [缓存] 复用底面截面，跳过网格解析与并集")
        return cached
    with _get_lock(_FOOTPRINT_LOCKS, cache_key):
        cached = _FOOTPRINT_CACHE.get(cache_key)
        if cached:
            log("  [缓存] 复用底面截面，跳过网格解析与并集")
            return cached
        mesh = apply_orientation(load_mesh_cached(inp_path), orient)
        # split 只算一次，平台高度与截面提取共用
        try:
            comps = mesh.split() or [mesh]
        except Exception:
            comps = [mesh]
        plate_z = find_plate_z(mesh, layer, comps=comps)
        slice_z = plate_z + layer * 0.5
        polys, hole_polys = get_cross_section_polygons(mesh, slice_z, comps=comps)
        if not polys:
            raise RuntimeError("未找到截面，请调整薄膜厚度或朝向")
        model_area = unary_union(polys)
        ma_geoms = model_area.geoms if model_area.geom_type == 'MultiPolygon' else [model_area]
        proj_coords = []
        for g in ma_geoms:
            region = [[[round(x, 2), round(y, 2)] for x, y in g.exterior.coords[:-1]]]
            for interp in g.interiors:
                region.append([[round(x, 2), round(y, 2)] for x, y in interp.coords[:-1]])
            proj_coords.append(region)
        model_ext = [[[round(x, 2), round(y, 2)] for x, y in g.exterior.coords[:-1]] for g in ma_geoms]
        hole_coords = [[[round(x, 2), round(y, 2)] for x, y in h.coords[:-1]]
                        for g in ma_geoms for h in g.interiors]
        # 底面接触截面（manifold 水平切片，带绕向：CCW=外环、CW=孔）。
        # 薄膜由投影（外边界）+ 接触截面（内边界）共同决定，见 generate_film / build_preview_section。
        contact_loops = _contact_section_loops(mesh, plate_z, layer, log)
        contact_region = None
        contact_ext_polys = None
        contact_holes = None
        if contact_loops:
            _exts, _holes = [], []
            for lp in contact_loops:
                a = np.asarray(lp, dtype=float)
                if len(a) < 4:
                    continue
                # 闭合鞋带公式（np.roll 补上首尾闭合边；漏闭合边时大面积环可能误判符号）
                an = np.roll(a, -1, axis=0)
                sa = float(np.sum(a[:, 0] * an[:, 1] - an[:, 0] * a[:, 1]) * 0.5)
                p = Polygon(a)
                if not p.is_valid or p.area <= 1e-9:
                    continue
                (_exts if sa > 0 else _holes).append(p)
            if _exts:
                contact_ext_polys = _exts
                contact_region = unary_union(_exts)
                if _holes:
                    contact_region = contact_region.difference(unary_union(_holes))
                contact_holes = _holes
        ext = mesh.extents
        entry = {
            'mesh': mesh,
            'plate_z': plate_z,
            'slice_z': slice_z,
            'model_area': model_area,
            'hole_polys': hole_polys,
            'proj_coords': proj_coords,
            'model_ext': model_ext,
            'hole_coords': hole_coords,
            'contact_loops': contact_loops,
            'contact_region': contact_region,
            'contact_ext_polys': contact_ext_polys,
            'contact_holes': contact_holes,
            'model_extents': [round(float(ext[0]), 1), round(float(ext[1]), 1), round(float(ext[2]), 1)],
            'n_verts': len(mesh.vertices),
            'n_faces': len(mesh.faces),
        }
        _FOOTPRINT_CACHE.clear()
        _FOOTPRINT_CACHE[cache_key] = entry
        return entry


def build_preview_section(inp_path, orient, layer, outward, fill_holes=True, mode='hull', skip_small=0, skip_large=0, bed_w=0, bed_d=0, thickness=0.1, log=print):
    """
    首层预览（与 generate_film 同一底面口径，共享底面缓存）：
    - 模型投影 = 切片高度底面 footprint（三角面投影并集，孔洞留空）
    - 薄膜 = 实际薄膜区域（与 generate_film 同一逻辑：填充孔洞=整片覆盖，否则环形膜）
    - 底面缓存命中时跳过网格解析与并集，秒出
    """
    from shapely.geometry import Polygon as ShpPolygon
    fp = get_footprint(inp_path, orient, layer, log)
    proj_coords = fp['proj_coords']
    model_area = fp['model_area']
    model_ext = fp['model_ext']
    hole_coords = fp['hole_coords']
    hole_polys = fp['hole_polys']
    plate_z = fp['plate_z']
    # 模型底层截面 = 底面接触实体切片（get_footprint 已计算；失败回退投影外廓）
    if fp.get('contact_loops'):
        model_ext = fp['contact_loops']

    # 薄膜实际区域（快速：基于缓存的底面，与 generate_film 同一逻辑）
    # 外扩边界由投影决定；内边界（首层占位）由底面接触截面决定，二者共同决定薄膜
    ma_geoms = model_area.geoms if model_area.geom_type == 'MultiPolygon' else [model_area]
    exteriors = [ShpPolygon(g.exterior.coords) for g in ma_geoms]
    solid = unary_union(exteriors)
    if mode == 'hull':
        film_boundary = solid.convex_hull.buffer(outward, join_style=1)
    else:
        film_boundary = solid.buffer(outward, join_style=2, mitre_limit=5.0)
    contact_ext = fp.get('contact_ext_polys')
    contact_holes = fp.get('contact_holes')
    if fill_holes:
        # 填充孔洞（整片覆膜）：膜铺满整个底面投影（与实际输出一致）。
        # 模型投影（全模型俯视图）与底层截面（底面接触面）仍然存在，只是与膜重叠，照常显示。
        film_2d = film_boundary
        # 跳过指定大小的孔洞（用接触截面真实孔洞；与 generate_film 一致）
        holes_src = contact_holes if contact_holes is not None else hole_polys
        skip = []
        if skip_small and skip_small > 0:
            skip += [h for h in holes_src if h.area < skip_small and h.intersects(film_2d)]
        if skip_large and skip_large > 0:
            skip += [h for h in holes_src if h.area > skip_large and h.intersects(film_2d)]
        if skip:
            film_2d = film_2d.difference(unary_union(skip))
    else:
        cut = unary_union(contact_ext) if contact_ext else solid
        film_2d = film_boundary.difference(cut)
    film_regions = []
    if not film_2d.is_empty:
        for g in (film_2d.geoms if film_2d.geom_type == 'MultiPolygon' else [film_2d]):
            if g.area < 1.0:
                continue
            region = [[[round(x, 2), round(y, 2)] for x, y in g.exterior.coords[:-1]]]
            for interp in g.interiors:
                region.append([[round(x, 2), round(y, 2)] for x, y in interp.coords[:-1]])
            film_regions.append(region)
    # 薄膜总面积与覆膜总尺寸（XY 外包盒），用于耗材预估与平台适配检查
    film_area = 0.0 if film_2d.is_empty else film_2d.area
    fb = film_boundary.bounds  # 2D: (minx, miny, maxx, maxy)
    film_w, film_d = fb[2] - fb[0], fb[3] - fb[1]
    bed_warning = None
    over = []
    if bed_w > 0 and film_w > bed_w:
        over.append(f"宽 {film_w:.1f}mm 超平台 {bed_w:.0f}mm")
    if bed_d > 0 and film_d > bed_d:
        over.append(f"深 {film_d:.1f}mm 超平台 {bed_d:.0f}mm")
    if over:
        bed_warning = "覆膜后超出打印平台：" + "，".join(over)
    # 预览只返回"实际保留为孔"的孔洞：被膜填充的孔按薄膜展示；
    # 勾选填充时被跳过（太小/太大）的孔、以及未勾选填充时的全部孔，才以孔图例显示。
    # 孔洞源 = 底面接触截面的真实孔洞（接触截面失败时回退投影孔洞）
    if contact_holes is not None:
        holes_src = contact_holes
        holes_all_coords = [[[round(x, 2), round(y, 2)] for x, y in h.exterior.coords[:-1]] for h in contact_holes]
    else:
        holes_src = hole_polys
        holes_all_coords = hole_coords
    if fill_holes:
        holes_out = [holes_all_coords[i] for i, h in enumerate(holes_src)
                     if (skip_small and skip_small > 0 and h.area < skip_small)
                     or (skip_large and skip_large > 0 and h.area > skip_large)]
    else:
        holes_out = holes_all_coords
    log(f"  平台 {plate_z:.2f}，投影 {len(proj_coords)} 块，薄膜 {len(film_regions)} 区域，{len(holes_out)} 孔洞保留（共检出 {len(holes_all_coords)}）")
    return {
        'model_projection': proj_coords,
        'model_exterior': model_ext,
        'film_regions': film_regions,
        'holes': holes_out,
        'film_area': round(film_area, 1),
        'model_area': round(model_area.area, 3) if not model_area.is_empty else 0.0,
        'layer': round(layer, 2),
        'film_bounds': [round(film_w, 1), round(film_d, 1)],
        'bed_warning': bed_warning,
        # 截面标高图例（UI③）：平台 / 切片取位 / 膜顶 三级标高
        'elevation': {
            'bed_z': 0.0,
            'slice_z': round(layer, 2),
            'film_top_z': round(float(thickness), 2),
        },
    }


def get_model_info(inp):
    """获取模型基本信息（精简版：只保留打印相关的实用数据）"""
    mesh = load_mesh_cached(inp)
    ext = mesh.extents
    vol = abs(mesh.volume) if mesh.is_watertight else None
    area = mesh.area
    est_material = round(vol / 1000 * 1.24, 2) if vol else None
    return {
        'name': Path(inp).name,
        # 尺寸/表面积自适应精度：<1mm 或 <0.01cm² 时保留 3 位小数，避免归一化单位模型显示为 0
        'extents': [round(e, 3) if e < 1 else round(e, 1) for e in ext],
        'volume_cm3': round(vol / 1000, 2) if vol else None,
        'area_cm2': round(area / 100, 3) if area / 100 < 0.01 else round(area / 100, 1),
        'watertight': mesh.is_watertight,
        'est_material_g': est_material,
    }


# ═══════════════════════════════════════════════════════════
# 输出文件名模板
# ═══════════════════════════════════════════════════════════

def _fmt_num(v):
    """数字占位符格式化：去掉无意义尾零（0.10 -> 0.1，7.0 -> 7）"""
    try:
        return '%g' % float(v)
    except Exception:
        return str(v)


def name_params_from_cfg(cfg):
    """把当前参数折算成文件名占位符的值（拼图式命名用）"""
    return {
        'thickness': _fmt_num(cfg.get('thickness', 0.1)),
        'outward': _fmt_num(cfg.get('outward', 7.0)),
        'mode': '凸包' if cfg.get('mode', 'hull') == 'hull' else '沿边',
        'holes': '填孔' if cfg.get('fill_holes', True) else '不填孔',
        'union': '并集' if cfg.get('boolean_union', True) else '非并集',
        'material': str(cfg.get('material') or 'PLA'),
        'film': '膜' if cfg.get('add_film', True) else '转换',
    }


def render_out_name(stem, ext, tmpl='', orig_name='', params=None):
    """按模板渲染输出文件名。占位符：{stem}=原文件名（无扩展名）、{name}=原始完整文件名、
    {ext}=输出格式扩展名（不含点）、{EXT}=大写扩展名；params 提供参数占位符
    （{thickness}/{outward}/{mode}/{holes}/{union}/{material}/{film}）。
    留空/缺省 = {stem}_filled.{ext}。渲染后剥离路径分隔符与非法字符，防路径穿越。"""
    tmpl = (tmpl or '').strip()
    if not tmpl:
        return f"{stem}_filled.{ext}"
    out = (tmpl.replace('{stem}', stem)
                        .replace('{name}', orig_name or stem)
                        .replace('{ext}', ext)
                        .replace('{EXT}', ext.upper()))
    if params:
        for k, v in params.items():
            out = out.replace('{%s}' % k, str(v))
    # 剥离路径分隔符与 Windows 非法文件名字符
    for ch in '\\/:*?"<>|':
        out = out.replace(ch, '_')
    out = out.strip().lstrip('.') or f"{stem}_filled.{ext}"
    if not out.lower().endswith('.' + ext.lower()):
        out += '.' + ext
    return out


# ═══════════════════════════════════════════════════════════
# Web 应用
# ═══════════════════════════════════════════════════════════

class App:
    def __init__(self):
        self.log_q = queue.Queue()
        self.busy = False
        self.last_result = None  # {'ok': bool, 'msg': str}：最近一次任务结果，前端轮询一次性消费
        self.cfg = {
            'add_film': True,
            'thickness': 0.1, 'outward': 7.0,
            'mode': 'hull', 'fill_holes': True, 'boolean_union': True,
            'skip_small': 0.0, 'skip_large': 0.0,
            'orientation': 'original', 'output_fmt': 'stl',
            'material': 'PLA',
            'output_dir': '', 'out_name_fmt': '', 'bed_w': 0, 'bed_d': 0,
            'memory': True, 'auto_open': True
        }
        self._load()

    def _load(self):
        try:
            if SETTINGS_FILE.exists():
                d = json.loads(SETTINGS_FILE.read_text(encoding='utf-8'))
                self.cfg.update({k: d[k] for k in self.cfg if k in d})
        except Exception:
            pass

    def _save(self):
        try:
            SETTINGS_FILE.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception:
            pass

    def log(self, msg):
        """写入日志队列，带时间戳"""
        ts = time.strftime('%H:%M:%S')
        self.log_q.put(f"[{ts}] {msg}")

    # ── 单文件生成 ────────────────────────────────────────
    def run(self, inp, out, cfg):
        if self.busy:
            return {"error": "busy"}
        self.busy = True
        # 与已保存配置合并（请求参数优先），缺键时回退默认值，避免 KeyError
        merged = {**self.cfg, **{k: v for k, v in cfg.items() if k in self.cfg}}
        threading.Thread(target=self._worker, args=(inp, out, merged), daemon=True).start()
        return {"ok": True}

    def _worker(self, inp, out, cfg):
        try:
            self.log(f"{'=' * 50}")
            self.log(f"{'格式转换' if not cfg.get('add_film', True) else '生成'}：{Path(inp).name}")
            if cfg.get('add_film', True):
                generate_film(inp, out, cfg, log=self.log)
            else:
                convert_only(inp, out, cfg, log=self.log)
            self.log("✅ 完成！")
            self.last_result = {'ok': True, 'msg': f"生成完成：{Path(out).name}"}
            if self.cfg.get('auto_open'):
                import subprocess
                subprocess.Popen(['explorer', str(Path(out).parent)])
        except Exception as e:
            self.log(f"❌ {e}")
            self.last_result = {'ok': False, 'msg': f"生成失败：{e}"}
        finally:
            self.busy = False
            if self.cfg.get('memory'):
                self._save()

    # ── 批量处理 ──────────────────────────────────────────
    def run_batch(self, files, outdir, cfg):
        """
        files: list of {path, orientation} dicts
        """
        if self.busy:
            return {"error": "busy"}
        if not files:
            return {"error": "no files"}
        self.busy = True
        merged = {**self.cfg, **{k: v for k, v in cfg.items() if k in self.cfg}}
        threading.Thread(target=self._batch_worker, args=(files, outdir, merged), daemon=True).start()
        return {"ok": True, "count": len(files)}

    def _batch_worker(self, files, outdir, cfg):
        ok_count = 0
        fail_count = 0
        try:
            self.log(f"{'=' * 50}")
            self.log(f"批量处理：{len(files)} 个文件")
            os.makedirs(outdir, exist_ok=True)
            for i, f in enumerate(files, 1):
                name = Path(f['path']).name
                stem = Path(f['path']).stem
                file_cfg = {**cfg}
                if 'orientation' in f:
                    file_cfg['orientation'] = f['orientation']
                # 单文件参数覆盖（前端已折算有效值，只合并已知键）
                if f.get('params'):
                    file_cfg.update({k: v for k, v in f['params'].items() if k in self.cfg})
                fmt = file_cfg.get('output_fmt', 'stl')
                # 单文件可覆盖输出目录（自定义参数 output_dir 非空时生效）
                file_outdir = file_cfg.get('output_dir') or outdir
                os.makedirs(file_outdir, exist_ok=True)
                outpath = os.path.join(file_outdir, render_out_name(stem, fmt,
                                                                    file_cfg.get('out_name_fmt', ''),
                                                                    name,
                                                                    name_params_from_cfg(file_cfg)))
                self.log(f"[{i}/{len(files)}] {name}" + ("（自定义参数）" if f.get('params') else ""))
                try:
                    if file_cfg.get('add_film', True):
                        generate_film(f['path'], outpath, file_cfg, log=self.log)
                    else:
                        convert_only(f['path'], outpath, file_cfg, log=self.log)
                    ok_count += 1
                except Exception as e:
                    self.log(f"❌ {name}: {e}")
                    fail_count += 1
            self.log(f"{'=' * 50}")
            self.log(f"✅ 批量完成：成功 {ok_count}，失败 {fail_count}")
            self.last_result = {'ok': fail_count == 0,
                                'msg': f"批量完成：成功 {ok_count} 个，失败 {fail_count} 个"}
            if self.cfg.get('auto_open'):
                import subprocess
                subprocess.Popen(['explorer', outdir])
        except Exception as e:
            self.log(f"❌ 批量处理异常：{e}")
            self.last_result = {'ok': False, 'msg': f"批量处理异常：{e}"}
        finally:
            self.busy = False
            if self.cfg.get('memory'):
                self._save()

    # ── 模型信息（同步，快速） ────────────────────────────
    def model_info(self, inp):
        try:
            return {"ok": True, "info": get_model_info(inp)}
        except Exception as e:
            # AssertionError 等异常 str(e) 为空，退回异常类名避免前端拿到空错误信息
            return {"error": str(e) or type(e).__name__}

    # ── 日志 & 状态 ───────────────────────────────────────
    def get_logs(self):
        logs = []
        try:
            while True:
                logs.append(self.log_q.get_nowait())
        except queue.Empty:
            pass
        return logs

    def get_status(self):
        # last_result 一次性消费：前端轮询到即清除，避免重复弹通知或页面重载后弹旧结果
        r = self.last_result
        self.last_result = None
        return {"busy": self.busy, "config": self.cfg, "last_result": r}


app = App()


# ═══════════════════════════════════════════════════════════
# 前端页面
# ═══════════════════════════════════════════════════════════

HTML_PAGE = r'''<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<title>FirstCoat — 首层附着膜生成器</title>
<link rel="icon" type="image/png" href="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAOH0lEQVR4nK1a6Y8j21U/d6vNS7vd6/Q23T3LexHzeC9EkRB8gKBABEh8QShSCJvyZ+RL/g+kKEjAlwi+ICHWL08QKRBgeLyXN/NmpvfuGbvdtrttl2u5957olu1uL1W2Z8jpVqlcVffe8zvrPaeKWIV7cEcEAGEGkeQ4/hj2b6TfnT4W7tYloywMLt6djA/ns9gdWzuTlcHt2ytjq2aNJePXR9hLnWQE4hiAdMkl0s2UwRzPZxFJW32S6bHlyPAtOp2V1HXSJhq+Qiaev+UAR1UEKXPMI6mhIeMAZnnA7exTRDs8xzDH8yoQZuhtZAKaKpw5CNNGTJ8gAxhCGkLMnnGY5SEfmIV6ilG+MyEgmR4ASbr2hpx4Pr5HQE9b5e1m69GoV4ycz1x6wgcyaE4WETOVcyu51CQw6WCpJkreDcA8AdEs9v8wLDLHEulK4PMpegpv5N0saWIEmcpAJs2fid+d5tFgQtMzd7ocs0xoTnNIti6zH5p8ajxcDuh2PzWn/ud14tEFhmnc8lPyKs6QJQ6OE/uprGne1YQmpT0elQePJVcIIdQICLUewpmajDHbB2Y4w9v6wEzTumWd6TiK200E4G6eChu1SmBMBngY1UzqDm9syJ0U+NxZdr4Y02M9CiO/7pTX937z24Sxk4//pnt5zr0CsxzQCvvaIG+zxer5Bhlo8g4nGRQ082wTMrWJAJQQoEyFXRl0cqvbe1//1oNv/Glx+z4QaJ+fv/zHHxz+81+13xxxJ8dsF7QewIAMVaRa5uSydwDmoR6AiVKGUKRUB74M/cLG/v43/vjBb/1J4d6aDECFEgCYzZkD7Urt8F/+8tU//ODm9Atmu9zJAaKxqzm4nAJvDMCkjCfz/NCkxFiMDH0Vdhd23n/423+29/U/zK2UZRdUJIFSkpQGBFFrTQXnLnQbN0f/+tcv/v77zcPPmGVzJ4fYc/GZmT7djKcDGIT58SK1zz3KWIb+wt4Hj3/3O/d//ZtuuSB90LE0wcfY62ieGMAQHgTX/snHP3z+d3/eePmUOx5hItOlRxZN0U+qCWXsYe9mJYZ7FfPC8kd/9N2HX/t96tlhB7SUlNGxZcgQBuzDUIRyp0hAwhf/9MP//v73VOeKMJ7srrODUMo9cyE1kU146ihLyYFh1PY+/Gbw5FtnFeo3YkE14xQH+3tMaHg68zO5xoSwHNKuBc9+8uo8+pDv/AaoLhCaYuR3E0wknIFks/LAAG5qPdgvfQEIbdbUlR+/vhJrS7haJo4FSpv/W/tD7FsTIlBGhCB+O3zx9OTop0ft+jV3SzrR52ABnJVsBs4wwDZlN5oBamj3iYicMcYhivHoQr2uwVqZri1T1yJKE6XNEwCgNTBBhU0618Hz/zo6/vyoc+NzwW3XJoKrZF5CSGJgqZE6q5IeLSnnpgECI7iBjCkIDlLCSUVX6kYV60vUtYlURkvCgs51cPT50YlhvSMM65axJp1oqp/BCEHzlxaoU2XZp3kAjDbdeqcmziSh5vahxFQsBkrjWQWrV3qlTNfLVMvO0U+Ojz8/7ra7whK254BG1IMoDombU4rmSEBnMZ6JJhXAmCvdxpHkxIQVgpQCp5Ds1YaHGRiQaEPD2SVWr8Lm//17u3EjbKsndUhYvwNOElkwZpKGRqQaNE0q0xml8BQAY/rrcX/bhErkRCgwCpwTTsf6WP3BaJ5iDFQMcaxt10rczhgI9EwdMTE/YhZiif0xipBwT/oRoI8h3SsyAUxY3xj3ibqBMxACqI2CD0IcEoMlieR9izMO3BuhNVJjcn2sic/2yn80orY4ujYBDpEGY0MUzL513h31pAbSUmJf9j3BM7AEWEKjbU4SGfWU0LPsW4UMoreJMMnBHHX/dsI9EpP4cjYUPYwFYQTCCGNlspPx74EsRsDMBjCqhL7SE7PhDDjTFiOOoKWStXHferxnuOLUdPjMjjSJz731ElS9MJXssc0siQ0l8jd2yAgzV9jeprXwC/r4UtYbgNoMkH3dTLWOPqRZeaAX4CgzrkWQeJa1siL2dsUHj91f3rSjR+pTTawkemCi/wRCr8mfiHyQxUyQNDHSJFzjH8lsnMpY5r6yaz/8vc6/HcSfvJQHJ7JaVe1O4miJHgbxKosm2+tD+TZxUdRSoWK5orOzw/f3cl993/vKrr2/xlZ58DQXCaQWEIWgAJUZ1/f6WxUSMA7KEoERopnhHihBBmiD5tpa8lZ/5b3u/nZw8KXwPw78Hz+TB4fRxXncbjNMitK7nlNKpZ/tAwR0HAEldqGUu3ff3thyP9pf+/avdjYLmhIWg+6Gsfa1y5BoyrQRvwSiEyNC44fmjCXcQ49pqhkYJJwiR+CoBMQejXiMHWE7jvjybv7D+1u/80uNv/hR8Mlh+OaifXEctpqASJmY6QO373b6WFUcF1a2Suu7TnkVHDtiKm613fPG+kK+U7Ibtu5E2tm9hsJheLooLz3oUgMDjSqISvwhMSrkxChBEM3NES2iGUgOpMjc+9baY+Ft6kgSz7FKlNudoFVtVXyf2663/Whxeadbv7yunrRr55SykfQxkPXwdnpo24v45Gt/oAgPOtfAKLG4FjRyqG+B2Cjd++D+xpcfsJ2VhgXXqitDgOtCfF4OLwq6JZgy1oEKqaYoVfXTHykdgsNQgBREuYQvs+IDu/TIspcJt0ieirxEfV6vPn315ulheHKVj8AKNI0URhKUdnIlRvCnH//tyI56IO50E0IAJ7+yvLXfalabtfN2p2FKEWoXCQ/Org8qnxz85/Ol/fWdjx7uvrcdlrymFwcrZ/YjISuL0dlCfOWS0AQbkIgFqjRVFtEF6u1Ypffswg4TBVNm5pE5N93Wq6Pn//Oy/uKC1H0nwgVJaKC0iafS80qLK9teYbl28iLJfTB3RUbI8u5X8+X1pXs75fUtDfFV7bTZrMQYE0sQx4o58bmOHOatL9x/srvxiw/55vKNBR0dxgHEjUJwXgqredXBi1c/JgVZeuwtPbK8dcZskqOiEIN8U3/92cH5p0ed84bVjrwYeIQkjHUQCmaVSuulxQ1UUD8/qh6/6DQv/ebBwJVHdjoZXQmEe1/6Ne7kQ7/FhVVe3Vze2rVyXqtdq9VO/aAFnFHH0oJ2qfY50pK7+nhj78NHy493VNFt07gby7hlt6tuu3W5tMOcMnOEyCOjN93GwfnRJy8rz89U3fdicCQhoQI/IFK5dr68tJXLLQU3N5WDZ/WLwzgKLScHoJqvP50w9fGS8g4DonYKKwvrj5x8GQiNw65WKl9aWt3aW1hZDVVQq51eX1ckKmpZKFgsiC8wyvHCZnnvyf7OkwcLGyshB193CeEOsRyFnTf1g89eHnx20DqpiXbsSSJigCCGMGTAioWl8uIWI1bj4rR69LxVr1DKuO0RAjLsdFuvo+416VVtowY/qYHBHS0BiJ1fzJW3cqUNZnkyDmUUWLZTXt9e2bpPbdFsvqldnXYjH4SgFtcW7QrwuWbl3MbDzfc/em/r0Q4AvD44e/a/X5x+cSobvhuiY6xFYxCTWNrCWVzcLBZXo1b78vjl5dmrqNsRlsMsR6so8puhfyXDdpIJWYoHZGig9yuJ6FoiKm7nvNK9/NKO7ZU0YBz4AFgsr61u7eWXlvzwplo5arVqmgK1bRAsYtjhKF1WWi1RQq4qDd6VOUUtSSCUGIYUoZBfWlzcsEW+dVmtHH7erJ4DIrddypgM/dC/ivyGkkGyhzLZezwPDKLQZFdioslKALVCLSnjTn45t7TjLqxSbssokHHkePnVzb3F9Q1Nsd44q9cvwjigXBBbICOhigHAIowqgnGMUWRxu1S+VyptYCgvj19Vj18E/jXjglsuahV3m4F/JYMbo3/C0mxmzAVGTGismJtUiNbK7LMst+iVNnLlbcsraq2ioMsYW1heX93ed4v5m1btsnritxvJXoSZbKYUAfC84uLytueWuo1G5fBZ/c2xklLYHmVcxd3IrxtriXzT8qcsrZWbhmEUwCwa1AbGrrSi3HKLa7nytltcJYwZR5dxrlBa2d5fWFmLZbdePe12bgDRyS8slDeoZvWLk8rRs851jVIuHBcQ4uAm7NSi4Fqr2GxZ+yKf2ahLMaH5X7f2Nv2mJaGVJIQIbyFf3vYWN4SdU0rGQZdbVnltq7y2yS1baRV22tXjF1dnB3EUCMtlwlJxEPmN0K/JqGOk2Bf5HDRR5KQBSO3dp3bIkn43aqlRc+F6pXXj6PklAIgDH7WmnMswDFoNraWwXUKoijpBuxZ261qGA5FP+a5llIdhFgZlJ7EKG5lA52m5jzo6oczOL+XL225pnQtHKxUHXRl2Eytvhp1aHLYQFaEsaQpididxqA+SRQMTSgPwbtRXSKwRLTvvLqwJp6ilDP1m5F+pOEjqm1kOamhUIalvQvo/+z6QgXTEeKZreehuvz5Wvd5/v8NOWL/7OV6nk+zZRtmf7HYlc8zR2OqPTItlQ285BkV8v2tJCCN8kDvvyowxjsn0JTNB9X4nV3oA7qr/iTHZZjheXg9hGFogm9eZBk5gDuKz/HTc6FLWHhHwbJefb6GZlNKVmBJ0psMbHj79zdykIeHEA0Mt2PHrKY1fmjbjXf8/ba7pMs4y8Ymv5UZ+ktGTyeWGORlZfcobmtQPGYZxpr7WeivzwKGL88wwb2dujLnhRvEYhsm1U51vcs55eCXzDJnpxFmzT7n4FjkcxgHj28alrK9V5o8GU8amviya7lEk4/rtFZwO4HaBVElM/1x0JqVtDSD169m3oJmZ+B04znKDsWem/HwLyuqNTvk4ch6a2hnHnw/rkNCYCc37ZmoOykoCP2f6GSUx/k+1JoNGAAAAAElFTkSuQmCC">
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{--bg:#0f1117;--panel:#161b22;--border:#30363d;--text:#c9d1d9;--muted:#8b949e;--accent:#58a6ff;--film:#3fb68b;--btn:#238636;--danger:#f85149}
body{font-family:'Segoe UI','Microsoft YaHei',sans-serif;background:var(--bg);color:var(--text);padding:20px}
.btn,.nm-chip,select,input,.file-item,.pm-gear{transition:background .15s,border-color .15s,color .15s}
.btn:focus-visible,select:focus-visible,input:focus-visible,.nm-chip:focus-visible{outline:2px solid rgba(88,166,255,.5);outline-offset:1px}
.container{max-width:1200px;margin:0 auto}
h1{font-size:22px;color:#58a6ff;margin-bottom:16px}
h1 span{color:#8b949e;font-size:13px;font-weight:normal;margin-left:8px}
.layout{display:grid;grid-template-columns:minmax(430px,45%) minmax(380px,1fr);gap:16px;align-items:start}
.col-left{min-width:0}
.col-right{min-width:0;position:sticky;top:16px}
@media(max-width:900px){.layout{grid-template-columns:1fr}.col-right{position:static}}
.top-panel{position:absolute;right:0;top:50px;z-index:1000;background:#161b22;border:1px solid #30363d;border-radius:8px;padding:12px 14px;width:400px;max-width:92vw;box-shadow:0 8px 24px rgba(0,0,0,.5)}
#section_svg svg{max-height:400px}
/* 批量汇总表：真实表格样式 */
.sum-table{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0}
.sum-table th,.sum-table td{border:1px solid #30363d;padding:7px 10px;text-align:center}
.sum-table th{background:#2b5b8a;color:#fff;font-weight:600;white-space:nowrap}
.sum-table td{background:#0d1117;color:#c9d1d9}
.sum-table tbody tr:nth-child(even) td{background:#161b22}
.sum-note{color:#8b949e;font-size:12px;line-height:1.7;margin:8px 0 0}
.card{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:16px;margin-bottom:12px}
.card h2{font-size:13px;color:#8b949e;margin-bottom:10px;text-transform:uppercase;letter-spacing:1px}
.drop{border:2px dashed #30363d;border-radius:8px;padding:20px;text-align:center;color:#8b949e;cursor:pointer;transition:.2s}
.drop:hover,.drop.active{border-color:#58a6ff;color:#58a6ff;background:#0d1b2a}
.file-list{margin-top:8px;max-height:320px;overflow-y:auto;overflow-x:hidden}
.file-list::-webkit-scrollbar{width:10px}
.file-list::-webkit-scrollbar-track{background:#0d1117;border-radius:5px}
.file-list::-webkit-scrollbar-thumb{background:#484f58;border-radius:5px;border:2px solid #0d1117}
.file-list::-webkit-scrollbar-thumb:hover{background:#8b949e}
.file-list.collapsed{max-height:120px !important;overflow:hidden;position:relative}
.file-list-resize{height:10px;cursor:ns-resize;background:#30363d;border-radius:5px;margin-top:6px;opacity:.55;user-select:none}
.file-list-resize:hover{opacity:1;background:#58a6ff}
.file-list.collapsed::after{content:'';position:absolute;bottom:0;left:0;right:0;height:40px;background:linear-gradient(transparent,#161b22)}
.file-item{display:flex;align-items:center;gap:8px;padding:6px 10px;background:#0d1117;border:1px solid #30363d;border-radius:6px;margin-bottom:4px;font-size:13px;transition:background .15s,border-color .15s}
.file-item:hover{background:#161b22;border-color:#484f58}
.file-item .size{color:#484f58;font-size:12px;flex:0 0 auto;white-space:nowrap}
.file-item .rm{cursor:pointer;color:#f85149;font-weight:bold;padding:2px 8px;font-size:16px;border-radius:4px}
.file-item .rm:hover{background:rgba(248,81,73,.15)}
.file-item select{background:#161b22;border:1px solid #30363d;color:#c9d1d9;padding:2px 6px;border-radius:4px;font-size:12px;width:auto;flex:0 0 auto}
.file-item .pm-gear{cursor:pointer;color:#8b949e;border:1px solid #30363d;border-radius:4px;padding:2px 9px;font-size:13px;background:#161b22;flex:0 0 auto;user-select:none;transition:.15s}
.file-item .pm-gear:hover{color:#58a6ff;border-color:#58a6ff}
.file-item .pm-gear.on{color:#58a6ff;border-color:#58a6ff;background:rgba(88,166,255,.12)}
.pm-inline{background:#0d1117;border:1px solid #58a6ff;border-radius:6px;padding:10px 12px;margin:4px 0 8px 0;font-size:13px}
.pm-inline .pm-btns{display:flex;gap:8px;margin-top:10px;justify-content:flex-end}
.nm-chip{display:inline-block;padding:3px 11px;border:1px solid #30363d;border-radius:999px;cursor:pointer;font-size:12px;margin:2px 5px 2px 0;background:#161b22;color:#c9d1d9;transition:.12s;user-select:none}
.nm-chip:hover{border-color:#58a6ff;color:#58a6ff;background:rgba(88,166,255,.1)}
.lg-item{cursor:pointer;display:inline-flex;align-items:center;gap:6px;user-select:none;background:#161b22;border:1px solid #30363d;border-radius:999px;padding:3px 11px;color:#c9d1d9;font-size:11px;transition:.15s}
.lg-item:hover{border-color:#58a6ff}
.lg-item.off{opacity:.35;pointer-events:none}
.file-item .pm-sum{font-size:10px;color:#8b949e;white-space:nowrap;flex:0 0 auto}
.file-item .name{flex:1 1 auto;min-width:0;color:#e6edf3;font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pm-title{font-size:14px;color:#58a6ff;margin-bottom:12px;font-weight:500}
.pm-btns{display:flex;gap:8px;margin-top:14px;justify-content:flex-end}
.sub-params{margin:4px 0 8px 14px;padding:6px 10px 8px 12px;border-left:2px solid #30363d;background:rgba(22,27,34,.45);border-radius:0 6px 6px 0}
.sub-params .row{margin-bottom:6px}
.sub-params .row:last-child{margin-bottom:0}
.sub-label{font-size:11px;color:#8b949e;margin-bottom:4px;letter-spacing:.3px}
input[type=text],input[type=number],select{background:#0d1117;border:1px solid #30363d;color:#c9d1d9;padding:6px 10px;border-radius:6px;font-size:13px;width:100%}
input[type=number]{width:80px}
.row{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:8px}
.pgroup{display:inline-flex;align-items:center;gap:6px;flex:none;white-space:nowrap}
.pgroup .check{white-space:nowrap}
.row label{font-size:13px;color:#8b949e;min-width:fit-content}
.col{flex:1;min-width:120px}
.btn{background:#238636;color:#fff;border:none;padding:8px 18px;border-radius:6px;cursor:pointer;font-size:14px;transition:.2s}
.btn:hover{background:#2ea043}
.btn.secondary{background:#21262d;border:1px solid #30363d;color:#c9d1d9}
.btn.secondary:hover{background:#30363d}
.btn:disabled{background:#21262d;color:#484f58;cursor:not-allowed}
.check{display:flex;align-items:center;gap:6px;font-size:13px}
.check input{accent-color:#238636}
.radio{display:flex;gap:12px}
.radio label{display:flex;align-items:center;gap:4px;font-size:13px;cursor:pointer}
.radio input{accent-color:#238636}
.log{background:#0d1117;border:1px solid #30363d;border-radius:6px;padding:10px;font-family:Consolas,monospace;font-size:12px;height:220px;overflow-y:auto;color:#8b949e;line-height:1.7}
.log .ok{color:#3fb68b}
.log .err{color:#f85149}
.log .warn{color:#d29922}
.log .info{color:#58a6ff}
.log .time{color:#484f58}
.progress{height:3px;background:#21262d;border-radius:2px;overflow:hidden;margin:8px 0;display:none}
.progress.active{display:block}
.progress::after{content:'';display:block;height:100%;width:30%;background:#58a6ff;border-radius:2px;animation:slide 1s infinite}
@keyframes slide{0%{transform:translateX(-100%)}100%{transform:translateX(350%)}}
.model-info{background:#0d1117;border:1px solid #30363d;border-radius:6px;padding:10px;font-size:12px;line-height:1.8;color:#8b949e;display:none}
.model-info.show{display:block}
.model-info b{color:#c9d1d9}
.toast{position:fixed;top:20px;right:20px;background:#21262d;border:1px solid #30363d;border-radius:8px;padding:10px 16px;font-size:13px;color:#c9d1d9;z-index:999;opacity:0;transition:opacity .3s;pointer-events:none}
.toast.show{opacity:1}
.toast.ok{border-color:#238636}
.toast.err{border-color:#f85149}
/* 屏幕正中央的重要提示（校验拦截/错误/生成结果），比普通 toast 醒目得多 */
#toast_center{position:fixed;left:50%;top:50%;transform:translate(-50%,-50%) scale(.92);background:#1c2128;border:1px solid #30363d;border-radius:12px;padding:16px 30px;font-size:16px;font-weight:600;color:#c9d1d9;z-index:10000;opacity:0;transition:opacity .22s,transform .22s;pointer-events:none;box-shadow:0 10px 40px rgba(0,0,0,.55);max-width:72vw;text-align:center;white-space:pre-wrap}
#toast_center.show{opacity:1;transform:translate(-50%,-50%) scale(1)}
#toast_center.ok{border-color:#238636;box-shadow:0 10px 40px rgba(35,134,54,.28)}
#toast_center.err{border-color:#f85149;box-shadow:0 10px 40px rgba(248,81,73,.28)}
/* ── 输出目录选择器弹窗（参照 Windows 资源管理器布局：左树 + 右列表） ── */
.fm-panel{background:#161b22;border:1px solid #30363d;border-radius:12px;width:780px;max-width:92vw;max-height:84vh;display:flex;flex-direction:column;box-shadow:0 16px 48px rgba(0,0,0,.55);animation:fm-pop .18s ease-out}
.fm-body{display:flex;flex:1;min-height:0}
.fm-tree{width:188px;flex:0 0 188px;border-right:1px solid #21262d;background:#0d1117;border-radius:8px 0 0 8px;overflow-y:auto;padding:8px 6px}
.fm-tree::-webkit-scrollbar{width:8px}
.fm-tree::-webkit-scrollbar-thumb{background:#30363d;border-radius:6px;border:2px solid #0d1117}
.fm-tree-group{color:#8b949e;font-size:11px;padding:9px 8px 4px;font-weight:600;letter-spacing:.5px}
.fm-tree-group:first-child{padding-top:2px}
.fm-tree-item{display:flex;align-items:center;gap:7px;padding:5px 8px;border-radius:6px;cursor:pointer;font-size:12.5px;color:#c9d1d9;transition:.1s;border:1px solid transparent;user-select:none}
.fm-tree-item:hover{background:#161b22}
.fm-tree-item.active{background:rgba(31,111,235,.15);border-color:rgba(31,111,235,.5);color:#e6edf3}
.fm-tree-item .fm-tname{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.fm-tree-item .fm-tmeta{margin-left:auto;color:#484f58;font-size:10px;flex:0 0 auto}
.fm-main{flex:1;display:flex;flex-direction:column;min-width:0}
@keyframes fm-pop{from{opacity:0;transform:scale(.97) translateY(6px)}to{opacity:1;transform:none}}
.fm-titlebar{display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid #21262d;background:linear-gradient(180deg,#1a2233,#161b22);border-radius:12px 12px 0 0}
.fm-title{color:#e6edf3;font-size:14px;display:flex;align-items:center;gap:9px}
.fm-title .fm-ico{display:inline-flex;align-items:center;justify-content:center;width:27px;height:27px;background:rgba(31,111,235,.13);border:1px solid rgba(31,111,235,.35);border-radius:7px;font-size:14px}
.fm-ibox{display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto}
.fm-close{cursor:pointer;color:#8b949e;font-size:15px;padding:4px 9px;border-radius:6px;transition:.12s}
.fm-close:hover{background:#21262d;color:#e6edf3}
.fm-crumbs{padding:9px 14px;border-bottom:1px solid #21262d;font-size:12px;display:flex;flex-wrap:wrap;align-items:center;gap:3px;min-height:36px}
.fm-crumb{color:#58a6ff;cursor:pointer;padding:3px 10px;border-radius:999px;border:1px solid transparent;transition:.12s;user-select:none}
.fm-crumb:hover{background:#1f2a3d;border-color:rgba(31,111,235,.35)}
.fm-crumb.current{color:#e6edf3;cursor:default;background:#21262d;border-color:#30363d}
.fm-crumb.current:hover{background:#21262d;border-color:#30363d}
.fm-crumb-sep{color:#3d444d;font-size:11px}
.fm-toolbar{display:flex;gap:6px;padding:8px 12px;border-bottom:1px solid #21262d;align-items:center}
.fm-tbtn{padding:4px 11px;font-size:12px;border-radius:6px;background:transparent;border:1px solid #30363d;color:#c9d1d9;cursor:pointer;transition:.12s}
.fm-tbtn:hover{background:#21262d;border-color:#8b949e}
.fm-tbtn:disabled{opacity:.35;cursor:default;background:transparent;border-color:#30363d}
.fm-hint{font-size:11px;color:#484f58}
.fm-list{flex:1;overflow-y:auto;padding:6px;min-height:220px;background:#0d1117;border:1px solid #21262d;border-radius:8px;margin:10px 14px 0}
.fm-list::-webkit-scrollbar{width:10px}
.fm-list::-webkit-scrollbar-track{background:transparent}
.fm-list::-webkit-scrollbar-thumb{background:#30363d;border-radius:6px;border:2px solid #0d1117}
.fm-list::-webkit-scrollbar-thumb:hover{background:#484f58}
.fm-row{display:flex;align-items:center;gap:10px;padding:8px 12px;border-radius:7px;cursor:pointer;font-size:13px;transition:background .1s;border:1px solid transparent}
.fm-row:hover{background:#161b22;border-color:#21262d}
.fm-row.selected{background:rgba(31,111,235,.15);border-color:rgba(31,111,235,.55)}
.fm-row .fm-name{color:#e6edf3;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.fm-row .fm-meta{color:#484f58;font-size:11px;flex:0 0 auto}
.fm-empty{color:#484f58;text-align:center;padding:36px;font-size:12px}
.fm-pathrow{display:flex;gap:8px;padding:12px 16px 4px;align-items:center}
.fm-pathrow label{font-size:12px;color:#8b949e;flex:0 0 auto}
.fm-footer{display:flex;gap:8px;padding:10px 16px 14px;align-items:center}
.fm-syslink{color:#58a6ff;font-size:12px;cursor:pointer;border-bottom:1px dashed transparent;transition:.12s}
.fm-syslink:hover{border-bottom-color:#58a6ff}
.file-tab{display:inline-flex;align-items:center;gap:5px;padding:3px 10px;border-radius:6px;border:1px solid #30363d;background:#161b22;color:#8b949e;font-size:12px;cursor:pointer;max-width:200px;user-select:none}
.file-tab .ft-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.file-tab.active{background:#0d1b2a;border-color:#58a6ff;color:#58a6ff}
.file-tab .ft-x{opacity:.6;font-weight:bold}
.file-tab .ft-x:hover{opacity:1;color:#f85149}
</style>
</head>
<body>
<div class="container">
<div style="position:relative">
<img src="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAOH0lEQVR4nK1a6Y8j21U/d6vNS7vd6/Q23T3LexHzeC9EkRB8gKBABEh8QShSCJvyZ+RL/g+kKEjAlwi+ICHWL08QKRBgeLyXN/NmpvfuGbvdtrttl2u5957olu1uL1W2Z8jpVqlcVffe8zvrPaeKWIV7cEcEAGEGkeQ4/hj2b6TfnT4W7tYloywMLt6djA/ns9gdWzuTlcHt2ytjq2aNJePXR9hLnWQE4hiAdMkl0s2UwRzPZxFJW32S6bHlyPAtOp2V1HXSJhq+Qiaev+UAR1UEKXPMI6mhIeMAZnnA7exTRDs8xzDH8yoQZuhtZAKaKpw5CNNGTJ8gAxhCGkLMnnGY5SEfmIV6ilG+MyEgmR4ASbr2hpx4Pr5HQE9b5e1m69GoV4ycz1x6wgcyaE4WETOVcyu51CQw6WCpJkreDcA8AdEs9v8wLDLHEulK4PMpegpv5N0saWIEmcpAJs2fid+d5tFgQtMzd7ocs0xoTnNIti6zH5p8ajxcDuh2PzWn/ud14tEFhmnc8lPyKs6QJQ6OE/uprGne1YQmpT0elQePJVcIIdQICLUewpmajDHbB2Y4w9v6wEzTumWd6TiK200E4G6eChu1SmBMBngY1UzqDm9syJ0U+NxZdr4Y02M9CiO/7pTX937z24Sxk4//pnt5zr0CsxzQCvvaIG+zxer5Bhlo8g4nGRQ082wTMrWJAJQQoEyFXRl0cqvbe1//1oNv/Glx+z4QaJ+fv/zHHxz+81+13xxxJ8dsF7QewIAMVaRa5uSydwDmoR6AiVKGUKRUB74M/cLG/v43/vjBb/1J4d6aDECFEgCYzZkD7Urt8F/+8tU//ODm9Atmu9zJAaKxqzm4nAJvDMCkjCfz/NCkxFiMDH0Vdhd23n/423+29/U/zK2UZRdUJIFSkpQGBFFrTQXnLnQbN0f/+tcv/v77zcPPmGVzJ4fYc/GZmT7djKcDGIT58SK1zz3KWIb+wt4Hj3/3O/d//ZtuuSB90LE0wcfY62ieGMAQHgTX/snHP3z+d3/eePmUOx5hItOlRxZN0U+qCWXsYe9mJYZ7FfPC8kd/9N2HX/t96tlhB7SUlNGxZcgQBuzDUIRyp0hAwhf/9MP//v73VOeKMJ7srrODUMo9cyE1kU146ihLyYFh1PY+/Gbw5FtnFeo3YkE14xQH+3tMaHg68zO5xoSwHNKuBc9+8uo8+pDv/AaoLhCaYuR3E0wknIFks/LAAG5qPdgvfQEIbdbUlR+/vhJrS7haJo4FSpv/W/tD7FsTIlBGhCB+O3zx9OTop0ft+jV3SzrR52ABnJVsBs4wwDZlN5oBamj3iYicMcYhivHoQr2uwVqZri1T1yJKE6XNEwCgNTBBhU0618Hz/zo6/vyoc+NzwW3XJoKrZF5CSGJgqZE6q5IeLSnnpgECI7iBjCkIDlLCSUVX6kYV60vUtYlURkvCgs51cPT50YlhvSMM65axJp1oqp/BCEHzlxaoU2XZp3kAjDbdeqcmziSh5vahxFQsBkrjWQWrV3qlTNfLVMvO0U+Ojz8/7ra7whK254BG1IMoDombU4rmSEBnMZ6JJhXAmCvdxpHkxIQVgpQCp5Ds1YaHGRiQaEPD2SVWr8Lm//17u3EjbKsndUhYvwNOElkwZpKGRqQaNE0q0xml8BQAY/rrcX/bhErkRCgwCpwTTsf6WP3BaJ5iDFQMcaxt10rczhgI9EwdMTE/YhZiif0xipBwT/oRoI8h3SsyAUxY3xj3ibqBMxACqI2CD0IcEoMlieR9izMO3BuhNVJjcn2sic/2yn80orY4ujYBDpEGY0MUzL513h31pAbSUmJf9j3BM7AEWEKjbU4SGfWU0LPsW4UMoreJMMnBHHX/dsI9EpP4cjYUPYwFYQTCCGNlspPx74EsRsDMBjCqhL7SE7PhDDjTFiOOoKWStXHferxnuOLUdPjMjjSJz731ElS9MJXssc0siQ0l8jd2yAgzV9jeprXwC/r4UtYbgNoMkH3dTLWOPqRZeaAX4CgzrkWQeJa1siL2dsUHj91f3rSjR+pTTawkemCi/wRCr8mfiHyQxUyQNDHSJFzjH8lsnMpY5r6yaz/8vc6/HcSfvJQHJ7JaVe1O4miJHgbxKosm2+tD+TZxUdRSoWK5orOzw/f3cl993/vKrr2/xlZ58DQXCaQWEIWgAJUZ1/f6WxUSMA7KEoERopnhHihBBmiD5tpa8lZ/5b3u/nZw8KXwPw78Hz+TB4fRxXncbjNMitK7nlNKpZ/tAwR0HAEldqGUu3ff3thyP9pf+/avdjYLmhIWg+6Gsfa1y5BoyrQRvwSiEyNC44fmjCXcQ49pqhkYJJwiR+CoBMQejXiMHWE7jvjybv7D+1u/80uNv/hR8Mlh+OaifXEctpqASJmY6QO373b6WFUcF1a2Suu7TnkVHDtiKm613fPG+kK+U7Ibtu5E2tm9hsJheLooLz3oUgMDjSqISvwhMSrkxChBEM3NES2iGUgOpMjc+9baY+Ft6kgSz7FKlNudoFVtVXyf2663/Whxeadbv7yunrRr55SykfQxkPXwdnpo24v45Gt/oAgPOtfAKLG4FjRyqG+B2Cjd++D+xpcfsJ2VhgXXqitDgOtCfF4OLwq6JZgy1oEKqaYoVfXTHykdgsNQgBREuYQvs+IDu/TIspcJt0ieirxEfV6vPn315ulheHKVj8AKNI0URhKUdnIlRvCnH//tyI56IO50E0IAJ7+yvLXfalabtfN2p2FKEWoXCQ/Org8qnxz85/Ol/fWdjx7uvrcdlrymFwcrZ/YjISuL0dlCfOWS0AQbkIgFqjRVFtEF6u1Ypffswg4TBVNm5pE5N93Wq6Pn//Oy/uKC1H0nwgVJaKC0iafS80qLK9teYbl28iLJfTB3RUbI8u5X8+X1pXs75fUtDfFV7bTZrMQYE0sQx4o58bmOHOatL9x/srvxiw/55vKNBR0dxgHEjUJwXgqredXBi1c/JgVZeuwtPbK8dcZskqOiEIN8U3/92cH5p0ed84bVjrwYeIQkjHUQCmaVSuulxQ1UUD8/qh6/6DQv/ebBwJVHdjoZXQmEe1/6Ne7kQ7/FhVVe3Vze2rVyXqtdq9VO/aAFnFHH0oJ2qfY50pK7+nhj78NHy493VNFt07gby7hlt6tuu3W5tMOcMnOEyCOjN93GwfnRJy8rz89U3fdicCQhoQI/IFK5dr68tJXLLQU3N5WDZ/WLwzgKLScHoJqvP50w9fGS8g4DonYKKwvrj5x8GQiNw65WKl9aWt3aW1hZDVVQq51eX1ckKmpZKFgsiC8wyvHCZnnvyf7OkwcLGyshB193CeEOsRyFnTf1g89eHnx20DqpiXbsSSJigCCGMGTAioWl8uIWI1bj4rR69LxVr1DKuO0RAjLsdFuvo+416VVtowY/qYHBHS0BiJ1fzJW3cqUNZnkyDmUUWLZTXt9e2bpPbdFsvqldnXYjH4SgFtcW7QrwuWbl3MbDzfc/em/r0Q4AvD44e/a/X5x+cSobvhuiY6xFYxCTWNrCWVzcLBZXo1b78vjl5dmrqNsRlsMsR6so8puhfyXDdpIJWYoHZGig9yuJ6FoiKm7nvNK9/NKO7ZU0YBz4AFgsr61u7eWXlvzwplo5arVqmgK1bRAsYtjhKF1WWi1RQq4qDd6VOUUtSSCUGIYUoZBfWlzcsEW+dVmtHH7erJ4DIrddypgM/dC/ivyGkkGyhzLZezwPDKLQZFdioslKALVCLSnjTn45t7TjLqxSbssokHHkePnVzb3F9Q1Nsd44q9cvwjigXBBbICOhigHAIowqgnGMUWRxu1S+VyptYCgvj19Vj18E/jXjglsuahV3m4F/JYMbo3/C0mxmzAVGTGismJtUiNbK7LMst+iVNnLlbcsraq2ioMsYW1heX93ed4v5m1btsnritxvJXoSZbKYUAfC84uLytueWuo1G5fBZ/c2xklLYHmVcxd3IrxtriXzT8qcsrZWbhmEUwCwa1AbGrrSi3HKLa7nytltcJYwZR5dxrlBa2d5fWFmLZbdePe12bgDRyS8slDeoZvWLk8rRs851jVIuHBcQ4uAm7NSi4Fqr2GxZ+yKf2ahLMaH5X7f2Nv2mJaGVJIQIbyFf3vYWN4SdU0rGQZdbVnltq7y2yS1baRV22tXjF1dnB3EUCMtlwlJxEPmN0K/JqGOk2Bf5HDRR5KQBSO3dp3bIkn43aqlRc+F6pXXj6PklAIgDH7WmnMswDFoNraWwXUKoijpBuxZ261qGA5FP+a5llIdhFgZlJ7EKG5lA52m5jzo6oczOL+XL225pnQtHKxUHXRl2Eytvhp1aHLYQFaEsaQpididxqA+SRQMTSgPwbtRXSKwRLTvvLqwJp6ilDP1m5F+pOEjqm1kOamhUIalvQvo/+z6QgXTEeKZreehuvz5Wvd5/v8NOWL/7OV6nk+zZRtmf7HYlc8zR2OqPTItlQ285BkV8v2tJCCN8kDvvyowxjsn0JTNB9X4nV3oA7qr/iTHZZjheXg9hGFogm9eZBk5gDuKz/HTc6FLWHhHwbJefb6GZlNKVmBJ0psMbHj79zdykIeHEA0Mt2PHrKY1fmjbjXf8/ba7pMs4y8Ymv5UZ+ktGTyeWGORlZfcobmtQPGYZxpr7WeivzwKGL88wwb2dujLnhRvEYhsm1U51vcs55eCXzDJnpxFmzT7n4FjkcxgHj28alrK9V5o8GU8amviya7lEk4/rtFZwO4HaBVElM/1x0JqVtDSD169m3oJmZ+B04znKDsWem/HwLyuqNTvk4ch6a2hnHnw/rkNCYCc37ZmoOykoCP2f6GSUx/k+1JoNGAAAAAElFTkSuQmCC" alt="" style="height:30px;width:30px;border-radius:7px;vertical-align:middle;margin-right:9px"><h1>FirstCoat <span data-i18n="v1.9.0 — 首层附着膜生成器">v''' + VERSION + r''' — 首层附着膜生成器</span>
</h1>
<div style="display:flex;gap:8px;margin-top:8px;justify-content:flex-end">
  <select id="lang_sel" onchange="i18nSet(this.value)" title="界面语言 / UI language"
    style="width:auto;flex:0 0 auto;padding:2px 8px;font-size:12px;background:#0d1117;color:#c9d1d9;border:1px solid #30363d;border-radius:6px;cursor:pointer;margin-top:8px">
    <option value="zh">简体中文</option>
    <option value="zh-TW">繁體中文</option>
    <option value="en">English</option>
    <option value="es">Español</option>
    <option value="fr">Français</option>
    <option value="de">Deutsch</option>
    <option value="ja">日本語</option>
    <option value="ko">한국어</option>
  </select>
  <button class="btn secondary" onclick="toggleTopPanel('mem')" style="padding:3px 12px;font-size:12px"><span data-i18n="⚙ 记忆&amp;配置">⚙ 记忆&amp;配置</span></button>
  <button class="btn secondary" onclick="toggleTopPanel('log')" style="padding:3px 12px;font-size:12px"><span data-i18n="📋 日志">📋 日志</span></button>
</div>
<div class="top-panel" id="top_mem_panel" style="display:none">
  <div class="row">
    <label class="check"><input type="checkbox" id="memory" checked><span data-i18n="记忆模式（自动保存设置）">记忆模式（自动保存设置）</span></label>
    <label class="check"><input type="checkbox" id="auto_open" checked><span data-i18n="完成后打开目录">完成后打开目录</span></label>
  </div>
  <div class="row">
    <button class="btn secondary" onclick="exportCfg()"><span data-i18n="导出配置...">导出配置...</span></button>
    <button class="btn secondary" onclick="document.getElementById('importfile').click()"><span data-i18n="导入配置...">导入配置...</span></button>
    <input type="file" id="importfile" accept=".json" style="display:none">
  </div>
</div>
<div class="top-panel" id="top_log_panel" style="display:none">
  <div style="display:flex;gap:6px;margin-bottom:6px;justify-content:flex-end">
    <button class="btn secondary" style="padding:2px 10px;font-size:11px" onclick="exportLog()"><span data-i18n="导出">导出</span></button>
    <button class="btn secondary" style="padding:2px 10px;font-size:11px" onclick="allLogs=[];renderLogPanel()"><span data-i18n="清空">清空</span></button>
  </div>
  <div class="log" id="log"></div>
</div>
</div>

<div class="layout">
<!-- ═══ 左栏：参数设置 ═══ -->
<div class="col-left">

<!-- 文件区 -->
<div class="card">
  <h2><span data-i18n="文件">文件</span> <span id="file_count" style="color:#484f58;font-weight:normal"></span></h2>
  <div class="drop" id="drop" onclick="document.getElementById('fileinput').click()">
    <span data-i18n="拖入文件到此处，或点击选择">拖入文件到此处，或点击选择</span><br>
    <small style="color:#484f58"><span data-i18n="支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS"><span data-i18n="支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX"><span data-i18n="支持格式：STL">支持格式：STL</span> / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX</span> / STEP / STP / IGES / IGS</span></small>
    <input type="file" id="fileinput" accept=".stl,.3mf,.obj,.ply,.gltf,.glb,.dae,.off,.binvox,.step,.stp,.iges,.igs" multiple style="display:none">
  </div>
  <!-- 文件标签页（列表顶部，点击切换当前文件） -->
  <div id="file_tabs" style="display:none;flex-wrap:wrap;gap:4px;margin-top:8px"></div>
  <!-- 文件搜索（列表顶部） -->
  <div class="row" id="file_search_bar" style="display:none;gap:6px;margin-top:8px">
    <label class="check" style="flex:0 0 auto;white-space:nowrap"><input type="checkbox" id="check_all" checked onchange="toggleCheckAll()"><span data-i18n="全选">全选</span></label>
    <input type="text" id="file_search" placeholder="搜索文件名，回车跳转…" data-i18n-ph="搜索文件名，回车跳转…" style="flex:1" onkeydown="if(event.key==='Enter')jumpToFile(1)">
    <button class="btn secondary" style="padding:3px 10px;font-size:12px" onclick="jumpToFile(1)"><span data-i18n="下一个 ▾">下一个 ▾</span></button>
    <button class="btn secondary" style="padding:3px 10px;font-size:12px" onclick="jumpToFile(-1)"><span data-i18n="上一个 ▴">上一个 ▴</span></button>
  </div>
  <!-- 文件列表（滑动窗口，可滚动） -->
  <div class="file-list" id="filelist"></div>
  <!-- 拖动调整列表高度 -->
  <div class="file-list-resize" id="filelist_resize" title="拖动调整最多同时显示的文件数" data-i18n-tt="拖动调整最多同时显示的文件数" style="display:none"></div>
  <!-- 折叠按钮（列表下方居中） -->
  <div id="collapse_bar2" style="display:none;text-align:center;margin-top:6px">
    <button class="btn secondary" id="collapse_btn1" style="padding:3px 14px;font-size:12px" onclick="toggleFileList()"><span data-i18n="收起 ▲">收起 ▲</span></button>
  </div>
</div>

<!-- 批处理参数 -->
<div class="card">
  <h2><span data-i18n="批处理参数">批处理参数</span></h2>
  <div class="row">
    <label><span data-i18n="朝向">朝向</span></label>
    <select id="batch_orient" style="width:auto;background:#0d1117;border:1px solid #30363d;color:#c9d1d9;padding:2px 6px;border-radius:4px;font-size:12px">
      <option value=""><span data-i18n="不设置（保持各文件当前朝向）">不设置（保持各文件当前朝向）</span></option>
      <option value="original"><span data-i18n="原始朝向">原始朝向</span></option>
      <option value="flip_180"><span data-i18n="翻转180°">翻转180°</span></option>
      <option value="rot_x_90"><span data-i18n="绕X 90°">绕X 90°</span></option>
      <option value="rot_x_-90"><span data-i18n="绕X -90°">绕X -90°</span></option>
      <option value="rot_y_90"><span data-i18n="绕Y 90°">绕Y 90°</span></option>
      <option value="rot_y_-90"><span data-i18n="绕Y -90°">绕Y -90°</span></option>
    </select>
  </div>
  <div class="row">
    <label class="check"><input type="checkbox" id="add_film" checked><span data-i18n="生成附着膜">生成附着膜</span></label>
    <small style="color:#484f58" id="film_hint"><span data-i18n="取消勾选后仅做格式转换（可配合朝向旋转使用），不生成附着膜">取消勾选后仅做格式转换（可配合朝向旋转使用），不生成附着膜</span></small>
  </div>
  <div id="film_params">
  <div class="sub-params">
    <div class="sub-label"><span data-i18n="薄膜参数">薄膜参数</span></div>
    <div class="row">
      <span class="pgroup">
        <label><span data-i18n="厚度(mm)">厚度(mm)</span></label><input type="number" id="thickness" style="width:64px;flex:none" step="0.05" min="0.05" max="5" onchange="requestPreview()" value="0.1" title="薄膜厚度" data-i18n-tt="薄膜厚度">
      </span>
      <span class="pgroup">
        <label><span data-i18n="外扩(mm)">外扩(mm)</span></label><input type="number" id="outward" style="width:64px;flex:none" step="1" min="0" max="50" onchange="requestPreview()">
      </span>
    </div>
    <div class="row radio">
      <label><span data-i18n="轮廓模式">轮廓模式</span></label>
      <label><input type="radio" name="mode" value="hull" checked onchange="requestPreview()"><span data-i18n="凸包全覆盖">凸包全覆盖</span></label>
      <label><input type="radio" name="mode" value="edge" onchange="requestPreview()"><span data-i18n="沿边缘等距外扩">沿边缘等距外扩</span></label>
    </div>
    <div class="row">
      <label class="check"><input type="checkbox" id="fill_holes" checked onchange="toggleFillHoles()"><span data-i18n="填充孔洞">填充孔洞</span></label>
      <label class="check"><input type="checkbox" id="boolean_union" checked><span data-i18n="布尔并集(单Body)">布尔并集(单Body)</span></label>
    </div>
    <div class="sub-params" id="skip_params">
      <div class="row">
        <span class="pgroup">
          <label class="check"><input type="checkbox" id="skip_small_en" onchange="requestPreview()"><span data-i18n="跳过小孔 &lt;">跳过小孔 &lt;</span></label>
          <input type="number" id="skip_small" value="2" step="0.5" min="0" style="width:60px" onchange="requestPreview()">
          <span style="color:#484f58;font-size:11px">mm²</span>
        </span>
        <span class="pgroup">
          <label class="check"><input type="checkbox" id="skip_large_en" onchange="requestPreview()"><span data-i18n="跳过大孔 &gt;">跳过大孔 &gt;</span></label>
          <input type="number" id="skip_large" value="0" step="10" min="0" style="width:60px" onchange="requestPreview()">
          <span style="color:#484f58;font-size:11px">mm²</span>
        </span>
      </div>
    </div>
  </div>
  </div><!-- /film_params -->
  <div class="row">
    <label><span data-i18n="输出目录">输出目录</span></label>
    <div class="col"><input type="text" id="outdir" placeholder="输入输出目录，如 D:\输出" data-i18n-ph="输入输出目录，如 D:\输出"></div>
    <button class="btn secondary" onclick="pickOutputDir()"><span data-i18n="浏览...">浏览...</span></button>
  </div>
  <div class="row">
    <label><span data-i18n="文件名格式">文件名格式</span></label>
    <div class="col"><input type="text" id="outname_fmt" placeholder="留空 = 原名_filled.扩展名；或点右侧按钮拼图拼接" data-i18n-ph="留空 = 原名_filled.扩展名；或点右侧按钮拼图拼接" spellcheck="false" oninput="nmPreview()"></div>
    <button class="btn secondary" id="nm_toggle_btn" onclick="toggleNameBuilder()"><span data-i18n="🧩 拼名称">🧩 拼名称</span></button>
  </div>
  <div id="name_builder" style="display:none;background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:10px 12px;margin:-2px 0 10px">
    <div style="font-size:12px;color:#8b949e;margin-bottom:6px"><span data-i18n="点下面的词块往右拼，拼成你想要的文件名格式：">点下面的词块往右拼，拼成你想要的文件名格式：</span></div>
    <div style="margin-bottom:6px"><span style="font-size:12px;color:#58a6ff;margin-right:6px"><span data-i18n="名称">名称</span></span><span class="nm-chips" id="nm_g1"></span></div>
    <div style="margin-bottom:6px"><span style="font-size:12px;color:#58a6ff;margin-right:6px"><span data-i18n="参数">参数</span></span><span class="nm-chips" id="nm_g2"></span></div>
    <div style="margin-bottom:8px"><span style="font-size:12px;color:#58a6ff;margin-right:6px"><span data-i18n="符号">符号</span></span><span class="nm-chips" id="nm_g3"></span></div>
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
      <button class="btn secondary" style="padding:3px 12px;font-size:12px" onclick="nmUndo()"><span data-i18n="撤销">撤销</span></button>
      <button class="btn secondary" style="padding:3px 12px;font-size:12px" onclick="nmClear()"><span data-i18n="清空">清空</span></button>
      <span id="nm_preview" style="font-size:12px;color:#3fb68b;font-family:Consolas,monospace"></span>
    </div>
  </div>
  <div class="row">
    <label><span data-i18n="格式">格式</span></label>
    <select id="outfmt" style="width:auto">
      <option value="stl" selected>STL</option>
      <option value="3mf">3MF</option>
      <option value="obj">OBJ</option>
      <option value="ply">PLY</option>
      <option value="gltf">GLTF</option>
      <option value="off">OFF</option>
      <option value="dae">DAE</option>
    </select>
    <label style="margin-left:12px"><span data-i18n="平台(mm)">平台(mm)</span></label>
    <input type="number" id="bed_w" placeholder="宽" data-i18n-ph="宽" min="0" step="10" style="width:64px" title="打印平台宽度，留空不检查" data-i18n-tt="打印平台宽度，留空不检查">
    <input type="number" id="bed_d" placeholder="深" data-i18n-ph="深" min="0" step="10" style="width:64px" title="打印平台深度，留空不检查" data-i18n-tt="打印平台深度，留空不检查">
    <span style="font-size:11px;color:#484f58"><span data-i18n="留空不检查">留空不检查</span></span>
  </div>
  <div class="row" style="margin-top:4px;justify-content:flex-end">
    <button class="btn" onclick="applyBatchParams()" style="padding:5px 16px;font-size:13px"><span data-i18n="应用到勾选文件">应用到勾选文件</span></button>
  </div>
</div>

</div><!-- /col-left -->

<!-- ═══ 右栏：预览 + 生成 + 输出 ═══ -->
<div class="col-right">

<!-- 首层预览（整合模型信息） -->
<div class="card" id="section_card">
  <h2 style="display:flex;align-items:center;gap:6px;flex-wrap:wrap"><span data-i18n="首层预览">首层预览</span>
    <select id="material_sel" onchange="onMaterialChange()" title="耗材材质（影响重量预估）" data-i18n-tt="耗材材质（影响重量预估）"
      style="width:auto;font-size:12px;font-weight:normal;text-transform:none;background:#161b22;color:#c9d1d9;border:1px solid #30363d;border-radius:4px;padding:1px 4px">
      <option value="PLA">PLA · 1.24 g/cm³</option>
      <option value="ABS">ABS · 1.04 g/cm³</option>
      <option value="PETG">PETG · 1.27 g/cm³</option>
      <option value="TPU">TPU · 1.21 g/cm³</option>
      <option value="PA"><span data-i18n="尼龙 PA · 1.14 g/cm³">尼龙 PA · 1.14 g/cm³</span></option>
      <option value="PC">PC · 1.20 g/cm³</option>
      <option value="PP">PP · 0.90 g/cm³</option>
      <option value="CUSTOM"><span data-i18n="自定义耗材…">自定义耗材…</span></option>
    </select>
    <span id="custom_density_wrap" style="display:none;align-items:center;gap:4px;margin-left:2px;text-transform:none">
      <input type="number" id="custom_density" value="1.24" step="0.01" min="0.5" max="3"
        style="width:62px;padding:1px 4px;font-size:12px;background:#0d1117;border:1px solid #30363d;color:#c9d1d9;border-radius:4px"
        onchange="onMaterialChange()" oninput="onMaterialChange()">
      <span style="font-size:12px;color:#8b949e">g/cm³</span>
    </span>
  </h2>
  <div class="model-info show" id="modelinfo" style="display:block;margin-bottom:8px"><span data-i18n="选择文件后自动显示">选择文件后自动显示</span></div>
  <div id="preview_param_hint" style="margin-bottom:6px"></div>
  <div id="section_progress" style="display:none;margin-bottom:8px">
    <div style="font-size:12px;color:#8b949e;margin-bottom:4px"><span data-i18n="正在计算投影截面，请稍候...">正在计算投影截面，请稍候...</span></div>
    <div class="progress active" style="display:block"></div>
  </div>
  <div style="position:relative">
    <button class="btn secondary" style="position:absolute;top:6px;right:6px;z-index:5;padding:2px 10px;font-size:11px" onclick="openZoom()" title="放大查看首层预览二维图" data-i18n-tt="放大查看首层预览二维图"><span data-i18n="⛶ 展开">⛶ 展开</span></button>
    <div id="section_svg" style="width:100%;min-height:120px;max-height:420px;background:#0d1117;border-radius:6px;overflow:hidden;display:flex;align-items:center;justify-content:center">
      <span style="color:#484f58;font-size:13px"><span data-i18n="选择文件后自动显示">选择文件后自动显示</span></span>
    </div>
  </div>
  <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap">
    <label class="lg-item" id="lg_item_projection" title="点击勾选/取消该图层显示" data-i18n-tt="点击勾选/取消该图层显示"><input type="checkbox" checked onchange="toggleLayer('projection',this.checked)" style="margin:0"> <span style="display:inline-block;width:10px;height:10px;background:#274568;border:1px solid #58a6ff;border-radius:2px"></span><span data-i18n="模型投影"> 模型投影</span></label>
    <label class="lg-item" id="lg_item_film" title="覆膜区域：含被填充的孔" data-i18n-tt="覆膜区域：含被填充的孔"><input type="checkbox" checked onchange="toggleLayer('film',this.checked)" style="margin:0"> <span style="display:inline-block;width:10px;height:10px;background:#1f4b40;border:1px solid #3fb68b;border-radius:2px"></span><span data-i18n="薄膜"> 薄膜</span></label>
    <label class="lg-item" id="lg_item_exterior" title="点击勾选/取消该图层显示" data-i18n-tt="点击勾选/取消该图层显示"><input type="checkbox" checked onchange="toggleLayer('exterior',this.checked)" style="margin:0"> <span style="display:inline-block;width:10px;height:10px;background:#1e3a5c;border:1px solid #58a6ff;border-radius:2px"></span><span data-i18n="底层截面"> 底层截面</span></label>
    <label class="lg-item" id="lg_item_holes" title="保留未覆膜的孔" data-i18n-tt="保留未覆膜的孔"><input type="checkbox" checked onchange="toggleLayer('holes',this.checked)" style="margin:0"> <span style="display:inline-block;width:10px;height:10px;background:#423365;border:1px solid #a371f7;border-radius:2px"></span><span data-i18n="孔洞"> 孔洞</span></label>
  </div>
  <div id="elevation_legend" style="margin-top:6px;font-size:12px;color:#8b949e;display:none"><span data-i18n="标高刻度：平台">标高刻度：平台</span> <span style="color:#58a6ff">0</span><span data-i18n="｜ 切片 z="> ｜ 切片 z=</span><span id="elev_slice">--</span><span data-i18n="mm ｜ 膜顶 z=">mm ｜ 膜顶 z=</span><span id="elev_top">--</span>mm</div>
  <div id="section_extra"></div>
</div>

<!-- 操作按钮（右栏最底部） -->
<div class="card">
  <button class="btn" id="btnRun" onclick="doRun()" style="width:100%;margin-bottom:8px;padding:10px 18px;font-size:15px"><span data-i18n="🚀 开始生成">🚀 开始生成</span></button>
  <div class="progress" id="progress"></div>
</div>

</div><!-- /col-right -->
</div><!-- /layout -->
</div>

<!-- 导出预览弹窗（汇总表/日志：先临时展示，需要才下载） -->
<div id="export_modal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,0.6);z-index:9998;align-items:center;justify-content:center">
  <div style="background:#161b22;border:1px solid #30363d;border-radius:8px;max-width:80vw;max-height:80vh;display:flex;flex-direction:column;padding:14px">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
      <strong id="export_title" style="color:#58a6ff"><span data-i18n="导出预览">导出预览</span></strong>
      <span>
        <button class="btn secondary" style="padding:2px 10px;font-size:12px" onclick="downloadExport()"><span data-i18n="下载">下载</span></button>
        <button class="btn secondary" style="padding:2px 10px;font-size:12px" onclick="closeExport()"><span data-i18n="关闭">关闭</span></button>
      </span>
    </div>
    <pre id="export_content" style="flex:1;overflow:auto;background:#0d1117;border-radius:6px;padding:10px;font-size:12px;color:#c9d1d9;white-space:pre-wrap;word-break:break-all;max-height:60vh"></pre>
  </div>
</div>

<!-- 输出目录选择器（页面内弹窗，样式跟随主题；替代系统对话框） -->
<div id="folder_modal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,0.6);z-index:9998;align-items:center;justify-content:center">
  <div class="fm-panel">
    <div class="fm-titlebar">
      <span class="fm-title"><span class="fm-ico"><svg viewBox="0 0 16 16" width="15" height="15"><path d="M1 4.5C1 3.11929 2.11929 2 3.5 2H5.58579C5.98361 2 6.36514 2.15804 6.64645 2.43934L8 3.79289L5.93934 5.85355C5.84557 5.94732 5.71839 6 5.58579 6H1V4.5ZM1 7V11.5C1 12.8807 2.11929 14 3.5 14H12.5C13.8807 14 15 12.8807 15 11.5V6.5C15 5.11929 13.8807 4 12.5 4H9.20711L6.64645 6.56066C6.36514 6.84197 5.98361 7 5.58579 7H1Z" fill="#f2b950"/></svg></span><span data-i18n="选择输出目录">选择输出目录</span></span>
      <span class="fm-close" onclick="closeFolderModal()">✕</span>
    </div>
    <div class="fm-body">
      <div class="fm-tree" id="fm_tree"></div>
      <div class="fm-main">
        <div class="fm-crumbs" id="fm_crumbs"></div>
        <div class="fm-toolbar">
          <button id="fm_up" class="fm-tbtn" onclick="fmUp()"><span class="fm-ibox" style="margin-right:5px"><svg viewBox="0 0 16 16" width="13" height="13"><path d="M8.00001 14C7.58579 14 7.25001 13.6642 7.25001 13.25V4.46302L4.30894 7.75009C4.03274 8.05878 3.5586 8.08512 3.24991 7.80893C2.94122 7.53273 2.91488 7.05859 3.19108 6.7499L7.44107 1.9999C7.58335 1.84089 7.78663 1.75 8 1.75C8.21338 1.75 8.41666 1.84089 8.55894 1.9999L12.8089 6.7499C13.0851 7.05859 13.0588 7.53273 12.7501 7.80893C12.4414 8.08512 11.9673 8.05878 11.6911 7.75009L8.75001 4.46302V13.25C8.75001 13.6642 8.41422 14 8.00001 14Z" fill="currentColor"/></svg></span><span data-i18n="上级">上级</span></button>
          <button class="fm-tbtn" onclick="fmGoTop()"><span class="fm-ibox" style="margin-right:5px"><svg viewBox="0 0 16 16" width="13" height="13"><path d="M3.50098 2C2.67255 2 2.00098 2.67157 2.00098 3.5V10.4971C2.00098 11.3256 2.67255 11.9971 3.50098 11.9971H6.00012V13H4.49573C4.21959 13 3.99573 13.2239 3.99573 13.5C3.99573 13.7761 4.21959 14 4.49573 14H11.5001C11.7763 14 12.0001 13.7761 12.0001 13.5C12.0001 13.2239 11.7763 13 11.5001 13H10.0001V11.9971H12.501C13.3294 11.9971 14.001 11.3256 14.001 10.4971V3.5C14.001 2.67157 13.3294 2 12.501 2H3.50098ZM9.00012 11.9971V13H7.00012V11.9971H9.00012Z" fill="#58a6ff"/></svg></span><span data-i18n="此电脑">此电脑</span></button>
          <button class="fm-tbtn" onclick="fmRefresh()"><span class="fm-ibox" style="margin-right:5px"><svg viewBox="0 0 16 16" width="13" height="13"><path d="M3.5 8C3.5 5.51472 5.51472 3.5 8 3.5C9.33213 3.5 10.5296 4.07854 11.3543 5H9.75C9.33579 5 9 5.33579 9 5.75C9 6.16421 9.33579 6.5 9.75 6.5H12.75C13.1642 6.5 13.5 6.16421 13.5 5.75V2.75C13.5 2.33579 13.1642 2 12.75 2C12.3358 2 12 2.33579 12 2.75V3.52793C10.9389 2.57829 9.53718 2 8 2C4.68629 2 2 4.68629 2 8C2 11.3137 4.68629 14 8 14C11.0248 14 13.5257 11.7624 13.9399 8.85192C13.9982 8.44184 13.7131 8.0621 13.303 8.00374C12.8929 7.94538 12.5132 8.23052 12.4548 8.6406C12.1444 10.8222 10.2675 12.5 8 12.5C5.51472 12.5 3.5 10.4853 3.5 8Z" fill="currentColor"/></svg></span><span data-i18n="刷新">刷新</span></button>
          <button class="fm-tbtn" onclick="fmMkdir()"><span class="fm-ibox" style="margin-right:5px"><svg viewBox="0 0 16 16" width="13" height="13"><path d="M1 4.5C1 3.11929 2.11929 2 3.5 2H5.58579C5.98361 2 6.36514 2.15804 6.64645 2.43934L8 3.79289L5.93934 5.85355C5.84557 5.94732 5.71839 6 5.58579 6H1V4.5ZM1 7V11.5C1 12.8807 2.11929 14 3.5 14H6.59971C6.21628 13.2499 6 12.4002 6 11.5C6 8.46243 8.46243 6 11.5 6C12.8296 6 14.0491 6.47182 15 7.25716V6.5C15 5.11929 13.8807 4 12.5 4H9.20711L6.64645 6.56066C6.36514 6.84197 5.98361 7 5.58579 7H1ZM16 11.5C16 13.9853 13.9853 16 11.5 16C9.01472 16 7 13.9853 7 11.5C7 9.01472 9.01472 7 11.5 7C13.9853 7 16 9.01472 16 11.5ZM12 9.5C12 9.22386 11.7761 9 11.5 9C11.2239 9 11 9.22386 11 9.5V11H9.5C9.22386 11 9 11.2239 9 11.5C9 11.7761 9.22386 12 9.5 12H11V13.5C11 13.7761 11.2239 14 11.5 14C11.7761 14 12 13.7761 12 13.5V12H13.5C13.7761 12 14 11.7761 14 11.5C14 11.2239 13.7761 11 13.5 11H12V9.5Z" fill="currentColor"/></svg></span><span data-i18n="新建文件夹">新建文件夹</span></button>
          <span style="flex:1"></span>
          <span class="fm-hint"><span data-i18n="双击进入 · 回车选定">双击进入 · 回车选定</span></span>
        </div>
        <div class="fm-list" id="fm_list"></div>
      </div>
    </div>
    <div class="fm-pathrow">
      <label><span data-i18n="路径">路径</span></label>
      <input type="text" id="fm_path" placeholder="可直接输入路径，如 D:\\输出" onkeydown="if(event.key==='Enter')fmConfirm()">
    </div>
    <div class="fm-footer">
      <span style="font-size:11px;color:#484f58" id="fm_selected_hint"></span>
      <span style="flex:1"></span>
      <span class="fm-syslink" onclick="pickOutputDirSystem()"><span data-i18n="使用系统对话框…">使用系统对话框…</span></span>
      <button class="btn secondary" style="padding:6px 14px" onclick="closeFolderModal()"><span data-i18n="取消">取消</span></button>
      <button class="btn" style="padding:6px 16px" onclick="fmConfirm()"><span data-i18n="选择此文件夹">选择此文件夹</span></button>
    </div>
  </div>
</div>

<!-- Toast -->
<div class="toast" id="toast"></div>
<div id="toast_center"></div>

<!-- 首层预览放大层：缩放 + 拖拽平移 -->
<div id="zoom_overlay" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,0.78);z-index:1000;align-items:center;justify-content:center" onclick="if(event.target===this)closeZoom()">
  <div style="position:relative;width:70vw;height:80vh;background:#0d1117;border:1px solid #30363d;border-radius:10px;overflow:hidden">
    <div style="position:absolute;top:8px;right:12px;z-index:2;display:flex;gap:6px">
      <button class="btn secondary" onclick="zoomStep(1.25)" title="放大">＋</button>
      <button class="btn secondary" onclick="zoomStep(0.8)" title="缩小">－</button>
      <button class="btn secondary" onclick="zoomReset()"><span data-i18n="复位">复位</span></button>
      <button class="btn secondary" onclick="closeZoom()"><span data-i18n="✕ 关闭">✕ 关闭</span></button>
    </div>
    <div style="position:absolute;bottom:8px;left:12px;font-size:11px;color:#484f58;z-index:2"><span data-i18n="滚轮缩放 · 按住拖拽平移">滚轮缩放 · 按住拖拽平移</span></div>
    <div id="zoom_svg" style="width:100%;height:100%;cursor:grab;transform-origin:center center"
      onmousedown="zoomStart(event)" onwheel="zoomWheel(event)"></div>
  </div>
</div>

<!-- 单文件/批量参数弹窗：初始值取当前全局参数（单文件模式取该文件已有定制） -->
<!-- 居中参数弹窗已移除：单文件参数改为行内下拉（toggleParamPanel） -->


<script>
(function(){
var D = {"zh-TW": {"FirstCoat — 首层附着膜生成器": "FirstCoat — 首層附著膜產生器", "v1.9.0 — 首层附着膜生成器": "v1.9.0 — 首層附著膜產生器", "⚙ 记忆&配置": "⚙ 記憶&設定", "📋 日志": "📋 日誌", "记忆模式（自动保存设置）": "記憶模式（自動儲存設定）", "完成后打开目录": "完成後開啟目錄", "启用预览图 PNG 导出": "啟用預覽圖 PNG 匯出", "启用膜轮廓 DXF 导出": "啟用膜輪廓 DXF 匯出", "导出配置...": "匯出設定...", "导入配置...": "匯入設定...", "导出": "匯出", "清空": "清空", "文件": "檔案", "拖入文件到此处，或点击选择": "拖入檔案到此处，或點擊選擇", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS": "支援格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS", "全选": "全選", "下一个 ▾": "下一個 ▾", "上一个 ▴": "上一個 ▴", "收起 ▲": "收起 ▲", "展开全部 ▼": "展開全部 ▼", "批处理参数": "批處理參數", "朝向": "朝向", "不设置（保持各文件当前朝向）": "不設定（保持各檔案目前朝向）", "原始朝向": "原始朝向", "翻转180°": "翻轉180°", "绕X 90°": "繞X 90°", "绕X -90°": "繞X -90°", "绕Y 90°": "繞Y 90°", "绕Y -90°": "繞Y -90°", "生成附着膜": "生成附著膜", "取消勾选后仅做格式转换（可配合朝向旋转使用），不生成附着膜": "取消勾選後僅做格式轉換（可配合朝向旋轉使用），不生成附著膜", "薄膜参数": "薄膜參數", "厚度(mm)": "厚度(mm)", "外扩(mm)": "外擴(mm)", "轮廓模式": "輪廓模式", "凸包全覆盖": "凸包全覆蓋", "沿边缘等距外扩": "沿邊緣等距外擴", "填充孔洞": "填充孔洞", "布尔并集(单Body)": "布林並集(單Body)", "跳过小孔 <": "跳過小孔 <", "跳过大孔 >": "跳过大孔 >", "输出目录": "輸出目錄", "浏览...": "瀏覽...", "文件名格式": "檔名格式", "🧩 拼名称": "🧩 拼名稱", "点下面的词块往右拼，拼成你想要的文件名格式：": "點下面的詞塊往右拼，拼成你想要的檔名格式：", "名称": "名稱", "参数": "參數", "符号": "符號", "撤销": "撤銷", "格式": "格式", "平台(mm)": "平台(mm)", "留空不检查": "留空不檢查", "应用到勾选文件": "應用到勾選文件", "首层预览": "首層預覽", "尼龙 PA · 1.14 g/cm³": "尼龍 PA · 1.14 g/cm³", "自定义耗材…": "自訂耗材…", "选择文件后自动显示": "選擇檔案後自動顯示", "正在计算投影截面，请稍候...": "正在計算投影截面，請稍候...", "⛶ 展开": "⛶ 展開", "模型投影": "模型投影", "薄膜": "薄膜", "底层截面": "底層截面", "孔洞": "孔洞", "标高刻度：平台": "標高刻度：平台", "｜ 切片 z=": "｜ 切片 z=", "mm ｜ 膜顶 z=": "mm ｜ 膜頂 z=", "🖼 导出预览图 PNG": "🖼 匯出預覽圖 PNG", "📐 导出膜轮廓 DXF": "📐 匯出膜輪廓 DXF", "🚀 开始生成": "🚀 開始生成", "导出预览": "匯出預覽", "下载": "下載", "关闭": "關閉", "选择输出目录": "選擇輸出目錄", "上级": "上級", "此电脑": "此電腦", "刷新": "刷新", "新建文件夹": "新建資料夾", "双击进入 · 回车选定": "雙擊進入 · 回車選定", "路径": "路徑", "使用系统对话框…": "使用系統對話框…", "取消": "取消", "选择此文件夹": "選擇此資料夾", "复位": "復位", "✕ 关闭": "✕ 關閉", "滚轮缩放 · 按住拖拽平移": "滾輪縮放 · 按住拖拽平移", "不支持的格式:": "不支援的格式:", "文件超过 2 GiB 上限，未上传:": "檔案超過 2 GiB 上限，未上傳:", "上传失败:": "上傳失敗:", "上传错误:": "上傳錯誤:", "｜ 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "｜ 無法連線本機服務：服務視窗可能已關閉——重新雙擊 run.bat 後刷新此頁", "请先勾选要应用的文件": "請先勾選要應用的文件", "（含朝向）": "（含朝向）", "请输入文件名关键字": "請輸入檔名關鍵字", "没有匹配的文件": "沒有匹配的文件", "填充孔": "填充孔", "不填充": "不填充", "凸包": "凸包", "边缘": "邊緣", "· 仅转换": "· 僅轉換", "已就绪": "已就緒", "超过 2 GiB 上限，未上传": "超過 2 GiB 上限，未上傳", "未就绪（上传中）": "未就緒（上傳中）", "计算中...": "計算中...", "请求失败": "請求失敗", "：本地服务可能未运行，请重新双击 run.bat 后刷新": "：本機服務可能未運行，請重新雙擊 run.bat 後刷新", "请先选择文件": "請先選擇文件", "导出失败": "匯出失敗", "已导出": "已匯出", "导出请求失败:": "匯出請求失敗:", "正在渲染预览图 PNG…": "正在渲染預覽圖 PNG…", "正在导出膜轮廓 DXF…": "正在匯出膜輪廓 DXF…", "预览数据缺失：模型加载失败（可能是伴生文件缺失或格式损坏），请查看详情": "預覽數據缺失：模型載入失敗（可能是伴生檔案缺失或格式損壞），請查看詳情", "请先生成首层预览": "請先生成首層預覽", "加载中...": "載入中...", "✓ 是": "✓ 是", "✗ 否": "✗ 否", "设置加载失败，使用界面默认值": "設定載入失敗，使用介面預設值", "原名称": "原名稱", "原文件名": "原檔名", "扩展名": "副檔名", "大写扩展名": "大寫副檔名", "厚度": "厚度", "外扩": "外擴", "轮廓(凸包/沿边)": "輪廓(凸包/沿邊)", "孔洞(填/不填)": "孔洞(填/不填)", "下划线": "底線", "短横线": "連字符", "点": "點", "留空 = 原名_filled.": "留空 = 原名_filled.", "沿边": "沿邊", "填孔": "填孔", "不填孔": "不填孔", "并集": "並集", "非并集": "非並集", "膜": "膜", "转换": "轉換", "预览：": "預覽：", "请先勾选要处理的文件": "請先勾選要處理的文件", "请指定输出目录": "請指定輸出目錄", "无法提交任务:": "無法提交任務:", "错误:": "錯誤:", "开始生成": "開始生成", "配置已导入": "設定已匯入", "导入失败:": "匯入失敗:", "请输入输出目录路径：": "請輸入輸出目錄路徑：", "快速访问": "快速訪問", "总": "總", "无法读取目录": "無法讀取目錄", "目录读取失败：": "目錄讀取失敗：", "已在最高层级（此电脑）": "已在最高層級（此電腦）", "新文件夹名称：": "新資料夾名稱：", "创建失败": "建立失敗", "创建失败：": "建立失敗：", "请输入或选择目录": "請輸入或選擇目錄", "（无子文件夹，可直接输入路径或新建）": "（無子資料夾，可直接輸入路徑或新建）", "警告": "警告", "没有可下载的内容": "沒有可下載的內容", "日志为空": "日誌為空", "日志导出预览": "日誌匯出預覽", "请先上传文件": "請先上傳文件", "是": "是", "否": "否", "自定义": "自訂", "全局": "全域", "文件名": "檔名", "尺寸 (mm)": "尺寸 (mm)", "体积 (cm³)": "體積 (cm³)", "耗材预估 (g)": "耗材預估 (g)", "水密性": "水密性", "参数来源": "參數來源", "已上传": "已上傳", "个文件": "個檔案", "已对": "已對", "个文件应用朝向": "個檔案應用朝向", "个文件应用批处理参数": "個檔案應用批處理參數", "匹配": "匹配", "批量处理": "批處理", "正在汇总": "正在汇总", "批量汇总表（": "批處理匯總表（", "个文件）": "個檔案）", "项 ·": "項 ·", "仅转换": "僅轉換", "首层总面积：": "首層總面積：", "模型": "模型", "薄膜占比：": "薄膜佔比：", "（模型面积极小，占比无参考意义）": "（模型面積極小，佔比無參考意義）", "（相当于模型面积的 +": "（相當於模型面積的 +", "）": "）", "薄膜耗材：": "薄膜耗材：", "g（按膜厚": "g（按膜厚", "mm，": "mm，", "覆膜总尺寸：": "覆膜總尺寸：", "尺寸：": "尺寸：", "表面积：": "表面積：", "体积：": "體積：", "预估耗材：": "預估耗材：", "水密性：": "水密性：", "⚙ 此文件使用自定义参数（预览按该文件参数渲染）": "⚙ 此檔案使用自訂參數（預覽按該檔案參數渲染）", "⚠ 模型投影面积极小（": "⚠ 模型投影面積極小（", "mm²），模型单位可能不是 mm：外扩等参数为绝对毫米值，相对此模型过大，建议缩放模型后再处理": "mm²），模型單位可能不是 mm：外擴等參數為絕對毫米值，相對此模型過大，建議縮放模型後再處理", "水密性：✓ = 网格封闭可正常打印；参数来源\"自定义\" = 该文件使用覆盖批处理的单独参数。": "水密性：✓ = 網格封閉可正常打印；參數來源\"自訂\" = 該檔案使用覆蓋批處理的單獨參數。", "切片": "切片", "膜顶": "膜頂", "平台": "平台", "（模型 ": "（模型 ", "薄膜 ": "薄膜 ", "%（模型面积极小，占比无参考意义）": "%（模型面積極小，佔比無參考意義）", "%）": "%）", "g（按膜厚 ": "g（按膜厚 ", "耗材预估（g) = 体积（cm³) × 当前耗材密度（": "耗材預估（g) = 體積（cm³) × 目前耗材密度（", "，仅计算模型实体本身、不含附着膜；": "，僅計算模型實體本身、不含附著膜；", "沿边缘外扩": "沿邊緣外擴", "布尔并集": "布林並集", "输出格式": "輸出格式", "跟随批处理": "跟隨批處理", "默认朝向": "預設朝向", "恢复批处理参数值": "恢復批處理參數值", "收起": "收起", "移除": "移除", "单独设置该文件参数": "單獨設置該檔案參數", "勾选要参与处理的文件": "勾選要參與處理的文件", "该文件当前生效参数": "該檔案目前生效參數", "文件大小": "檔案大小", "从队列移除该文件": "從佇列移除該檔案", "拖动调整最多同时显示的文件数": "拖動調整最多同時顯示的檔案數", "放大查看首层预览二维图": "放大查看首層預覽二維圖", "耗材材质（影响重量预估）": "耗材材質（影響重量預估）", "薄膜厚度": "薄膜厚度", "点击勾选/取消该图层显示": "點擊勾選/取消該圖層顯示", "覆膜区域：含被填充的孔": "覆膜區域：含被填充的孔", "保留未覆膜的孔": "保留未覆膜的孔", "将当前首层截面预览渲染导出为 PNG 图片（含标高刻度）": "將目前首層截面預覽渲染匯出為 PNG 圖片（含標高刻度）", "将当前膜轮廓导出为 DXF 二维工程图（外轮廓/内孔分层）": "將目前膜輪廓匯出為 DXF 二維工程圖（外輪廓/內孔分層）", "搜索文件名，回车跳转…": "搜尋檔名，迴車跳轉…", "输入输出目录，如 D:\\输出": "輸入輸出目錄，如 D:\\輸出", "留空 = 原名_filled.扩展名；或点右侧按钮拼图拼接": "留空 = 原名_filled.副檔名；或點右側按鈕拼圖拼接", "留空 = 用左侧批处理目录": "留空 = 用左側批處理目錄", "宽": "寬", "深": "深", "| 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "| 無法連接本地服務：服務視窗可能已關閉——重新雙擊 run.bat 後刷新此頁", "%（相当于模型面积的 +": "%（相當於模型面積的 +", "拼名称": "拼名稱", "耗材预估(g) = 体积(cm³) × 当前耗材密度（": "耗材預估(g) = 體積(cm³) × 目前耗材密度（", "跳过小孔 &lt;": "跳過小孔 &lt;", "跳过大孔 &gt;": "跳过大孔 &gt;", "打印平台宽度，留空不检查": "打印平台寬度，留空不檢查", "打印平台深度，留空不检查": "打印平台深度，留空不檢查", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX": "支援格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX", "支持格式：STL": "支援格式：STL"}, "en": {"FirstCoat — 首层附着膜生成器": "FirstCoat — First-Layer Adhesion Film Generator", "v1.9.0 — 首层附着膜生成器": "v1.9.0 — First-Layer Adhesion Film Generator", "⚙ 记忆&配置": "⚙ Settings", "📋 日志": "📋 Log", "记忆模式（自动保存设置）": "Memory mode (auto-save settings)", "完成后打开目录": "Open folder when done", "启用预览图 PNG 导出": "Enable preview PNG export", "启用膜轮廓 DXF 导出": "Enable film contour DXF export", "导出配置...": "Export settings...", "导入配置...": "Import settings...", "导出": "Export", "清空": "Clear", "文件": "FILES", "拖入文件到此处，或点击选择": "Drag files here, or click to browse", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS": "Supported formats: STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS", "全选": "Select all", "下一个 ▾": "Next ▾", "上一个 ▴": "Previous ▴", "收起 ▲": "Collapse ▲", "展开全部 ▼": "Expand all ▼", "批处理参数": "Batch settings", "朝向": "Orientation", "不设置（保持各文件当前朝向）": "Not set (keep each file's current orientation)", "原始朝向": "Original orientation", "翻转180°": "Flip 180°", "绕X 90°": "Rotate X 90°", "绕X -90°": "Rotate X -90°", "绕Y 90°": "Rotate Y 90°", "绕Y -90°": "Rotate Y -90°", "生成附着膜": "Generate adhesion film", "取消勾选后仅做格式转换（可配合朝向旋转使用），不生成附着膜": "When unchecked, only format conversion is done (can be combined with orientation rotation); no adhesion film is generated", "薄膜参数": "Film settings", "厚度(mm)": "Thickness (mm)", "外扩(mm)": "Outward offset (mm)", "轮廓模式": "Outline mode", "凸包全覆盖": "Convex hull coverage", "沿边缘等距外扩": "Edge offset (equal distance)", "填充孔洞": "Fill holes", "布尔并集(单Body)": "Boolean union (single body)", "跳过小孔 <": "Skip holes smaller than <", "跳过大孔 >": "Skip holes larger than >", "输出目录": "Output folder", "浏览...": "Browse...", "文件名格式": "Filename pattern", "🧩 拼名称": "🧩 Filename builder", "点下面的词块往右拼，拼成你想要的文件名格式：": "Click the chips below to build your filename pattern:", "名称": "Name", "参数": "Params", "符号": "Symbols", "撤销": "Undo", "格式": "Format", "平台(mm)": "Build plate (mm)", "留空不检查": "Leave empty to skip check", "应用到勾选文件": "Apply to selected files", "首层预览": "FIRST-LAYER PREVIEW", "尼龙 PA · 1.14 g/cm³": "Nylon PA · 1.14 g/cm³", "自定义耗材…": "Custom material…", "选择文件后自动显示": "Shown automatically after selecting a file", "正在计算投影截面，请稍候...": "Computing projection section, please wait...", "⛶ 展开": "⛶ Expand", "模型投影": "Model projection", "薄膜": "film", "底层截面": "Contact footprint", "孔洞": "Holes", "标高刻度：平台": "Elevation: bed", "｜ 切片 z=": "| slice z=", "mm ｜ 膜顶 z=": "mm | film top z=", "🖼 导出预览图 PNG": "🖼 Export preview PNG", "📐 导出膜轮廓 DXF": "📐 Export film contour DXF", "🚀 开始生成": "🚀 Start", "导出预览": "Export preview", "下载": "Download", "关闭": "Close", "选择输出目录": "Select output folder", "上级": "Up level", "此电脑": "This PC", "刷新": "Refresh", "新建文件夹": "New folder", "双击进入 · 回车选定": "Double-click to open · Enter to select", "路径": "Path", "使用系统对话框…": "Use system dialog…", "取消": "Cancel", "选择此文件夹": "Select this folder", "复位": "Reset", "✕ 关闭": "✕ Close", "滚轮缩放 · 按住拖拽平移": "Scroll to zoom · drag to pan", "不支持的格式:": "Unsupported format:", "文件超过 2 GiB 上限，未上传:": "File exceeds the 2 GiB limit, not uploaded:", "上传失败:": "Upload failed:", "上传错误:": "Upload error:", "｜ 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "| Cannot reach the local service: the service window may be closed — double-click run.bat again, then refresh this page", "请先勾选要应用的文件": "Please select the files to apply to first", "（含朝向）": "(incl. orientation)", "请输入文件名关键字": "Enter a filename keyword", "没有匹配的文件": "No matching files", "填充孔": "Holes filled", "不填充": "Holes open", "凸包": "Convex hull", "边缘": "Edge", "· 仅转换": "· convert only", "已就绪": "Ready", "超过 2 GiB 上限，未上传": "Exceeds 2 GiB limit, not uploaded", "未就绪（上传中）": "Not ready (uploading)", "计算中...": "Computing...", "请求失败": "Request failed", "：本地服务可能未运行，请重新双击 run.bat 后刷新": ": the local service may not be running — double-click run.bat again and refresh", "请先选择文件": "Please select a file first", "导出失败": "Export failed", "已导出": "Exported", "导出请求失败:": "Export request failed:", "正在渲染预览图 PNG…": "Rendering preview PNG…", "正在导出膜轮廓 DXF…": "Exporting film contour DXF…", "预览数据缺失：模型加载失败（可能是伴生文件缺失或格式损坏），请查看详情": "Preview data missing: model failed to load (a sidecar file may be missing or the format is corrupt) — see details", "请先生成首层预览": "Generate the first-layer preview first", "加载中...": "Loading...", "✓ 是": "✓ Yes", "✗ 否": "✗ No", "设置加载失败，使用界面默认值": "Settings failed to load, using interface defaults", "原名称": "Original name", "原文件名": "Original filename", "扩展名": "Extension", "大写扩展名": "Uppercase extension", "厚度": "Thickness", "外扩": "Offset", "轮廓(凸包/沿边)": "Outline (hull/edge)", "孔洞(填/不填)": "Holes (fill/no)", "下划线": "Underscore", "短横线": "Hyphen", "点": "Dot", "留空 = 原名_filled.": "Empty = name_filled.", "沿边": "Edge", "填孔": "Fill holes", "不填孔": "Keep holes", "并集": "Union", "非并集": "No union", "膜": "Film", "转换": "Convert", "预览：": "Preview:", "请先勾选要处理的文件": "Please select the files to process first", "请指定输出目录": "Please specify an output folder", "无法提交任务:": "Cannot submit task:", "错误:": "Error:", "开始生成": "Start generating", "配置已导入": "Settings imported", "导入失败:": "Import failed:", "请输入输出目录路径：": "Enter the output folder path:", "快速访问": "Quick access", "总": "Total", "无法读取目录": "Cannot read folder", "目录读取失败：": "Failed to read folder:", "已在最高层级（此电脑）": "Already at the top level (This PC)", "新文件夹名称：": "New folder name:", "创建失败": "Creation failed", "创建失败：": "Creation failed:", "请输入或选择目录": "Enter or select a folder", "（无子文件夹，可直接输入路径或新建）": "(No subfolders — type a path or create one)", "警告": "Warning", "没有可下载的内容": "Nothing to download", "日志为空": "Log is empty", "日志导出预览": "Log export preview", "请先上传文件": "Please upload files first", "是": "Yes", "否": "No", "自定义": "Custom", "全局": "Global", "文件名": "Filename", "尺寸 (mm)": "Size (mm)", "体积 (cm³)": "Volume (cm³)", "耗材预估 (g)": "Est. material (g)", "水密性": "Watertight", "参数来源": "Params source", "已上传": "Uploaded", "个文件": "file(s)", "已对": "Applied to", "个文件应用朝向": "file(s): orientation", "个文件应用批处理参数": "file(s): batch settings", "匹配": "Match", "批量处理": "Processing batch", "正在汇总": "Aggregating", "批量汇总表（": "Batch summary (", "个文件）": "file(s))", "项 ·": "items ·", "仅转换": "convert only", "首层总面积：": "First-layer total area:", "模型": "model", "薄膜占比：": "Film share:", "（模型面积极小，占比无参考意义）": "(model area is tiny; share is not meaningful)", "（相当于模型面积的 +": "(equivalent to +", "）": ")", "薄膜耗材：": "Film material:", "g（按膜厚": "g (at film thickness", "mm，": "mm, ", "覆膜总尺寸：": "Overall film size:", "尺寸：": "Size:", "表面积：": "Surface area:", "体积：": "Volume:", "预估耗材：": "Est. material:", "水密性：": "Watertight:", "⚙ 此文件使用自定义参数（预览按该文件参数渲染）": "⚙ This file uses custom parameters (preview rendered with them)", "⚠ 模型投影面积极小（": "⚠ Model projection area is tiny (", "mm²），模型单位可能不是 mm：外扩等参数为绝对毫米值，相对此模型过大，建议缩放模型后再处理": "mm²) — the model unit may not be mm: parameters like offset are absolute millimeters, too large for this model; scale the model first", "水密性：✓ = 网格封闭可正常打印；参数来源\"自定义\" = 该文件使用覆盖批处理的单独参数。": "Watertight ✓ = closed mesh, printable; Params source \"Custom\" = this file uses its own parameters overriding the batch.", "切片": "slice", "膜顶": "film top", "平台": "bed", "（模型 ": "(model ", "薄膜 ": "film ", "%（模型面积极小，占比无参考意义）": "% (model area is tiny; share not meaningful)", "%）": "%)", "g（按膜厚 ": "g (at film thickness ", "耗材预估（g) = 体积（cm³) × 当前耗材密度（": "Est. material (g) = volume (cm³) × current material density (", "，仅计算模型实体本身、不含附着膜；": ", model solid only, adhesion film excluded;", "沿边缘外扩": "Edge offset", "布尔并集": "Boolean union", "输出格式": "Output format", "跟随批处理": "Follow batch", "默认朝向": "Default orientation", "恢复批处理参数值": "Restore batch parameter values", "收起": "Collapse", "移除": "Remove", "单独设置该文件参数": "Set parameters for this file individually", "勾选要参与处理的文件": "Select files to include in processing", "该文件当前生效参数": "Currently effective parameters of this file", "文件大小": "File size", "从队列移除该文件": "Remove this file from the queue", "拖动调整最多同时显示的文件数": "Drag to adjust the max number of files shown at once", "放大查看首层预览二维图": "Expand to view the first-layer 2D preview", "耗材材质（影响重量预估）": "Material (affects weight estimate)", "薄膜厚度": "Film thickness", "点击勾选/取消该图层显示": "Click to show/hide this layer", "覆膜区域：含被填充的孔": "Film area: includes filled holes", "保留未覆膜的孔": "Holes left uncovered by film", "将当前首层截面预览渲染导出为 PNG 图片（含标高刻度）": "Render the current first-layer section preview as a PNG image (incl. elevation scale)", "将当前膜轮廓导出为 DXF 二维工程图（外轮廓/内孔分层）": "Export the current film contour as a DXF 2D drawing (outer/inner holes on layers)", "搜索文件名，回车跳转…": "Search filenames, press Enter to jump…", "输入输出目录，如 D:\\输出": "Output folder, e.g. D:\\prints", "留空 = 原名_filled.扩展名；或点右侧按钮拼图拼接": "Empty = name_filled.ext; or use the chip builder on the right", "留空 = 用左侧批处理目录": "Empty = use batch output folder at left", "宽": "W", "深": "D", "| 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "| Cannot reach the local service: the service window may be closed — double-click run.bat again and refresh this page", "%（相当于模型面积的 +": "%(equivalent to +", "拼名称": "Name builder", "耗材预估(g) = 体积(cm³) × 当前耗材密度（": "Est. material (g) = volume (cm³) × current material density (", "跳过小孔 &lt;": "Skip holes smaller than &lt;", "跳过大孔 &gt;": "Skip holes larger than &gt;", "打印平台宽度，留空不检查": "Build plate width in mm; leave empty to skip the check", "打印平台深度，留空不检查": "Build plate depth in mm; leave empty to skip the check", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX": "Supported formats: STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX", "支持格式：STL": "Supported formats: STL"}, "es": {"FirstCoat — 首层附着膜生成器": "FirstCoat — Generador de película de adhesión de primera capa", "v1.9.0 — 首层附着膜生成器": "v1.9.0 — Generador de película de adhesión de primera capa", "⚙ 记忆&配置": "⚙ Ajustes", "📋 日志": "📋 Registro", "记忆模式（自动保存设置）": "Modo memoria (auto-guardado de ajustes)", "完成后打开目录": "Abrir carpeta al terminar", "启用预览图 PNG 导出": "Activar exportación PNG de vista previa", "启用膜轮廓 DXF 导出": "Activar exportación DXF del contorno", "导出配置...": "Exportar ajustes...", "导入配置...": "Importar ajustes...", "导出": "Exportar", "清空": "Vaciar", "文件": "ARCHIVOS", "拖入文件到此处，或点击选择": "Arrastra archivos aquí o haz clic para explorar", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS": "Formatos compatibles: STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS", "全选": "Seleccionar todo", "下一个 ▾": "Siguiente ▾", "上一个 ▴": "Anterior ▴", "收起 ▲": "Contraer ▲", "展开全部 ▼": "Expandir todo ▼", "批处理参数": "Ajustes por lotes", "朝向": "Orientación", "不设置（保持各文件当前朝向）": "No configurado (mantener la orientación actual de cada archivo)", "原始朝向": "Orientación original", "翻转180°": "Girar 180°", "绕X 90°": "Rotar X 90°", "绕X -90°": "Rotar X -90°", "绕Y 90°": "Rotar Y 90°", "绕Y -90°": "Rotar Y -90°", "生成附着膜": "Generar película de adhesión", "取消勾选后仅做格式转换（可配合朝向旋转使用），不生成附着膜": "Si se desmarca, solo se hace conversión de formato (combina con rotación); no se genera película de adhesión", "薄膜参数": "Ajustes de película", "厚度(mm)": "Grosor (mm)", "外扩(mm)": "Expandir hacia afuera (mm)", "轮廓模式": "Modo de contorno", "凸包全覆盖": "Cobertura de envolvente convexa", "沿边缘等距外扩": "Desplazamiento equidistante desde el borde", "填充孔洞": "Rellenar agujeros", "布尔并集(单Body)": "Unión booleana (cuerpo único)", "跳过小孔 <": "Omitir agujeros menores de <", "跳过大孔 >": "Omitir agujeros mayores de >", "输出目录": "Carpeta de salida", "浏览...": "Examinar...", "文件名格式": "Patrón de nombre de archivo", "🧩 拼名称": "🧩 Componer nombre", "点下面的词块往右拼，拼成你想要的文件名格式：": "Toca los bloques de abajo para formar el patrón de nombre:", "名称": "Nombre", "参数": "Parámetros", "符号": "Símbolos", "撤销": "Deshacer", "格式": "Formato", "平台(mm)": "Plataforma (mm)", "留空不检查": "Dejar vacío para no comprobar", "应用到勾选文件": "Aplicar a archivos seleccionados", "首层预览": "VISTA PREVIA DE PRIMERA CAPA", "尼龙 PA · 1.14 g/cm³": "Nailón PA · 1,14 g/cm³", "自定义耗材…": "Material personalizado…", "选择文件后自动显示": "Se muestra automáticamente al seleccionar un archivo", "正在计算投影截面，请稍候...": "Calculando sección de proyección, espere...", "⛶ 展开": "⛶ Expandir", "模型投影": "Proyección del modelo", "薄膜": "película", "底层截面": "Huella de contacto", "孔洞": "Agujeros", "标高刻度：平台": "Cota: cama", "｜ 切片 z=": "| capa z=", "mm ｜ 膜顶 z=": "mm | cima de película z=", "🖼 导出预览图 PNG": "🖼 Exportar PNG de vista previa", "📐 导出膜轮廓 DXF": "📐 Exportar contorno DXF", "🚀 开始生成": "🚀 Comenzar", "导出预览": "Vista previa de exportación", "下载": "Descargar", "关闭": "Cerrar", "选择输出目录": "Seleccionar carpeta de salida", "上级": "Subir", "此电脑": "Este equipo", "刷新": "Actualizar", "新建文件夹": "Nueva carpeta", "双击进入 · 回车选定": "Doble clic para entrar · Enter para seleccionar", "路径": "Ruta", "使用系统对话框…": "Usar diálogo del sistema…", "取消": "Cancelar", "选择此文件夹": "Seleccionar esta carpeta", "复位": "Reiniciar", "✕ 关闭": "✕ Cerrar", "滚轮缩放 · 按住拖拽平移": "Rueda para hacer zoom · arrastra para mover", "不支持的格式:": "Formato no compatible:", "文件超过 2 GiB 上限，未上传:": "El archivo supera el límite de 2 GiB, no se subió:", "上传失败:": "Error al subir:", "上传错误:": "Error de subida:", "｜ 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "| No se puede conectar al servicio local: es posible que la ventana del servicio esté cerrada; vuelve a hacer doble clic en run.bat y actualiza esta página", "请先勾选要应用的文件": "Primero marca los archivos a los que aplicar", "（含朝向）": "(incl. orientación)", "请输入文件名关键字": "Introduce una palabra clave del nombre", "没有匹配的文件": "No hay archivos que coincidan", "填充孔": "Agujeros rellenos", "不填充": "Agujeros abiertos", "凸包": "Envolvente convexa", "边缘": "Borde", "· 仅转换": "· solo convertir", "已就绪": "Listo", "超过 2 GiB 上限，未上传": "Supera el límite de 2 GiB, no subido", "未就绪（上传中）": "No listo (subiendo)", "计算中...": "Calculando...", "请求失败": "Solicitud fallida", "：本地服务可能未运行，请重新双击 run.bat 后刷新": ": es posible que el servicio local no esté en marcha; vuelve a ejecutar run.bat y actualice", "请先选择文件": "Primero seleccione un archivo", "导出失败": "Error al exportar", "已导出": "Exportado", "导出请求失败:": "Error en la solicitud de exportación:", "正在渲染预览图 PNG…": "Renderizando PNG de vista previa…", "正在导出膜轮廓 DXF…": "Exportando contorno DXF de la película…", "预览数据缺失：模型加载失败（可能是伴生文件缺失或格式损坏），请查看详情": "Faltan datos de vista previa: error al cargar el modelo (puede faltar un archivo asociado o el formato está dañado); vea los detalles", "请先生成首层预览": "Genere primero la vista previa de la primera capa", "加载中...": "Cargando...", "✓ 是": "✓ Sí", "✗ 否": "✗ No", "设置加载失败，使用界面默认值": "Error al cargar los ajustes; se usan los valores predeterminados", "原名称": "Nombre original", "原文件名": "Nombre de archivo original", "扩展名": "Extensión", "大写扩展名": "Extensión en mayúsculas", "厚度": "Grosor", "外扩": "Desplazamiento", "轮廓(凸包/沿边)": "Contorno (convexo/borde)", "孔洞(填/不填)": "Agujeros (rellenar/no)", "下划线": "Guion bajo", "短横线": "Guion", "点": "Punto", "留空 = 原名_filled.": "Vacío = nombre_filled.", "沿边": "Borde", "填孔": "Rellenar", "不填孔": "No rellenar", "并集": "Unión", "非并集": "Sin unión", "膜": "Película", "转换": "Convertir", "预览：": "Vista previa:", "请先勾选要处理的文件": "Primero marca los archivos a procesar", "请指定输出目录": "Especifique una carpeta de salida", "无法提交任务:": "No se puede enviar la tarea:", "错误:": "Error:", "开始生成": "Comenzar a generar", "配置已导入": "Ajustes importados", "导入失败:": "Error al importar:", "请输入输出目录路径：": "Introduzca la ruta de la carpeta de salida:", "快速访问": "Acceso rápido", "总": "Total", "无法读取目录": "No se puede leer la carpeta", "目录读取失败：": "Error al leer la carpeta:", "已在最高层级（此电脑）": "Ya está en el nivel superior (Este equipo)", "新文件夹名称：": "Nombre de la nueva carpeta:", "创建失败": "Error al crear", "创建失败：": "Error al crear:", "请输入或选择目录": "Introduzca o seleccione una carpeta", "（无子文件夹，可直接输入路径或新建）": "(Sin subcarpetas: escriba una ruta o cree una)", "警告": "Advertencia", "没有可下载的内容": "No hay contenido para descargar", "日志为空": "El registro está vacío", "日志导出预览": "Vista previa de exportación del registro", "请先上传文件": "Primero suba archivos", "是": "Sí", "否": "No", "自定义": "Personalizado", "全局": "Global", "文件名": "Nombre de archivo", "尺寸 (mm)": "Tamaño (mm)", "体积 (cm³)": "Volumen (cm³)", "耗材预估 (g)": "Material est. (g)", "水密性": "Hermético", "参数来源": "Origen de parámetros", "已上传": "Subido", "个文件": "archivo(s)", "已对": "Aplicado a", "个文件应用朝向": "archivo(s): orientación", "个文件应用批处理参数": "archivo(s): ajustes por lotes", "匹配": "Coincidencia", "批量处理": "Procesando lote", "正在汇总": "Agregando", "批量汇总表（": "Resumen por lotes (", "个文件）": "archivo(s))", "项 ·": "elementos ·", "仅转换": "solo conversión", "首层总面积：": "Superficie total de primera capa:", "模型": "modelo", "薄膜占比：": "Proporción de película:", "（模型面积极小，占比无参考意义）": "(la superficie del modelo es mínima; la proporción no es significativa)", "（相当于模型面积的 +": "(equivalente al +", "）": ")", "薄膜耗材：": "Material de la película:", "g（按膜厚": "g (con grosor de película", "mm，": "mm, ", "覆膜总尺寸：": "Tamaño total de la película:", "尺寸：": "Tamaño:", "表面积：": "Superficie:", "体积：": "Volumen:", "预估耗材：": "Material est.:", "水密性：": "Hermético:", "⚙ 此文件使用自定义参数（预览按该文件参数渲染）": "⚙ Este archivo usa parámetros personalizados (vista previa renderizada con ellos)", "⚠ 模型投影面积极小（": "⚠ La superficie de proyección del modelo es mínima (", "mm²），模型单位可能不是 mm：外扩等参数为绝对毫米值，相对此模型过大，建议缩放模型后再处理": "mm²); la unidad del modelo puede no ser mm: parámetros como el desplazamiento son milímetros absolutos, demasiado grandes para este modelo; escale el modelo primero", "水密性：✓ = 网格封闭可正常打印；参数来源\"自定义\" = 该文件使用覆盖批处理的单独参数。": "Hermético ✓ = malla cerrada, imprimible; Origen \"Personalizado\" = este archivo usa parámetros propios que sobrescriben los del lote.", "切片": "capa", "膜顶": "cima de la película", "平台": "cama", "（模型 ": "(modelo ", "薄膜 ": "película ", "%（模型面积极小，占比无参考意义）": "% (área del modelo mínima; proporción no significativa)", "%）": "%)", "g（按膜厚 ": "g (con grosor de ", "耗材预估（g) = 体积（cm³) × 当前耗材密度（": "Material est. (g) = volumen (cm³) × densidad actual (", "，仅计算模型实体本身、不含附着膜；": ", solo el sólido del modelo, sin película de adhesión;", "沿边缘外扩": "Desplazamiento desde el borde", "布尔并集": "Unión booleana", "输出格式": "Formato de salida", "跟随批处理": "Seguir por lotes", "默认朝向": "Orientación predeterminada", "恢复批处理参数值": "Restaurar parámetros del lote", "收起": "Contraer", "移除": "Quitar", "单独设置该文件参数": "Configurar parámetros de este archivo individualmente", "勾选要参与处理的文件": "Selecciona los archivos a procesar", "该文件当前生效参数": "Parámetros actuales de este archivo", "文件大小": "Tamaño de archivo", "从队列移除该文件": "Quitar este archivo de la cola", "拖动调整最多同时显示的文件数": "Arrastra para ajustar el nº máximo de archivos mostrados", "放大查看首层预览二维图": "Expandir para ver la vista 2D de la primera capa", "耗材材质（影响重量预估）": "Material (afecta la estimación de peso)", "薄膜厚度": "Grosor de la película", "点击勾选/取消该图层显示": "Haz clic para mostrar/ocultar esta capa", "覆膜区域：含被填充的孔": "Zona de película: incluye agujeros rellenos", "保留未覆膜的孔": "Agujeros sin cubrir con película", "将当前首层截面预览渲染导出为 PNG 图片（含标高刻度）": "Renderizar la vista previa de la sección actual como PNG (incl. escala de cotas)", "将当前膜轮廓导出为 DXF 二维工程图（外轮廓/内孔分层）": "Exportar el contorno actual como DXF 2D (contorno exterior/agujeros en capas)", "搜索文件名，回车跳转…": "Buscar nombres de archivo, Enter para ir…", "输入输出目录，如 D:\\输出": "Carpeta de salida, p. ej. D:\\salida", "留空 = 原名_filled.扩展名；或点右侧按钮拼图拼接": "Vacío = nombre_filled.ext; o usa el compositor de bloques a la derecha", "留空 = 用左侧批处理目录": "Vacío = usar carpeta por lotes de la izquierda", "宽": "Ancho", "深": "Prof.", "| 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "| No se puede conectar al servicio local: es posible que la ventana del servicio esté cerrada — vuelve a hacer doble clic en run.bat y actualiza esta página", "%（相当于模型面积的 +": "%(equivalente a +", "拼名称": "Componer nombre", "耗材预估(g) = 体积(cm³) × 当前耗材密度（": "Material estimado (g) = volumen (cm³) × densidad actual del material (", "跳过小孔 &lt;": "Omitir agujeros menores de &lt;", "跳过大孔 &gt;": "Omitir agujeros mayores de &gt;", "打印平台宽度，留空不检查": "Ancho de la plataforma en mm; deja vacío para omitir la comprobación", "打印平台深度，留空不检查": "Profundidad de la plataforma en mm; deja vacío para omitir la comprobación", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX": "Formatos compatibles: STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX", "支持格式：STL": "Formatos compatibles: STL"}, "fr": {"FirstCoat — 首层附着膜生成器": "FirstCoat — Générateur de film d'adhésion de première couche", "v1.9.0 — 首层附着膜生成器": "v1.9.0 — Générateur de film d'adhésion de première couche", "⚙ 记忆&配置": "⚙ Réglages", "📋 日志": "📋 Journal", "记忆模式（自动保存设置）": "Mode mémoire (enregistrement auto. des réglages)", "完成后打开目录": "Ouvrir le dossier à la fin", "启用预览图 PNG 导出": "Activer l'export PNG d'aperçu", "启用膜轮廓 DXF 导出": "Activer l'export DXF du contour", "导出配置...": "Exporter les réglages...", "导入配置...": "Importer les réglages...", "导出": "Exporter", "清空": "Effacer", "文件": "FICHIERS", "拖入文件到此处，或点击选择": "Glissez des fichiers ici ou cliquez pour parcourir", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS": "Formats pris en charge : STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS", "全选": "Tout sélectionner", "下一个 ▾": "Suivant ▾", "上一个 ▴": "Précédent ▴", "收起 ▲": "Réduire ▲", "展开全部 ▼": "Tout déployer ▼", "批处理参数": "Paramètres par lot", "朝向": "Orientation", "不设置（保持各文件当前朝向）": "Non défini (conserver l'orientation actuelle de chaque fichier)", "原始朝向": "Orientation d'origine", "翻转180°": "Retourner de 180°", "绕X 90°": "Pivoter X 90°", "绕X -90°": "Pivoter X -90°", "绕Y 90°": "Pivoter Y 90°", "绕Y -90°": "Pivoter Y -90°", "生成附着膜": "Générer le film d'adhésion", "取消勾选后仅做格式转换（可配合朝向旋转使用），不生成附着膜": "Si décoché, seule la conversion de format est effectuée (combinaison possible avec rotation) ; aucun film d'adhésion", "薄膜参数": "Paramètres du film", "厚度(mm)": "Épaisseur (mm)", "外扩(mm)": "Recul externe (mm)", "轮廓模式": "Mode de contour", "凸包全覆盖": "Couverture par enveloppe convexe", "沿边缘等距外扩": "Recul équidistant le long du bord", "填充孔洞": "Remplir les trous", "布尔并集(单Body)": "Union booléenne (corps unique)", "跳过小孔 <": "Ignorer les trous plus petits que <", "跳过大孔 >": "Ignorer les trous plus grands que >", "输出目录": "Dossier de sortie", "浏览...": "Parcourir...", "文件名格式": "Motif de nom de fichier", "🧩 拼名称": "🧩 Composer de nom", "点下面的词块往右拼，拼成你想要的文件名格式：": "Cliquez sur les blocs ci-dessous pour composer votre motif :", "名称": "Nom", "参数": "Paramètres", "符号": "Symboles", "撤销": "Annuler", "格式": "Format", "平台(mm)": "Plate de build (mm)", "留空不检查": "Laisser vide pour ne pas vérifier", "应用到勾选文件": "Appliquer aux fichiers sélectionnés", "首层预览": "APERÇU DE LA PREMIÈRE COUCHE", "尼龙 PA · 1.14 g/cm³": "Nylon PA · 1,14 g/cm³", "自定义耗材…": "Matériau personnalisé…", "选择文件后自动显示": "Affiché automatiquement après sélection d'un fichier", "正在计算投影截面，请稍候...": "Calcul du profil de projection, veuillez patienter...", "⛶ 展开": "⛶ Agrandir", "模型投影": "Projection du modèle", "薄膜": "film", "底层截面": "Empreinte de contact", "孔洞": "Trous", "标高刻度：平台": "Cote : plateau", "｜ 切片 z=": "| coupe z=", "mm ｜ 膜顶 z=": "mm | sommet du film z=", "🖼 导出预览图 PNG": "🖼 Exporter l'aperçu PNG", "📐 导出膜轮廓 DXF": "📐 Exporter le contour DXF", "🚀 开始生成": "🚀 Démarrer", "导出预览": "Aperçu d'exportation", "下载": "Télécharger", "关闭": "Fermer", "选择输出目录": "Sélectionner le dossier de sortie", "上级": "Monter", "此电脑": "Ce PC", "刷新": "Actualiser", "新建文件夹": "Nouveau dossier", "双击进入 · 回车选定": "Double-clic pour entrer · Entrée pour choisir", "路径": "Chemin", "使用系统对话框…": "Utiliser la boîte de dialogue système…", "取消": "Annuler", "选择此文件夹": "Sélectionner ce dossier", "复位": "Réinitialiser", "✕ 关闭": "✕ Fermer", "滚轮缩放 · 按住拖拽平移": "Molette pour zoomer · glisser pour déplacer", "不支持的格式:": "Format non pris en charge :", "文件超过 2 GiB 上限，未上传:": "Le fichier dépasse la limite de 2 GiB, non téléversé :", "上传失败:": "Échec du téléversement :", "上传错误:": "Erreur de téléversement :", "｜ 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "| Impossible de rejoindre le service local : la fenêtre du service est peut-être fermée — relancez run.bat puis actualisez cette page", "请先勾选要应用的文件": "Veuillez d'abord cocher les fichiers concernés", "（含朝向）": "(orientation incluse)", "请输入文件名关键字": "Saisissez un mot-clé de nom de fichier", "没有匹配的文件": "Aucun fichier correspondant", "填充孔": "Trous remplis", "不填充": "Trous ouverts", "凸包": "Enveloppe convexe", "边缘": "Bord", "· 仅转换": "· conversion uniquement", "已就绪": "Prêt", "超过 2 GiB 上限，未上传": "Dépasse 2 GiB, non téléversé", "未就绪（上传中）": "Pas prêt (téléversement)", "计算中...": "Calcul...", "请求失败": "Échec de la requête", "：本地服务可能未运行，请重新双击 run.bat 后刷新": ": le service local ne tourne peut-être pas — relancez run.bat puis actualisez", "请先选择文件": "Veuillez d'abord sélectionner un fichier", "导出失败": "Échec de l'exportation", "已导出": "Exporté", "导出请求失败:": "Échec de la demande d'exportation :", "正在渲染预览图 PNG…": "Rendu de l'aperçu PNG…", "正在导出膜轮廓 DXF…": "Exportation du contour DXF…", "预览数据缺失：模型加载失败（可能是伴生文件缺失或格式损坏），请查看详情": "Données d'aperçu manquantes : échec du chargement du modèle (fichier compagnon manquant ou format corrompu) — voir détails", "请先生成首层预览": "Générez d'abord l'aperçu de la première couche", "加载中...": "Chargement...", "✓ 是": "✓ Oui", "✗ 否": "✗ Non", "设置加载失败，使用界面默认值": "Échec du chargement des réglages, valeurs par défaut de l'interface utilisées", "原名称": "Nom original", "原文件名": "Nom de fichier d'origine", "扩展名": "Extension", "大写扩展名": "Extension en majuscules", "厚度": "Épaisseur", "外扩": "Recul", "轮廓(凸包/沿边)": "Contour (enveloppe/bord)", "孔洞(填/不填)": "Trous (remplir/non)", "下划线": "Soupir", "短横线": "Tiret", "点": "Point", "留空 = 原名_filled.": "Vide = nom_filled.", "沿边": "Bord", "填孔": "Remplir", "不填孔": "Ne pas remplir", "并集": "Union", "非并集": "Sans union", "膜": "Film", "转换": "Convertir", "预览：": "Aperçu :", "请先勾选要处理的文件": "Veuillez d'abord cocher les fichiers à traiter", "请指定输出目录": "Veuillez indiquer un dossier de sortie", "无法提交任务:": "Impossible d'envoyer la tâche :", "错误:": "Erreur :", "开始生成": "Démarrer la génération", "配置已导入": "Réglages importés", "导入失败:": "Échec de l'importation :", "请输入输出目录路径：": "Saisissez le chemin du dossier de sortie :", "快速访问": "Accès rapide", "总": "Total", "无法读取目录": "Impossible de lire le dossier", "目录读取失败：": "Échec de la lecture du dossier :", "已在最高层级（此电脑）": "Déjà au niveau supérieur (Ce PC)", "新文件夹名称：": "Nom du nouveau dossier :", "创建失败": "Échec de la création", "创建失败：": "Échec de la création :", "请输入或选择目录": "Saisissez ou sélectionnez un dossier", "（无子文件夹，可直接输入路径或新建）": "(Aucun sous-dossier : saisissez un chemin ou en créez un)", "警告": "Avertissement", "没有可下载的内容": "Rien à télécharger", "日志为空": "Le journal est vide", "日志导出预览": "Aperçu d'exportation du journal", "请先上传文件": "Veuillez d'abord téléverser des fichiers", "是": "Oui", "否": "Non", "自定义": "Personnalisé", "全局": "Global", "文件名": "Nom de fichier", "尺寸 (mm)": "Taille (mm)", "体积 (cm³)": "Volume (cm³)", "耗材预估 (g)": "Matériau estim. (g)", "水密性": "Étanchéité", "参数来源": "Source des paramètres", "已上传": "Téléversé", "个文件": "fichier(s)", "已对": "Appliqué à", "个文件应用朝向": "fichier(s) : orientation", "个文件应用批处理参数": "fichier(s) : paramètres par lot", "匹配": "Correspondance", "批量处理": "Traitement par lot", "正在汇总": "Agrégation", "批量汇总表（": "Résumé par lot (", "个文件）": "fichier(s))", "项 ·": "éléments ·", "仅转换": "conversion uniquement", "首层总面积：": "Surface totale de la première couche :", "模型": "modèle", "薄膜占比：": "Part du film :", "（模型面积极小，占比无参考意义）": "(surface du modèle trop faible ; le pourcentage n'a pas de sens)", "（相当于模型面积的 +": "(équivalent à +", "）": ")", "薄膜耗材：": "Matériau du film :", "g（按膜厚": "g (à l'épaisseur", "mm，": "mm, ", "覆膜总尺寸：": "Dimension totale du film :", "尺寸：": "Taille:", "表面积：": "Surface:", "体积：": "Volume:", "预估耗材：": "Matériau estim.:", "水密性：": "Étanchéité :", "⚙ 此文件使用自定义参数（预览按该文件参数渲染）": "⚙ Ce fichier utilise des paramètres personnalisés (aperçu rendu avec ceux-ci)", "⚠ 模型投影面积极小（": "⚠ La surface de projection du modèle est minime (", "mm²），模型单位可能不是 mm：外扩等参数为绝对毫米值，相对此模型过大，建议缩放模型后再处理": "mm²) — l'unité du modèle n'est peut-être pas le mm : des paramètres comme le recul sont des millimètres absolus, trop grands pour ce modèle ; réduisez d'abord l'échelle", "水密性：✓ = 网格封闭可正常打印；参数来源\"自定义\" = 该文件使用覆盖批处理的单独参数。": "Étanchéité ✓ = maillage fermé, imprimable ; Source \"Personnalisé\" = ce fichier utilise ses propres paramètres au lieu de ceux du lot.", "切片": "coupe", "膜顶": "sommet du film", "平台": "plateau", "（模型 ": "(modèle ", "薄膜 ": "film ", "%（模型面积极小，占比无参考意义）": "% (surface du modèle trop faible ; part sans signification)", "%）": "%)", "g（按膜厚 ": "g (à l'épaisseur ", "耗材预估（g) = 体积（cm³) × 当前耗材密度（": "Matériau estim. (g) = volume (cm³) × densité actuelle (", "，仅计算模型实体本身、不含附着膜；": ", solide du modèle uniquement, film d'adhésion exclu ;", "沿边缘外扩": "Recul le long du bord", "布尔并集": "Union booléenne", "输出格式": "Format de sortie", "跟随批处理": "Suivre le lot", "默认朝向": "Orientation par défaut", "恢复批处理参数值": "Restaurer les paramètres du lot", "收起": "Réduire", "移除": "Retirer", "单独设置该文件参数": "Paramètres individuels pour ce fichier", "勾选要参与处理的文件": "Sélectionner les fichiers à traiter", "该文件当前生效参数": "Paramètres actuellement en vigueur pour ce fichier", "文件大小": "Taille du fichier", "从队列移除该文件": "Retirer ce fichier de la file", "拖动调整最多同时显示的文件数": "Glisser pour ajuster le nombre max. de fichiers affichés", "放大查看首层预览二维图": "Agrander l'aperçu 2D de la première couche", "耗材材质（影响重量预估）": "Matériau (affecte l'estimation du poids)", "薄膜厚度": "Épaisseur du film", "点击勾选/取消该图层显示": "Cliquez pour afficher/masquer cette couche", "覆膜区域：含被填充的孔": "Zone du film : inclut les trous remplis", "保留未覆膜的孔": "Trous non couverts par le film", "将当前首层截面预览渲染导出为 PNG 图片（含标高刻度）": "Rendre l'aperçu de la section actuelle en PNG (avec échelle de cotes)", "将当前膜轮廓导出为 DXF 二维工程图（外轮廓/内孔分层）": "Exporter le contour actuel en DXF 2D (contour extérieur/trous en calques)", "搜索文件名，回车跳转…": "Rechercher des noms, Entrée pour aller…", "输入输出目录，如 D:\\输出": "Dossier de sortie, ex. D:\\sortie", "留空 = 原名_filled.扩展名；或点右侧按钮拼图拼接": "Vide = name_filled.ext ; ou utilisez le composant à droite", "留空 = 用左侧批处理目录": "Vide = utiliser le dossier par lot à gauche", "宽": "L", "深": "Prof.", "| 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "| Impossible de connecter le service local : la fenêtre du service est peut-être fermée — double-cliquez à nouveau sur run.bat puis actualisez cette page", "%（相当于模型面积的 +": "%(équivalent à +", "拼名称": "Composer le nom", "耗材预估(g) = 体积(cm³) × 当前耗材密度（": "Matériau estimatif (g) = volume (cm³) × densité actuelle du matériau (", "跳过小孔 &lt;": "Ignorer les trous plus petits que &lt;", "跳过大孔 &gt;": "Ignorer les trous plus grands que &gt;", "打印平台宽度，留空不检查": "Largeur de la plateforme en mm ; laissez vide pour ignorer la vérification", "打印平台深度，留空不检查": "Profondeur de la plateforme en mm ; laissez vide pour ignorer la vérification", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX": "Formats pris en charge : STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX", "支持格式：STL": "Formats pris en charge : STL"}, "de": {"FirstCoat — 首层附着膜生成器": "FirstCoat — Generator für Erste-Schicht-Adhäsionsfolie", "v1.9.0 — 首层附着膜生成器": "v1.9.0 — Generator für Erste-Schicht-Adhäsionsfolie", "⚙ 记忆&配置": "⚙ Einstellungen", "📋 日志": "📋 Protokoll", "记忆模式（自动保存设置）": "Speichermodus (Einstellungen automatisch speichern)", "完成后打开目录": "Ordner nach Abschluss öffnen", "启用预览图 PNG 导出": "Vorschau-PNG-Export aktivieren", "启用膜轮廓 DXF 导出": "Folienkontur-DXF-Export aktivieren", "导出配置...": "Einstellungen exportieren...", "导入配置...": "Einstellungen importieren...", "导出": "Exportieren", "清空": "Leeren", "文件": "DATEIEN", "拖入文件到此处，或点击选择": "Dateien hierher ziehen oder klicken zum Durchsuchen", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS": "Unterdstützte Formate: STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS", "全选": "Alle auswählen", "下一个 ▾": "Weiter ▾", "上一个 ▴": "Zurück ▴", "收起 ▲": "Einklappen ▲", "展开全部 ▼": "Alle ausklappen ▼", "批处理参数": "Batch-Einstellungen", "朝向": "Ausrichtung", "不设置（保持各文件当前朝向）": "Nicht gesetzt (aktuelle Ausrichtung jeder Datei beibehalten)", "原始朝向": "Originalausrichtung", "翻转180°": "Um 180° drehen", "绕X 90°": "Um X 90°", "绕X -90°": "Um X -90°", "绕Y 90°": "Um Y 90°", "绕Y -90°": "Um Y -90°", "生成附着膜": "Adhäsionsfolie generieren", "取消勾选后仅做格式转换（可配合朝向旋转使用），不生成附着膜": "Wenn deaktiviert, wird nur die Formatumwandlung durchgeführt (kombinierbar mit Drehung); keine Adhäsionsfolie", "薄膜参数": "Folien-Einstellungen", "厚度(mm)": "Dicke (mm)", "外扩(mm)": "Auswärtsversatz (mm)", "轮廓模式": "Konturmodus", "凸包全覆盖": "Konvexhülle-Abdeckung", "沿边缘等距外扩": "Gleichmäßiger Randabstand", "填充孔洞": "Löcher füllen", "布尔并集(单Body)": "Boolesche Vereinigung (einzelnes Body)", "跳过小孔 <": "Kleinere Löcher überspringen <", "跳过大孔 >": "Größere Löcher überspringen >", "输出目录": "Ausgabeordner", "浏览...": "Durchsuchen...", "文件名格式": "Dateinamensformat", "🧩 拼名称": "🧩 Dateiname basteln", "点下面的词块往右拼，拼成你想要的文件名格式：": "Klicken Sie unten auf die Bausteine, um Ihr Dateinamensformat zu bilden:", "名称": "Name", "参数": "Parameter", "符号": "Symbole", "撤销": "Rückgängig", "格式": "Format", "平台(mm)": "Baufläche (mm)", "留空不检查": "Leer lassen = nicht prüfen", "应用到勾选文件": "Auf ausgewählte Dateien anwenden", "首层预览": "ERSTE-SCHICHT-VORSCHAU", "尼龙 PA · 1.14 g/cm³": "Nylon PA · 1,14 g/cm³", "自定义耗材…": "Benutzerdefiniertes Material…", "选择文件后自动显示": "Wird nach Dateiauswahl automatisch angezeigt", "正在计算投影截面，请稍候...": "Projektionsquerschnitt wird berechnet, bitte warten...", "⛶ 展开": "⛶ Expandieren", "模型投影": "Modellprojektion", "薄膜": "Folie", "底层截面": "Kontaktfläche", "孔洞": "Löcher", "标高刻度：平台": "Kotenlinie: Bett", "｜ 切片 z=": "| Schicht z=", "mm ｜ 膜顶 z=": "mm | Folienoberkante z=", "🖼 导出预览图 PNG": "🖼 Vorschau-PNG exportieren", "📐 导出膜轮廓 DXF": "📐 Folienkontur-DXF exportieren", "🚀 开始生成": "🚀 Starten", "导出预览": "Exportvorschau", "下载": "Herunterladen", "关闭": "Schließen", "选择输出目录": "Ausgabeordner auswählen", "上级": "Eine Ebene höher", "此电脑": "Dieser PC", "刷新": "Aktualisieren", "新建文件夹": "Neuer Ordner", "双击进入 · 回车选定": "Doppelklick zum Öffnen · Enter zur Auswahl", "路径": "Pfad", "使用系统对话框…": "Systemdialog verwenden…", "取消": "Abbrechen", "选择此文件夹": "Diesen Ordner auswählen", "复位": "Zurücksetzen", "✕ 关闭": "✕ Schließen", "滚轮缩放 · 按住拖拽平移": "Mausrad zoomt · Ziehen verschiebt", "不支持的格式:": "Nicht unterstütztes Format:", "文件超过 2 GiB 上限，未上传:": "Datei überschreitet das 2-GiB-Limit, nicht hochgeladen:", "上传失败:": "Hochladen fehlgeschlagen:", "上传错误:": "Hochladefehler:", "｜ 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "| Lokaler Dienst nicht erreichbar: Das Dienstfenster ist möglicherweise geschlossen — führen Sie run.bat erneut aus und aktualisieren Sie diese Seite", "请先勾选要应用的文件": "Bitte wählen Sie zuerst die zu verwendenden Dateien aus", "（含朝向）": "(inkl. Ausrichtung)", "请输入文件名关键字": "Dateinamensschlüsselwort eingeben", "没有匹配的文件": "Keine passenden Dateien", "填充孔": "Löcher gefüllt", "不填充": "Löcher offen", "凸包": "Konvexhülle", "边缘": "Kante", "· 仅转换": "· nur Konvertieren", "已就绪": "Bereit", "超过 2 GiB 上限，未上传": "Überschreitet 2 GiB, nicht hochgeladen", "未就绪（上传中）": "Nicht bereit (wird hochgeladen)", "计算中...": "Wird berechnet...", "请求失败": "Anfrage fehlgeschlagen", "：本地服务可能未运行，请重新双击 run.bat 后刷新": ": Der lokale Dienst läuft möglicherweise nicht — führen Sie run.bat erneut aus und aktualisieren", "请先选择文件": "Bitte wählen Sie zuerst eine Datei aus", "导出失败": "Export fehlgeschlagen", "已导出": "Exportiert", "导出请求失败:": "Exportanfrage fehlgeschlagen:", "正在渲染预览图 PNG…": "Vorschau-PNG wird gerendert…", "正在导出膜轮廓 DXF…": "Folienkontur-DXF wird exportiert…", "预览数据缺失：模型加载失败（可能是伴生文件缺失或格式损坏），请查看详情": "Vorschau Daten fehlen: Modell konnte nicht geladen werden (Begleitdatei fehlt oder Format beschädigt) — Details ansehen", "请先生成首层预览": "Erstellen Sie zuerst die Erste-Schicht-Vorschau", "加载中...": "Wird geladen...", "✓ 是": "✓ Ja", "✗ 否": "✗ Nein", "设置加载失败，使用界面默认值": "Einstellungen konnten nicht geladen werden, Standards der Oberfläche werden verwendet", "原名称": "Originalname", "原文件名": "Originaldateiname", "扩展名": "Endung", "大写扩展名": "Große Endung", "厚度": "Dicke", "外扩": "Versatz", "轮廓(凸包/沿边)": "Kontur (Hülle/Kante)", "孔洞(填/不填)": "Löcher (füllen/nein)", "下划线": "Unterstrich", "短横线": "Gedächtnisstrich", "点": "Punkt", "留空 = 原名_filled.": "Leer = name_filled.", "沿边": "Kante", "填孔": "Füllen", "不填孔": "Nicht füllen", "并集": "Vereinigung", "非并集": "Ohne Vereinigung", "膜": "Folie", "转换": "Konvertieren", "预览：": "Vorschau:", "请先勾选要处理的文件": "Bitte wählen Sie zuerst die zu verarbeitenden Dateien aus", "请指定输出目录": "Bitte geben Sie einen Ausgabeordner an", "无法提交任务:": "Aufgabe kann nicht übermittelt werden:", "错误:": "Fehler:", "开始生成": "Generierung starten", "配置已导入": "Einstellungen importiert", "导入失败:": "Import fehlgeschlagen:", "请输入输出目录路径：": "Geben Sie den Pfad des Ausgabeordners ein:", "快速访问": "Schnellzugriff", "总": "Gesamt", "无法读取目录": "Ordner kann nicht gelesen werden", "目录读取失败：": "Ordner konnte nicht gelesen werden:", "已在最高层级（此电脑）": "Bereits im obersten Level (Dieser PC)", "新文件夹名称：": "Name des neuen Ordners:", "创建失败": "Erstellen fehlgeschlagen", "创建失败：": "Erstellen fehlgeschlagen:", "请输入或选择目录": "Ordner eingeben oder auswählen", "（无子文件夹，可直接输入路径或新建）": "(Kein Unterordner — Pfad eingeben oder neu erstellen)", "警告": "Warnung", "没有可下载的内容": "Nichts zum Herunterladen", "日志为空": "Protokoll ist leer", "日志导出预览": "Protokoll-Exportvorschau", "请先上传文件": "Bitte laden Sie zuerst Dateien hoch", "是": "Ja", "否": "Nein", "自定义": "Benutzerdefiniert", "全局": "Global", "文件名": "Dateiname", "尺寸 (mm)": "Größe (mm)", "体积 (cm³)": "Volumen (cm³)", "耗材预估 (g)": "Geschätztes Material (g)", "水密性": "Wasserdichtigkeit", "参数来源": "Parameterquelle", "已上传": "Hochgeladen", "个文件": "Datei(en)", "已对": "Angewendet auf", "个文件应用朝向": "Datei(en): Ausrichtung", "个文件应用批处理参数": "Datei(en): Batch-Einstellungen", "匹配": "Treffer", "批量处理": "Batch-Verarbeitung", "正在汇总": "Zusammenfassen", "批量汇总表（": "Batch-Übersicht (", "个文件）": "Datei(en))", "项 ·": "Einträge ·", "仅转换": "nur Konvertieren", "首层总面积：": "Gesamtfläche der ersten Schicht:", "模型": "Modell", "薄膜占比：": "Folianteil:", "（模型面积极小，占比无参考意义）": "(Modellfläche sehr klein; Anteil nicht aussagekräftig)", "（相当于模型面积的 +": "(entspricht +", "）": ")", "薄膜耗材：": "Folienmaterial:", "g（按膜厚": "g (bei Folienstärke", "mm，": "mm, ", "覆膜总尺寸：": "Gesamt-Folienabmessung:", "尺寸：": "Größe:", "表面积：": "Oberfläche:", "体积：": "Volumen:", "预估耗材：": "Geschätztes Material:", "水密性：": "Wasserdichtigkeit:", "⚙ 此文件使用自定义参数（预览按该文件参数渲染）": "⚙ Diese Datei verwendet benutzerdefinierte Parameter (Vorschau entsprechend gerendert)", "⚠ 模型投影面积极小（": "⚠ Modellprojektionsfläche sehr klein (", "mm²），模型单位可能不是 mm：外扩等参数为绝对毫米值，相对此模型过大，建议缩放模型后再处理": "mm²) — die Modelleinheit ist mögl. nicht mm: Parameter wie Versatz sind absolute Millimeter, zu groß für dieses Modell; skalieren Sie zuerst das Modell", "水密性：✓ = 网格封闭可正常打印；参数来源\"自定义\" = 该文件使用覆盖批处理的单独参数。": "Wasserdicht ✓ = geschlossenes Mesh, druckbar; Quelle \"Benutzerdefiniert\" = diese Datei verwendet eigene Parameter statt der Batch-Einstellungen.", "切片": "Schicht", "膜顶": "Folienoberkante", "平台": "Bett", "（模型 ": "(Modell ", "薄膜 ": "Folie ", "%（模型面积极小，占比无参考意义）": "% (Modellfläche winzig; Anteil nicht aussagekräftig)", "%）": "%)", "g（按膜厚 ": "g (bei Folienstärke ", "耗材预估（g) = 体积（cm³) × 当前耗材密度（": "Geschätztes Material (g) = Volumen (cm³) × aktuelle Dichte (", "，仅计算模型实体本身、不含附着膜；": ", nur Modellkörper, ohne Adhäsionsfolie;", "沿边缘外扩": "Randabstand", "布尔并集": "Boolesche Vereinigung", "输出格式": "Ausgabeformat", "跟随批处理": "Batch folgen", "默认朝向": "Standard-Ausrichtung", "恢复批处理参数值": "Batch-Parameter wiederherstellen", "收起": "Einklappen", "移除": "Entfernen", "单独设置该文件参数": "Parameter für diese Datei einzeln einstellen", "勾选要参与处理的文件": "Dateien zur Verarbeitung auswählen", "该文件当前生效参数": "Aktuell wirksame Parameter dieser Datei", "文件大小": "Dateigröße", "从队列移除该文件": "Diese Datei aus der Warteschlange entfernen", "拖动调整最多同时显示的文件数": "Ziehen, um max. Anzahl gezeigter Dateien anzupassen", "放大查看首层预览二维图": "Erste-Schicht-2D-Vorschau vergrößern", "耗材材质（影响重量预估）": "Material (beeinflusst Gewichtsabschätzung)", "薄膜厚度": "Foliendicke", "点击勾选/取消该图层显示": "Klicken, um diese Ebene ein-/auszublenden", "覆膜区域：含被填充的孔": "Folienbereich: inkl. gefüllter Löcher", "保留未覆膜的孔": "Nicht mit Folie abgedeckte Löcher", "将当前首层截面预览渲染导出为 PNG 图片（含标高刻度）": "Aktuelle Erste-Schicht-Schnittvorschau als PNG exportieren (inkl. Kotenlinie)", "将当前膜轮廓导出为 DXF 二维工程图（外轮廓/内孔分层）": "Aktuelle Folienkontur als DXF-2D-Zeichnung exportieren (Außenkontur/Innerlöcher getrennt)", "搜索文件名，回车跳转…": "Dateinamen suchen, Enter zum Springen…", "输入输出目录，如 D:\\输出": "Ausgabeordner, z. B. D:\\Ausgabe", "留空 = 原名_filled.扩展名；或点右侧按钮拼图拼接": "Leer = name_filled.ext; oder Chip-Bildner rechts nutzen", "留空 = 用左侧批处理目录": "Leer = Batch-Ausgabeordner links verwenden", "宽": "Breite", "深": "Tiefe", "| 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "| Lokaler Dienst nicht erreichbar: Das Dienstfenster wurde möglicherweise geschlossen — doppelklicken Sie erneut auf run.bat und aktualisieren Sie diese Seite", "%（相当于模型面积的 +": "%(entspricht +", "拼名称": "Name bilden", "耗材预估(g) = 体积(cm³) × 当前耗材密度（": "Geschätztes Material (g) = Volumen (cm³) × aktuelle Materialdichte (", "跳过小孔 &lt;": "Kleinere Löcher überspringen &lt;", "跳过大孔 &gt;": "Größere Löcher überspringen &gt;", "打印平台宽度，留空不检查": "Plattformbreite in mm; leer lassen, um die Prüfung zu überspringen", "打印平台深度，留空不检查": "Plattformhöhe in mm; leer lassen, um die Prüfung zu überspringen", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX": "Unterdstützte Formate: STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX", "支持格式：STL": "Unterdstützte Formate: STL"}, "ja": {"FirstCoat — 首层附着膜生成器": "FirstCoat — 第一層接着フィルム生成ツール", "v1.9.0 — 首层附着膜生成器": "v1.9.0 — 第一層接着フィルム生成ツール", "⚙ 记忆&配置": "⚙ 設定", "📋 日志": "📋 ログ", "记忆模式（自动保存设置）": "メモリモード（設定を自動保存）", "完成后打开目录": "完了後にフォルダーを開く", "启用预览图 PNG 导出": "プレビュー PNG エクスポートを有効化", "启用膜轮廓 DXF 导出": "フィルム輪郭 DXF エクスポートを有効化", "导出配置...": "設定をエクスポート...", "导入配置...": "設定をインポート...", "导出": "エクスポート", "清空": "クリア", "文件": "ファイル", "拖入文件到此处，或点击选择": "ファイルをここにドラッグ、またはクリックして選択", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS": "対応形式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS", "全选": "すべて選択", "下一个 ▾": "次へ ▾", "上一个 ▴": "前へ ▴", "收起 ▲": "折りたたむ ▲", "展开全部 ▼": "すべて展開 ▼", "批处理参数": "バッチ設定", "朝向": "向き", "不设置（保持各文件当前朝向）": "未設定（各ファイルの現在の向きを保持）", "原始朝向": "元の向き", "翻转180°": "180°反転", "绕X 90°": "X軸90°回転", "绕X -90°": "X軸-90°回転", "绕Y 90°": "Y軸90°回転", "绕Y -90°": "Y軸-90°回転", "生成附着膜": "接着フィルムを生成", "取消勾选后仅做格式转换（可配合朝向旋转使用），不生成附着膜": "オフにすると書式変換のみ（向き回転と組み合わせ可）；接着フィルムは生成されません", "薄膜参数": "フィルム設定", "厚度(mm)": "厚さ(mm)", "外扩(mm)": "外側オフセット(mm)", "轮廓模式": "輪郭モード", "凸包全覆盖": "凸包全覆盖", "沿边缘等距外扩": "辺に沿った等距離オフセット", "填充孔洞": "穴を填充", "布尔并集(单Body)": "ブール合体(単一Body)", "跳过小孔 <": "小さい穴をスキップ <", "跳过大孔 >": "大きい穴をスキップ >", "输出目录": "出力フォルダー", "浏览...": "参照...", "文件名格式": "ファイル名形式", "🧩 拼名称": "🧩 名前をつなぐ", "点下面的词块往右拼，拼成你想要的文件名格式：": "下の詞ブロックをクリックして右に並べ、 원하는 ファイル名形式を組み立て：", "名称": "名称", "参数": "パラメータ", "符号": "記号", "撤销": "元に戻す", "格式": "形式", "平台(mm)": "平台(mm)", "留空不检查": "空欄で確認スキップ", "应用到勾选文件": "選択ファイルに適用", "首层预览": "第一層プレビュー", "尼龙 PA · 1.14 g/cm³": "ナイロン PA · 1.14 g/cm³", "自定义耗材…": "カスタム耗材…", "选择文件后自动显示": "ファイル選択後に自動表示", "正在计算投影截面，请稍候...": "投影断面を計算中、お待ちください...", "⛶ 展开": "⛶ 展開", "模型投影": "モデル投影", "薄膜": "フィルム", "底层截面": "接触フットプリント", "孔洞": "穴", "标高刻度：平台": "標高刻度：プラットフォーム", "｜ 切片 z=": "| スライス z=", "mm ｜ 膜顶 z=": "mm ｜ フィルム頂 z=", "🖼 导出预览图 PNG": "🖼 プレビュー PNG をエクスポート", "📐 导出膜轮廓 DXF": "📐 フィルム輪郭 DXF をエクスポート", "🚀 开始生成": "🚀 生成を開始", "导出预览": "エクスポートプレビュー", "下载": "ダウンロード", "关闭": "閉じる", "选择输出目录": "出力フォルダーを選択", "上级": "上一級", "此电脑": "このPC", "刷新": "再読み込み", "新建文件夹": "新しいフォルダー", "双击进入 · 回车选定": "ダブルクリックで開く · Enter で決定", "路径": "パス", "使用系统对话框…": "システムダイアログを使用…", "取消": "キャンセル", "选择此文件夹": "このフォルダーを選択", "复位": "リセット", "✕ 关闭": "✕ 閉じる", "滚轮缩放 · 按住拖拽平移": "ホイールでズーム · ドラッグでパン", "不支持的格式:": "未対応の形式:", "文件超过 2 GiB 上限，未上传:": "ファイルが 2 GiB 上限を超えているためアップロードできません:", "上传失败:": "アップロード失敗:", "上传错误:": "アップロードエラー:", "｜ 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "| ローカルサービスに接続できません：サービスウィンドウが閉じた可能性があります — run.bat を再度ダブルクリックしてからこのページを再読み込み", "请先勾选要应用的文件": "先に適用対象ファイルをチェックしてください", "（含朝向）": "(向きを含む)", "请输入文件名关键字": "ファイル名キーワードを入力してください", "没有匹配的文件": "一致するファイルがありません", "填充孔": "穴填充", "不填充": "穴非填充", "凸包": "凸包", "边缘": "辺", "· 仅转换": "· 変換のみ", "已就绪": "準備完了", "超过 2 GiB 上限，未上传": "2 GiB 超過で未アップロード", "未就绪（上传中）": "未準備（アップロード中）", "计算中...": "計算中...", "请求失败": "リクエスト失敗", "：本地服务可能未运行，请重新双击 run.bat 后刷新": ": ローカルサービスが動いていない可能性があります — run.bat を再実行して再読み込み", "请先选择文件": "先にファイルを選択してください", "导出失败": "エクスポート失敗", "已导出": "エクスポート済み", "导出请求失败:": "エクスポート要求失敗:", "正在渲染预览图 PNG…": "プレビュー PNG を描画中…", "正在导出膜轮廓 DXF…": "フィルム輪郭 DXF をエクスポート中…", "预览数据缺失：模型加载失败（可能是伴生文件缺失或格式损坏），请查看详情": "プレビューデータ欠落：モデルの読み込みに失敗（関連ファイル欠落または形式破損の可能性）— 詳細を確認", "请先生成首层预览": "先に第一層プレビューを生成してください", "加载中...": "読み込み中...", "✓ 是": "✓ はい", "✗ 否": "✗ いいえ", "设置加载失败，使用界面默认值": "設定の読み込みに失敗し、UI の既定値を使用します", "原名称": "元の名称", "原文件名": "元のファイル名", "扩展名": "拡張子", "大写扩展名": "大文字拡張子", "厚度": "厚さ", "外扩": "オフセット", "轮廓(凸包/沿边)": "輪郭(凸包/沿辺)", "孔洞(填/不填)": "穴(填/非填)", "下划线": "アンダースコア", "短横线": "ハイフン", "点": "ドット", "留空 = 原名_filled.": "空欄 = 原名_filled.", "沿边": "沿辺", "填孔": "填穴", "不填孔": "穴非填充", "并集": "合体", "非并集": "非合体", "膜": "膜", "转换": "変換", "预览：": "プレビュー：", "请先勾选要处理的文件": "先に処理対象ファイルをチェックしてください", "请指定输出目录": "出力フォルダーを指定してください", "无法提交任务:": "タスクを提出できません:", "错误:": "エラー:", "开始生成": "生成を開始", "配置已导入": "設定をインポートしました", "导入失败:": "インポート失敗:", "请输入输出目录路径：": "出力フォルダーのパスを入力：", "快速访问": "クイックアクセス", "总": "計", "无法读取目录": "フォルダーを読み取れません", "目录读取失败：": "フォルダー読み取り失敗：", "已在最高层级（此电脑）": "既に最上位（このPC）", "新文件夹名称：": "新しいフォルダー名：", "创建失败": "作成失敗", "创建失败：": "作成失敗：", "请输入或选择目录": "フォルダーを入力または選択", "（无子文件夹，可直接输入路径或新建）": "(サブフォルダーなし — パスを入力または新規作成)", "警告": "警告", "没有可下载的内容": "ダウンロード可能な内容がありません", "日志为空": "ログが空です", "日志导出预览": "ログエクスポートプレビュー", "请先上传文件": "先にファイル进行アップロードしてください", "是": "はい", "否": "いいえ", "自定义": "カスタム", "全局": "全体", "文件名": "ファイル名", "尺寸 (mm)": "寸法 (mm)", "体积 (cm³)": "体積 (cm³)", "耗材预估 (g)": "耗材見積 (g)", "水密性": "水密性", "参数来源": "パラメータ出典", "已上传": "アップロード済み", "个文件": "個ファイル", "已对": "適用", "个文件应用朝向": "個ファイルに向き適用", "个文件应用批处理参数": "個ファイルにバッチ設定適用", "匹配": "一致", "批量处理": "バッチ処理", "正在汇总": "集計中", "批量汇总表（": "バッチ集計表（", "个文件）": "個ファイル）", "项 ·": "項目 ·", "仅转换": "変換のみ", "首层总面积：": "第一層総面積：", "模型": "モデル", "薄膜占比：": "フィルム占比：", "（模型面积极小，占比无参考意义）": "（モデル面積が極小のため占比には参考意義なし）", "（相当于模型面积的 +": "（モデル面積の +", "）": "）", "薄膜耗材：": "フィルム耗材：", "g（按膜厚": "g（膜厚", "mm，": "mm、", "覆膜总尺寸：": "覆膜総尺寸：", "尺寸：": "寸法：", "表面积：": "表面積：", "体积：": "体積：", "预估耗材：": "耗材見積：", "水密性：": "水密性：", "⚙ 此文件使用自定义参数（预览按该文件参数渲染）": "⚙ このファイルはカスタムパラメータを使用（プレビューは当該パラメータで描画）", "⚠ 模型投影面积极小（": "⚠ モデル投影面積が極小（", "mm²），模型单位可能不是 mm：外扩等参数为绝对毫米值，相对此模型过大，建议缩放模型后再处理": "mm²) — モデルの単位が mm でない可能性があります：オフセット等のパラメータは絶対ミリメートル値で、このモデルに対して大きすぎます。先にモデルをスケールしてください", "水密性：✓ = 网格封闭可正常打印；参数来源\"自定义\" = 该文件使用覆盖批处理的单独参数。": "水密性 ✓ = メッシュが閉じており通常通り印刷可能；パラメータ出典\"カスタム\" = このファイルはバッチ設定を上書きする個別パラメータを使用。", "切片": "スライス", "膜顶": "フィルム頂", "平台": "プラットフォーム", "（模型 ": "（モデル ", "薄膜 ": "フィルム ", "%（模型面积极小，占比无参考意义）": "%（モデル面積が極小のため占比無意味）", "%）": "%）", "g（按膜厚 ": "g（膜厚 ", "耗材预估（g) = 体积（cm³) × 当前耗材密度（": "耗材預估（g) = 体積（cm³) × 現在の耗材密度（", "，仅计算模型实体本身、不含附着膜；": ", モデル实体のみ、接着フィルム不含；", "沿边缘外扩": "辺に沿ってオフセット", "布尔并集": "ブール合体", "输出格式": "出力形式", "跟随批处理": "バッチに従う", "默认朝向": "既定の向き", "恢复批处理参数值": "バッチパラメータ値を復元", "收起": "折りたたむ", "移除": "削除", "单独设置该文件参数": "このファイルのパラメータを個別設定", "勾选要参与处理的文件": "処理対象ファイルをチェック", "该文件当前生效参数": "このファイルの有効パラメータ", "文件大小": "ファイルサイズ", "从队列移除该文件": "このファイルをキューから削除", "拖动调整最多同时显示的文件数": "ドラッグで同時に表示する最大ファイル数を調整", "放大查看首层预览二维图": "第一層プレビュー2D図を拡大表示", "耗材材质（影响重量预估）": "耗材材質（重量見積に影響）", "薄膜厚度": "フィルム厚さ", "点击勾选/取消该图层显示": "クリックでこの層の表示切替", "覆膜区域：含被填充的孔": "覆膜領域：填充された穴を含む", "保留未覆膜的孔": "覆膜されない穴を保持", "将当前首层截面预览渲染导出为 PNG 图片（含标高刻度）": "現在の第一層断面プレビューを PNG に描画エクスポート（標高刻度含む）", "将当前膜轮廓导出为 DXF 二维工程图（外轮廓/内孔分层）": "現在のフィルム輪郭を DXF 2D 図面にエクスポート（外輪郭/内孔を別レイヤー）", "搜索文件名，回车跳转…": "ファイル名を検索、Enter で移動…", "输入输出目录，如 D:\\输出": "出力フォルダーを入力、例 D:\\出力", "留空 = 原名_filled.扩展名；或点右侧按钮拼图拼接": "空欄 = 原名_filled.拡張子；または右のボタンでパズル式拼接", "留空 = 用左侧批处理目录": "空欄 = 左側のバッチ出力フォルダーを使用", "宽": "幅", "深": "深さ", "| 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "| ローカルサービスに接続できません：サービスウィンドウが閉じた可能性があります——run.bat を再実行してこのページを再読み込みしてください", "%（相当于模型面积的 +": "%（モデル面積の +", "拼名称": "名前を組み立てる", "耗材预估(g) = 体积(cm³) × 当前耗材密度（": "推定耗材(g) = 体積(cm³) × 現在の耗材密度（", "跳过小孔 &lt;": "小さい穴をスキップ &lt;", "跳过大孔 &gt;": "大きい穴をスキップ &gt;", "打印平台宽度，留空不检查": "プラットフォーム幅(mm); 空欄でチェックをスキップ", "打印平台深度，留空不检查": "プラットフォーム奥行き(mm); 空欄でチェックをスキップ", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX": "対応形式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX", "支持格式：STL": "対応形式：STL"}, "ko": {"FirstCoat — 首层附着膜生成器": "FirstCoat — 1층 접착 필름 생성기", "v1.9.0 — 首层附着膜生成器": "v1.9.0 — 1층 접착 필름 생성기", "⚙ 记忆&配置": "⚙ 설정", "📋 日志": "📋 로그", "记忆模式（自动保存设置）": "메모리 모드(설정 자동 저장)", "完成后打开目录": "완료 후 폴더 열기", "启用预览图 PNG 导出": "프리뷰 PNG 내보내기 사용", "启用膜轮廓 DXF 导出": "필름 윤곽 DXF 내보내기 사용", "导出配置...": "설정 내보내기...", "导入配置...": "설정 가져오기...", "导出": "내보내기", "清空": "지우기", "文件": "파일", "拖入文件到此处，或点击选择": "파일을 여기에 드롭하거나 클릭하여 선택", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS": "지원 형식: STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS", "全选": "모두 선택", "下一个 ▾": "다음 ▾", "上一个 ▴": "이전 ▴", "收起 ▲": "접기 ▲", "展开全部 ▼": "모두 펼치기 ▼", "批处理参数": "일괄 설정", "朝向": "방향", "不设置（保持各文件当前朝向）": "설정 안 함(각 파일의 현재 방향 유지)", "原始朝向": "원본 방향", "翻转180°": "180° 뒤집기", "绕X 90°": "X축 90°", "绕X -90°": "X축 -90°", "绕Y 90°": "Y축 90°", "绕Y -90°": "Y축 -90°", "生成附着膜": "접착 필름 생성", "取消勾选后仅做格式转换（可配合朝向旋转使用），不生成附着膜": "해제하면 형식 변환만 수행(방향 회전과 조합 가능); 접착 필름 생성 안 함", "薄膜参数": "필름 설정", "厚度(mm)": "두께(mm)", "外扩(mm)": "외곽 확장(mm)", "轮廓模式": "윤곽 모드", "凸包全覆盖": "볼록껍질 전체 커버", "沿边缘等距外扩": "가장자리 등거리 외곽", "填充孔洞": "홀 채우기", "布尔并集(单Body)": "불리언 합집합(단일 Body)", "跳过小孔 <": "작은 홀 스킵 <", "跳过大孔 >": "큰 홀 스킵 >", "输出目录": "출력 폴더", "浏览...": "탐색...", "文件名格式": "파일명 형식", "🧩 拼名称": "🧩 이름 만들기", "点下面的词块往右拼，拼成你想要的文件名格式：": "아래 단어 블록을 클릭해 원하는 파일명 형식을 짜세요:", "名称": "이름", "参数": "파라미터", "符号": "기호", "撤销": "실행 취소", "格式": "형식", "平台(mm)": "플랫폼(mm)", "留空不检查": "비워두면 확인 생략", "应用到勾选文件": "선택 파일에 적용", "首层预览": "1층 프리뷰", "尼龙 PA · 1.14 g/cm³": "나일론 PA · 1.14 g/cm³", "自定义耗材…": "사용자 지정 소재…", "选择文件后自动显示": "파일 선택 후 자동 표시", "正在计算投影截面，请稍候...": "투영 단면을 계산 중입니다...", "⛶ 展开": "⛶ 펼치기", "模型投影": "모델 투영", "薄膜": "필름", "底层截面": "접촉 면적", "孔洞": "홀", "标高刻度：平台": "고도 눈금: 베드", "｜ 切片 z=": "| 슬라이스 z=", "mm ｜ 膜顶 z=": "mm ｜ 필름 상단 z=", "🖼 导出预览图 PNG": "🖼 프리뷰 PNG 내보내기", "📐 导出膜轮廓 DXF": "📐 필름 윤곽 DXF 내보내기", "🚀 开始生成": "🚀 생성 시작", "导出预览": "내보내기 미리보기", "下载": "다운로드", "关闭": "닫기", "选择输出目录": "출력 폴더 선택", "上级": "상위", "此电脑": "이 컴퓨터", "刷新": "새로고침", "新建文件夹": "새 폴더", "双击进入 · 回车选定": "더블클릭으로 진입 · Enter로 선택", "路径": "경로", "使用系统对话框…": "시스템 대화상자 사용…", "取消": "취소", "选择此文件夹": "이 폴더 선택", "复位": "초기화", "✕ 关闭": "✕ 닫기", "滚轮缩放 · 按住拖拽平移": "휠로 줌 · 드래그로平移", "不支持的格式:": "지원하지 않는 형식:", "文件超过 2 GiB 上限，未上传:": "파일이 2 GiB 한도를 초과하여 업로드되지 않음:", "上传失败:": "업로드 실패:", "上传错误:": "업로드 오류:", "｜ 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "| 로컬 서비스에 연결할 수 없습니다: 서비스 창이 닫혔을 수 있음 — run.bat을 다시 더블클릭한 후 이 페이지를 새로고침", "请先勾选要应用的文件": "적용할 파일을 먼저 선택하세요", "（含朝向）": "(방향 포함)", "请输入文件名关键字": "파일명 키워드를 입력하세요", "没有匹配的文件": "일치하는 파일이 없습니다", "填充孔": "홀 채움", "不填充": "홀 비채움", "凸包": "볼록껍질", "边缘": "가장자리", "· 仅转换": "· 변환만", "已就绪": "준비됨", "超过 2 GiB 上限，未上传": "2 GiB 초과, 업로드 안 됨", "未就绪（上传中）": "준비 안 됨(업로드 중)", "计算中...": "계산 중...", "请求失败": "요청 실패", "：本地服务可能未运行，请重新双击 run.bat 后刷新": ": 로컬 서비스가 실행되지 않을 수 있음 — run.bat을 다시 실행하고 새로고침", "请先选择文件": "먼저 파일을 선택하세요", "导出失败": "내보내기 실패", "已导出": "내보냄", "导出请求失败:": "내보내기 요청 실패:", "正在渲染预览图 PNG…": "프리뷰 PNG 렌더링 중…", "正在导出膜轮廓 DXF…": "필름 윤곽 DXF 내보내는 중…", "预览数据缺失：模型加载失败（可能是伴生文件缺失或格式损坏），请查看详情": "프리뷰 데이터 부족: 모델 로딩 실패(부속 파일 누락 또는 형식 손상 가능) — 세부 정보 보기", "请先生成首层预览": "먼저 1층 프리뷰를 생성하세요", "加载中...": "로딩 중...", "✓ 是": "✓ 예", "✗ 否": "✗ 아니요", "设置加载失败，使用界面默认值": "설정 로드 실패, UI 기본값 사용", "原名称": "원본 이름", "原文件名": "원본 파일명", "扩展名": "확장자", "大写扩展名": "대문자 확장자", "厚度": "두께", "外扩": "외곽", "轮廓(凸包/沿边)": "윤곽(볼록/가장자리)", "孔洞(填/不填)": "홀(채움/비움)", "下划线": "언더스코어", "短横线": "하이픈", "点": "점", "留空 = 原名_filled.": "비워두면 = 原名_filled.", "沿边": "가장자리", "填孔": "채움", "不填孔": "비채움", "并集": "합집합", "非并集": "비합집합", "膜": "필름", "转换": "변환", "预览：": "미리보기:", "请先勾选要处理的文件": "처리할 파일을 먼저 선택하세요", "请指定输出目录": "출력 폴더를 지정하세요", "无法提交任务:": "작업을 제출할 수 없습니다:", "错误:": "오류:", "开始生成": "생성 시작", "配置已导入": "설정을 가져왔습니다", "导入失败:": "가져오기 실패:", "请输入输出目录路径：": "출력 폴더 경로를 입력하세요:", "快速访问": "빠른 접근", "总": "합계", "无法读取目录": "폴더를 읽을 수 없음", "目录读取失败：": "폴더 읽기 실패:", "已在最高层级（此电脑）": "최상위 레벨(이 컴퓨터)에 있음", "新文件夹名称：": "새 폴더 이름:", "创建失败": "생성 실패", "创建失败：": "생성 실패:", "请输入或选择目录": "폴더를 입력하거나 선택", "（无子文件夹，可直接输入路径或新建）": "(하위 폴더 없음 — 경로를 입력하거나 새로 만들기)", "警告": "경고", "没有可下载的内容": "다운로드할 내용이 없음", "日志为空": "로그가 비어 있음", "日志导出预览": "로그 내보내기 미리보기", "请先上传文件": "먼저 파일을 업로드하세요", "是": "예", "否": "아니요", "自定义": "사용자 지정", "全局": "전체", "文件名": "파일명", "尺寸 (mm)": "크기 (mm)", "体积 (cm³)": "부피 (cm³)", "耗材预估 (g)": "소모품 추정 (g)", "水密性": "기밀성", "参数来源": "파라미터 출처", "已上传": "업로드됨", "个文件": "개 파일", "已对": "적용됨", "个文件应用朝向": "개 파일에 방향 적용", "个文件应用批处理参数": "개 파일에 일괄 설정 적용", "匹配": "일치", "批量处理": "일괄 처리", "正在汇总": "집계 중", "批量汇总表（": "일괄汇总表(", "个文件）": "개 파일)", "项 ·": "항목 ·", "仅转换": "변환만", "首层总面积：": "1층 총 면적:", "模型": "모델", "薄膜占比：": "필름 비중:", "（模型面积极小，占比无参考意义）": "(모델 면적이 너무 작아 비중이 무의미)", "（相当于模型面积的 +": "(모델 면적의 +", "）": ")", "薄膜耗材：": "필름 소모품:", "g（按膜厚": "g(필름 두께", "mm，": "mm,", "覆膜总尺寸：": "필름 전체 크기:", "尺寸：": "크기:", "表面积：": "표면적:", "体积：": "부피:", "预估耗材：": "소모품 추정:", "水密性：": "기밀성:", "⚙ 此文件使用自定义参数（预览按该文件参数渲染）": "⚙ 이 파일은 사용자 지정 파라미터 사용(미리보기는 해당 파라미터로 렌더링)", "⚠ 模型投影面积极小（": "⚠ 모델 투영 면적이 극소(", "mm²），模型单位可能不是 mm：外扩等参数为绝对毫米值，相对此模型过大，建议缩放模型后再处理": "mm²) — 모델 단위가 mm이 아닐 수 있음: 외곽 등 파라미터는 절대 밀리미터 값으로 이 모델에 비해 너무 큼. 먼저 모델을 축소하세요", "水密性：✓ = 网格封闭可正常打印；参数来源\"自定义\" = 该文件使用覆盖批处理的单独参数。": "기밀성 ✓ = 메시가 밀폐되어 정상 출력 가능; 파라미터 출처 \"사용자 지정\" = 해당 파일이 일괄 처리를 덮어쓰는 별도 파라미터 사용.", "切片": "슬라이스", "膜顶": "필름 상단", "平台": "베드", "（模型 ": "(모델 ", "薄膜 ": "필름 ", "%（模型面积极小，占比无参考意义）": "%(모델 면적 극소, 비중 무의미)", "%）": "%)", "g（按膜厚 ": "g(필름 두께 ", "耗材预估（g) = 体积（cm³) × 当前耗材密度（": "소모품 추정(g) = 부피(cm³) × 현재 소재 밀도(", "，仅计算模型实体本身、不含附着膜；": ", 모델 고체만, 접착 필름 제외;", "沿边缘外扩": "가장자리 외곽", "布尔并集": "불리언 합집합", "输出格式": "출력 형식", "跟随批处理": "일괄 처리 따르기", "默认朝向": "기본 방향", "恢复批处理参数值": "일괄 처리 파라미터 값 복원", "收起": "접기", "移除": "제거", "单独设置该文件参数": "해당 파일 파라미터 개별 설정", "勾选要参与处理的文件": "처리할 파일 선택", "该文件当前生效参数": "해당 파일 현재 적용 파라미터", "文件大小": "파일 크기", "从队列移除该文件": "큐에서 해당 파일 제거", "拖动调整最多同时显示的文件数": "드래그하여 동시 표시 최대 파일 수 조정", "放大查看首层预览二维图": "1층 프리뷰 2D도 확대 보기", "耗材材质（影响重量预估）": "소재(중량预估에 영향)", "薄膜厚度": "필름 두께", "点击勾选/取消该图层显示": "클릭하여 해당 레이어 표시 켜기/끄기", "覆膜区域：含被填充的孔": "覆膜 영역: 채워진 홀 포함", "保留未覆膜的孔": "覆膜되지 않은 홀 유지", "将当前首层截面预览渲染导出为 PNG 图片（含标高刻度）": "현재 1층 단면 프리뷰를 PNG로 렌더링 내보내기(고도 눈금 포함)", "将当前膜轮廓导出为 DXF 二维工程图（外轮廓/内孔分层）": "현재 필름 윤곽을 DXF 2D 도면으로 내보내기(외곽/내홀 레이어 분리)", "搜索文件名，回车跳转…": "파일명 검색, Enter로 이동…", "输入输出目录，如 D:\\输出": "출력 폴더 입력, 예: D:\\출력", "留空 = 原名_filled.扩展名；或点右侧按钮拼图拼接": "비워두면 = 原名_filled.확장자; 또는 오른쪽 버튼으로 블록 결합", "留空 = 用左侧批处理目录": "비워두면 = 왼쪽 일괄 처리 폴더 사용", "宽": "너비", "深": "깊이", "| 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页": "| 로컬 서비스에 연결할 수 없음: 서비스 창이 닫혔을 수 있음 — run.bat을 다시 더블클릭한 후 이 페이지를 새로고침하세요", "%（相当于模型面积的 +": "%(모델 면적의 +", "拼名称": "이름 조합", "耗材预估(g) = 体积(cm³) × 当前耗材密度（": "예상 소재(g) = 부피(cm³) × 현재 소재 밀도(", "跳过小孔 &lt;": "작은 홀 스킵 &lt;", "跳过大孔 &gt;": "큰 홀 스킵 &gt;", "打印平台宽度，留空不检查": "플랫폼 너비(mm); 비워두면 검사 스킵", "打印平台深度，留空不检查": "플랫폼 깊이(mm); 비워두면 검사 스킵", "支持格式：STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX": "지원 형식: STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX", "支持格式：STL": "지원 형식: STL"}};
var CUR = "zh";
try { var sv = localStorage.getItem("ff_ui_lang"); if (sv && (sv === "zh" || Object.prototype.hasOwnProperty.call(D, sv))) CUR = sv; } catch(e){}
window.I18N_CUR = CUR;
window.t = function(k){ var d = D[CUR]; return (d && Object.prototype.hasOwnProperty.call(d, k)) ? d[k] : k; };
window.i18nApply = function(){
  try {
    document.querySelectorAll("[data-i18n]").forEach(function(el){ el.textContent = window.t(el.getAttribute("data-i18n")); });
    document.querySelectorAll("[data-i18n-ph]").forEach(function(el){ el.setAttribute("placeholder", window.t(el.getAttribute("data-i18n-ph"))); });
    document.querySelectorAll("[data-i18n-tt]").forEach(function(el){ el.setAttribute("title", window.t(el.getAttribute("data-i18n-tt"))); });
    document.title = window.t("FirstCoat — 首层附着膜生成器");
    var sel = document.getElementById('lang_sel'); if (sel) sel.value = CUR;
    if (typeof renderFileList === "function") renderFileList();
    if (typeof fileQueue !== "undefined" && typeof selectedFileIdx !== "undefined" && selectedFileIdx >= 0
        && fileQueue[selectedFileIdx] && typeof displayModelInfo === "function")
        displayModelInfo(fileQueue[selectedFileIdx].info);
    if (typeof _lastPreview !== "undefined" && _lastPreview && typeof renderPreviewSVG === "function")
        renderPreviewSVG(_lastPreview.section, _lastPreview.film_area, _lastPreview.bed_warning,
                         _lastPreview.film_bounds, _lastPreview.model_area, _lastPreview.layer, _lastPreview.thickness);
    if (typeof fileQueue !== "undefined" && typeof selectedFileIdx !== "undefined" && selectedFileIdx >= 0
        && fileQueue[selectedFileIdx] && typeof updateParamHint === "function")
        updateParamHint(fileQueue[selectedFileIdx]);
    if (typeof _openParamIdx !== "undefined" && _openParamIdx >= 0 &&
        document.getElementById("open_param_panel") && typeof toggleParamPanel === "function") {
      var i = _openParamIdx; closeParamPanel(); _openParamIdx = -1; toggleParamPanel(i);
    }
  } catch(e){}
};
window.i18nSet = function(c){ CUR = (c === "zh" || Object.prototype.hasOwnProperty.call(D, c)) ? c : "zh";
  window.I18N_CUR = CUR; try { localStorage.setItem("ff_ui_lang", CUR); } catch(e){} window.i18nApply(); };
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", window.i18nApply);
else window.i18nApply();
})();
</script>

<script>
// 全局错误捕获：显示在页面上方便调试
window.onerror = function(msg, url, line, col, err) {
    const el = document.createElement('div');
    el.style.cssText = 'position:fixed;bottom:10px;left:10px;background:#f85149;color:#fff;padding:8px 14px;border-radius:6px;font-size:12px;z-index:9999;max-width:600px';
    el.textContent = `JS Error: ${msg} (line ${line})`;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 8000);
    return false;
};

// HTML 转义：凡拼进 innerHTML / insertAdjacentHTML 的动态值（文件名、目录名、
// 服务端错误信息、日志行）一律先过这里，防恶意命名的文件/目录注入 HTML 或脚本
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

// ═══════════════════════════════════════════════════════════
// 附着膜开关：折叠/展开膜参数区（不生成覆膜时膜参数无意义）
// ═══════════════════════════════════════════════════════════
document.getElementById('add_film').onchange = function() {
    const on = this.checked;
    document.getElementById('film_params').style.display = on ? '' : 'none';
    document.getElementById('film_hint').textContent = on ? '' : t('取消勾选后仅做格式转换（可配合朝向旋转使用），不生成附着膜');
};

// ═══════════════════════════════════════════════════════════
// 全局状态
// ═══════════════════════════════════════════════════════════
let fileQueue = [];  // [{file, serverPath, name, size, orientation}]
const MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024;  // 与后端 MAX_UPLOAD_BYTES 一致（2 GiB）：超限文件前端直接拦截，不发起上传
const VALID_EXTS = ['.stl', '.3mf', '.obj', '.ply', '.gltf', '.glb', '.dae', '.off', '.binvox', '.step', '.stp', '.iges', '.igs'];

// ═══════════════════════════════════════════════════════════
// Toast 通知
// ═══════════════════════════════════════════════════════════
let _toastTimer = null, _toastCTimer = null;
// 校验拦截/错误（type='err'）与重要结果（center=true）显示在屏幕正中央，醒目不打断；
// 普通过程信息仍走右上角小条
function toast(msg, type='', center=false) {
    if (center || type === 'err') {
        const t = document.getElementById('toast_center');
        t.textContent = msg;
        t.className = 'show ' + type;
        clearTimeout(_toastCTimer);
        _toastCTimer = setTimeout(() => t.className = '', 4000);
    } else {
        const t = document.getElementById('toast');
        t.textContent = msg;
        t.className = 'toast show ' + type;
        clearTimeout(_toastTimer);
        _toastTimer = setTimeout(() => t.className = 'toast', 3000);
    }
}

// ═══════════════════════════════════════════════════════════
// 文件管理
// ═══════════════════════════════════════════════════════════
const drop = document.getElementById('drop');
const fi = document.getElementById('fileinput');

drop.ondragover = e => { e.preventDefault(); drop.classList.add('active'); };
drop.ondragleave = () => drop.classList.remove('active');
drop.ondrop = e => {
    e.preventDefault();
    drop.classList.remove('active');
    addFiles(Array.from(e.dataTransfer.files));
};
fi.onchange = () => { addFiles(Array.from(fi.files)); fi.value = ''; };

function addFiles(files) {
    files.forEach(f => {
        const ext = '.' + f.name.split('.').pop().toLowerCase();
        if (!VALID_EXTS.includes(ext)) {
            toast(t('不支持的格式:') + ' ' + f.name, 'err');
            return;
        }
        fileQueue.push({ file: f, serverPath: null, name: f.name, size: f.size, orientation: '' });
    });
    renderFileList();
    uploadPending();
}

function removeFile(idx) {
    const f = fileQueue[idx];
    fileQueue.splice(idx, 1);
    // 清理该文件的预览缓存
    if (f && f.serverPath) {
        Object.keys(_previewCache).forEach(k => { if (k.startsWith(f.serverPath + '|')) delete _previewCache[k]; });
    }
    renderFileList();
}

function setFileOrientation(idx, val) {
    fileQueue[idx].orientation = val;
    if (idx === selectedFileIdx) requestPreview();
}

async function uploadPending() {
    let uploaded = 0;
    for (let i = 0; i < fileQueue.length; i++) {
        const f = fileQueue[i];
        if (f.serverPath) continue;
        if (f.file.size > MAX_UPLOAD_BYTES) {
            if (!f.tooLarge) { f.tooLarge = true; toast(t('文件超过 2 GiB 上限，未上传:') + ' ' + f.name, 'err'); }
            continue;
        }
        try {
            const r = await fetch('/api/upload', {
                method: 'POST',
                headers: { 'X-Filename': encodeURIComponent(f.name) },
                body: f.file
            });
            const d = await r.json();
            if (d.error) { toast(t('上传失败:') + ' ' + d.error, 'err'); continue; }
            f.serverPath = d.path;
            uploaded++;
            // 上传后立即预取模型信息（缓存，点击时秒显）
            fetchModelInfo(f);
            if (i === 0) selectFile(0);
        } catch (e) {
            toast(t('上传错误:') + ' ' + e.message + netHint(e), 'err');
        }
    }
    if (uploaded) toast(`${t('已上传')} ${uploaded} ${t('个文件')}`, 'ok');
    renderFileList();
}

async function fetchModelInfo(f) {
    try {
        const r = await fetch('/api/model_info', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ input: f.serverPath })
        });
        const d = await r.json();
        if (!d.error) f.info = d.info;
        // 如果当前选中的是这个文件，立即刷新显示
        if (fileQueue[selectedFileIdx] === f) displayModelInfo(f.info);
    } catch (e) {}
}

function netHint(e){
    if (e && (e.name === 'TypeError' || /fetch|NetworkError|network/i.test(e.message || '')))
        return t('| 无法连接本地服务：服务窗口可能已关闭——重新双击 run.bat 后刷新本页');
    return '';
}

let selectedFileIdx = -1;
let fileListCollapsed = false;

function toggleFileList() {
    fileListCollapsed = !fileListCollapsed;
    const collapsed = fileListCollapsed;
    const fl = document.getElementById('filelist');
    // 折叠时不隐藏，只限制高度显示前3个文件；展开时清除拖动设置的高度
    fl.classList.toggle('collapsed', collapsed);
    if (!collapsed) fl.style.maxHeight = '';
    // 折叠/展开时按钮都保持可见（修复：折叠后按钮消失无法再展开）
    document.getElementById('collapse_bar2').style.display = (fileQueue.length > 0) ? '' : 'none';
    // 按钮文字和颜色同步
    const txt = collapsed ? t('展开全部 ▼') : t('收起 ▲');
    const btn1 = document.getElementById('collapse_btn1');
    btn1.textContent = txt;
    // 折叠状态：展开按钮标黄色
    btn1.style.background = collapsed ? '#d29922' : '';
    btn1.style.color = collapsed ? '#000' : '';
    btn1.style.borderColor = collapsed ? '#d29922' : '';
    const btn2 = document.getElementById('collapse_bar2').querySelector('button');
    if (btn2) {
        btn2.textContent = txt;
        btn2.style.background = collapsed ? '#d29922' : '';
        btn2.style.color = collapsed ? '#000' : '';
        btn2.style.borderColor = collapsed ? '#d29922' : '';
    }
}

function toggleCheckAll() {
    const checked = document.getElementById('check_all').checked;
    document.querySelectorAll('.file-check').forEach((cb, i) => { cb.checked = checked; if (fileQueue[i]) fileQueue[i].checked = checked; });
}

function applyBatchOrient() {
    const orient = document.getElementById('batch_orient').value;
    let count = 0;
    document.querySelectorAll('.file-check').forEach((cb, i) => {
        if (cb.checked && fileQueue[i]) {
            fileQueue[i].orientation = orient;
            count++;
        }
    });
    renderFileList();
    toast(`${t('已对')} ${count} ${t('个文件应用朝向')}`, 'ok');
}

// ═══ 单文件/批量参数覆盖 ═══
let _openParamIdx = -1;
let _paramMaxHSaved = null;  // 展开自定义设置前文件列表容器的高度（折叠时恢复）
let _paramScrollSaved = null;  // 展开前文件列表的滚动位置（折叠时恢复）

// 全局参数原始值（含跳过开关与原始阈值，供弹窗回填）
function getGlobalParams() {
    return {
        add_film: document.getElementById('add_film').checked,
        thickness: parseFloat(document.getElementById('thickness').value) || 0.1,
        outward: parseFloat(document.getElementById('outward').value) || 7,
        mode: (document.querySelector('input[name=mode]:checked') || {}).value || 'hull',
        fill_holes: document.getElementById('fill_holes').checked,
        boolean_union: document.getElementById('boolean_union').checked,
        skip_small_en: document.getElementById('skip_small_en').checked,
        skip_small: parseFloat(document.getElementById('skip_small').value) || 0,
        skip_large_en: document.getElementById('skip_large_en').checked,
        skip_large: parseFloat(document.getElementById('skip_large').value) || 0,
        output_dir: document.getElementById('outdir').value.trim(),
        output_fmt: document.getElementById('outfmt').value,
    };
}

// 文件实际生效参数：全局参数 + 文件覆盖（跳过项按开关折算有效值），形状与 getCfg() 一致
function effRunCfg(f) {
    const cfg = getCfg();
    if (f && f.params) {
        const p = f.params;
        Object.assign(cfg, {
            add_film: p.add_film, thickness: p.thickness,
            outward: p.outward,
            mode: p.mode, fill_holes: p.fill_holes,
            boolean_union: p.boolean_union,
            skip_small: p.skip_small_en ? p.skip_small : 0,
            skip_large: p.skip_large_en ? p.skip_large : 0,
            output_fmt: p.output_fmt,
            out_name_fmt: p.out_name_fmt,
        });
    }
    return cfg;
}

// 预览区提示：当前文件是否使用自定义参数
function updateParamHint(f) {
    const el = document.getElementById('preview_param_hint');
    if (el) el.innerHTML = (f && f.params)
        ? '<span style="font-size:12px;color:#58a6ff">' + t('⚙ 此文件使用自定义参数（预览按该文件参数渲染）') + '</span>'
        : '';
}

// 批处理参数 → 应用到勾选文件
function applyBatchParams() {
    const p = getGlobalParams();
    const orient = document.getElementById('batch_orient').value;
    let count = 0;
    document.querySelectorAll('.file-check').forEach((cb, i) => {
        if (cb.checked && fileQueue[i]) {
            fileQueue[i].params = Object.assign({}, p);
            if (orient) fileQueue[i].orientation = orient;
            count++;
        }
    });
    if (!count) { toast(t('请先勾选要应用的文件'), 'err'); return; }
    toast(`${t('已对')} ${count} ${t('个文件应用批处理参数')}` + (orient ? t('（含朝向）') : ''), 'ok');
    renderFileList();
    requestPreview();
}

// 文件搜索：跳转下一个/上一个匹配项并选中
let _searchIdx = 0;
function jumpToFile(dir) {
    const q = document.getElementById('file_search').value.trim().toLowerCase();
    if (!q) { toast(t('请输入文件名关键字'), 'err'); return; }
    const names = fileQueue.map(f => f.name.toLowerCase());
    if (!names.some(n => n.includes(q))) { toast(t('没有匹配的文件'), 'err'); return; }
    const n = fileQueue.length;
    let idx = _searchIdx;
    const total = names.filter(nn => nn.includes(q)).length;
    for (let k = 0; k < n; k++) {
        idx = (idx + dir + n) % n;
        if (names[idx].includes(q)) {
            _searchIdx = idx;
            selectFile(idx);
            const row = document.querySelectorAll('.file-item')[idx];
            if (row) {
                row.scrollIntoView({block: 'nearest'});
                row.style.borderColor = '#d29922';
                setTimeout(() => { row.style.borderColor = ''; }, 1200);
            }
            const rank = names.slice(0, idx + 1).filter(nn => nn.includes(q)).length;
            toast(`${t('匹配')} ${rank}/${total}：${fileQueue[idx].name}`, 'ok');
            return;
        }
    }
}

// 顶部按钮展开面板（记忆&配置 / 日志），同时只展开一个
function toggleTopPanel(name) {
    const map = {mem: 'top_mem_panel', log: 'top_log_panel'};
    for (const k in map) {
        const p = document.getElementById(map[k]);
        if (k === name) p.style.display = (p.style.display === 'none') ? 'block' : 'none';
        else p.style.display = 'none';
    }
    if (name === 'log' && document.getElementById('top_log_panel').style.display === 'block') pollLogs();
}

// 拖动列表底部手柄调整高度
(function () {
    const h = document.getElementById('filelist_resize');
    h.addEventListener('mousedown', function (e) {
        e.preventDefault();
        const fl = document.getElementById('filelist');
        const startY = e.clientY, startH = fl.offsetHeight;
        fl.classList.remove('collapsed');
        function mm(ev) { fl.style.maxHeight = Math.max(60, startH + ev.clientY - startY) + 'px'; }
        function mu() { document.removeEventListener('mousemove', mm); document.removeEventListener('mouseup', mu); }
        document.addEventListener('mousemove', mm);
        document.addEventListener('mouseup', mu);
    });
})();

// 行内参数摘要小字：显示该文件实际生效参数
function paramSummary(f) {
    const c = effRunCfg(f);
    return `${c.thickness}mm · ${t('外扩')}${c.outward}mm · ${c.fill_holes ? t('填充孔') : t('不填充')} · ${c.mode === 'hull' ? t('凸包') : t('边缘')}${c.add_film ? '' : ' · ' + t('仅转换')}`;
}

// 单文件参数：行内下拉面板（改参即时生效，预览实时更新）
function toggleParamPanel(idx) {
    if (_openParamIdx === idx) { closeParamPanel(); return; }
    closeParamPanel();
    _openParamIdx = idx;
    const f = fileQueue[idx];
    if (!f) return;
    const c = effRunCfg(f);
    const rows = document.querySelectorAll('.file-item');
    const div = document.createElement('div');
    div.id = 'open_param_panel';
    div.className = 'pm-inline';
    div.onclick = function(e) { e.stopPropagation(); };
    div.innerHTML = `
      <div class="row">
        <label>${t('朝向')}</label>
        <select id="fp_orientation" style="width:auto" onchange="liveFileParam()">
          <option value="">${t('默认朝向')}</option>
          <option value="original">${t('原始朝向')}</option>
          <option value="flip_180">${t('翻转180°')}</option>
          <option value="rot_x_90">${t('绕X 90°')}</option>
          <option value="rot_x_-90">${t('绕X -90°')}</option>
          <option value="rot_y_90">${t('绕Y 90°')}</option>
          <option value="rot_y_-90">${t('绕Y -90°')}</option>
        </select>
      </div>
      <div class="row"><label class="check"><input type="checkbox" id="fp_add_film" ${c.add_film ? 'checked' : ''} onchange="toggleFpFilm();liveFileParam()">${t('生成附着膜')}</label></div>
      <div class="sub-params" id="fp_film_params" style="${c.add_film ? '' : 'display:none'}">
        <div class="sub-label">${t('薄膜参数')}</div>
        <div class="row">
          <span class="pgroup">
            <label>${t('厚度')}</label><input type="number" id="fp_thickness" style="width:64px" step="0.05" min="0.05" max="5" value="${c.thickness}" onchange="liveFileParam()">
          </span>
          <span class="pgroup">
            <label>${t('外扩')}</label><input type="number" id="fp_outward" style="width:64px" step="1" min="0" max="50" value="${c.outward}" onchange="liveFileParam()">
          </span>
        </div>
        <div class="row radio">
          <label>${t('轮廓模式')}</label>
          <label><input type="radio" name="fp_mode" value="hull" ${c.mode === 'hull' ? 'checked' : ''} onchange="liveFileParam()">${t('凸包全覆盖')}</label>
          <label><input type="radio" name="fp_mode" value="edge" ${c.mode === 'edge' ? 'checked' : ''} onchange="liveFileParam()">${t('沿边缘外扩')}</label>
        </div>
        <div class="row">
          <label class="check"><input type="checkbox" id="fp_fill_holes" ${c.fill_holes ? 'checked' : ''} onchange="toggleFpFillHoles();liveFileParam()">${t('填充孔洞')}</label>
          <label class="check"><input type="checkbox" id="fp_boolean_union" ${c.boolean_union ? 'checked' : ''} onchange="liveFileParam()">${t('布尔并集')}</label>
        </div>
        <div class="sub-params" id="fp_skip_params" style="${c.fill_holes ? '' : 'display:none'}">
          <div class="row">
            <span class="pgroup">
              <label class="check"><input type="checkbox" id="fp_skip_small_en" ${c.skip_small > 0 ? 'checked' : ''} onchange="liveFileParam()">${t('跳过小孔 &lt;')}</label>
              <input type="number" id="fp_skip_small" value="${c.skip_small || 2}" step="0.5" min="0" style="width:60px" onchange="liveFileParam()">
              <span style="color:#484f58;font-size:11px">mm²</span>
            </span>
            <span class="pgroup">
              <label class="check"><input type="checkbox" id="fp_skip_large_en" ${c.skip_large > 0 ? 'checked' : ''} onchange="liveFileParam()">${t('跳过大孔 &gt;')}</label>
              <input type="number" id="fp_skip_large" value="${c.skip_large || 0}" step="10" min="0" style="width:60px" onchange="liveFileParam()">
              <span style="color:#484f58;font-size:11px">mm²</span>
            </span>
          </div>
        </div>
      </div>
      <div class="row">
        <label>${t('输出目录')}</label>
        <input type="text" id="fp_outdir" value="${(f.params && f.params.output_dir) || ''}" placeholder="${t('留空 = 用左侧批处理目录')}" style="flex:1" onchange="liveFileParam()">
        <button class="btn secondary" onclick="openFolderModal('fp_outdir')">${t('浏览...')}</button>
      </div>
      <div class="row">
        <label>${t('输出格式')}</label>
        <select id="fp_outfmt" style="width:auto" onchange="liveFileParam()">
          <option value="">${t('跟随批处理')}</option>
          <option value="stl">STL</option>
          <option value="3mf">3MF</option>
          <option value="obj">OBJ</option>
          <option value="ply">PLY</option>
          <option value="gltf">GLTF</option>
          <option value="off">OFF</option>
          <option value="dae">DAE</option>
        </select>
      </div>
      <div class="row">
        <label>${t('文件名格式')}</label>
        <input type="text" id="fp_name_tmpl" value="${(f.params && f.params.out_name_fmt) || ''}" placeholder="${t('留空 = 原名_filled.扩展名；或点右侧按钮拼图拼接')}" style="flex:1" oninput="fpnmPreview()" onchange="liveFileParam()">
      <button class="btn secondary" id="fpnm_toggle_btn" onclick="toggleFpNameBuilder()">🧩 ${t('拼名称')}</button>

      </div>
      <div id="fp_name_builder" style="display:none;background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:10px 12px;margin:-2px 0 10px">
        <div style="font-size:12px;color:#8b949e;margin-bottom:6px">${t('点下面的词块往右拼，拼成你想要的文件名格式：')}</div>
        <div style="margin-bottom:6px"><span style="font-size:12px;color:#58a6ff;margin-right:6px">${t('名称')}</span><span class="nm-chips" id="fpnm_g1"></span></div>
        <div style="margin-bottom:6px"><span style="font-size:12px;color:#58a6ff;margin-right:6px">${t('参数')}</span><span class="nm-chips" id="fpnm_g2"></span></div>
        <div style="margin-bottom:8px"><span style="font-size:12px;color:#58a6ff;margin-right:6px">${t('符号')}</span><span class="nm-chips" id="fpnm_g3"></span></div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <button class="btn secondary" style="padding:3px 12px;font-size:12px" onclick="fpnmUndo()">${t('撤销')}</button>
          <button class="btn secondary" style="padding:3px 12px;font-size:12px" onclick="fpnmClear()">${t('清空')}</button>
          <span id="fpnm_preview" style="font-size:12px;color:#3fb68b;font-family:Consolas,monospace"></span>
        </div>
      </div>
      <div class="pm-btns">
        <button class="btn secondary" onclick="resetFileParams(${idx})">${t('恢复批处理参数值')}</button>
        <button class="btn secondary" onclick="closeParamPanel()">${t('收起')}</button>
      </div>`;
    rows[idx].after(div);
    document.getElementById('fp_orientation').value = f.orientation || '';
    document.getElementById('fp_outfmt').value = (f.params && f.params.output_fmt) || '';
    initFpNameBuilder();
    fpnmPreview();
    // 展开后容器撑高到"刚好包含该文件行+自定义面板"（仅此一个文件行，该行滚到顶部），折叠时恢复原大小
    const fl = document.getElementById('filelist');
    if (fl) {
        if (_paramMaxHSaved === null) {
            _paramMaxHSaved = fl.style.maxHeight || getComputedStyle(fl).maxHeight;
            _paramScrollSaved = fl.scrollTop;
        }
        requestAnimationFrame(() => {
            const flR = fl.getBoundingClientRect();
            const rowR = rows[idx].getBoundingClientRect();
            fl.scrollTop += (rowR.top - flR.top);  // 该文件行滚到容器顶部，其他行滚出可视区
            fl.style.maxHeight = (rowR.height + div.offsetHeight + 14) + 'px';
            div.scrollIntoView({block: 'nearest'});
        });
    }
}

function closeParamPanel() {
    const p = document.getElementById('open_param_panel');
    if (p) p.remove();
    _openParamIdx = -1;
    // 折叠后恢复展开前的容器高度与滚动位置
    if (_paramMaxHSaved !== null) {
        const fl = document.getElementById('filelist');
        if (fl) {
            fl.style.maxHeight = _paramMaxHSaved;
            fl.scrollTop = _paramScrollSaved;
        }
        _paramMaxHSaved = null;
        _paramScrollSaved = null;
    }
}

// 行内下拉改参 → 即时写入 f.params 并重算预览（不重建列表，避免丢焦点）
function liveFileParam() {
    const f = fileQueue[_openParamIdx];
    if (!f) return;
    f.orientation = document.getElementById('fp_orientation').value;
    f.params = {
        add_film: document.getElementById('fp_add_film').checked,
        thickness: parseFloat(document.getElementById('fp_thickness').value) || 0.1,
        outward: parseFloat(document.getElementById('fp_outward').value) || 7,
        mode: (document.querySelector('input[name=fp_mode]:checked') || {}).value || 'hull',
        fill_holes: document.getElementById('fp_fill_holes').checked,
        boolean_union: document.getElementById('fp_boolean_union').checked,
        skip_small_en: document.getElementById('fp_skip_small_en').checked,
        skip_small: parseFloat(document.getElementById('fp_skip_small').value) || 0,
        skip_large_en: document.getElementById('fp_skip_large_en').checked,
        skip_large: parseFloat(document.getElementById('fp_skip_large').value) || 0,
        output_dir: document.getElementById('fp_outdir').value.trim(),
        output_fmt: document.getElementById('fp_outfmt').value || document.getElementById('outfmt').value,
        out_name_fmt: document.getElementById('fp_name_tmpl').value.trim(),
    };
    // 只更新该行的摘要与齿轮状态
    const row = document.querySelectorAll('.file-item')[_openParamIdx];
    if (row) {
        const sum = row.querySelector('.pm-sum');
        if (sum) sum.textContent = paramSummary(f);
        const gear = row.querySelector('.pm-gear');
        if (gear) gear.classList.add('on');
    }
    requestPreview();
}

function resetFileParams(idx) {
    const f = fileQueue[idx];
    if (f) f.params = null;
    closeParamPanel();
    renderFileList();
    requestPreview();
}

function selectFile(idx, e) {
    if (e) e.stopPropagation();
    selectedFileIdx = idx;
    renderLogPanel();  // 切换标签页时刷新日志视图
    const f = fileQueue[idx];
    // 更新高亮
    document.querySelectorAll('.file-item').forEach((el, i) => {
        el.style.borderColor = (i === idx) ? '#58a6ff' : '';
        el.style.background = (i === idx) ? '#0d1b2a' : '';
    });
    // v1.2.1 修复：标签页高亮跟随当前选中文件
    document.querySelectorAll('#file_tabs > .file-tab').forEach((el, i) => {
        el.classList.toggle('active', i === idx);
    });
    // 显示模型信息：有缓存秒显，无缓存则请求
    if (f && f.info) {
        displayModelInfo(f.info);
    } else if (f && f.serverPath) {
        displayModelInfo(null);
        fetchModelInfo(f);
    }
    // 截面预览：命中缓存秒显，否则请求后端（已定制文件按其自定义参数取缓存键）
    if (f && f.serverPath) {
        const cfg = effRunCfg(f);
        const orient = f.orientation || 'original';
        const key = previewKey(f, cfg, orient);
        if (_previewCache[key]) {
            if (previewAbort) previewAbort.abort();  // 中止在途请求，防止旧响应覆盖缓存预览
            _lastPreview = _previewCache[key];
            renderPreviewSVG(_lastPreview.section, _lastPreview.film_area, _lastPreview.bed_warning, _lastPreview.film_bounds, _lastPreview.model_area, _lastPreview.layer, _lastPreview.thickness);
            updateParamHint(f);
            return;
        }
    }
    requestPreview();
}

function fmtSize(bytes) {
    // 文件大小自适应单位：B / KB / MB / GB / TB
    if (bytes == null) return '';
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    let s = bytes, i = 0;
    while (s >= 1024 && i < units.length - 1) { s /= 1024; i++; }
    return (i === 0 ? s : s.toFixed(1)) + ' ' + units[i];
}

function renderFileList() {
    closeParamPanel();
    const el = document.getElementById('filelist');
    const hasFiles = fileQueue.length > 0;
    // 有文件时显示搜索栏、拖动条、折叠按钮，无文件时隐藏
    document.getElementById('file_search_bar').style.display = hasFiles ? 'flex' : 'none';
    document.getElementById('filelist_resize').style.display = hasFiles ? '' : 'none';
    document.getElementById('collapse_bar2').style.display = hasFiles ? '' : 'none';
    document.getElementById('file_count').textContent = hasFiles ? `(${fileQueue.length} ${t('个文件')})` : '';
    // 渲染文件标签页（点击切换当前文件）
    const tabs = document.getElementById('file_tabs');
    tabs.style.display = hasFiles ? 'flex' : 'none';
    tabs.innerHTML = fileQueue.map((f, i) => {
        const active = (i === selectedFileIdx);
        return `<div class="file-tab${active ? ' active' : ''}" onclick="selectFile(${i}, event)"><span class="ft-name">${esc(f.name)}</span><span class="ft-x" onclick="removeFile(${i});event.stopPropagation()" title="${t('移除')}">×</span></div>`;
    }).join('');
    // 渲染文件列表
    el.innerHTML = fileQueue.map((f, i) => {
        const ready = !!f.serverPath;
        const stateColor = ready ? '' : (f.tooLarge ? '#f85149' : '#d29922');
        const stateText = ready ? t('已就绪') : (f.tooLarge ? t('超过 2 GiB 上限，未上传') : t('未就绪（上传中）'));
        const isSelected = (i === selectedFileIdx);
        const sizeText = f.size ? (f.size > 1048576 ? (f.size/1048576).toFixed(1)+' MB' : Math.round(f.size/1024)+' KB') : '';
        const gearBtn = `<span class="pm-gear${f.params ? ' on' : ''}" onclick="toggleParamPanel(${i});event.stopPropagation()" title="${t('单独设置该文件参数')}">⚙</span>`;
        const sumText = ready ? paramSummary(f) : '';
        return `<div class="file-item" onclick="selectFile(${i}, event)" style="cursor:pointer${isSelected ? ';border-color:#58a6ff;background:#0d1b2a' : ''}">
            <input type="checkbox" class="file-check"${f.checked !== false ? ' checked' : ''} onclick="event.stopPropagation()" onchange="fileQueue[${i}].checked=this.checked" title="${t('勾选要参与处理的文件')}">
            <span class="name" style="color:${stateColor}" title="${esc(f.name)}（${stateText}）">${esc(f.name)}</span>
            <span class="pm-sum" title="${t('该文件当前生效参数')}">${sumText}</span>
            <span class="size" title="${t('文件大小')}">${sizeText}</span>
            ${gearBtn}
            <span class="rm" onclick="removeFile(${i});event.stopPropagation()" title="${t('从队列移除该文件')}">×</span>
        </div>`;
    }).join('');
}

let previewAbort = null;

async function requestPreview() {
    // 取消之前的请求
    if (previewAbort) previewAbort.abort();
    const ready = fileQueue.filter(f => f.serverPath);
    if (!ready.length) return;
    const f = (selectedFileIdx >= 0 && fileQueue[selectedFileIdx]) ? fileQueue[selectedFileIdx] : ready[0];
    const orient = f.orientation || 'original';
    const cfg = effRunCfg(f);  // 已定制文件按其自定义参数预览
    updateParamHint(f);

    // 显示进度条
    document.getElementById('section_progress').style.display = '';
    document.getElementById('section_svg').innerHTML = '<span style="color:#484f58;font-size:13px">' + t('计算中...') + '</span>';

    previewAbort = new AbortController();
    try {
        const r = await fetch('/api/preview_section', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ input: f.serverPath, orientation: orient, thickness: cfg.thickness, outward: cfg.outward, fill_holes: cfg.fill_holes, mode: cfg.mode, skip_small: cfg.skip_small, skip_large: cfg.skip_large, bed_w: parseFloat(document.getElementById('bed_w').value) || 0, bed_d: parseFloat(document.getElementById('bed_d').value) || 0 }),
            signal: previewAbort.signal
        });
        const d = await r.json();
        document.getElementById('section_progress').style.display = 'none';
        if (d.error) {
            document.getElementById('section_svg').innerHTML = '<span style="color:#f85149;font-size:13px">' + esc(d.error) + '</span>';
            return;
        }
        _lastPreview = { section: d.section, film_area: d.film_area, bed_warning: d.bed_warning, film_bounds: d.film_bounds, model_area: d.model_area, layer: d.layer, thickness: cfg.thickness };
        _previewCache[previewKey(f, cfg, orient)] = _lastPreview;
        renderPreviewSVG(d.section, d.film_area, d.bed_warning, d.film_bounds, d.model_area, d.layer, cfg.thickness);
    } catch (e) {
        if (e.name !== 'AbortError') {
            document.getElementById('section_progress').style.display = 'none';
            document.getElementById('section_svg').innerHTML = '<span style="color:#f85149;font-size:13px">' + t('请求失败') + (netHint(e) ? t('：本地服务可能未运行，请重新双击 run.bat 后刷新') : '') + '</span>';
        }
    }
}

// 图例图层显隐状态（跨预览重绘保持）
let _layerVisible = { film: true, holes: true, projection: true, exterior: true };
function toggleLayer(name, on) {
    _layerVisible[name] = !!on;
    // 同步主预览与放大层中的同名图层
    document.querySelectorAll('.ff-layer').forEach(g => {
        if (g.getAttribute('data-layer') === name) g.style.display = on ? '' : 'none';
    });
}

function renderPreviewSVG(data, filmArea, bedWarning, filmBounds, modelArea, layerH, filmThickness) {
    const el = document.getElementById('section_svg');
    // 防御：服务端异常导致 section 缺失时，给出可读错误而非 JS 崩溃
    if (!data || !Array.isArray(data.model_projection) || !Array.isArray(data.film_regions)) {
        el.innerHTML = '';
        const pe = document.getElementById('preview_error');
        if (pe) { pe.textContent = t('预览数据缺失：模型加载失败（可能是伴生文件缺失或格式损坏），请查看详情'); pe.classList.add('show'); }
        return;
    }
    // 截面标高图例（UI③）：平台 0 / 切片取位高度 / 膜顶标高（后端 preview_section 给出）
    const elv = document.getElementById('elevation_legend');
    if (elv) {
        if (data.elevation) {
            document.getElementById('elev_slice').textContent = data.elevation.slice_z;
            document.getElementById('elev_top').textContent = data.elevation.film_top_z;
            elv.style.display = 'block';
        } else {
            elv.style.display = 'none';
        }
    }
    let allX = [], allY = [];
    const collect = (rings) => rings.forEach(r => r.forEach(p => { allX.push(p[0]); allY.push(p[1]); }));
    data.model_projection.forEach(region => collect(region));
    collect(data.model_exterior); collect(data.holes);
    data.film_regions.forEach(region => collect(region));
    if (!allX.length) return;
    const pad = 5;
    const minX = Math.min(...allX) - pad, maxX = Math.max(...allX) + pad;
    const minY = Math.min(...allY) - pad, maxY = Math.max(...allY) + pad;
    const w = maxX - minX, h = maxY - minY;
    const toSvg = (pts) => pts.map(p => `${(p[0]-minX).toFixed(1)},${(p[1]-minY).toFixed(1)}`).join(' ');
    const toPath = (rings) => rings.map(r => 'M' + r.map(p => `${(p[0]-minX).toFixed(1)} ${(p[1]-minY).toFixed(1)}`).join('L') + 'Z').join('');
    let svg = `<svg viewBox="0 0 ${w.toFixed(1)} ${h.toFixed(1)}" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;min-height:200px">`;
    // 四个独立图层（各 60% 透明度，半透明叠加互不遮挡），图例勾选控制显隐（_layerVisible）。
    // 绘制顺序（底→顶）：薄膜 > 孔洞 > 投影 > 底层截面
    const lyr = (name, inner) => `<g class="ff-layer" data-layer="${name}" opacity="0.6"${_layerVisible[name] ? '' : ' style="display:none"'}>${inner}</g>`;
    // vector-effect="non-scaling-stroke"：描边宽度恒为屏幕像素，不随 viewBox 缩放。
    // 小尺寸/归一化单位模型（如 0.15mm 的模型）视图框仅 ~24mm，1 用户单位≈37px，
    // 固定 stroke-width 会把薄膜描成粗绿圈造成「圆环」错觉。
    // 绘制顺序（底→顶）：薄膜 > 孔洞 > 投影 > 底层截面。膜垫底，蓝色截面置顶清晰可读。
    let filmS = '';
    data.film_regions.forEach(region => {
        filmS += `<path d="${toPath(region)}" fill="#1f4b40" fill-rule="evenodd" stroke="#3fb68b" stroke-width="1" vector-effect="non-scaling-stroke"/>`;
    });
    svg += lyr('film', filmS);
    let holesS = '';
    data.holes.forEach(ring => {
        holesS += `<polygon points="${toSvg(ring)}" fill="#423365" stroke="#a371f7" stroke-width="0.6" vector-effect="non-scaling-stroke"/>`;
    });
    svg += lyr('holes', holesS);
    let projS = '';
    data.model_projection.forEach(region => {
        projS += `<path d="${toPath(region)}" fill="#274568" fill-rule="evenodd" stroke="#58a6ff" stroke-width="0.8" vector-effect="non-scaling-stroke"/>`;
    });
    svg += lyr('projection', projS);
    // 模型底层截面 = 底面接触实体切片（manifold 水平切片，孔洞真实留空，
    // 外环 CCW/孔 CW 绕向 + nonzero 填充；多部件重叠处按并集填充）
    let extS = '';
    if (data.model_exterior && data.model_exterior.length) {
        extS = `<path d="${toPath(data.model_exterior)}" fill="#1e3a5c" fill-rule="nonzero" stroke="#58a6ff" stroke-width="1.2" vector-effect="non-scaling-stroke"/>`;
    }
    svg += lyr('exterior', extS);
    svg += '</svg>';
    // 首层面积统计 + 薄膜占比/增量 + 薄膜耗材（层高由切片软件决定，此处不估算模型克重）
    let extra = '';
    const thickness = filmThickness || parseFloat(document.getElementById('thickness').value) || 0.1;
    const matLabel = getMatLabel();
    const density = getDensity();
    modelArea = modelArea || 0;
    if (filmArea > 0 || modelArea > 0) {
        const total = modelArea + filmArea;
        const pctTotal = total > 0 ? filmArea / total * 100 : 0;
        const gFilm = filmArea * thickness * density / 1000;
        // 面积自适应精度：归一化单位模型面积 <1mm² 时保留 3 位小数，避免抹零
        const fmtA = (v) => v < 1 ? v.toFixed(3) : v.toFixed(0);
        extra += `<div style="margin-top:4px;font-size:12px;color:#8b949e">${t('首层总面积：')}${fmtA(total)} mm²${t('（模型 ')}${fmtA(modelArea)} + ${t('薄膜 ')}${fmtA(filmArea)}${t('）')}</div>`;
        if (modelArea < 1e-3) {
            extra += `<div style="margin-top:2px;font-size:12px;color:#58a6ff">${t('薄膜占比：')}${pctTotal.toFixed(1)}${t('%（模型面积极小，占比无参考意义）')}</div>`;
        } else {
            const pctModel = filmArea / modelArea * 100;
            extra += `<div style="margin-top:2px;font-size:12px;color:#58a6ff">${t('薄膜占比：')}${pctTotal.toFixed(1)}${t('%（相当于模型面积的 +')}${pctModel >= 100000 ? pctModel.toFixed(0) : pctModel.toFixed(1)}${t('%）')}</div>`;
        }
        extra += `<div style="margin-top:2px;font-size:12px;color:#3fb68b">${t('薄膜耗材：')}${gFilm.toFixed(1)} ${t('g（按膜厚 ')}${thickness} ${t('mm，')}${matLabel}）</div>`;
        if (modelArea < 1 && filmArea > 0) {
            extra += `<div style="margin-top:2px;font-size:12px;color:#d29922">${t('⚠ 模型投影面积极小（')}${modelArea.toFixed(3)} ${t('mm²），模型单位可能不是 mm：外扩等参数为绝对毫米值，相对此模型过大，建议缩放模型后再处理')}</div>`;
        }
    }
    if (bedWarning) {
        extra += `<div style="margin-top:4px;font-size:12px;color:#f85149">⚠ ${bedWarning}</div>`;
    } else if (filmBounds) {
        extra += `<div style="margin-top:4px;font-size:12px;color:#8b949e">${t('覆膜总尺寸：')}${filmBounds[0].toFixed(1)} × ${filmBounds[1].toFixed(1)} mm</div>`;
    }
    el.innerHTML = svg;
    document.getElementById('section_extra').innerHTML = extra;
}

// 首层预览放大查看：缩放 + 拖拽平移
let _zoom = { s: 1, x: 0, y: 0, dragging: false, lx: 0, ly: 0 };
function openZoom() {
    const svg = document.getElementById('section_svg').querySelector('svg');
    if (!svg) { toast(t('请先生成首层预览'), 'err'); return; }
    _zoom = { s: 1, x: 0, y: 0, dragging: false, lx: 0, ly: 0 };
    document.getElementById('zoom_svg').innerHTML = svg.outerHTML;
    document.getElementById('zoom_overlay').style.display = 'flex';
    applyZoom();
}
function closeZoom() { document.getElementById('zoom_overlay').style.display = 'none'; }
function applyZoom() {
    const el = document.getElementById('zoom_svg');
    el.style.transform = `translate(${_zoom.x}px, ${_zoom.y}px) scale(${_zoom.s})`;
}
function zoomStep(f) { _zoom.s = Math.min(10, Math.max(0.3, _zoom.s * f)); applyZoom(); }
function zoomReset() { _zoom.s = 1; _zoom.x = 0; _zoom.y = 0; applyZoom(); }
function zoomWheel(e) { zoomStep(e.deltaY < 0 ? 1.1 : 0.9); }
function zoomStart(e) { _zoom.dragging = true; _zoom.lx = e.clientX; _zoom.ly = e.clientY; e.preventDefault(); }
document.addEventListener('mousemove', e => {
    if (_zoom.dragging) {
        _zoom.x += e.clientX - _zoom.lx; _zoom.y += e.clientY - _zoom.ly;
        _zoom.lx = e.clientX; _zoom.ly = e.clientY;
        applyZoom();
    }
});
document.addEventListener('mouseup', () => { _zoom.dragging = false; });

// 耗材密度表（g/cm³），用于重量预估
const MATERIALS = { PLA: 1.24, ABS: 1.04, PETG: 1.27, TPU: 1.21, PA: 1.14, PC: 1.20, PP: 0.90 };

function getDensity() {
    // 当前选中耗材的密度（g/cm³），自定义时读取输入框
    const mat = document.getElementById('material_sel').value;
    if (mat === 'CUSTOM') {
        const d = parseFloat(document.getElementById('custom_density').value);
        return (isNaN(d) || d <= 0) ? 1.24 : d;
    }
    return MATERIALS[mat] || 1.24;
}

function getMatLabel() {
    const mat = document.getElementById('material_sel').value;
    return mat === 'CUSTOM' ? `${t('自定义')} ${getDensity().toFixed(2)}` : mat;
}

// 缓存最近一次预览数据，切换耗材时无需重新请求即可刷新预估
let _lastPreview = null;

// 预览缓存：以"文件+参数"为键，切换文件再切回时命中缓存秒显
const _previewCache = {};
function previewKey(f, cfg, orient) {
    return [f.serverPath, orient, cfg.thickness, cfg.outward, cfg.fill_holes, cfg.mode, cfg.skip_small, cfg.skip_large,
            parseFloat(document.getElementById('bed_w').value) || 0, parseFloat(document.getElementById('bed_d').value) || 0].join('|');
}

function displayModelInfo(info) {
    const el = document.getElementById('modelinfo');
    if (!info) {
        el.innerHTML = '<span style="color:#484f58">' + t('加载中...') + '</span>';
        return;
    }
    const matLabel = getMatLabel();
    const density = getDensity();
    let html = `<b>${esc(info.name)}</b><br>
        ${t('尺寸：')}${info.extents[0]} × ${info.extents[1]} × ${info.extents[2]} mm<br>
        ${t('表面积：')}${info.area_cm2} cm²`;
    if (info.volume_cm3 !== null) {
        html += `<br>${t('体积：')}${info.volume_cm3} cm³ &nbsp;|&nbsp; ${t('预估耗材：')}${(info.volume_cm3 * density).toFixed(1)} g (${matLabel})`;
    }
    html += `<br>${t('水密性：')}${info.watertight ? t('✓ 是') : t('✗ 否')}`;
    el.innerHTML = html;
}

function onMaterialChange() {
    // 自定义耗材时显示密度输入框
    const isCustom = document.getElementById('material_sel').value === 'CUSTOM';
    document.getElementById('custom_density_wrap').style.display = isCustom ? 'inline-flex' : 'none';
    // 切换耗材后即时重算重量预估（用缓存的模型信息，无需重新请求）
    const sf = (selectedFileIdx >= 0 && fileQueue[selectedFileIdx]) ? fileQueue[selectedFileIdx] : null;
    if (sf && sf.info) {
        displayModelInfo(sf.info);
    }
    // 首层预览的耗材预估联动刷新（用缓存的预览数据，无需重新请求）
    if (_lastPreview) renderPreviewSVG(_lastPreview.section, _lastPreview.film_area, _lastPreview.bed_warning, _lastPreview.film_bounds, _lastPreview.model_area, _lastPreview.layer, _lastPreview.thickness);
    // 记住选择（config_import 只更新已知键，material 已在默认配置中注册）
    fetch('/api/config_import', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ config: { material: document.getElementById('material_sel').value } })
    }).catch(() => {});
}

// ═══════════════════════════════════════════════════════════
// 参数收集
// ═══════════════════════════════════════════════════════════
function getCfg() {
    return {
        add_film: document.getElementById('add_film').checked,
        thickness: parseFloat(document.getElementById('thickness').value) || 0.1,
        outward: parseFloat(document.getElementById('outward').value) || 7,
        mode: (document.querySelector('input[name=mode]:checked') || {}).value || 'hull',
        fill_holes: document.getElementById('fill_holes').checked,
        boolean_union: document.getElementById('boolean_union').checked,
        skip_small: document.getElementById('skip_small_en').checked ? parseFloat(document.getElementById('skip_small').value) : 0,
        skip_large: document.getElementById('skip_large_en').checked ? parseFloat(document.getElementById('skip_large').value) : 0,
        orientation: (selectedFileIdx >= 0 && fileQueue[selectedFileIdx] && fileQueue[selectedFileIdx].orientation) || 'original',
        output_fmt: document.getElementById('outfmt').value,
        material: document.getElementById('material_sel').value,
        output_dir: document.getElementById('outdir').value.trim(),
        out_name_fmt: document.getElementById('outname_fmt').value.trim(),
        bed_w: parseFloat(document.getElementById('bed_w').value) || 0,
        bed_d: parseFloat(document.getElementById('bed_d').value) || 0,
        memory: document.getElementById('memory').checked,
        auto_open: document.getElementById('auto_open').checked,
    };
}

async function loadCfg() {
    // 第 66 轮：整函数兜底——fetch 失败/非 JSON/config 缺失/mode 无匹配单选框时
    // 明示「使用界面默认值」，不再静默失效或抛未捕获异常
    try {
        const r = await fetch('/api/config');
        if (!r.ok) throw new Error('HTTP ' + r.status);
        const d = await r.json();
        const c = d && d.config;
        if (!c) throw new Error('empty config');
        document.getElementById('thickness').value = c.thickness;
        document.getElementById('outward').value = c.outward;
        const modeRadio = document.querySelector(`input[name=mode][value="${c.mode}"]`);
        if (modeRadio) modeRadio.checked = true;
        document.getElementById('fill_holes').checked = c.fill_holes;
        document.getElementById('boolean_union').checked = c.boolean_union;
        document.getElementById('add_film').checked = c.add_film !== false;
        document.getElementById('add_film').dispatchEvent(new Event('change'));
        document.getElementById('memory').checked = c.memory;
        document.getElementById('auto_open').checked = c.auto_open;
        // orientation 现在从文件列表读取，不再全局设置
        if (c.output_fmt) document.getElementById('outfmt').value = c.output_fmt;
        if (c.material) document.getElementById('material_sel').value = c.material;
        document.getElementById('custom_density_wrap').style.display = document.getElementById('material_sel').value === 'CUSTOM' ? 'inline-flex' : 'none';
        if (c.skip_small > 0) { document.getElementById('skip_small_en').checked = true; document.getElementById('skip_small').value = c.skip_small; }
        if (c.skip_large > 0) { document.getElementById('skip_large_en').checked = true; document.getElementById('skip_large').value = c.skip_large; }
        if (c.output_dir) document.getElementById('outdir').value = c.output_dir;
        if (c.out_name_fmt) document.getElementById('outname_fmt').value = c.out_name_fmt;
        if (c.bed_w) document.getElementById('bed_w').value = c.bed_w;
        if (c.bed_d) document.getElementById('bed_d').value = c.bed_d;
        toggleFillHoles();
    } catch (e) {
        toast(t('设置加载失败，使用界面默认值') + netHint(e), 'err');
    }
}

// ═══════════════════════════════════════════════════════════
// 拼图式文件名编排
// ═══════════════════════════════════════════════════════════
const NM_GROUPS = [
    { id: 'nm_g1', chips: [
        [t('原名称'), '{stem}'], [t('原文件名'), '{name}'], [t('扩展名'), '{ext}'], [t('大写扩展名'), '{EXT}'],
    ]},
    { id: 'nm_g2', chips: [
        [t('厚度'), '{thickness}'], [t('外扩'), '{outward}'],
        [t('轮廓(凸包/沿边)'), '{mode}'], [t('孔洞(填/不填)'), '{holes}'],
    ]},
    { id: 'nm_g3', chips: [
        [t('下划线'), '_'], [t('短横线'), '-'], [t('点'), '.'],
    ]},
];
let nmStack = [];  // 记录每次追加的词块长度，供撤销用

function initNameBuilder() {
    for (const g of NM_GROUPS) {
        const box = document.getElementById(g.id);
        for (const [label, tok] of g.chips) {
            const s = document.createElement('span');
            s.className = 'nm-chip';
            s.textContent = label;
            s.onclick = () => nmAppend(tok);
            box.appendChild(s);
        }
    }
}

function toggleNameBuilder() {
    const p = document.getElementById('name_builder');
    const show = p.style.display === 'none';
    p.style.display = show ? 'block' : 'none';
    document.getElementById('nm_toggle_btn').style.borderColor = show ? '#58a6ff' : '';
    if (show) nmPreview();
}

function nmAppend(tok) {
    const el = document.getElementById('outname_fmt');
    el.value += tok;
    nmStack.push(tok.length);
    nmPreview();
    el.focus();
}

function nmUndo() {
    const el = document.getElementById('outname_fmt');
    const n = nmStack.pop();
    if (n) { el.value = el.value.slice(0, -n); nmPreview(); }
}

function nmClear() {
    document.getElementById('outname_fmt').value = '';
    nmStack = [];
    nmPreview();
}

// 实时预览：用当前表单参数 + 队列第一个文件名试渲染（与后端 render_out_name 同规则）
function nmPreview() {
    const p = document.getElementById('nm_preview');
    const tmpl = document.getElementById('outname_fmt').value.trim();
    const ext = document.getElementById('outfmt').value;
    if (!tmpl) { p.textContent = t('留空 = 原名_filled.') + ext; return; }
    let fname = (fileQueue && fileQueue.length) ? (fileQueue[0].name || '') : '';
    fname = fname.split(/[\\/]/).pop() || 'model.' + ext;
    const stem = fname.replace(/\.[^.]+$/, '');
    const map = {
        stem: stem, name: fname, ext: ext, EXT: ext.toUpperCase(),
        thickness: parseFloat(document.getElementById('thickness').value) || 0.1,
        outward: parseFloat(document.getElementById('outward').value) || 7,
        mode: ((document.querySelector('input[name=mode]:checked') || {}).value === 'hull') ? t('凸包') : t('沿边'),
        holes: document.getElementById('fill_holes').checked ? t('填孔') : t('不填孔'),
        union: document.getElementById('boolean_union').checked ? t('并集') : t('非并集'),
        material: document.getElementById('material_sel').value,
        film: document.getElementById('add_film').checked ? t('膜') : t('转换'),
    };
    let out = tmpl;
    for (const k of Object.keys(map)) out = out.split('{' + k + '}').join(String(map[k]));
    for (const ch of '\\/:*?"<>|') out = out.split(ch).join('_');
    out = out.trim().replace(/^\.+/, '');
    if (!out) out = stem + '_filled.' + ext;
    if (!out.includes('.')) out += '.' + ext;
    p.textContent = t('预览：') + out;
}

// ── 单文件面板的同款拼图（目标输入为 fp_name_tmpl，参数取该文件生效值）──
let fpnmStack = [];

function initFpNameBuilder() {
    fpnmStack = [];
    NM_GROUPS.forEach((g, i) => {
        const box = document.getElementById('fpnm_g' + (i + 1));
        if (!box) return;
        for (const [label, tok] of g.chips) {
            const s = document.createElement('span');
            s.className = 'nm-chip';
            s.textContent = label;
            s.onclick = () => fpnmAppend(tok);
            box.appendChild(s);
        }
    });
}

function toggleFpNameBuilder() {
    const p = document.getElementById('fp_name_builder');
    if (!p) return;
    const show = p.style.display === 'none';
    p.style.display = show ? 'block' : 'none';
    document.getElementById('fpnm_toggle_btn').style.borderColor = show ? '#58a6ff' : '';
    // 拼图面板展开/收起会改变自定义面板高度，同步撑开文件列表容器，避免词块被裁切遮挡
    const fl = document.getElementById('filelist');
    const panel = document.getElementById('open_param_panel');
    const row = document.querySelectorAll('.file-item')[_openParamIdx];
    if (fl && panel && row) {
        requestAnimationFrame(() => {
            const flR = fl.getBoundingClientRect();
            const rowR = row.getBoundingClientRect();
            fl.scrollTop += (rowR.top - flR.top);
            fl.style.maxHeight = (rowR.height + panel.offsetHeight + 14) + 'px';
            if (show) p.scrollIntoView({block: 'nearest'});
        });
    }
    if (show) fpnmPreview();
}

function fpnmAppend(tok) {
    const el = document.getElementById('fp_name_tmpl');
    el.value += tok;
    fpnmStack.push(tok.length);
    fpnmPreview();
    liveFileParam();
    el.focus();
}

function fpnmUndo() {
    const el = document.getElementById('fp_name_tmpl');
    const n = fpnmStack.pop();
    if (n) { el.value = el.value.slice(0, -n); fpnmPreview(); liveFileParam(); }
}

function fpnmClear() {
    document.getElementById('fp_name_tmpl').value = '';
    fpnmStack = [];
    fpnmPreview();
    liveFileParam();
}

function fpnmPreview() {
    const p = document.getElementById('fpnm_preview');
    const el = document.getElementById('fp_name_tmpl');
    if (!p || !el) return;
    const f = fileQueue[_openParamIdx];
    const tmpl = el.value.trim();
    const ext = document.getElementById('fp_outfmt').value || document.getElementById('outfmt').value;
    if (!tmpl) { p.textContent = t('留空 = 原名_filled.') + ext; return; }
    let fname = (f && f.name) ? (f.name.split(/[\\/]/).pop() || ('model.' + ext)) : ('model.' + ext);
    const stem = fname.replace(/\.[^.]+$/, '');
    const c = f ? effRunCfg(f) : { thickness: 0.1, outward: 7, mode: 'hull', fill_holes: true, boolean_union: true, add_film: true };
    const map = {
        stem: stem, name: fname, ext: ext, EXT: ext.toUpperCase(),
        thickness: c.thickness, outward: c.outward,
        mode: (c.mode === 'hull') ? t('凸包') : t('沿边'),
        holes: c.fill_holes ? t('填孔') : t('不填孔'),
        union: c.boolean_union ? t('并集') : t('非并集'),
        material: document.getElementById('material_sel').value,
        film: c.add_film ? t('膜') : t('转换'),
    };
    let out = tmpl;
    for (const k of Object.keys(map)) out = out.split('{' + k + '}').join(String(map[k]));
    for (const ch of '\\/:*?"<>|') out = out.split(ch).join('_');
    out = out.trim().replace(/^\.+/, '');
    if (!out) out = stem + '_filled.' + ext;
    if (!out.includes('.')) out += '.' + ext;
    p.textContent = t('预览：') + out;
}


// ═══════════════════════════════════════════════════════════
// 操作：生成 / 检测
// ═══════════════════════════════════════════════════════════
async function doRun() {
    // 只处理勾选的文件（复选框默认全勾）
    const checks = Array.from(document.querySelectorAll('.file-check'));
    const ready = fileQueue.filter((f, i) => f.serverPath && checks[i] && checks[i].checked);
    if (!fileQueue.some(f => f.serverPath)) { toast(t('请先选择文件'), 'err'); return; }
    if (!ready.length) { toast(t('请先勾选要处理的文件'), 'err'); return; }
    const outdir = document.getElementById('outdir').value.trim();
    if (!outdir) { toast(t('请指定输出目录'), 'err'); return; }
    const cfg = getCfg();
    let r, d;
    try {
        if (ready.length === 1) {
            // 单文件（含自定义参数覆盖）
            const f = ready[0];
            const fileCfg = effRunCfg(f);
            if (f.orientation) fileCfg.orientation = f.orientation;
            r = await fetch('/api/run', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ input: f.serverPath, output_dir: outdir, cfg: fileCfg })
            });
        } else {
            // 批量：每个文件携带自己的参数覆盖（无则为 null 跟随全局）
            const files = ready.map(f => ({ path: f.serverPath, orientation: f.orientation || cfg.orientation, params: f.params || null }));
            r = await fetch('/api/run_batch', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ files, output_dir: outdir, cfg })
            });
        }
        d = await r.json();
    } catch (e) {
        toast(t('无法提交任务:') + ' ' + e.message + netHint(e), 'err');
        return;
    }
    if (d.error) { toast(t('错误:') + ' ' + d.error, 'err'); return; }
    _wasBusy = true;  // 标记进行中：即使生成快于轮询间隔，结束时也能弹出结果通知
    setBusy(true);
    toast(ready.length === 1 ? t('开始生成') : `${t('批量处理')} ${ready.length} ${t('个文件')}`, 'ok');
}

function setBusy(b) {
    document.getElementById('btnRun').disabled = b;
    document.getElementById('progress').classList.toggle('active', b);
}

// ═══════════════════════════════════════════════════════════
// 配置导入导出
// ═══════════════════════════════════════════════════════════
function exportCfg() {
    const cfg = getCfg();
    const blob = new Blob([JSON.stringify(cfg, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'firstcoat_profile.json';
    a.click();
}

document.getElementById('importfile').onchange = function () {
    const f = this.files[0];
    if (!f) return;
    const reader = new FileReader();
    reader.onload = e => {
        try {
            const c = JSON.parse(e.target.result);
            const fields = ['thickness','outward','mode','fill_holes','boolean_union','skip_small','skip_large','orientation','output_fmt','material','output_dir','out_name_fmt','bed_w','bed_d','memory','auto_open'];
            // 直接保存到服务器
            fetch('/api/config_import', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ config: c })
            }).then(() => { loadCfg(); toast(t('配置已导入'), 'ok'); });
        } catch (err) { toast(t('导入失败:') + ' ' + err, 'err'); }
    };
    reader.readAsText(f);
};

// ═══════════════════════════════════════════════════════════
// 输出目录选择：默认页面内弹窗（主题统一、即时打开、可点选文件夹）；
// 弹窗内保留「使用系统对话框」入口（IFileOpenDialog，与导入同一 Windows 接口）
// ═══════════════════════════════════════════════════════════
let _fmCurrent = null;
let _fmParent = null;

function pickOutputDir() { openFolderModal('outdir'); }
// 折叠联动：不填充孔洞（环形膜）时跳过孔洞无意义；不生成覆膜时膜参数无意义
function toggleFillHoles() {
    const on = document.getElementById('fill_holes').checked;
    const sp = document.getElementById('skip_params');
    if (sp) sp.style.display = on ? '' : 'none';
    requestPreview();
}
function toggleFpFilm() {
    const on = document.getElementById('fp_add_film').checked;
    const fp = document.getElementById('fp_film_params');
    if (fp) fp.style.display = on ? '' : 'none';
}
function toggleFpFillHoles() {
    const on = document.getElementById('fp_fill_holes').checked;
    const sp = document.getElementById('fp_skip_params');
    if (sp) sp.style.display = on ? '' : 'none';
}

async function pickOutputDirSystem() {
    const cur = document.getElementById('outdir').value;
    try {
        const r = await fetch('/api/pick_folder', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ init_dir: cur })
        });
        const d = await r.json();
        if (d.path) {
            document.getElementById('outdir').value = d.path;
            localStorage.setItem('ff_last_outdir', d.path);
            closeFolderModal();
        }
        if (d.error) throw new Error(d.error);
        // 用户在对话框中取消，保持原值
    } catch (e) {
        const path = prompt(t('请输入输出目录路径：'), cur);
        if (path) document.getElementById('outdir').value = path;
    }
}

// ── Fluent UI 图标（微软 fluentui-system-icons 16px 高清矢量，内联无外部依赖）──
// 单色图标只存 path d，按上下文染色；彩色图标自带渐变 defs（与 Windows 资源管理器同源风格）
const FM_ICO_PATHS = {
    folder:    'M1 4.5C1 3.11929 2.11929 2 3.5 2H5.58579C5.98361 2 6.36514 2.15804 6.64645 2.43934L8 3.79289L5.93934 5.85355C5.84557 5.94732 5.71839 6 5.58579 6H1V4.5ZM1 7V11.5C1 12.8807 2.11929 14 3.5 14H12.5C13.8807 14 15 12.8807 15 11.5V6.5C15 5.11929 13.8807 4 12.5 4H9.20711L6.64645 6.56066C6.36514 6.84197 5.98361 7 5.58579 7H1Z',
    folderOpen:'M1 4.5V9.46652L1.99103 7.75C2.61625 6.6671 3.77169 6 5.02212 6L12.95 6C12.7184 4.85888 11.7095 4 10.5 4H7.20711L5.64645 2.43934C5.36514 2.15804 4.98361 2 4.58579 2H3.5C2.11929 2 1 3.11929 1 4.5ZM5.02212 7L12.9953 7C14.5349 7 15.4972 8.66667 14.7274 10L13.1425 12.7451C12.6959 13.5186 11.8706 13.9951 10.9774 13.9951H3.00422C1.46462 13.9951 0.502367 12.3285 1.27217 10.9951L2.85706 8.25C3.30364 7.4765 4.12896 7 5.02212 7Z',
    folderAdd: 'M1 4.5C1 3.11929 2.11929 2 3.5 2H5.58579C5.98361 2 6.36514 2.15804 6.64645 2.43934L8 3.79289L5.93934 5.85355C5.84557 5.94732 5.71839 6 5.58579 6H1V4.5ZM1 7V11.5C1 12.8807 2.11929 14 3.5 14H6.59971C6.21628 13.2499 6 12.4002 6 11.5C6 8.46243 8.46243 6 11.5 6C12.8296 6 14.0491 6.47182 15 7.25716V6.5C15 5.11929 13.8807 4 12.5 4H9.20711L6.64645 6.56066C6.36514 6.84197 5.98361 7 5.58579 7H1ZM16 11.5C16 13.9853 13.9853 16 11.5 16C9.01472 16 7 13.9853 7 11.5C7 9.01472 9.01472 7 11.5 7C13.9853 7 16 9.01472 16 11.5ZM12 9.5C12 9.22386 11.7761 9 11.5 9C11.2239 9 11 9.22386 11 9.5V11H9.5C9.22386 11 9 11.2239 9 11.5C9 11.7761 9.22386 12 9.5 12H11V13.5C11 13.7761 11.2239 14 11.5 14C11.7761 14 12 13.7761 12 13.5V12H13.5C13.7761 12 14 11.7761 14 11.5C14 11.2239 13.7761 11 13.5 11H12V9.5Z',
    desktop:   'M3.50098 2C2.67255 2 2.00098 2.67157 2.00098 3.5V10.4971C2.00098 11.3256 2.67255 11.9971 3.50098 11.9971H6.00012V13H4.49573C4.21959 13 3.99573 13.2239 3.99573 13.5C3.99573 13.7761 4.21959 14 4.49573 14H11.5001C11.7763 14 12.0001 13.7761 12.0001 13.5C12.0001 13.2239 11.7763 13 11.5001 13H10.0001V11.9971H12.501C13.3294 11.9971 14.001 11.3256 14.001 10.4971V3.5C14.001 2.67157 13.3294 2 12.501 2H3.50098ZM9.00012 11.9971V13H7.00012V11.9971H9.00012Z',
    music:     'M12 5.20951V10.2675C11.7058 10.0974 11.3643 9.99998 11 9.99998C9.89543 9.99998 9 10.8954 9 12C9 13.1045 9.89543 14 11 14C12.1046 14 13 13.1045 13 12V1.92568C13 1.37245 12.4519 0.986213 11.9309 1.17228L5.53093 3.458C5.21254 3.57171 5 3.8733 5 4.21139V11.2675C4.70583 11.0974 4.36429 11 4 11C2.89543 11 2 11.8954 2 13C2 14.1045 2.89543 15 4 15C5.10457 15 6 14.1045 6 13V7.35237L12 5.20951Z',
    harddrive: 'M12.5 8.00006C13.3284 8.00006 14 8.67163 14 9.50006V10.5018C13.9996 10.899 13.8416 11.2798 13.5607 11.5607C13.2794 11.842 12.8978 12.0001 12.5 12.0001H3.5C3.10218 12.0001 2.72064 11.842 2.43934 11.5607C2.15804 11.2794 2 10.8979 2 10.5001L2 9.50006C2.00033 8.67191 2.67177 8.00006 3.5 8.00006H12.5ZM13.5584 7.2345L11.885 3.72707V3.72007C11.7857 3.50319 11.6256 3.31976 11.4241 3.19198C11.2227 3.06419 10.9885 2.99753 10.75 3.00007H5.25C5.01163 2.99773 4.77769 3.06448 4.57645 3.19225C4.37521 3.32002 4.21528 3.50335 4.116 3.72007V3.72707L2.44179 7.23441C2.76315 7.08406 3.12177 7.00006 3.5 7.00006H12.5C12.8783 7.00006 13.237 7.08409 13.5584 7.2345ZM12 10.5001C12.2761 10.5001 12.5 10.2762 12.5 10.0001C12.5 9.72392 12.2761 9.50006 12 9.50006C11.7239 9.50006 11.5 9.72392 11.5 10.0001C11.5 10.2762 11.7239 10.5001 12 10.5001Z',
    arrowUp:   'M8.00001 14C7.58579 14 7.25001 13.6642 7.25001 13.25V4.46302L4.30894 7.75009C4.03274 8.05878 3.5586 8.08512 3.24991 7.80893C2.94122 7.53273 2.91488 7.05859 3.19108 6.7499L7.44107 1.9999C7.58335 1.84089 7.78663 1.75 8 1.75C8.21338 1.75 8.41666 1.84089 8.55894 1.9999L12.8089 6.7499C13.0851 7.05859 13.0588 7.53273 12.7501 7.80893C12.4414 8.08512 11.9673 8.05878 11.6911 7.75009L8.75001 4.46302V13.25C8.75001 13.6642 8.41422 14 8.00001 14Z',
    refresh:   'M3.5 8C3.5 5.51472 5.51472 3.5 8 3.5C9.33213 3.5 10.5296 4.07854 11.3543 5H9.75C9.33579 5 9 5.33579 9 5.75C9 6.16421 9.33579 6.5 9.75 6.5H12.75C13.1642 6.5 13.5 6.16421 13.5 5.75V2.75C13.5 2.33579 13.1642 2 12.75 2C12.3358 2 12 2.33579 12 2.75V3.52793C10.9389 2.57829 9.53718 2 8 2C4.68629 2 2 4.68629 2 8C2 11.3137 4.68629 14 8 14C11.0248 14 13.5257 11.7624 13.9399 8.85192C13.9982 8.44184 13.7131 8.0621 13.303 8.00374C12.8929 7.94538 12.5132 8.23052 12.4548 8.6406C12.1444 10.8222 10.2675 12.5 8 12.5C5.51472 12.5 3.5 10.4853 3.5 8Z',
    download:  'M3.5 13H12.5C12.9142 13 13.25 13.3358 13.25 13.75C13.25 14.1297 12.9678 14.4435 12.6018 14.4932L12.5 14.5H3.5C3.08579 14.5 2.75 14.1642 2.75 13.75C2.75 13.3703 3.03215 13.0565 3.39823 13.0068L3.5 13H12.5H3.5ZM7.89823 1.00685L8 1C8.3797 1 8.69349 1.28215 8.74315 1.64823L8.75 1.75V9.438L11.0052 7.18414C11.2715 6.91787 11.6881 6.89366 11.9817 7.11152L12.0659 7.18414C12.3321 7.4504 12.3563 7.86707 12.1385 8.16068L12.0659 8.2448L8.53033 11.7803C8.26406 12.0466 7.8474 12.0708 7.55379 11.8529L7.46967 11.7803L3.93414 8.2448C3.64124 7.9519 3.64124 7.47703 3.93414 7.18414C4.2004 6.91787 4.61707 6.89366 4.91068 7.11152L4.9948 7.18414L7.25 9.44V1.75C7.25 1.3703 7.53215 1.05651 7.89823 1.00685L8 1L7.89823 1.00685Z',
};
const FM_ICO_COLOR = {
    home: '<path d="M6 9H10V14H6V9Z" fill="url(#ffg_home0)"/><path d="M8.68701 2.27336C8.30151 1.90888 7.69849 1.90888 7.31299 2.27336L2.46948 6.85269C2.1698 7.13603 2 7.53025 2 7.94266V12.5119C2 13.3403 2.67157 14.0119 3.5 14.0119H5H6.5V10.0119C6.5 9.73579 6.72386 9.51193 7 9.51193H9C9.27614 9.51193 9.5 9.73579 9.5 10.0119V14.0119H11H12.5C13.3284 14.0119 14 13.3403 14 12.5119V7.94266C14 7.53025 13.8302 7.13603 13.5305 6.8527L8.68701 2.27336Z" fill="url(#ffg_home1)"/><path fill-rule="evenodd" clip-rule="evenodd" d="M8.00434 2.63569L13.7352 8.0456C14.0364 8.32994 14.511 8.31627 14.7954 8.01506C15.0797 7.71386 15.066 7.23918 14.7648 6.95484L8.86096 1.38156C8.37633 0.924068 7.61801 0.92725 7.13723 1.38879L1.2306 7.05916C0.931794 7.34601 0.922104 7.82079 1.20896 8.1196C1.49582 8.41841 1.97059 8.4281 2.2694 8.14124L8.00434 2.63569Z" fill="url(#ffg_home2)"/><defs><linearGradient id="ffg_home0" x1="8" y1="9" x2="4.7958" y2="14.6982" gradientUnits="userSpaceOnUse"><stop stop-color="#944600"/><stop offset="1" stop-color="#CD8E02"/></linearGradient><linearGradient id="ffg_home1" x1="3.14532" y1="1.41259" x2="14.9295" y2="10.9813" gradientUnits="userSpaceOnUse"><stop stop-color="#FFD394"/><stop offset="1" stop-color="#FFB357"/></linearGradient><linearGradient id="ffg_home2" x1="10.2622" y1="-0.695553" x2="6.94492" y2="7.89525" gradientUnits="userSpaceOnUse"><stop stop-color="#FF921F"/><stop offset="1" stop-color="#EB4824"/></linearGradient></defs>',
    page: '<path d="M8.00364 1L9.5 4.5L13 6L12.9916 13.5C12.9916 14.3284 12.32 15 11.4916 15H4.5C3.67157 15 3 14.3284 3 13.5V2.5C3 1.67157 3.67157 1 4.5 1H8.00364Z" fill="url(#ffg_page0)"/><path d="M8.00364 1L9.5 4.5L13 6L12.9916 13.5C12.9916 14.3284 12.32 15 11.4916 15H4.5C3.67157 15 3 14.3284 3 13.5V2.5C3 1.67157 3.67157 1 4.5 1H8.00364Z" fill="url(#ffg_page1)" fill-opacity="0.5"/><path d="M8 4.5V1L13 6H9.5C8.67157 6 8 5.32843 8 4.5Z" fill="url(#ffg_page2)"/><defs><linearGradient id="ffg_page0" x1="9.99409" y1="1" x2="11.2635" y2="12.7813" gradientUnits="userSpaceOnUse"><stop stop-color="#6CE0FF"/><stop offset="1" stop-color="#4894FE"/></linearGradient><radialGradient id="ffg_page1" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(13.4079 1.4375) rotate(130.372) scale(8.35524 4.87457)"><stop offset="0.362364" stop-color="#4A43CB"/><stop offset="1" stop-color="#4A43CB" stop-opacity="0"/></radialGradient><linearGradient id="ffg_page2" x1="10.4917" y1="3.08333" x2="9.24166" y2="5.16666" gradientUnits="userSpaceOnUse"><stop stop-color="#9FF0F9"/><stop offset="1" stop-color="#B3E0FF"/></linearGradient></defs>',
    photo: '<path d="M2 4.5C2 3.11929 3.11929 2 4.5 2H11.5C12.8807 2 14 3.11929 14 4.5V11.5C14 12.8807 12.8807 14 11.5 14H4.5C3.11929 14 2 12.8807 2 11.5V4.5Z" fill="url(#ffg_photo0)"/><path d="M13.5858 12.8787C13.1383 13.5544 12.3712 14 11.5 14H4.5C3.62884 14 2.86176 13.5544 2.41422 12.8787L6.79796 8.49499C7.46185 7.8311 8.53823 7.8311 9.20212 8.49499L13.5858 12.8787Z" fill="url(#ffg_photo1)"/><path d="M11.5002 5.50207C11.5002 6.0555 11.0516 6.50414 10.4982 6.50414C9.94474 6.50414 9.49609 6.0555 9.49609 5.50207C9.49609 4.94864 9.94474 4.5 10.4982 4.5C11.0516 4.5 11.5002 4.94864 11.5002 5.50207Z" fill="url(#ffg_photo2)"/><defs><radialGradient id="ffg_photo0" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(-2.71429 -4.75) rotate(51.6869) scale(33.182 30.1812)"><stop offset="0.337728" stop-color="#0FAFFF"/><stop offset="0.529425" stop-color="#367AF2"/></radialGradient><linearGradient id="ffg_photo1" x1="6.28571" y1="7.99707" x2="7.5721" y2="14.3471" gradientUnits="userSpaceOnUse"><stop stop-color="#B3E0FF"/><stop offset="1" stop-color="#8CD0FF"/></linearGradient><linearGradient id="ffg_photo2" x1="10.0973" y1="4.27732" x2="10.8295" y2="6.91314" gradientUnits="userSpaceOnUse"><stop stop-color="#FDFDFD"/><stop offset="1" stop-color="#B3E0FF"/></linearGradient></defs>',
    contact: '<path d="M11.5 8C12.3284 8 13 8.67157 13 9.5V10C13 11.9714 11.1405 14 8 14C4.85951 14 3 11.9714 3 10V9.5C3 8.67157 3.67157 8 4.5 8H11.5Z" fill="url(#ffg_contact0)"/><path d="M11.5 8C12.3284 8 13 8.67157 13 9.5V10C13 11.9714 11.1405 14 8 14C4.85951 14 3 11.9714 3 10V9.5C3 8.67157 3.67157 8 4.5 8H11.5Z" fill="url(#ffg_contact1)"/><path d="M8 1.5C9.51878 1.5 10.75 2.73122 10.75 4.25C10.75 5.76878 9.51878 7 8 7C6.48122 7 5.25 5.76878 5.25 4.25C5.25 2.73122 6.48122 1.5 8 1.5Z" fill="url(#ffg_contact2)"/><defs><linearGradient id="ffg_contact0" x1="5.37804" y1="8.79761" x2="7.61628" y2="14.7542" gradientUnits="userSpaceOnUse"><stop offset="0.125321" stop-color="#9C6CFE"/><stop offset="1" stop-color="#7A41DC"/></linearGradient><linearGradient id="ffg_contact1" x1="8" y1="7.28571" x2="11.1641" y2="17.1388" gradientUnits="userSpaceOnUse"><stop stop-color="#885EDB" stop-opacity="0"/><stop offset="1" stop-color="#E362F8"/></linearGradient><linearGradient id="ffg_contact2" x1="6.55792" y1="2.23115" x2="9.36093" y2="6.70691" gradientUnits="userSpaceOnUse"><stop offset="0.125321" stop-color="#9C6CFE"/><stop offset="1" stop-color="#7A41DC"/></linearGradient></defs>',
    video: '<path d="M13.1442 11.7886L7.34009 7.99999L13.1442 4.21143C13.9423 3.69042 15.0001 4.26313 15.0001 5.2163V10.7837C15.0001 11.7368 13.9423 12.3096 13.1442 11.7886Z" fill="url(#ffg_video0)"/><path d="M13.1442 11.7887L7.3396 8.00001L13.1442 4.21135C13.9424 3.69038 15.0001 4.26308 15.0001 5.21624V10.7838C15.0001 11.7369 13.9424 12.3096 13.1442 11.7887Z" fill="url(#ffg_video1)" fill-opacity="0.75"/><path d="M1 5.5C1 4.11929 2.09894 3 3.45455 3H7.54545C8.90106 3 10 4.11929 10 5.5V10.5C10 11.8807 8.90106 13 7.54545 13H3.45455C2.09894 13 1 11.8807 1 10.5V5.5Z" fill="url(#ffg_video2)"/><path opacity="0.5" d="M2 9.5C2 8.67157 2.67157 8 3.5 8H7.5C8.32843 8 9 8.67157 9 9.5C9 10.3284 8.32843 11 7.5 11H3.5C2.67157 11 2 10.3284 2 9.5Z" fill="url(#ffg_video3)"/><path d="M7.5 10.3C7.91421 10.3 8.25 9.96426 8.25 9.55005C8.25 9.13584 7.91421 8.80005 7.5 8.80005C7.08579 8.80005 6.75 9.13584 6.75 9.55005C6.75 9.96426 7.08579 10.3 7.5 10.3Z" fill="#BABAFF"/><path d="M3.5 9C3.22386 9 3 9.22386 3 9.5C3 9.77614 3.22386 10 3.5 10H5.5C5.77614 10 6 9.77614 6 9.5C6 9.22386 5.77614 9 5.5 9H3.5Z" fill="#BABAFF"/><defs><radialGradient id="ffg_video0" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(10.909 3.2) rotate(72.2745) scale(10.0776 26.0793)"><stop offset="0.0810009" stop-color="#F08AF4"/><stop offset="0.341244" stop-color="#9C6CFE"/><stop offset="1" stop-color="#4E44DB"/></radialGradient><linearGradient id="ffg_video1" x1="8.50006" y1="8" x2="14.9905" y2="7.75026" gradientUnits="userSpaceOnUse"><stop stop-color="#312A9A"/><stop offset="1" stop-color="#312A9A" stop-opacity="0"/></linearGradient><radialGradient id="ffg_video2" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(-0.63612 3.4166) rotate(45.6253) scale(14.8065 31.1039)"><stop stop-color="#F08AF4"/><stop offset="0.341244" stop-color="#9C6CFE"/><stop offset="1" stop-color="#4E44DB"/></radialGradient><linearGradient id="ffg_video3" x1="1.84095" y1="7.99996" x2="2.82762" y2="12.0252" gradientUnits="userSpaceOnUse"><stop stop-color="#3B148A"/><stop offset="1" stop-color="#4B20A0"/></linearGradient></defs>',
};
// 单色图标的资源管理器配色；未列出的用 currentColor 跟随文字
const FM_ICO_TINT = { folder: '#f2b950', folderOpen: '#f2b950', desktop: '#58a6ff', download: '#3fb689', music: '#f0883e', harddrive: '#8b949e' };
function fmIco(name, size) {
    size = size || 16;
    if (FM_ICO_PATHS[name]) {
        const c = FM_ICO_TINT[name] || 'currentColor';
        return '<svg viewBox="0 0 16 16" width="' + size + '" height="' + size + '" style="display:block;flex:0 0 auto"><path d="' + FM_ICO_PATHS[name] + '" fill="' + c + '"/></svg>';
    }
    if (FM_ICO_COLOR[name]) {
        return '<svg viewBox="0 0 16 16" width="' + size + '" height="' + size + '" style="display:block;flex:0 0 auto">' + FM_ICO_COLOR[name] + '</svg>';
    }
    return fmIco('folder', size);
}

let _fmTreeData = { qa: null, pc: null };

async function fmLoadTree() {
    // 左侧导航树数据：快速访问 + 此电脑盘符（与资源管理器左侧栏一致）
    try {
        if (!_fmTreeData.qa) {
            const r = await fetch('/api/fs_list', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ path: 'QuickAccess' }) });
            _fmTreeData.qa = (await r.json()).dirs || [];
        }
        if (!_fmTreeData.pc) {
            const r = await fetch('/api/fs_list', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ path: 'ThisPC' }) });
            _fmTreeData.pc = (await r.json()).drives || [];
        }
    } catch (e) {}
    fmRenderTree();
}

function fmRenderTree() {
    const tree = document.getElementById('fm_tree');
    if (!tree) return;
    tree.innerHTML = '';
    const cur = _fmCurrent || '';
    const mkItem = (icon, name, path, meta) => {
        const el = document.createElement('div');
        el.className = 'fm-tree-item';
        // 高亮：当前路径恰为该节点，或其子目录内（前缀匹配）
        const norm = path.replace(/\\+$/, '');
        const active = cur === path || cur.replace(/\\+$/, '').startsWith(norm + '\\')
            || (path === 'ThisPC' && cur !== 'QuickAccess' && cur !== '' && /^[A-Za-z]:/.test(cur));
        if (active && path !== 'QuickAccess') el.classList.add('active');
        el.innerHTML = `<span class="fm-ibox">${fmIco(icon, 16)}</span><span class="fm-tname">${esc(name)}</span>` + (meta ? `<span class="fm-tmeta">${esc(meta)}</span>` : '');
        el.onclick = () => fmGo(path);
        tree.appendChild(el);
        if (el.classList.contains('active')) el.scrollIntoView({ block: 'nearest' });
    };
    const grp = (label) => {
        const g = document.createElement('div');
        g.className = 'fm-tree-group';
        g.textContent = label;
        tree.appendChild(g);
    };
    grp(t('快速访问'));
    (_fmTreeData.qa || []).forEach(item => {
        if (item.path === 'ThisPC') return;  // 此电脑单列一组
        mkItem(item.icon || 'folder', item.name, item.path);
    });
    grp(t('此电脑'));
    if (cur === 'QuickAccess') {
        // 在快速访问根级时高亮组标题
    }
    (_fmTreeData.pc || []).forEach(drv => mkItem('harddrive', drv.name, drv.path,
        (drv.meta || '').replace('总 ', '').replace(' GB', '')));
}

let _fmTarget = 'outdir';
function openFolderModal(targetId) {
    _fmTarget = targetId || 'outdir';
    const cur = document.getElementById(_fmTarget).value.trim()
        || localStorage.getItem('ff_last_outdir') || 'C:\\';
    document.getElementById('folder_modal').style.display = 'flex';
    fmLoadTree();
    fmGo(cur);
}
function closeFolderModal() { document.getElementById('folder_modal').style.display = 'none'; }

async function fmGo(path) {
    try {
        const r = await fetch('/api/fs_list', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ path })
        });
        const d = await r.json();
        if (!d.ok) { toast(d.error || t('无法读取目录'), 'err'); return; }
        _fmCurrent = d.path;
        _fmParent = d.parent;
        fmSyncUpBtn();
        fmRenderTree();
        document.getElementById('fm_path').value = d.path;
        document.getElementById('fm_selected_hint').textContent = '';
        fmRenderCrumbs(d.path);
        fmRenderDirs(d);
    } catch (e) { toast(t('目录读取失败：') + e + netHint(e), 'err'); }
}
function fmRefresh() { if (_fmCurrent) fmGo(_fmCurrent); }
function fmUp() { if (_fmParent) fmGo(_fmParent); }
function fmGoTop() { fmGo('ThisPC'); }

function fmSyncUpBtn() {
    // 已到「此电脑」顶级时置灰「上级」按钮（避免误以为失灵）
    const up = document.getElementById('fm_up');
    if (up) {
        up.disabled = !_fmParent;
        up.style.opacity = _fmParent ? '1' : '0.35';
        up.style.cursor = _fmParent ? 'pointer' : 'default';
        up.title = _fmParent ? '' : t('已在最高层级（此电脑）');
    }
}

async function fmMkdir() {
    const name = prompt(t('新文件夹名称：'), t('新建文件夹'));
    if (!name) return;
    try {
        const r = await fetch('/api/fs_mkdir', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ path: _fmCurrent, name })
        });
        const d = await r.json();
        if (!d.ok) { toast(d.error || t('创建失败'), 'err'); return; }
        fmRefresh();
    } catch (e) { toast(t('创建失败：') + e + netHint(e), 'err'); }
}

function fmConfirm() {
    const p = document.getElementById('fm_path').value.trim();
    if (!p) { toast(t('请输入或选择目录'), 'err'); return; }
    document.getElementById(_fmTarget).value = p;
    localStorage.setItem('ff_last_outdir', p);
    closeFolderModal();
    if (_fmTarget === 'fp_outdir') { liveFileParam(); }
}

function fmRenderCrumbs(path) {
    const box = document.getElementById('fm_crumbs');
    box.innerHTML = '';
    const mkCrumb = (label, target, isCurrent, ico) => {
        const span = document.createElement('span');
        span.className = 'fm-crumb' + (isCurrent ? ' current' : '');
        if (ico) {
            const ic = document.createElement('span');
            ic.className = 'fm-ibox';
            ic.style.marginRight = '5px';
            ic.innerHTML = fmIco(ico, 14);
            span.appendChild(ic);
        }
        span.appendChild(document.createTextNode(label));
        if (!isCurrent) span.onclick = () => fmGo(target);
        return span;
    };
    const mkSep = () => {
        const s = document.createElement('span');
        s.textContent = '›';
        s.className = 'fm-crumb-sep';
        return s;
    };
    if (path === 'QuickAccess') {
        box.appendChild(mkCrumb(t('快速访问'), null, true, 'home'));
        return;
    }
    box.appendChild(mkCrumb(t('快速访问'), 'QuickAccess', false, 'home'));
    box.appendChild(mkSep());
    if (path === 'ThisPC') {
        box.appendChild(mkCrumb('此电脑', null, true, 'desktop'));
        return;
    }
    box.appendChild(mkCrumb('此电脑', 'ThisPC', false, 'desktop'));
    box.appendChild(mkSep());
    const segs = path.replace(/\\+$/g, '').split('\\').filter(Boolean);
    let acc = '';
    segs.forEach((s, i) => {
        acc = (i === 0) ? s + '\\' : acc + s + '\\';
        const last = i === segs.length - 1;
        box.appendChild(mkCrumb(s, acc, last));
        if (!last) box.appendChild(mkSep());
    });
}

function fmRenderDirs(d) {
    const list = document.getElementById('fm_list');
    list.innerHTML = '';
    const mkRow = (icon, name, meta, path, dbl) => {
        const row = document.createElement('div');
        row.className = 'fm-row';
        row.innerHTML = `<span class="fm-ibox">${fmIco(icon, 16)}</span><span class="fm-name">${esc(name)}</span><span class="fm-meta">${esc(meta)}</span>`;
        row.onclick = () => {
            list.querySelectorAll('.fm-row.selected').forEach(r => r.classList.remove('selected'));
            row.classList.add('selected');
            document.getElementById('fm_path').value = path;
        };
        row.ondblclick = () => dbl();
        list.appendChild(row);
    };
    if (d.drives && d.drives.length) {
        d.drives.forEach(drv => mkRow('harddrive', drv.name, drv.meta || '', drv.path, () => fmGo(drv.path)));
    }
    d.dirs.forEach(dir => mkRow(dir.icon || 'folder', dir.name,
        dir.files >= 0 ? `${dir.files} ${t('项 ·')} ${dir.mtime}` : (dir.mtime || ''),
        dir.path, () => fmGo(dir.path)));
    if (!d.dirs.length && !(d.drives && d.drives.length)) {
        list.innerHTML = '<div class="fm-empty">' + t('（无子文件夹，可直接输入路径或新建）') + '</div>';
    }
}

// ═══════════════════════════════════════════════════════════
// 日志轮询
// ═══════════════════════════════════════════════════════════
let _wasBusy = false;
let allLogs = [];  // 日志行数组（{html, fileIdx}），支持按标签页过滤显示
function logFileIdx(line) {
    for (let i = 0; i < fileQueue.length; i++) {
        if (fileQueue[i].name && line.includes(fileQueue[i].name)) return i;
    }
    return null;
}
function renderLogPanel() {
    const el = document.getElementById('log');
    // v1.2.1 修复：按当前选中文件标签过滤日志（fileIdx 为 null 的通用行始终显示）
    const rows = (selectedFileIdx < 0) ? allLogs
        : allLogs.filter(l => l.fileIdx === selectedFileIdx || l.fileIdx == null);
    el.innerHTML = rows.map(l => l.html).join('');
    el.scrollTop = el.scrollHeight;
}
async function pollLogs() {
    try {
        const r = await fetch('/api/logs');
        const logs = await r.json();
        if (logs.length) {
            logs.forEach(l => {
                let cls = '';
                if (l.includes('✅')) cls = 'ok';
                else if (l.includes('❌')) cls = 'err';
                else if (l.includes('警告')) cls = 'warn';
                const timeMatch = l.match(/^\[\d{2}:\d{2}:\d{2}\]\s/);
                const time = timeMatch ? timeMatch[0] : '';
                const msg = timeMatch ? l.replace(timeMatch[0], '') : l;
                const timeHtml = time ? `<span class="time">${time}</span> ` : '';
                const html = cls
                    ? `${timeHtml}<span class="${cls}">${esc(msg)}</span>\n`
                    : `${timeHtml}${esc(msg)}\n`;
                allLogs.push({ html, fileIdx: logFileIdx(l) });
            });
            renderLogPanel();
        }
        const s = await fetch('/api/status');
        const d = await s.json();
        if (d.busy) {
            setBusy(true);
            _wasBusy = true;
        } else if (_wasBusy) {
            // 忙碌→空闲：任务刚结束，屏幕中央弹出结果通知（服务端一次性消费）
            setBusy(false);
            const r = d.last_result;
            if (r) toast((r.ok ? '✅ ' : '❌ ') + r.msg, r.ok ? 'ok' : 'err', true);
            _wasBusy = false;
        }
    } catch (e) {}
    setTimeout(pollLogs, 400);
}

// ═══════════════════════════════════════════════════════════
// 导出预览弹窗：先生成临时内容网页展示，需要才下载
// ═══════════════════════════════════════════════════════════
let _exportData = { text: '', filename: 'export.txt', mime: 'text/plain', blob: null };

// opts 为字符串时按 mime 处理（纯文本模式）；为 {html:true} 时按 HTML 渲染；
// 为 {blob} 时下载二进制文件（如 XLSX），预览用 HTML 内容
function showExport(title, content, filename, opts) {
    if (typeof opts === 'string') opts = { mime: opts };
    opts = opts || {};
    _exportData = { text: opts.html ? '' : content, filename,
                    mime: opts.mime || 'text/plain', blob: opts.blob || null };
    document.getElementById('export_title').textContent = title;
    const body = document.getElementById('export_content');
    if (opts.html) body.innerHTML = content;
    else body.textContent = content;
    document.getElementById('export_modal').style.display = 'flex';
}
function closeExport() { document.getElementById('export_modal').style.display = 'none'; }
function downloadExport() {
    if (!_exportData.blob && !_exportData.text) { toast(t('没有可下载的内容'), 'err'); return; }
    const blob = _exportData.blob
        || new Blob([_exportData.text], { type: _exportData.mime + ';charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = _exportData.filename;
    a.click();
    URL.revokeObjectURL(a.href);
}

// 日志导出：读取当前日志 → 临时展示 → 可下载
function exportLog() {
    const text = document.getElementById('log').innerText.trim();
    if (!text) { toast(t('日志为空'), 'err'); return; }
    const ts = new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-');
    showExport(t('日志导出预览'), text, `firstcoat_log_${ts}.txt`);
}

// 批量汇总表：收集所有已上传文件信息 → 临时表格展示 → 可下载 CSV
async function generateBatchSummary() {
    const ready = fileQueue.filter(f => f.serverPath);
    if (!ready.length) { toast(t('请先上传文件'), 'err'); return; }
    toast(`${t('正在汇总')} ${ready.length} ${t('个文件')}...`, 'ok');
    const matLabel = getMatLabel();
    const density = getDensity();
    const rows = [];
    for (const f of ready) {
        let info = f.info;  // 优先复用上传时已缓存的模型信息，避免重复请求
        if (!info) {
            try {
                const r = await fetch('/api/model_info', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ input: f.serverPath })
                });
                const d = await r.json();
                info = d && d.info;
            } catch (e) {}
        }
        if (info && info.name) {
            const weight = info.volume_cm3 != null ? (info.volume_cm3 * density).toFixed(1) : '—';
            rows.push([info.name,
                `${info.extents[0]}×${info.extents[1]}×${info.extents[2]}`,
                info.volume_cm3 != null ? info.volume_cm3 : '—',
                weight,
                info.watertight ? t('是') : t('否'),
                f.params ? t('自定义') : t('全局')]);
        } else {
            rows.push([f.name, '—', '—', '—', '—', f.params ? t('自定义') : t('全局')]);
        }
    }
    // 真实 HTML 表格预览（单位随表头标注，耗材口径附说明）；esc 用 <script> 顶部全局版本
    const header = [t('文件名'), t('尺寸 (mm)'), t('体积 (cm³)'), t('耗材预估 (g)'), t('水密性'), t('参数来源')];
    let html = '<table class="sum-table"><thead><tr>'
        + header.map(h => `<th>${h}</th>`).join('') + '</tr></thead><tbody>';
    rows.forEach(r => { html += '<tr>' + r.map(c => `<td>${esc(c)}</td>`).join('') + '</tr>'; });
    html += '</tbody></table>';
    html += `<p class="sum-note">${t('耗材预估(g) = 体积(cm³) × 当前耗材密度（')}${esc(matLabel)}，${density} g/cm³）${t('，仅计算模型实体本身、不含附着膜；')}<br>`
        + t('水密性：✓ = 网格封闭可正常打印；参数来源"自定义" = 该文件使用覆盖批处理的单独参数。') + '</p>';
    // XLSX 下载（后端生成：真实表格、单位表头、说明行、自适应列宽行高）
    let blob = null;
    try {
        const r = await fetch('/api/summary_xlsx', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ rows, material_label: `${matLabel} ${density} g/cm³` })
        });
        if (r.ok) blob = await r.blob();
    } catch (e) {}
    showExport(`${t('批量汇总表（')}${rows.length} ${t('个文件）')}`, html, 'firstcoat_summary.xlsx',
               { blob, html: true });
}

loadCfg();
renderFileList();
initNameBuilder();
pollLogs();
</script>
</body>
</html>'''


def _safe_local_path(p):
    """仅允许本地盘符路径（如 C:\\xxx）、'ThisPC'（此电脑）、'QuickAccess'
    （快速访问根级：桌面/文档/下载/此电脑的同级），拒绝 UNC 网络共享。
    返回规范化路径或 None"""
    import string
    if not isinstance(p, str):
        return None
    p = p.replace('/', '\\').strip()
    if p in ('', 'ThisPC', 'thispc'):
        return 'ThisPC'
    if p in ('QuickAccess', 'quickaccess'):
        return 'QuickAccess'
    if p.startswith('\\\\'):
        return None  # UNC 网络共享
    p = p.rstrip('\\') or '\\'
    if len(p) >= 2 and p[0] in string.ascii_letters and p[1] == ':':
        return p + '\\'
    return None


def _is_managed_upload(p):
    """输入路径归属校验：只接受 /api/upload 落盘在 %TEMP%\\firstcoat_* 子目录内的文件。

    合法流程中前端持有的 serverPath 全部来自上传响应（mkdtemp 唯一子目录，
    第 55 轮），手工构造的任意本地路径（如 ..\\.. 指向磁盘其他位置）一律拒绝。
    第 63 轮 Origin 校验堵住跨站驱动后，本校验是第二道防线：即使未来前端引入
    XSS，攻击者也只能操作本工具自己的上传目录，无法借服务读取/处理磁盘上任意
    文件。realpath 双侧解析符号链接；跨盘符 relpath 抛 ValueError → 拒绝。
    """
    if not isinstance(p, str) or not p:
        return False
    try:
        tmp_root = os.path.realpath(tempfile.gettempdir())
        rel = os.path.relpath(os.path.realpath(p), tmp_root)
    except (OSError, ValueError):
        return False
    if os.path.isabs(rel):
        return False  # 不同盘符等异常形态兜底
    return rel.split(os.sep, 1)[0].startswith(UPLOAD_TMP_PREFIX)


def _host_header_ok(host_header):
    """Host 头白名单校验：堵 DNS rebinding（DNS 重绑定）。

    攻击者把自有域名的 DNS 从自己的服务器改指到 127.0.0.1 后，浏览器里的
    攻击页与本地服务在同一域名+端口下成为「同源」：Origin 与 Host 天然一致，
    第 63 轮 _origin_allowed 的 Origin==Host 比中会自洽放行，第 61 轮回环
    绑定 + Origin 校验两道防线被一起绕过。同类先例：JupyterLab
    CVE-2025-29924（Host 白名单通配符缺陷）、Jupyter MCP Server
    CVE-2026-24488（缺 Host 校验被 rebinding 劫持）。标准修复即对 Host 头
    做显式白名单校验（GitHub Security Blog「Localhost dangers: CORS and
    DNS rebinding」、CERT/CC VU#652514）。

    本服务只绑定回环地址，合法 Host 只可能是 localhost / 127.0.0.1 / ::1
    （带不带端口均可）。缺失 Host 头放行：HTTP/1.0 客户端与非浏览器工具
    （与 _origin_allowed 对无 Origin 请求放行的同一口径）。只比对主机名、
    不校验端口——rebinding 必然瞄准本服务端口，主机名白名单就是边界。
    """
    host = (host_header or '').strip().lower()
    if not host:
        return True
    if host.startswith('['):  # IPv6 literal: [::1] or [::1]:port
        end = host.find(']')
        if end == -1:
            return False
        if end != len(host) - 1 and host[end + 1] != ':':
            return False  # garbage forms like [::1].evil.com
        return host[1:end] in ('::1', '0:0:0:0:0:0:1')
    name = host.rsplit(':', 1)[0] if ':' in host else host
    return name in ('localhost', '127.0.0.1')

# ═══════════════════════════════════════════════════════════
# 输出目录选择对话框（与「打开」文件对话框同款的 Common Item Dialog）
# ═══════════════════════════════════════════════════════════
# 说明：导入文件的对话框由浏览器（Chrome）弹出，网页受浏览器安全限制只能拿到
# 文件内容、拿不到文件夹路径，所以输出目录必须由本服务进程自己弹对话框。
# 主方案：ctypes 直调 IFileOpenDialog(FOS_PICKFOLDERS)——与导入对话框同一
# Windows 接口（同一引擎、同一外观），进程内直接弹出，无外部依赖、接近即时。
# 兜底方案：PowerShell + Add-Type(C#) 调同一接口（启动约 1-2s），ctypes 失败时回退。
# GUID/vtable 取自 .NET Framework 生产源码 FileDialogNative.cs，与 pinvoke 双证一致。

_PS_PICK_FOLDER = r'''
$ErrorActionPreference = 'Stop'
$cs = @'
using System;
using System.Runtime.InteropServices;

namespace Picker
{
    public static class FolderPicker
    {
        [ComImport]
        [Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IShellItem
        {
            void BindToHandler(IntPtr pbc, ref Guid bhid, ref Guid riid, out IntPtr ppv);
            void GetParent([MarshalAs(UnmanagedType.Interface)] out IShellItem ppsi);
            void GetDisplayName(uint sigdnName, [MarshalAs(UnmanagedType.LPWStr)] out string ppszName);
            void GetAttributes(uint sfgaoMask, out uint psfgaoAttribs);
            void Compare([MarshalAs(UnmanagedType.Interface)] IShellItem psi, uint hint, out int piOrder);
        }

        [ComImport]
        [Guid("d57c7288-d4ad-4768-be02-9d969532d960")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IFileOpenDialog
        {
            [PreserveSig] int Show(IntPtr parent);
            void SetFileTypes(uint cFileTypes, IntPtr rgFilterSpec);
            void SetFileTypeIndex(uint iFileType);
            void GetFileTypeIndex(out uint piFileType);
            void Advise(IntPtr pfde, out uint pdwCookie);
            void Unadvise(uint dwCookie);
            void SetOptions(uint fos);
            void GetOptions(out uint pfos);
            void SetDefaultFolder([MarshalAs(UnmanagedType.Interface)] IShellItem psi);
            void SetFolder([MarshalAs(UnmanagedType.Interface)] IShellItem psi);
            void GetFolder([MarshalAs(UnmanagedType.Interface)] out IShellItem ppsi);
            void GetCurrentSelection([MarshalAs(UnmanagedType.Interface)] out IShellItem ppsi);
            void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string pszName);
            void GetFileName([MarshalAs(UnmanagedType.LPWStr)] out string pszName);
            void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string pszTitle);
            void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string pszText);
            void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string pszLabel);
            void GetResult([MarshalAs(UnmanagedType.Interface)] out IShellItem ppsi);
            void AddPlace([MarshalAs(UnmanagedType.Interface)] IShellItem psi, int alignment);
            void SetDefaultExtension([MarshalAs(UnmanagedType.LPWStr)] string pszDefaultExtension);
            void Close(int hr);
            void SetClientGuid(ref Guid guid);
            void ClearClientData();
            void SetFilter(IntPtr pFilter);
            void GetResults(out IntPtr ppenum);
            void GetSelectedItems(out IntPtr ppsai);
        }

        [ComImport]
        [Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")]
        [ClassInterface(ClassInterfaceType.None)]
        private class FileOpenDialogRCW
        {
        }

        [ComImport]
        [Guid("d57c7288-d4ad-4768-be02-9d969532d960")]
        [CoClass(typeof(FileOpenDialogRCW))]
        private interface NativeFileOpenDialog : IFileOpenDialog
        {
        }

        [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
        [return: MarshalAs(UnmanagedType.Interface)]
        private static extern object SHCreateItemFromParsingName(
            [MarshalAs(UnmanagedType.LPWStr)] string pszPath, IntPtr pbc, ref Guid riid);

        private const uint FOS_NOCHANGEDIR = 0x8;
        private const uint FOS_PICKFOLDERS = 0x20;
        private const uint FOS_FORCEFILESYSTEM = 0x40;
        private const uint SIGDN_FILESYSPATH = 0x80058000;
        private const int ERROR_CANCELLED = unchecked((int)0x800704C7);

        public static string PickFolder(string title, string folder)
        {
            NativeFileOpenDialog dlg = new NativeFileOpenDialog();
            try
            {
                if (!string.IsNullOrEmpty(folder))
                {
                    try
                    {
                        Guid siid = typeof(IShellItem).GUID;
                        object item = SHCreateItemFromParsingName(folder, IntPtr.Zero, ref siid);
                        if (item != null)
                        {
                            dlg.SetFolder((IShellItem)item);
                            Marshal.ReleaseComObject(item);
                        }
                    }
                    catch
                    {
                        // 初始目录无效则从默认位置打开，不阻断选择
                    }
                }
                dlg.SetOptions(FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM | FOS_NOCHANGEDIR);
                if (!string.IsNullOrEmpty(title))
                {
                    dlg.SetTitle(title);
                }
                int hr = dlg.Show(IntPtr.Zero);
                if (hr == ERROR_CANCELLED)
                {
                    return null;
                }
                if (hr != 0)
                {
                    throw new COMException("IFileOpenDialog::Show failed", hr);
                }
                IShellItem result;
                dlg.GetResult(out result);
                string path;
                result.GetDisplayName(SIGDN_FILESYSPATH, out path);
                return path;
            }
            finally
            {
                Marshal.ReleaseComObject(dlg);
            }
        }
    }
}
'@
try {
    Add-Type -TypeDefinition $cs
    $title = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('__TITLE_B64__'))
    $init  = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('__INIT_B64__'))
    $p = [Picker.FolderPicker]::PickFolder($title, $init)
    if ($null -ne $p) {
        [Console]::Out.Write([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($p)))
    }
} catch {
    [Console]::Error.Write($_.Exception.Message)
    exit 1
}
'''


def _pick_folder_powershell(title='选择输出目录', init_dir=None):
    """兜底方案：PowerShell + Add-Type(C#) 调 IFileOpenDialog(FOS_PICKFOLDERS)。
    与 ctypes 主方案同一 Windows 接口，但需启动 PowerShell 并编译 C#（约 1-2s）。
    路径经 Base64 传入/传出，规避引号与编码问题。
    返回选中路径；用户取消返回 None；失败抛异常由调用方兜底。"""
    if os.name != 'nt':
        raise RuntimeError('仅 Windows 支持文件夹选择对话框')
    import base64
    import subprocess
    import tempfile

    def _b64(s):
        return base64.b64encode(s.encode('utf-8')).decode('ascii')

    ps = (_PS_PICK_FOLDER
          .replace('__TITLE_B64__', _b64(title))
          .replace('__INIT_B64__', _b64(init_dir or '')))
    fd, ps1 = tempfile.mkstemp(suffix='.ps1', prefix='ff_pick_', dir=tempfile.gettempdir())
    try:
        with os.fdopen(fd, 'w', encoding='utf-8-sig') as f:
            f.write(ps)
        out = subprocess.run(
            ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy',
             'Bypass', '-WindowStyle', 'Hidden', '-File', ps1],
            capture_output=True, timeout=600)
    finally:
        try:
            os.unlink(ps1)
        except OSError:
            pass
    if out.returncode != 0:
        raise RuntimeError('文件夹对话框失败: '
                           + out.stderr.decode('gbk', 'ignore').strip()[:300])
    token = out.stdout.decode('ascii', 'ignore').strip().splitlines()
    if not token:
        return None  # 用户取消或无输出
    try:
        path = base64.b64decode(token[0]).decode('utf-8')
    except Exception:
        path = token[0]
    return path or None


def _pick_folder_ctypes(title='选择输出目录', init_dir=None):
    """主方案：ctypes 直调 IFileOpenDialog(FOS_PICKFOLDERS) 弹文件夹选择对话框。

    与导入文件对话框同一 Windows 接口（Common Item Dialog），进程内直接创建，
    无 PowerShell 启动/编译开销，接近即时弹出。vtable 顺序与 GUID 同 .NET
    Framework FileDialogNative.cs（生产验证）+ pinvoke 双证。
    返回选中路径；用户取消返回 None；失败抛异常由调用方回退 PowerShell 方案。
    """
    import ctypes
    from ctypes import wintypes

    class _GUID(ctypes.Structure):
        _fields_ = [('Data1', wintypes.DWORD), ('Data2', wintypes.WORD),
                    ('Data3', wintypes.WORD), ('Data4', ctypes.c_char * 8)]

    def _g(s):
        d = s.replace('-', '')
        g = _GUID()
        g.Data1 = int(d[0:8], 16)
        g.Data2 = int(d[8:12], 16)
        g.Data3 = int(d[12:16], 16)
        g.Data4 = bytes.fromhex(d[16:32])
        return g

    _H = ctypes.c_long
    _P = ctypes.c_void_p
    _PG = ctypes.POINTER(_GUID)
    _PP = ctypes.POINTER(_P)
    _LPWSTR = wintypes.LPWSTR
    _PSTR = ctypes.POINTER(_LPWSTR)
    _DW = wintypes.DWORD

    # vtable 顺序（含 IUnknown 前三项）与 .NET Framework FileDialogNative.cs 一致
    dlg_specs = [
        ('QueryInterface', _H, _P, _PG, _PP),
        ('AddRef', _H, _P),
        ('Release', _H, _P),
        ('Show', _H, _P, wintypes.HWND),
        ('SetFileTypes', _H, _P, wintypes.UINT, _P),
        ('SetFileTypeIndex', _H, _P, wintypes.UINT),
        ('GetFileTypeIndex', _H, _P, ctypes.POINTER(wintypes.UINT)),
        ('Advise', _H, _P, _P, ctypes.POINTER(_DW)),
        ('Unadvise', _H, _P, _DW),
        ('SetOptions', _H, _P, _DW),
        ('GetOptions', _H, _P, ctypes.POINTER(_DW)),
        ('SetDefaultFolder', _H, _P, _P),
        ('SetFolder', _H, _P, _P),
        ('GetFolder', _H, _P, _PP),
        ('GetCurrentSelection', _H, _P, _PP),
        ('SetFileName', _H, _P, _LPWSTR),
        ('GetFileName', _H, _P, _PSTR),
        ('SetTitle', _H, _P, _LPWSTR),
        ('SetOkButtonLabel', _H, _P, _LPWSTR),
        ('SetFileNameLabel', _H, _P, _LPWSTR),
        ('GetResult', _H, _P, _PP),
        ('AddPlace', _H, _P, _P, ctypes.c_int),
        ('SetDefaultExtension', _H, _P, _LPWSTR),
        ('Close', _H, _P, _H),
        ('SetClientGuid', _H, _P, _PG),
        ('ClearClientData', _H, _P),
        ('SetFilter', _H, _P, _P),
        ('GetResults', _H, _P, _PP),
        ('GetSelectedItems', _H, _P, _PP),
    ]
    item_specs = [
        ('QueryInterface', _H, _P, _PG, _PP),
        ('AddRef', _H, _P),
        ('Release', _H, _P),
        ('BindToHandler', _H, _P, _P, _PG, _PG, _PP),
        ('GetParent', _H, _P, _PP),
        ('GetDisplayName', _H, _P, _DW, _PSTR),
        ('GetAttributes', _H, _P, _DW, ctypes.POINTER(_DW)),
        ('Compare', _H, _P, _P, _DW, ctypes.POINTER(ctypes.c_int)),
    ]
    DlgVtbl = type('DlgVtbl', (ctypes.Structure,),
                   {'_fields_': [(n, ctypes.WINFUNCTYPE(rt, *at)) for n, rt, *at in dlg_specs]})
    ItemVtbl = type('ItemVtbl', (ctypes.Structure,),
                    {'_fields_': [(n, ctypes.WINFUNCTYPE(rt, *at)) for n, rt, *at in item_specs]})

    class _Com:
        def __init__(self, ptr, vtbl):
            self._p = ptr
            self._v = ctypes.cast(ctypes.cast(ptr, _PP).contents,
                                  ctypes.POINTER(vtbl)).contents

        def release(self):
            try:
                self._v.Release(self._p)
            except Exception:
                pass

    ole32 = ctypes.windll.ole32
    shell32 = ctypes.windll.shell32
    ole32.CoCreateInstance.argtypes = [_PG, _P, wintypes.ULONG, _PG, _PP]
    ole32.CoCreateInstance.restype = _H
    ole32.CoInitializeEx.argtypes = [_P, wintypes.DWORD]
    ole32.CoInitializeEx.restype = _H
    ole32.CoUninitialize.restype = None
    ole32.CoTaskMemFree.argtypes = [_P]
    shell32.SHCreateItemFromParsingName.argtypes = [wintypes.LPCWSTR, _P, _PG, _PP]
    shell32.SHCreateItemFromParsingName.restype = _H

    CLSCTX_INPROC_SERVER = 1
    COINIT_MULTITHREADED = 0
    FOS_NOCHANGEDIR = 0x8
    FOS_FORCEFILESYSTEM = 0x40
    FOS_PICKFOLDERS = 0x20
    SIGDN_FILESYSPATH = 0x80058000
    HRESULT_CANCELLED = 0x800704C7

    ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
    dlg = None
    try:
        iid = _g('d57c7288-d4ad-4768-be02-9d969532d960')   # IID_IFileOpenDialog
        clsid = _g('DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7')  # CLSID_FileOpenDialog
        ptr = _P()
        hr = ole32.CoCreateInstance(ctypes.byref(clsid), None, CLSCTX_INPROC_SERVER,
                                    ctypes.byref(iid), ctypes.byref(ptr))
        if hr & 0x80000000:
            raise RuntimeError(f'CoCreateInstance 失败: 0x{hr & 0xFFFFFFFF:08x}')
        dlg = _Com(ptr, DlgVtbl)

        if init_dir:
            # 初始目录：SHCreateItemFromParsingName 造 IShellItem 后 SetFolder
            iid_item = _g('43826D1E-E718-42EE-BC55-A1E261C37BFE')  # IID_IShellItem
            item_ptr = _P()
            hr2 = shell32.SHCreateItemFromParsingName(
                init_dir, None, ctypes.byref(iid_item), ctypes.byref(item_ptr))
            if not (hr2 & 0x80000000) and item_ptr:
                item = _Com(item_ptr, ItemVtbl)
                dlg._v.SetFolder(dlg._p, item_ptr)
                item.release()

        dlg._v.SetOptions(dlg._p, FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM | FOS_NOCHANGEDIR)
        dlg._v.SetTitle(dlg._p, title)
        hr = dlg._v.Show(dlg._p, None)
        if hr & 0x80000000:
            if hr & 0xFFFFFFFF == HRESULT_CANCELLED:
                return None  # 用户取消
            raise RuntimeError(f'IFileOpenDialog::Show 失败: 0x{hr & 0xFFFFFFFF:08x}')
        result = _P()
        dlg._v.GetResult(dlg._p, ctypes.byref(result))
        if not result:
            return None
        item = _Com(result, ItemVtbl)
        path_ptr = _LPWSTR()
        item._v.GetDisplayName(item._p, SIGDN_FILESYSPATH, ctypes.byref(path_ptr))
        path = ctypes.wstring_at(path_ptr)
        ole32.CoTaskMemFree(path_ptr)
        item.release()
        return path or None
    finally:
        if dlg is not None:
            dlg.release()
        ole32.CoUninitialize()


def _pick_folder_dialog(title='选择输出目录', init_dir=None):
    """弹出文件夹选择对话框（与导入文件对话框同一 Windows 接口、同一外观）。

    首选 ctypes 直调 IFileOpenDialog（即时弹出）；失败回退 PowerShell 方案；
    再失败由前端回退手动输入。返回选中路径；用户取消返回 None。"""
    if os.name != 'nt':
        raise RuntimeError('仅 Windows 支持文件夹选择对话框')
    try:
        return _pick_folder_ctypes(title, init_dir)
    except Exception:
        return _pick_folder_powershell(title, init_dir)


# ═══════════════════════════════════════════════════════════
# 批量汇总表 XLSX 导出（真实表格、单位标注、自适应列宽行高）
# ═══════════════════════════════════════════════════════════

def _disp_width(s):
    """显示宽度：CJK 全角字符计 2，其他计 1（用于列宽自适应）"""
    return sum(2 if ord(ch) > 0x2E7F else 1 for ch in str(s))


def _build_summary_xlsx(rows, material_label=''):
    """生成批量汇总表 XLSX 字节流。
    rows: [[文件名, 尺寸mm, 体积cm3, 耗材g, 水密性, 参数来源], ...]
    列宽按内容最大显示宽度自适应，行高固定适中值。"""
    import io
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError as e:
        raise RuntimeError(
            "批量汇总表需要 openpyxl：便携版请确认 runtime 目录完整，"
            "源码安装请执行 pip install openpyxl") from e

    headers = ['文件名', '尺寸 (mm)', '体积 (cm³)', '耗材预估 (g)', '水密性', '参数来源']
    thin = Side(style='thin', color='999999')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    center = Alignment(horizontal='center', vertical='center')

    wb = Workbook()
    ws = wb.active
    ws.title = '批量汇总表'

    # 表头
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='2B5B8A')
        cell.border = border
        cell.alignment = center
    ws.row_dimensions[1].height = 24  # 表头行高

    # 数据行
    for r, row in enumerate(rows, 2):
        for c, val in enumerate(row, 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.border = border
            cell.alignment = center
        ws.row_dimensions[r].height = 20  # 数据行高

    # 说明行（耗材口径等）
    note_row = len(rows) + 2
    note = ('说明：耗材预估(g) = 体积(cm³) × 当前耗材密度'
            + (f'（{material_label}）' if material_label else '')
            + '，仅计算模型实体本身、不含附着膜；'
              '水密性=模型网格是否封闭（✓ 封闭可正常打印）；'
              '参数来源"自定义"=该文件使用覆盖批处理的单独参数。')
    ws.cell(row=note_row, column=1, value=note).font = Font(color='666666', italic=True)
    ws.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=len(headers))

    # 列宽自适应：表头与数据取最大显示宽度 + 边距
    for c in range(1, len(headers) + 1):
        w = _disp_width(headers[c - 1])
        for r, row in enumerate(rows, 2):
            if c - 1 < len(row):
                w = max(w, _disp_width(row[c - 1]))
        ws.column_dimensions[get_column_letter(c)].width = w + 4

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ═══════════════════════════════════════════════════════════
# HTTP 服务器
# ═══════════════════════════════════════════════════════════

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, data, status=200):
        b = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _origin_allowed(self):
        # 跨站请求伪造（CSRF）兜底：恶意网页可用 Content-Type: text/plain 的 JSON
        # POST（CORS 安全列表，浏览器不触发预检）直接驱动本服务——服务端不校验
        # Origin 就会照常解析并执行（GHSA-66pg-h682-8cmf 同款攻击形态，2026-10）。
        # 本工具从不返回 Access-Control-Allow-Origin，跨站页面读不到响应，但
        # 「执行」本身已构成危害（CPU 密集几何计算占用、向任意 output_dir 写文件）。
        # 合法请求都来自本服务自己的页面：Origin 主机与 Host 头必然一致；非浏览器
        # 客户端（curl / http.client / 测试脚本）不带 Origin 头，直接放行。
        origin = self.headers.get('Origin')
        if not origin:
            return True
        if origin == 'null':
            return False  # file:// 等无源页面
        try:
            netloc = urllib.parse.urlparse(origin).netloc
        except (TypeError, ValueError):
            return False
        host = (self.headers.get('Host') or '').strip().lower()
        return bool(netloc) and netloc.strip().lower() == host

    def do_GET(self):
        # Host 白名单前置：堵 DNS rebinding，见 _host_header_ok；GET /api/logs
        # 虽无 ACAO 跨站读不到，rebinding 同源后照样可读。
        if not _host_header_ok(self.headers.get('Host')):
            self.close_connection = True
            self._json({"error": "Host 头非法，已拒绝"}, status=403)
            return
        path = self.path.split('?')[0]
        if path == '/':
            b = HTML_PAGE.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(b)))
            self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
            self.send_header('Pragma', 'no-cache')
            self.send_header('Expires', '0')
            self.end_headers()
            self.wfile.write(b)
        elif path == '/api/logs':
            self._json(app.get_logs())
        elif path in ('/api/config', '/api/status'):
            self._json(app.get_status())
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        # Host 白名单前置：堵 DNS rebinding——同源化后 Origin==Host 比中会
        # 自洽放行，见 _host_header_ok。此处包体未读，拒绝后连接不可复用。
        if not _host_header_ok(self.headers.get('Host')):
            self.close_connection = True
            self._json({"error": "Host 头非法，已拒绝"}, status=403)
            return
        # 同源校验前置：所有状态变更端点（上传/生成/预览/目录列举）一律拒绝跨站
        # Origin，见 _origin_allowed。此处包体未读，拒绝后连接不可复用。
        if not self._origin_allowed():
            self.close_connection = True
            self._json({"error": "拒绝跨站请求"}, status=403)
            return
        try:
            ln = int(self.headers.get('Content-Length', 0))
        except (TypeError, ValueError):
            self._json({"error": "请求格式错误"})
            return
        if ln < 0:
            self._json({"error": "请求格式错误"})
            return

        # ── 文件上传 ──
        if self.path == '/api/upload':
            # 体积上限前置校验：Content-Length 超限直接 413 拒绝，不读取包体。
            # 超限响应后必须置 close_connection——包体未读，连接不可复用。
            if ln > MAX_UPLOAD_BYTES:
                self.close_connection = True
                self._json({"error": f"文件超过 {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB 上传上限"}, status=413)
                return
            # 只保留文件名部分，防止路径分隔符逃逸出临时目录
            raw_name = Path(urllib.parse.unquote(self.headers.get('X-Filename', 'upload.stl'))).name or 'upload.stl'
            # 唯一子目录隔离同名上传：批量队列里不同文件夹的同名文件若共用 %TEMP% 根下
            # 同名路径会互相覆盖——两条目拿到同一 serverPath，预览/生成/缓存键（含路径）
            # 全部串号。mkdtemp 目录唯一且文件名保留（输出名派生自 Path(inp).stem）。
            tmp_path = os.path.join(tempfile.mkdtemp(prefix=UPLOAD_TMP_PREFIX), raw_name)
            # 分块落盘：整包 rfile.read(ln) 会把超大文件全量入内存（可致 OOM），
            # 分块后无论声明体积多大，内存占用恒为一个块。
            total = 0
            with open(tmp_path, 'wb') as f:
                while total < ln:
                    chunk = self.rfile.read(min(UPLOAD_CHUNK, ln - total))
                    if not chunk:
                        break
                    f.write(chunk)
                    total += len(chunk)
            if total == 0:
                os.remove(tmp_path)
                self._json({"error": "空文件"})
                return
            # 后台预热底面截面缓存（默认朝向+默认层高），用户预览/生成时直接命中
            threading.Thread(target=_warm_footprint, args=(tmp_path,), daemon=True).start()
            self._json({"ok": True, "path": tmp_path, "name": raw_name, "size": total})
            return

        # 其余 JSON 端点：请求体同样设上限，防止超大 body 全量入内存
        if ln > MAX_JSON_BODY_BYTES:
            self.close_connection = True
            self._json({"error": "请求体过大"}, status=413)
            return
        body = json.loads(self.rfile.read(ln) or b'{}')

        # ── 单文件生成 ──
        if self.path == '/api/run':
            inp = body.get('input', '')
            outdir = body.get('output_dir', '')
            cfg = body.get('cfg', {})
            # 输入路径归属校验（第 64 轮）：只接受本服务上传目录内的文件，
            # 拒绝手工构造的任意本地路径（详见 _is_managed_upload）。
            if not inp or not _is_managed_upload(inp):
                self._json({"error": "输入文件须来自本工具上传"}, status=403)
                return
            if not os.path.isfile(inp):
                self._json({"error": "文件不存在"})
                return
            out = outdir or str(Path(inp).parent)
            os.makedirs(out, exist_ok=True)
            fmt = cfg.get('output_fmt', 'stl')
            outpath = os.path.join(out, render_out_name(Path(inp).stem, fmt,
                                                        cfg.get('out_name_fmt', ''),
                                                        Path(inp).name,
                                                        name_params_from_cfg(cfg)))
            r = app.run(inp, outpath, cfg)
            self._json(r)

        # ── 批量处理 ──
        elif self.path == '/api/run_batch':
            files = body.get('files', [])
            outdir = body.get('output_dir', '')
            cfg = body.get('cfg', {})
            if not outdir:
                self._json({"error": "请指定输出目录"})
                return
            # 验证所有文件归属与存在性（归属校验见 _is_managed_upload）
            for f in files:
                fp = f.get('path', '')
                if not fp or not _is_managed_upload(fp):
                    self._json({"error": f"输入文件须来自本工具上传: {fp}"}, status=403)
                    return
                if not os.path.isfile(fp):
                    self._json({"error": f"文件不存在: {fp}"})
                    return
            r = app.run_batch(files, outdir, cfg)
            self._json(r)

        # ── 覆膜截面预览（投影模式） ──
        elif self.path == '/api/preview_section':
            inp = body.get('input', '')
            orient = body.get('orientation', 'original')
            try:
                thickness_v = float(body.get('thickness', 0.2))
                layer = max(0.2, thickness_v)
                outward = max(0.0, float(body.get('outward', 7.0)))
                skip_small = max(0.0, float(body.get('skip_small', 0) or 0))
                skip_large = max(0.0, float(body.get('skip_large', 0) or 0))
            except (TypeError, ValueError):
                self._json({"error": "参数格式错误"})
                return
            fill_holes = body.get('fill_holes', True)
            mode = body.get('mode', 'hull')
            # 输入路径归属校验（第 64 轮）：同 /api/run，见 _is_managed_upload
            if not inp or not _is_managed_upload(inp):
                self._json({"error": "输入文件须来自本工具上传"}, status=403)
                return
            if not os.path.isfile(inp):
                self._json({"error": "文件不存在"})
                return
            bed_w = max(0.0, float(body.get('bed_w', 0) or 0))
            bed_d = max(0.0, float(body.get('bed_d', 0) or 0))
            try:
                section = build_preview_section(inp, orient, layer, outward, fill_holes, mode, skip_small, skip_large, bed_w, bed_d, thickness=thickness_v)
                film_area = section.pop('film_area', 0)
                model_area = section.pop('model_area', 0)
                layer_h = section.pop('layer', 0.2)
                film_bounds = section.pop('film_bounds', None)
                bed_warning = section.pop('bed_warning', None)
                self._json({"ok": True, "section": section, "orientation": orient,
                            "film_area": film_area, "model_area": model_area, "layer": layer_h,
                            "film_bounds": film_bounds, "bed_warning": bed_warning})
            except Exception as e:
                # AssertionError 等异常 str(e) 为空，退回异常类名避免前端拿到空错误信息
                self._json({"error": str(e) or type(e).__name__})

        # ── 模型信息 ──
        elif self.path == '/api/model_info':
            inp = body.get('input', '')
            # 输入路径归属校验（第 64 轮）：同 /api/run，见 _is_managed_upload
            if not inp or not _is_managed_upload(inp):
                self._json({"error": "输入文件须来自本工具上传"}, status=403)
                return
            if not os.path.isfile(inp):
                self._json({"error": "文件不存在"})
                return
            self._json(app.model_info(inp))

        # ── 输出目录选择对话框（系统对话框兜底） ──
        elif self.path == '/api/pick_folder':
            try:
                p = _pick_folder_dialog('选择输出目录', body.get('init_dir') or None)
                self._json({"ok": True, "path": p})  # 取消时 path=null
            except Exception as e:
                self._json({"error": str(e) or type(e).__name__})

        # ── 页面内文件夹选择器：列目录（只读，拒绝 UNC 网络路径） ──
        # path 为 'ThisPC' 时返回全部本地磁盘（此电脑视图，可切换盘符）
        elif self.path == '/api/fs_list':
            import ctypes
            import string
            p = _safe_local_path(body.get('path', ''))
            if not p:
                self._json({"error": "路径无效或不允许网络共享"})
                return
            try:
                if p == 'QuickAccess':
                    # 快速访问根级：桌面/文档/下载/…/用户主目录 + 此电脑（同级）
                    # 与 Windows 资源管理器「此电脑」的同级层级一致；不列网络位置
                    up = os.path.expandvars(r'%USERPROFILE%')
                    items = []
                    for label, sub, ico in [('桌面', 'Desktop', 'desktop'),
                                            ('文档', 'Documents', 'page'),
                                            ('下载', 'Downloads', 'download'),
                                            ('图片', 'Pictures', 'photo'),
                                            ('音乐', 'Music', 'music'),
                                            ('视频', 'Videos', 'video')]:
                        full = os.path.join(up, sub)
                        if os.path.isdir(full):
                            items.append({'name': label, 'path': full,
                                          'mtime': '', 'files': -1, 'icon': ico})
                    home = os.path.basename(up) or '用户'
                    items.append({'name': home, 'path': up, 'mtime': '', 'files': -1,
                                  'icon': 'contact'})
                    items.append({'name': '此电脑', 'path': 'ThisPC',
                                  'mtime': '全部磁盘', 'files': -1, 'icon': 'desktop'})
                    self._json({"ok": True, 'path': 'QuickAccess', 'parent': None,
                                'dirs': items, 'drives': None})
                    return
                if p == 'ThisPC':
                    drives = []
                    for c in string.ascii_uppercase:
                        drv = f"{c}:\\"
                        dt = ctypes.windll.kernel32.GetDriveTypeW(drv)
                        # 3=本地磁盘 4=可移动磁盘；均列出，网络/光驱/无媒体不列
                        if dt not in (3, 4):
                            continue
                        total = ctypes.c_ulonglong()
                        free = ctypes.c_ulonglong()
                        ctypes.windll.kernel32.GetDiskFreeSpaceExW(
                            drv, ctypes.byref(total), None, ctypes.byref(free))
                        drives.append({
                            'name': ('本地磁盘 (' + c + '):' if dt == 3 else '可移动磁盘 (' + c + '):'),
                            'path': drv,
                            'meta': f"总 {round(total.value / 1024**3, 1)} GB · 可用 {round(free.value / 1024**3, 1)} GB"})
                    # 此电脑还有同级（桌面/文档/下载…），上级 = 快速访问根级
                    self._json({"ok": True, 'path': 'ThisPC', 'parent': 'QuickAccess',
                                'dirs': [], 'drives': drives})
                    return
                if not os.path.isdir(p):
                    self._json({"error": "目录不存在"})
                    return
                entries = []
                for name in sorted(os.listdir(p), key=str.lower):
                    full = os.path.join(p, name)
                    if not os.path.isdir(full):
                        continue
                    try:
                        st = os.stat(full)
                        cnt = 0
                        with os.scandir(full) as it:
                            for _ in it:
                                cnt += 1
                                if cnt >= 999:
                                    break
                        entries.append({'name': name, 'path': full,
                                        'mtime': time.strftime('%Y-%m-%d %H:%M',
                                                                time.localtime(st.st_mtime)),
                                        'files': cnt})
                    except OSError:
                        entries.append({'name': name, 'path': full, 'mtime': '', 'files': 0})
                # 盘符根的上级 = 此电脑（可切盘符）；否则逐级向上
                parent = 'ThisPC' if len(p.rstrip('\\')) == 2 else os.path.dirname(p.rstrip('\\'))
                self._json({"ok": True, 'path': p, 'parent': parent,
                            'dirs': entries, 'drives': None})
            except Exception as e:
                self._json({"error": str(e) or type(e).__name__})

        # ── 页面内文件夹选择器：新建文件夹 ──
        elif self.path == '/api/fs_mkdir':
            p = _safe_local_path(body.get('path', ''))
            name = (body.get('name') or '').strip()
            if not p or not name or '\\' in name or '/' in name or name in ('.', '..'):
                self._json({"error": "参数错误"})
                return
            full = os.path.join(p, name)
            try:
                os.mkdir(full)
                self._json({"ok": True, 'path': full})
            except OSError as e:
                self._json({"error": str(e)})

        # ── 批量汇总表 XLSX 导出 ──
        elif self.path == '/api/summary_xlsx':
            rows = body.get('rows', [])
            if not rows:
                self._json({"error": "无数据"})
                return
            try:
                data = _build_summary_xlsx(rows, body.get('material_label', ''))
            except Exception as e:
                self._json({"error": str(e) or type(e).__name__})
                return
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Disposition', 'attachment; filename="firstcoat_summary.xlsx"')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        # ── 配置导入 ──
        elif self.path == '/api/config_import':
            cfg = body.get('config', {})
            if isinstance(cfg, dict):
                app.cfg.update({k: v for k, v in cfg.items() if k in app.cfg})
                app._save()
            self._json({"ok": True})

        else:
            self.send_response(404)
            self.end_headers()


def _cleanup_stale_uploads():
    """启动时清理 %TEMP% 下遗留的上传临时目录（前缀 firstcoat_）。

    /api/upload 每次用 mkdtemp 建唯一子目录，生成完成后不删原文件（供复跑/
    重试），此前只能等 OS 清理 %TEMP%。这里启动时主动清一次：年龄取目录自身
    与其中文件的最新 mtime，阈值内（可能正在使用的）不碰；Windows 下 rmtree
    遇只读文件会失败（CPython issue 19643），onerror 清只读位后重试；被进程
    占用的文件静默跳过，留待下轮启动再清。任何异常都不阻断服务启动。"""
    now = time.time()
    try:
        entries = list(os.scandir(tempfile.gettempdir()))
    except OSError:
        return
    for ent in entries:
        if not ent.name.startswith(UPLOAD_TMP_PREFIX):
            continue
        d = ent.path
        try:
            if not os.path.isdir(d):
                continue
            newest = os.path.getmtime(d)
            with os.scandir(d) as subs:
                for sub in subs:
                    try:
                        newest = max(newest, sub.stat().st_mtime)
                    except OSError:
                        pass
            if now - newest < UPLOAD_TMP_MAX_AGE:
                continue

            def _onerror(func, path, exc_info):
                try:
                    os.chmod(path, stat.S_IWRITE)
                    func(path)
                except OSError:
                    pass

            shutil.rmtree(d, onerror=_onerror)
        except OSError:
            continue


def main():
    print(f"FirstCoat v{VERSION} — 首层附着膜生成器")
    print(f"打开浏览器: http://localhost:{PORT}")
    print(f"按 Ctrl+C 停止服务")
    _cleanup_stale_uploads()  # 启动清理：超 24h 的遗留上传临时目录
    try:
        httpd = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    except OSError as e:
        print(f"端口 {PORT} 被占用或无法启动：{e}")
        input("按回车退出...")
        sys.exit(1)
    httpd.daemon_threads = True  # 工作线程设为守护，Ctrl+C 时可干净退出
    # 无浏览器的机器上 webbrowser.open 会抛 Error（get() 找不到可运行浏览器即 raise），
    # 必须兜住：自动跳转失败不影响服务本身，打印地址供手动访问
    try:
        _opened = webbrowser.open(f'http://localhost:{PORT}')
    except Exception:
        _opened = False
    if not _opened:
        print(f"浏览器未自动打开，请手动访问： http://localhost:{PORT}")
    httpd.serve_forever()


if __name__ == '__main__':
    main()

