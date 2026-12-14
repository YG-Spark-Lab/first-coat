#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIT License. Copyright (c) 2026 YG-Spark-Lab

FirstCoat — First-Layer Adhesion Film Generator v1.0.1 (Web UI)
Starts a local server; the UI opens in your browser.

Core feature: builds a thin adhesion film on the underside of STL/3MF/OBJ models,
replacing a raft.
Extras: print orientation presets, model info panel, batch processing, multi-format export.
"""
import os, sys, json, threading, queue, webbrowser, time, tempfile, urllib.parse
import shutil, stat
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

# ── Dependency check ─────────────────────────────────────
_missing = []
for _m in ('numpy', 'trimesh', 'shapely', 'manifold3d'):
    try:
        __import__(_m)
    except ImportError:
        _missing.append(_m)
if _missing:
    print(f"Missing dependencies: {', '.join(_missing)}")
    print("Run setup_env.bat or: pip install " + " ".join(_missing))
    input("Press Enter to exit...")
    sys.exit(1)

import numpy as np
import trimesh
import shapely
from shapely.geometry import Polygon
from shapely.ops import unary_union

APP_DIR = Path(__file__).resolve().parent
SETTINGS_FILE = APP_DIR / "firstcoat_settings.json"
# The port can be overridden with the FF_PORT environment variable
# (lets localized builds run side by side)
try:
    PORT = int(os.environ.get('FF_PORT', 18790))
except ValueError:
    PORT = 18790
VERSION = "1.0.1"

# Supported input/output formats
# Mesh formats (read directly by trimesh): STL/3MF/OBJ/PLY/GLTF/GLB + OFF/DAE/COLLADA/BINVOX
# CAD solid formats (meshed via cadquery-ocp): STEP/IGES — both open, non-proprietary formats
INPUT_EXTS = {'.stl', '.3mf', '.obj', '.ply', '.gltf', '.glb',
              '.off', '.dae', '.binvox', '.step', '.stp', '.iges', '.igs'}
CAD_EXTS = {'.step', '.stp', '.iges', '.igs'}
OUTPUT_FORMATS = ['stl', '3mf', 'obj', 'ply', 'gltf', 'off', 'dae']

# Upload size limits: reject oversized Content-Length up front (413, body unread)
# and stream the body to disk in chunks instead of reading it all into memory
MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024   # 2 GiB: far above common STL/3MF meshes, enough to block bogus requests
MAX_JSON_BODY_BYTES = 16 * 1024 * 1024      # 16 MiB: request body cap for the other JSON endpoints (frontend sends <1 KB)
UPLOAD_CHUNK = 1024 * 1024                  # 1 MiB streaming step, upload memory stays constant
UPLOAD_TMP_PREFIX = 'firstcoat_'             # upload temp dir prefix: shared by mkdtemp and startup cleanup
UPLOAD_TMP_MAX_AGE = 24 * 3600               # stale upload dir cleanup threshold: 24 hours (seconds)

# Print orientation presets
ORIENTATIONS = {
    'original':   {'label': 'As loaded',        'axis': None, 'angle': None},
    'flip_180':   {'label': 'Flip 180°',        'axis': 'z',  'angle': 180},
    'rot_x_90':   {'label': 'Rotate X 90°',     'axis': 'x',  'angle': 90},
    'rot_x_-90':  {'label': 'Rotate X -90°',    'axis': 'x',  'angle': -90},
    'rot_y_90':   {'label': 'Rotate Y 90°',     'axis': 'y',  'angle': 90},
    'rot_y_-90':  {'label': 'Rotate Y -90°',    'axis': 'y',  'angle': -90},
}

# ═══════════════════════════════════════════════════════════
# Core engine
# ═══════════════════════════════════════════════════════════

def _sew_iges_shapes(raw_shapes, Shape):
    """Sew loose IGES faces: IGES is a pure surface format, every face is exported
    independently and shared borders do not match, so meshing face by face produces
    T-shaped cracks (non-watertight, non-manifold — manifold3d rejects them).
    Use BRepBuilderAPI_Sewing with a tolerance to build closed shells, then
    MakeSolid and mesh the result. The tolerance adapts to model scale
    (starts at 1e-6 x scale, retried at larger values). Falls back to raw shapes."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid
    scale = 0.0
    for s in raw_shapes:
        try:
            b = Shape.cast(s).BoundingBox()
            scale = max(scale, b.xmax - b.xmin, b.ymax - b.ymin, b.zmax - b.zmin)
        except Exception:
            pass
    base_tol = max(1e-4, scale * 1e-6)
    for tol in (base_tol, base_tol * 10, base_tol * 100):
        try:
            sew = BRepBuilderAPI_Sewing()
            sew.SetTolerance(tol)
            for s in raw_shapes:
                sew.Add(s)
            sew.Perform()
            if sew.NbFreeEdges() > 0 or sew.NbMultipleEdges() > 0:
                continue  # not sealed yet, retry with a larger tolerance
            targets = []
            for shell in Shape.cast(sew.SewedShape()).Shells():
                try:
                    ms = BRepBuilderAPI_MakeSolid(shell.wrapped)
                    ms.Build()
                    if ms.IsDone() and not ms.Solid().IsNull():
                        targets.append(ms.Solid())
                        continue
                except Exception:
                    pass
                targets.append(shell.wrapped)
            if targets:
                return targets
        except Exception:
            break
    return raw_shapes


def _load_cad_mesh(inp):
    """STEP/IGES and other CAD solid formats: mesh with the OCC kernel (cadquery-ocp)
    and return a Trimesh. Linear deflection 0.1 mm (matches common slicer precision).
    The flow follows cadquery's official importStep: transfer root entities one by one
    with TransferRoot, then collect via Shape(i) — RootForTransfer also returns
    non-geometric items such as product structure and yields Null shapes. IGES uses the
    same TransferRoots + Shape(i) collection path, but is first sewn by _sew_iges_shapes
    (meshing loose IGES faces directly produces T-shaped cracks)."""
    try:
        import OCP.IFSelect
        from cadquery.occ_impl.shapes import Shape
    except ImportError as e:
        raise RuntimeError(
            "STEP/IGES support needs cadquery/OCP: for the portable edition make "
            "sure the runtime folder is intact, or run "
            "pip install cadquery==2.5.1 cadquery-ocp-novtk for source installs") from e
    ext = os.path.splitext(str(inp))[1].lower()
    if ext in ('.step', '.stp'):
        from OCP.STEPControl import STEPControl_Reader
        reader = STEPControl_Reader()
        if int(reader.ReadFile(str(inp))) != int(OCP.IFSelect.IFSelect_RetDone):
            raise RuntimeError("Failed to read STEP file (unsupported version or encoding)")
        for i in range(reader.NbRootsForTransfer()):
            reader.TransferRoot(i + 1)
    else:
        from OCP.IGESControl import IGESControl_Reader
        reader = IGESControl_Reader()
        if int(reader.ReadFile(str(inp))) != int(OCP.IFSelect.IFSelect_RetDone):
            raise RuntimeError("Failed to read IGES file")
        reader.TransferRoots()
    raw_shapes = [reader.Shape(i + 1) for i in range(reader.NbShapes())]
    if ext in ('.iges', '.igs'):
        raw_shapes = _sew_iges_shapes(raw_shapes, Shape)
    meshes = []
    for shp in raw_shapes:
        sh = Shape.cast(shp)
        try:
            verts_cq, faces = sh.tessellate(0.1)
        except Exception:
            continue
        if len(verts_cq) and len(faces):
            verts = np.array([[p.x, p.y, p.z] for p in verts_cq], dtype=float)
            # process=True (default) merges vertices: the duplicated tessellation
            # vertices must be welded, otherwise the mesh is not watertight
            meshes.append(trimesh.Trimesh(vertices=verts,
                                          faces=np.array(faces, dtype=np.uint32)))
    if not meshes:
        raise RuntimeError("No meshable solids found in the CAD file")
    return trimesh.util.concatenate(meshes) if len(meshes) > 1 else meshes[0]


def _voxel_grid_to_mesh(grid, voxel_size, origin):
    """bool voxel grid -> block mesh (coplanar merged, watertight).
    grid[i,j,k] maps to the cube [origin+(i,j,k)*s, origin+(i+1,j+1,k+1)*s].
    Only faces exposed to the outside are emitted (empty neighbours); winding is
    finally corrected from the volume sign."""
    if grid.size == 0 or not grid.any():
        raise RuntimeError("Voxel data is empty")
    g = np.pad(grid, 1)  # False border, out-of-range neighbours count as empty
    all_v, all_f = [], []
    vbase = 0
    inner = (slice(1, -1),) * 3
    for axis in range(3):
        for sign in (0, 1):  # 0 = negative side, 1 = positive side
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
            # each quad gets its own 4 vertices: quad j starts at vbase + 4*j
            faces = np.empty((2 * N, 3), dtype=np.uint32)
            qbase = (vbase + 4 * np.arange(N))[:, None]
            faces[0::2] = qbase + np.array([0, 1, 2])
            faces[1::2] = qbase + np.array([0, 2, 3])
            all_v.append(verts)
            all_f.append(faces)
            vbase += 4 * N
    mesh = trimesh.Trimesh(vertices=np.vstack(all_v),
                           faces=np.vstack(all_f), process=True)
    # Winding varies per axis (cross products differ), so unify outward faces
    # with fix_normals on the closed volume
    try:
        trimesh.repair.fix_normals(mesh)
    except Exception:
        if mesh.volume < 0:
            mesh.invert()
    return mesh


def _load_binvox_mesh(inp):
    """Standard binvox reader (patrickmin.com spec: b/B/d/# header + palette + RLE data).
    trimesh's loader only understands its own dialect header (dim/translate/scale/data)
    and cannot read standard files, so parse it here: RLE-decode into a voxel grid,
    then go through _voxel_grid_to_mesh."""
    data = open(str(inp), 'rb').read()
    if not data.startswith(b'binvox 1'):
        raise RuntimeError("Not a binvox 1 file")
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
            pos -= len(line) + 1  # rewind to the start of the binary block (palette + RLE)
            break
        if not s or s == 'binvox 1':
            continue
        parts = s.split()
        if s.startswith('#'):
            # in the spec "# N" is both comment syntax and the palette entry count
            header['palette'] = int(parts[1]) if len(parts) > 1 else 0
            continue
        header[parts[0]] = parts[1:]
    if 'b' not in header or 'B' not in header or 'd' not in header:
        raise RuntimeError("Incomplete binvox header (missing b/B/d)")
    bbox_min = np.array(header['b'], dtype=float)
    bbox_max = np.array(header['B'], dtype=float)
    dims = np.array(header['d'], dtype=np.int64)
    palette_n = header.get('palette', 0)
    # skip the palette ((index,R,G,B,A) x N; N=0 still counts as one entry)
    pos += 5 * (palette_n if palette_n > 0 else 1)
    rle = np.frombuffer(data[pos:], dtype=np.uint8)
    if len(rle) < 2 or len(rle) % 2:
        raise RuntimeError("Corrupt binvox data block (bad RLE length)")
    counts = rle[0::2].astype(np.int32)
    values = rle[1::2]
    total = int(dims[0] * dims[1] * dims[2])
    flat = np.repeat(values, counts)
    if len(flat) < total:
        raise RuntimeError("binvox RLE data does not fill the voxel grid (corrupt file)")
    # data order is x fastest, then y, then z -> reshape(z,y,x) then transpose to (x,y,z)
    grid = (flat[:total].reshape(int(dims[2]), int(dims[1]), int(dims[0]))
            .transpose(2, 1, 0).astype(bool))
    voxel_size = (bbox_max - bbox_min) / dims
    mesh = _voxel_grid_to_mesh(grid, voxel_size, bbox_min)
    if mesh.is_watertight and mesh.volume > 0:
        return mesh
    # Diagonal-only voxel contact (edge/corner neighbours) creates non-manifold edges,
    # so the mesh is not watertight, normal repair fails and the boolean engine refuses
    # it ("Not all meshes are volumes"). Fall back to marching_cubes
    # (guaranteed manifold and watertight) and clip it back to the exact bbox with six
    # planes. Error <= half a voxel, an inherent limitation of voxel formats.
    return _binvox_mc_fallback(grid, voxel_size, bbox_min, bbox_max)


def _binvox_mc_fallback(grid, voxel_size, bbox_min, bbox_max):
    """marching_cubes rebuild (skimage) of a binvox voxel grid, clipped back to the
    exact bounding box on all six sides."""
    from trimesh.voxel.ops import matrix_to_marching_cubes
    from manifold3d import Manifold, Mesh as _MMesh
    mesh = matrix_to_marching_cubes(matrix=grid,
                                    pitch=[float(v) for v in voxel_size])
    mesh.apply_translation(bbox_min)
    trimesh.repair.fix_normals(mesh)
    if mesh.volume < 0:
        mesh.invert()
    mf = Manifold(mesh=_MMesh(
        vert_properties=np.ascontiguousarray(mesh.vertices, dtype=np.float32),
        tri_verts=np.ascontiguousarray(mesh.faces, dtype=np.uint32)))
    # trim the part of the MC isosurface that bulges outside the voxel border
    # (keep what is inside the bbox)
    mf = mf.trim_by_plane((0.0, 0.0, 1.0), float(bbox_min[2]))
    mf = mf.trim_by_plane((0.0, 0.0, -1.0), -float(bbox_max[2]))
    mf = mf.trim_by_plane((1.0, 0.0, 0.0), float(bbox_min[0]))
    mf = mf.trim_by_plane((-1.0, 0.0, 0.0), -float(bbox_max[0]))
    mf = mf.trim_by_plane((0.0, 1.0, 0.0), float(bbox_min[1]))
    mf = mf.trim_by_plane((0.0, -1.0, 0.0), -float(bbox_max[1]))
    fixed = mf.to_mesh()
    out = trimesh.Trimesh(vertices=np.array(fixed.vert_properties, dtype=np.float64),
                          faces=np.array(fixed.tri_verts, dtype=np.uint32))
    trimesh.repair.fix_normals(out)
    if out.volume < 0:
        out.invert()
    return out


def load_mesh(inp):
    """Load a mesh model and always return trimesh.Trimesh (shared by all call sites).
    force='mesh' merges every geometry of 3MF/GLTF style Scene containers into a single
    Trimesh, avoiding "'Scene' object has no attribute 'vertices'" errors.
    STEP/IGES are CAD solid formats that trimesh cannot read directly, so they take the
    cadquery-ocp meshing branch; BINVOX is parsed here from the standard spec
    (trimesh only understands its own dialect header)."""
    ext = os.path.splitext(str(inp))[1].lower()
    if ext in CAD_EXTS:
        return _load_cad_mesh(inp)
    if ext == '.binvox':
        return _load_binvox_mesh(inp)
    m = trimesh.load(inp, force='mesh')
    if not isinstance(m, trimesh.Trimesh):
        m = trimesh.Trimesh(vertices=m.vertices, faces=m.faces)
    return m


def _tri_polys(m):
    """Vectorized XY-projected triangle polygons of a mesh (degenerate faces filtered).
    shapely.polygons builds them all at once: about 3x faster than Polygon per face
    on 71k triangles."""
    tris = m.vertices[m.faces][:, :, :2]
    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    areas = 0.5 * np.abs((v1[:, 0] - v0[:, 0]) * (v2[:, 1] - v0[:, 1])
                         - (v2[:, 0] - v0[:, 0]) * (v1[:, 1] - v0[:, 1]))
    # The degenerate-face threshold scales with model size: a fixed 0.001 mm² filters
    # out every valid triangle of metre-based or normalized models (some PLY/OBJ) and
    # causes "no cross-section found"; mm-scale models keep the 0.001 cap so existing
    # behaviour is unchanged
    scale = float(np.ptp(m.vertices[:, 0])) * float(np.ptp(m.vertices[:, 1]))
    thresh = max(min(0.001, scale * 1e-6), 1e-12)
    sel = tris[areas > thresh]
    if len(sel) == 0:
        return None
    return shapely.polygons(sel)


def get_cross_section_polygons(mesh, slice_z, comps=None):
    """Extract the model footprint at the given Z height; returns
    (list of outer regions [holes included], list of holes).

    For every part present at that height, the union of its projected triangles is
    used. Compared with ring tracing in mesh.section, triangle union is robust for
    complex assemblies (parts overlapping in XY, thin walls) and never self-intersects
    or drops parts. When every part touches the plate this collapses to a single union
    (union is associative, the result is identical, saving N-1 unions).
    comps may be passed in if the caller already computed mesh.split()."""
    if comps is None:
        try:
            comps = mesh.split()
        except Exception:
            comps = [mesh]
    if not comps:
        # For meshes with unmerged vertices (glTF per-face normals, some OBJ) split()
        # may return an empty list; that does not mean there is no geometry, so fall
        # back to the mesh as a single part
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
    """Build plate height = the underside height shared by most parts (mode within
    tolerance). This keeps a part that sits slightly lower or higher from making the
    slice height miss the parts that do touch the plate.
    comps may be passed in if the caller already computed mesh.split()."""
    if comps is None:
        try:
            comps = mesh.split()
        except Exception:
            return float(mesh.bounds[0][2])
    if not comps:
        return float(mesh.bounds[0][2])
    zmins = sorted(round(float(c.bounds[0][2]), 2) for c in comps)
    tol = max(float(layer), 0.1)
    # of the candidate underside heights, pick the one with the most parts in tolerance
    best = max(set(zmins), key=lambda z: sum(1 for zi in zmins if abs(zi - z) <= tol))
    return best


def apply_orientation(mesh, orientation_key):
    """Rotate the model by a preset orientation and return a new mesh
    (the original object is not modified)"""
    if orientation_key not in ORIENTATIONS or orientation_key == 'original':
        return mesh
    o = ORIENTATIONS[orientation_key]
    if o['angle'] is None:
        return mesh
    from trimesh.transformations import rotation_matrix
    m = mesh.copy()  # a shallow copy is enough: apply_transform writes new vertices
    axis_vec = {'x': [1, 0, 0], 'y': [0, 1, 0], 'z': [0, 0, 1]}[o['axis']]
    T = rotation_matrix(np.radians(float(o['angle'])), axis_vec)
    m.apply_transform(T)
    return m


def _repair_with_manifold(s):
    """Repair a non-manifold/non-watertight extrusion with manifold3d
    (common with complex holed polygons)"""
    import manifold3d
    m3 = manifold3d.Manifold(mesh=manifold3d.Mesh(
        vert_properties=np.ascontiguousarray(s.vertices, dtype=np.float32),
        tri_verts=np.ascontiguousarray(s.faces, dtype=np.uint32)))
    mm = m3.to_mesh()
    return trimesh.Trimesh(vertices=np.array(mm.vert_properties),
                           faces=np.array(mm.tri_verts), process=False)


def _extrude_robust(poly, thickness):
    """Extrude a 2D polygon into a 3D solid (degenerate faces filtered).
    earcut triangulation emits zero-area triangles on complex holed polygons; after
    extrusion those side walls become non-manifold edges that manifold3d repair
    refuses outright (Not manifold). Filtering the degenerate faces before extrusion
    fixes it."""
    v, f = trimesh.creation.triangulate_polygon(poly)
    a = v[f][:, :, :2]
    cross = (a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1]) \
          - (a[:, 2, 0] - a[:, 0, 0]) * (a[:, 1, 1] - a[:, 0, 1])
    f = f[np.abs(cross) > 1e-12]
    return trimesh.creation.extrude_triangulation(vertices=v, faces=f, height=thickness)


def generate_film(inp, out, cfg, log=print):
    """
    Core pipeline: load model -> extract cross-section -> build film -> boolean union
    -> export

    cfg fields:
        thickness, layer, outward, mode, fill_holes,
        boolean_union, skip_small, skip_large, orientation
    """
    log(f"Loading: {inp}")
    orient = cfg.get('orientation', 'original')
    t0 = float(cfg.get('thickness', 0.1))
    # The slice height is an internal detail: derived from the film thickness
    # (slightly above the underside so the outline is captured)
    layer = cfg.get('layer') or max(0.2, t0)
    # The contact footprint (mesh load + orientation + projected union) comes from the
    # shared cache, so parameter sets already previewed hit it directly
    fp = get_footprint(inp, orient, layer, log)
    mesh = fp['mesh']
    log(f"  Vertices {fp['n_verts']}, faces {fp['n_faces']}")
    if orient != 'original':
        log(f"  Orientation: {ORIENTATIONS.get(orient, {}).get('label', '?')}")

    plate_z = fp['plate_z']
    z_min = mesh.bounds[0][2]
    if abs(plate_z - z_min) > 1e-6:
        log(f"  Build plate Z {plate_z:.2f} (model min {z_min:.2f}, sunken parts avoided)")

    model_area = fp['model_area']
    hole_polys = fp['hole_polys']
    # Contact footprint (manifold horizontal slice, real holes kept; None falls back to
    # the projected outline)
    contact_region = fp.get('contact_region')
    contact_ext = fp.get('contact_ext_polys')
    contact_holes = fp.get('contact_holes')
    ma_geoms = model_area.geoms if model_area.geom_type == 'MultiPolygon' else [model_area]
    log(f"  {len(ma_geoms)} region(s), {len(hole_polys)} hole(s), area {model_area.area:.1f} mm²")

    # Outward boundary
    exteriors = [Polygon(g.exterior.coords) for g in ma_geoms]
    solid = unary_union(exteriors)
    if cfg['mode'] == 'hull':
        film_boundary = solid.convex_hull.buffer(cfg['outward'], join_style=1)
        log(f"  Convex hull + {cfg['outward']} mm offset")
    else:
        film_boundary = solid.buffer(cfg['outward'], join_style=2, mitre_limit=5.0)
        log(f"  Edge offset {cfg['outward']} mm")

    # Film region
    if cfg['fill_holes']:
        # Fill holes: cover the whole area (including directly under the model) and
        # output one continuous film. Slicing then traces the outer outline once and
        # fills the interior, so the film never lifts where the ring meets the model.
        film_2d = film_boundary
        # Skip holes of a given size (use the real holes of the contact footprint; only
        # holes that actually intersect the film region are handled: holes inside the
        # solid body are not in the film, and subtracting them blindly creates
        # self-intersecting slivers whose extrusion is non-manifold)
        holes_src = contact_holes if contact_holes is not None else hole_polys
        skip = []
        if cfg['skip_small'] > 0:
            skip += [h for h in holes_src if h.area < cfg['skip_small'] and h.intersects(film_2d)]
        if cfg['skip_large'] > 0:
            skip += [h for h in holes_src if h.area > cfg['skip_large'] and h.intersects(film_2d)]
        if skip:
            film_2d = film_2d.difference(unary_union(skip))
            log(f"  Holes filled, {len(skip)} hole(s) kept open")
        log("  Mode: fill holes (solid film across the first layer, faster slicing)")
    else:
        cut = unary_union(contact_ext) if contact_ext else solid
        film_2d = film_boundary.difference(cut)

    if film_2d.is_empty or film_2d.area < 1.0:
        raise RuntimeError("Film area is zero — please check your settings")

    # Extrude into a 3D film (buffer noise slivers filtered, manifold3d repair for
    # non-watertight extrusions)
    films = []
    film_area = 0.0
    film_h = t0  # film thickness = the user value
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
                    # non-manifold caused by degenerate triangles: retry after filtering
                    s = _extrude_robust(g, film_h)
                    s.apply_translation([0, 0, plate_z])
                    if not s.is_watertight:
                        s = _repair_with_manifold(s)
            films.append(s)
            film_area += g.area
        except Exception as e:
            log(f"  Warning: extrusion failed {e}")
    if not films:
        raise RuntimeError("No film was generated")

    # Boolean union (single body): merge the films first, then union with the model,
    # which avoids multi-mesh union failures
    if cfg['boolean_union']:
        try:
            films_merged = trimesh.util.concatenate(films)
            result = trimesh.boolean.union([mesh, films_merged], engine='manifold')
            # Remove hollow residue shells created by the boolean (standalone negative
            # volume shells, e.g. air pockets sealed when the film caps a bottom hole)
            # so the output is a clean solid; also report the final solid count for
            # fusion verification
            comps = result.split()
            keep = [c for c in comps if c.volume >= 0]
            dropped = len(comps) - len(keep)
            if dropped:
                result = trimesh.util.concatenate(keep) if len(keep) > 1 else keep[0]
            if len(keep) == 1:
                log(f"  Boolean union done: merged into a single body ({len(result.faces)} faces)" + (f", {dropped} hollow shell(s) removed" if dropped else ""))
            else:
                log(f"  Boolean union done: {len(keep)} bodies (separate, non-touching parts are normal)" + (f", {dropped} hollow shell(s) removed" if dropped else ""))
        except Exception as e:
            result = trimesh.util.concatenate([mesh] + films)
            log(f"  Boolean union failed ({e}), falling back to multiple bodies")
    else:
        result = trimesh.util.concatenate([mesh] + films)

    # Export (format follows the output file extension)
    result.export(out)
    log(f"  Done! {out}")
    log(f"  Film {film_area:.0f} mm², {len(films)} patch(es), {cfg['thickness']} mm")


def convert_only(inp, out, cfg, log=print):
    """Format conversion only (optional orientation rotation), no adhesion film"""
    log(f"Loading: {inp}")
    mesh = load_mesh_cached(inp)
    log(f"  Vertices {len(mesh.vertices)}, faces {len(mesh.faces)}")

    orient = cfg.get('orientation', 'original')
    if orient != 'original':
        label = ORIENTATIONS.get(orient, {}).get('label', '?')
        mesh = apply_orientation(mesh, orient)
        log(f"  Orientation: {label}")

    mesh.export(out)
    log(f"  Done! {out}")




def _contact_section_loops(mesh, plate_z, layer, log=print):
    """Solid contact cross-section: cut a horizontal manifold3d section at plate height,
    keeping real holes. Only solid that actually touches the plate is included
    (overhanging parts naturally do not appear).
    Returns a list of loop coordinate lists [[ [x,y],... ], ...] (winding: outer CCW,
    holes CW, suitable for nonzero fill). Returns None on failure (the caller then
    falls back to the projected outline)."""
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
        log(f"  Warning: contact cross-section failed ({e}), using the projected outline")
        return None


# ── Performance caches ───────────────────────────────────
_MESH_CACHE = {}       # path -> raw mesh (unrotated), avoids re-parsing (31 MB STL ~0.8 s)
_FOOTPRINT_CACHE = {}  # (path, orient, layer) -> full footprint data, shared by preview/generate/inspect
_MESH_LOCKS = {}       # path -> Lock: concurrent loads of the same file parse it once
_FOOTPRINT_LOCKS = {}  # cache_key -> Lock: warm-up and preview/generate never duplicate work
_LOCKS_GUARD = threading.Lock()
_WARM_SEM = threading.Semaphore(1)  # upload warm-up runs serially so bulk uploads cannot starve the UI


def _get_lock(dict_, key):
    with _LOCKS_GUARD:
        lk = dict_.get(key)
        if lk is None:
            lk = threading.Lock()
            dict_[key] = lk
        return lk


def load_mesh_cached(inp):
    """Cache the raw mesh per path; orientation rotation works on a copy so the cached
    object is never modified.
    Per-key lock: when upload warm-up and model_info run concurrently, the same file is
    parsed only once."""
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
    """Parallel union for large inputs: bucket by centroid X (every triangle lands in
    exactly one bucket, and union is associative so the result is identical), union
    inside each bucket on a thread pool (shapely 2.x GEOS releases the GIL), then union
    the bucket results. Measured 1.92 s -> 0.64 s on 71k triangles
    (2.99x, area exactly identical). Small inputs take the plain path to avoid thread
    pool overhead."""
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
    """After upload, warm the footprint cache in the background (default orientation and
    layer height) so previews and generation hit it immediately"""
    with _WARM_SEM:
        try:
            get_footprint(inp_path, orient, layer, log=lambda *a: None)
        except Exception:
            pass


def get_footprint(inp_path, orient, layer, log=print):
    """Shared cache for the contact footprint (mesh load + orientation + projected
    union), used by preview/generate/inspect.
    A hit skips mesh parsing and the union (about 2.4 s saved on 71k faces).
    Per-key lock plus double check: while an upload warm-up thread is computing,
    preview/generate wait and reuse the result."""
    cache_key = (str(inp_path), orient, round(float(layer), 2))
    cached = _FOOTPRINT_CACHE.get(cache_key)
    if cached:
        log("  [cache] Reusing contact footprint, skipping mesh parsing and union")
        return cached
    with _get_lock(_FOOTPRINT_LOCKS, cache_key):
        cached = _FOOTPRINT_CACHE.get(cache_key)
        if cached:
            log("  [cache] Reusing contact footprint, skipping mesh parsing and union")
            return cached
        mesh = apply_orientation(load_mesh_cached(inp_path), orient)
        # split is computed once and shared by the plate height and cross-section
        try:
            comps = mesh.split() or [mesh]
        except Exception:
            comps = [mesh]
        plate_z = find_plate_z(mesh, layer, comps=comps)
        slice_z = plate_z + layer * 0.5
        polys, hole_polys = get_cross_section_polygons(mesh, slice_z, comps=comps)
        if not polys:
            raise RuntimeError("No cross-section found — try a different film thickness or orientation")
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
        # Contact cross-section (manifold horizontal slice, winding preserved:
        # CCW = outer loop, CW = hole).
        # The film is defined by the projection (outer boundary) plus the contact
        # section (inner boundary), see generate_film / build_preview_section.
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
                # Closed shoelace formula (np.roll adds the closing edge; without it a
                # large loop may get the wrong sign)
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


def build_preview_section(inp_path, orient, layer, outward, fill_holes=True, mode='hull', skip_small=0, skip_large=0, bed_w=0, bed_d=0, log=print):
    """
    First-layer preview (same footprint basis as generate_film, shared footprint cache):
    - Model projection = footprint at the slice height (projected triangle union, holes empty)
    - Film = the actual film region (same logic as generate_film: fill holes = solid
      coverage, otherwise a ring-shaped film)
    - A footprint cache hit skips mesh parsing and the union, so it renders instantly
    """
    from shapely.geometry import Polygon as ShpPolygon
    fp = get_footprint(inp_path, orient, layer, log)
    proj_coords = fp['proj_coords']
    model_area = fp['model_area']
    model_ext = fp['model_ext']
    hole_coords = fp['hole_coords']
    hole_polys = fp['hole_polys']
    plate_z = fp['plate_z']
    # Bottom cross-section = contact slice at the plate (already computed by
    # get_footprint; falls back to the projected outline)
    if fp.get('contact_loops'):
        model_ext = fp['contact_loops']

    # Actual film region (fast: based on the cached footprint, same logic as generate_film)
    # The outward boundary comes from the projection; the inner boundary (first-layer
    # footprint) comes from the contact section — together they define the film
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
        # Fill holes (solid coverage): the film covers the whole footprint projection,
        # exactly like the real output. The model projection (top view of the whole
        # model) and the bottom cross-section (contact area) are still drawn, they just
        # overlap the film.
        film_2d = film_boundary
        # Skip holes of a given size (real contact holes; same as generate_film)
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
    # Total film area and overall film size (XY bounding box), for material estimates
    # and build plate fit checks
    film_area = 0.0 if film_2d.is_empty else film_2d.area
    fb = film_boundary.bounds  # 2D: (minx, miny, maxx, maxy)
    film_w, film_d = fb[2] - fb[0], fb[3] - fb[1]
    bed_warning = None
    over = []
    if bed_w > 0 and film_w > bed_w:
        over.append(f"width {film_w:.1f} mm exceeds plate {bed_w:.0f} mm")
    if bed_d > 0 and film_d > bed_d:
        over.append(f"depth {film_d:.1f} mm exceeds plate {bed_d:.0f} mm")
    if over:
        bed_warning = "Exceeds the build plate after adding the film: " + ", ".join(over)
    # The preview only reports holes actually kept open: holes covered by the film are
    # drawn as film; only holes skipped in fill mode (too small/too large) and all holes
    # when fill is off are drawn with the hole legend.
    # Hole source = real holes of the contact section (falls back to projected holes when
    # the contact section fails)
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
    log(f"  Plate {plate_z:.2f}, {len(proj_coords)} projection patch(es), {len(film_regions)} film region(s), {len(holes_out)} hole(s) kept ({len(holes_all_coords)} detected)")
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
    }


def get_model_info(inp):
    """Basic model information (trimmed down to the numbers that matter for printing)"""
    mesh = load_mesh_cached(inp)
    ext = mesh.extents
    vol = abs(mesh.volume) if mesh.is_watertight else None
    area = mesh.area
    est_material = round(vol / 1000 * 1.24, 2) if vol else None
    return {
        'name': Path(inp).name,
        # Adaptive precision for size/surface area: 3 decimals below 1 mm or 0.01 cm² so
        # normalized-unit models do not display as 0
        'extents': [round(e, 3) if e < 1 else round(e, 1) for e in ext],
        'volume_cm3': round(vol / 1000, 2) if vol else None,
        'area_cm2': round(area / 100, 3) if area / 100 < 0.01 else round(area / 100, 1),
        'watertight': mesh.is_watertight,
        'est_material_g': est_material,
    }


# ═══════════════════════════════════════════════════════════
# Output filename templates
# ═══════════════════════════════════════════════════════════

def _fmt_num(v):
    """Number placeholder formatting: drop meaningless trailing zeros
    (0.10 -> 0.1, 7.0 -> 7)"""
    try:
        return '%g' % float(v)
    except Exception:
        return str(v)


def name_params_from_cfg(cfg):
    """Turn the current settings into filename placeholder values (filename builder)"""
    return {
        'thickness': _fmt_num(cfg.get('thickness', 0.1)),
        'outward': _fmt_num(cfg.get('outward', 7.0)),
        'mode': 'hull' if cfg.get('mode', 'hull') == 'hull' else 'edge',
        'holes': 'filled' if cfg.get('fill_holes', True) else 'open',
        'union': 'union' if cfg.get('boolean_union', True) else 'multi',
        'material': str(cfg.get('material') or 'PLA'),
        'film': 'film' if cfg.get('add_film', True) else 'convert',
    }


def render_out_name(stem, ext, tmpl='', orig_name='', params=None):
    """Render the output filename from a template. Placeholders: {stem} = original name
    without extension, {name} = original full filename,
    {ext} = output format extension (no dot), {EXT} = upper-case extension; params
    supplies the parameter placeholders
    ({thickness}/{outward}/{mode}/{holes}/{union}/{material}/{film}).
    Empty/default template = {stem}_filled.{ext}. Path separators and illegal characters
    are stripped after rendering to prevent path traversal."""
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
    # strip path separators and Windows-illegal filename characters
    for ch in '\\/:*?"<>|':
        out = out.replace(ch, '_')
    out = out.strip().lstrip('.') or f"{stem}_filled.{ext}"
    if '.' not in out:
        out += '.' + ext
    return out


# ═══════════════════════════════════════════════════════════
# Web app
# ═══════════════════════════════════════════════════════════

class App:
    def __init__(self):
        self.log_q = queue.Queue()
        self.busy = False
        self.last_result = None  # {'ok': bool, 'msg': str}: latest result, consumed once by the front end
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
        """Push a timestamped line into the log queue"""
        ts = time.strftime('%H:%M:%S')
        self.log_q.put(f"[{ts}] {msg}")

    # ── Single-file generation ───────────────────────────
    def run(self, inp, out, cfg):
        if self.busy:
            return {"error": "busy"}
        self.busy = True
        # Merge with the saved settings (request values win); missing keys fall back to
        # defaults so no KeyError can happen
        merged = {**self.cfg, **{k: v for k, v in cfg.items() if k in self.cfg}}
        threading.Thread(target=self._worker, args=(inp, out, merged), daemon=True).start()
        return {"ok": True}

    def _worker(self, inp, out, cfg):
        try:
            self.log(f"{'=' * 50}")
            self.log(f"{'Format conversion' if not cfg.get('add_film', True) else 'Generate'}: {Path(inp).name}")
            if cfg.get('add_film', True):
                generate_film(inp, out, cfg, log=self.log)
            else:
                convert_only(inp, out, cfg, log=self.log)
            self.log("✅ Done!")
            self.last_result = {'ok': True, 'msg': f"Finished: {Path(out).name}"}
            if self.cfg.get('auto_open'):
                import subprocess
                subprocess.Popen(['explorer', str(Path(out).parent)])
        except Exception as e:
            self.log(f"❌ {e}")
            self.last_result = {'ok': False, 'msg': f"Failed: {e}"}
        finally:
            self.busy = False
            if self.cfg.get('memory'):
                self._save()

    # ── Batch processing ─────────────────────────────────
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
            self.log(f"Batch run: {len(files)} file(s)")
            os.makedirs(outdir, exist_ok=True)
            for i, f in enumerate(files, 1):
                name = Path(f['path']).name
                stem = Path(f['path']).stem
                file_cfg = {**cfg}
                if 'orientation' in f:
                    file_cfg['orientation'] = f['orientation']
                # Per-file overrides (the front end already resolved effective values;
                # only known keys are merged)
                if f.get('params'):
                    file_cfg.update({k: v for k, v in f['params'].items() if k in self.cfg})
                fmt = file_cfg.get('output_fmt', 'stl')
                # A single file may override the output folder (custom output_dir wins)
                file_outdir = file_cfg.get('output_dir') or outdir
                os.makedirs(file_outdir, exist_ok=True)
                outpath = os.path.join(file_outdir, render_out_name(stem, fmt,
                                                                    file_cfg.get('out_name_fmt', ''),
                                                                    name,
                                                                    name_params_from_cfg(file_cfg)))
                self.log(f"[{i}/{len(files)}] {name}" + (" (custom settings)" if f.get('params') else ""))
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
            self.log(f"✅ Batch finished: {ok_count} succeeded, {fail_count} failed")
            self.last_result = {'ok': fail_count == 0,
                                'msg': f"Batch finished: {ok_count} succeeded, {fail_count} failed"}
            if self.cfg.get('auto_open'):
                import subprocess
                subprocess.Popen(['explorer', outdir])
        except Exception as e:
            self.log(f"❌ Batch error: {e}")
            self.last_result = {'ok': False, 'msg': f"Batch error: {e}"}
        finally:
            self.busy = False
            if self.cfg.get('memory'):
                self._save()

    # ── Model info (synchronous, fast) ───────────────────
    def model_info(self, inp):
        try:
            return {"ok": True, "info": get_model_info(inp)}
        except Exception as e:
            # str(e) is empty for AssertionError and friends; fall back to the class name
            # so the front end never gets an empty error message
            return {"error": str(e) or type(e).__name__}

    # ── Logs & status ────────────────────────────────────
    def get_logs(self):
        logs = []
        try:
            while True:
                logs.append(self.log_q.get_nowait())
        except queue.Empty:
            pass
        return logs

    def get_status(self):
        # last_result is consumed once: the front end clears it on poll so notifications
        # never repeat and a page reload does not replay old results
        r = self.last_result
        self.last_result = None
        return {"busy": self.busy, "config": self.cfg, "last_result": r}


app = App()


# ═══════════════════════════════════════════════════════════
# Front-end page
# ═══════════════════════════════════════════════════════════

HTML_PAGE = r'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>FirstCoat — First-Layer Adhesion Film Generator</title>
<link rel="icon" type="image/png" href="data:image/png;base64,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">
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
/* Batch summary sheet: a real table */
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
/* Important centered notices (validation blocks / errors / results) — far more visible than a normal toast */
#toast_center{position:fixed;left:50%;top:50%;transform:translate(-50%,-50%) scale(.92);background:#1c2128;border:1px solid #30363d;border-radius:12px;padding:16px 30px;font-size:16px;font-weight:600;color:#c9d1d9;z-index:10000;opacity:0;transition:opacity .22s,transform .22s;pointer-events:none;box-shadow:0 10px 40px rgba(0,0,0,.55);max-width:72vw;text-align:center;white-space:pre-wrap}
#toast_center.show{opacity:1;transform:translate(-50%,-50%) scale(1)}
#toast_center.ok{border-color:#238636;box-shadow:0 10px 40px rgba(35,134,54,.28)}
#toast_center.err{border-color:#f85149;box-shadow:0 10px 40px rgba(248,81,73,.28)}
/* ── Output folder picker dialog (Windows Explorer style: tree on the left, list on the right) ── */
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
</style>
</head>
<body>
<div class="container">
<div style="position:relative">
<img src="data:image/png;base64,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" alt="" style="height:30px;width:30px;border-radius:7px;vertical-align:middle;margin-right:9px"><h1>FirstCoat <span>v''' + VERSION + r''' — First-Layer Adhesion Film Generator</span>
  <span style="float:right;display:flex;gap:8px;padding-top:2px">
    <button class="btn secondary" onclick="toggleTopPanel('mem')" style="padding:3px 12px;font-size:12px">⚙ Settings</button>
    <button class="btn secondary" onclick="toggleTopPanel('log')" style="padding:3px 12px;font-size:12px">📋 Log</button>
  </span>
</h1>
<div class="top-panel" id="top_mem_panel" style="display:none">
  <div class="row">
    <label class="check"><input type="checkbox" id="memory" checked>Remember settings (auto-save)</label>
    <label class="check"><input type="checkbox" id="auto_open" checked>Open folder when done</label>
  </div>
  <div class="row">
    <button class="btn secondary" onclick="exportCfg()">Export settings...</button>
    <button class="btn secondary" onclick="document.getElementById('importfile').click()">Import settings...</button>
    <input type="file" id="importfile" accept=".json" style="display:none">
  </div>
</div>
<div class="top-panel" id="top_log_panel" style="display:none">
  <div style="display:flex;gap:6px;margin-bottom:6px;justify-content:flex-end">
    <button class="btn secondary" style="padding:2px 10px;font-size:11px" onclick="exportLog()">Export</button>
    <button class="btn secondary" style="padding:2px 10px;font-size:11px" onclick="document.getElementById('log').innerHTML=''">Clear</button>
  </div>
  <div class="log" id="log"></div>
</div>
</div>

<div class="layout">
<!-- ═══ Left column: settings ═══ -->
<div class="col-left">

<!-- Files -->
<div class="card">
  <h2>Files <span id="file_count" style="color:#484f58;font-weight:normal"></span></h2>
  <div class="drop" id="drop" onclick="document.getElementById('fileinput').click()">
    Drag files here, or click to browse<br>
    <small style="color:#484f58">Supported formats: STL / 3MF / OBJ / PLY / GLTF / GLB / STEP / IGES / DAE / OFF / BINVOX</small>
    <input type="file" id="fileinput" accept=".stl,.3mf,.obj,.ply,.gltf,.glb,.step,.stp,.iges,.igs,.dae,.off,.binvox" multiple style="display:none">
  </div>
  <!-- File search (top of the list) -->
  <div class="row" id="file_search_bar" style="display:none;gap:6px;margin-top:8px">
    <label class="check" style="flex:0 0 auto;white-space:nowrap"><input type="checkbox" id="check_all" checked onchange="toggleCheckAll()">Select all</label>
    <input type="text" id="file_search" placeholder="Search filenames, press Enter to jump…" style="flex:1" onkeydown="if(event.key==='Enter')jumpToFile(1)">
    <button class="btn secondary" style="padding:3px 10px;font-size:12px" onclick="jumpToFile(1)">Next ▾</button>
    <button class="btn secondary" style="padding:3px 10px;font-size:12px" onclick="jumpToFile(-1)">Previous ▴</button>
  </div>
  <!-- File list (scrolling window) -->
  <div class="file-list" id="filelist"></div>
  <!-- Drag to resize the list height -->
  <div class="file-list-resize" id="filelist_resize" title="Drag to change how many files are shown at once" style="display:none"></div>
  <!-- Collapse button (centered under the list) -->
  <div id="collapse_bar2" style="display:none;text-align:center;margin-top:6px">
    <button class="btn secondary" id="collapse_btn1" style="padding:3px 14px;font-size:12px" onclick="toggleFileList()">Collapse ▲</button>
  </div>
</div>

<!-- Batch settings -->
<div class="card">
  <h2>Batch settings</h2>
  <div class="row">
    <label>Orientation</label>
    <select id="batch_orient" style="width:auto;background:#0d1117;border:1px solid #30363d;color:#c9d1d9;padding:2px 6px;border-radius:4px;font-size:12px">
      <option value="">Not set (keep each file as it is)</option>
      <option value="original">As loaded</option>
      <option value="flip_180">Flip 180°</option>
      <option value="rot_x_90">Rotate X 90°</option>
      <option value="rot_x_-90">Rotate X -90°</option>
      <option value="rot_y_90">Rotate Y 90°</option>
      <option value="rot_y_-90">Rotate Y -90°</option>
    </select>
  </div>
  <div class="row">
    <label class="check"><input type="checkbox" id="add_film" checked>Generate adhesion film</label>
    <small style="color:#484f58" id="film_hint">Unchecked = format conversion only (rotation still applies), no adhesion film</small>
  </div>
  <div id="film_params">
  <div class="sub-params">
    <div class="sub-label">Film settings</div>
    <div class="row">
      <span class="pgroup">
        <label>Thickness (mm)</label><input type="number" id="thickness" style="width:64px;flex:none" step="0.05" min="0.05" max="5" onchange="requestPreview()" value="0.1" title="Film thickness">
      </span>
      <span class="pgroup">
        <label>Outward offset (mm)</label><input type="number" id="outward" style="width:64px;flex:none" step="1" min="0" max="50" onchange="requestPreview()">
      </span>
    </div>
    <div class="row radio">
      <label>Outline mode</label>
      <label><input type="radio" name="mode" value="hull" checked onchange="requestPreview()">Convex hull coverage</label>
      <label><input type="radio" name="mode" value="edge" onchange="requestPreview()">Edge offset (equal distance)</label>
    </div>
    <div class="row">
      <label class="check"><input type="checkbox" id="fill_holes" checked onchange="toggleFillHoles()">Fill holes</label>
      <label class="check"><input type="checkbox" id="boolean_union" checked>Boolean union (single body)</label>
    </div>
    <div class="sub-params" id="skip_params">
      <div class="row">
        <span class="pgroup">
          <label class="check"><input type="checkbox" id="skip_small_en" onchange="requestPreview()">Skip holes smaller than</label>
          <input type="number" id="skip_small" value="2" step="0.5" min="0" style="width:60px" onchange="requestPreview()">
          <span style="color:#484f58;font-size:11px">mm²</span>
        </span>
        <span class="pgroup">
          <label class="check"><input type="checkbox" id="skip_large_en" onchange="requestPreview()">Skip holes larger than</label>
          <input type="number" id="skip_large" value="0" step="10" min="0" style="width:60px" onchange="requestPreview()">
          <span style="color:#484f58;font-size:11px">mm²</span>
        </span>
      </div>
    </div>
  </div>
  </div><!-- /film_params -->
  <div class="row">
    <label>Output folder</label>
    <div class="col"><input type="text" id="outdir" placeholder="Output folder, e.g. D:\prints"></div>
    <button class="btn secondary" onclick="pickOutputDir()">Browse...</button>
  </div>
  <div class="row">
    <label>Filename pattern</label>
    <div class="col"><input type="text" id="outname_fmt" placeholder="Empty = name_filled.ext, or use the chip builder" spellcheck="false" oninput="nmPreview()"></div>
    <button class="btn secondary" id="nm_toggle_btn" onclick="toggleNameBuilder()">🧩 Filename builder</button>
  </div>
  <div id="name_builder" style="display:none;background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:10px 12px;margin:-2px 0 10px">
    <div style="font-size:12px;color:#8b949e;margin-bottom:6px">Click the chips below to build the filename pattern you want:</div>
    <div style="margin-bottom:6px"><span style="font-size:12px;color:#58a6ff;margin-right:6px">Name</span><span class="nm-chips" id="nm_g1"></span></div>
    <div style="margin-bottom:6px"><span style="font-size:12px;color:#58a6ff;margin-right:6px">Settings</span><span class="nm-chips" id="nm_g2"></span></div>
    <div style="margin-bottom:8px"><span style="font-size:12px;color:#58a6ff;margin-right:6px">Symbols</span><span class="nm-chips" id="nm_g3"></span></div>
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
      <button class="btn secondary" style="padding:3px 12px;font-size:12px" onclick="nmUndo()">Undo</button>
      <button class="btn secondary" style="padding:3px 12px;font-size:12px" onclick="nmClear()">Clear</button>
      <span id="nm_preview" style="font-size:12px;color:#3fb68b;font-family:Consolas,monospace"></span>
    </div>
  </div>
  <div class="row">
    <label>Format</label>
    <select id="outfmt" style="width:auto">
      <option value="stl" selected>STL</option>
      <option value="3mf">3MF</option>
      <option value="obj">OBJ</option>
      <option value="ply">PLY</option>
      <option value="gltf">GLTF</option>
      <option value="off">OFF</option>
      <option value="dae">DAE</option>
    </select>
    <label style="margin-left:12px">Build plate (mm)</label>
    <input type="number" id="bed_w" placeholder="W" min="0" step="10" style="width:64px" title="Build plate width, leave empty to skip the check">
    <input type="number" id="bed_d" placeholder="D" min="0" step="10" style="width:64px" title="Build plate depth, leave empty to skip the check">
    <span style="font-size:11px;color:#484f58">Leave empty to skip</span>
  </div>
  <div class="row" style="margin-top:4px;justify-content:flex-end">
    <button class="btn" onclick="applyBatchParams()" style="padding:5px 16px;font-size:13px">Apply to selected files</button>
  </div>
</div>

</div><!-- /col-left -->

<!-- ═══ Right column: preview + generate + output ═══ -->
<div class="col-right">

<!-- First-layer preview (with model info) -->
<div class="card" id="section_card">
  <h2 style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">First-layer preview
    <select id="material_sel" onchange="onMaterialChange()" title="Material (affects the weight estimate)"
      style="width:auto;font-size:12px;font-weight:normal;text-transform:none;background:#161b22;color:#c9d1d9;border:1px solid #30363d;border-radius:4px;padding:1px 4px">
      <option value="PLA">PLA · 1.24 g/cm³</option>
      <option value="ABS">ABS · 1.04 g/cm³</option>
      <option value="PETG">PETG · 1.27 g/cm³</option>
      <option value="TPU">TPU · 1.21 g/cm³</option>
      <option value="PA">Nylon PA · 1.14 g/cm³</option>
      <option value="PC">PC · 1.20 g/cm³</option>
      <option value="PP">PP · 0.90 g/cm³</option>
      <option value="CUSTOM">Custom material…</option>
    </select>
    <span id="custom_density_wrap" style="display:none;align-items:center;gap:4px;margin-left:2px;text-transform:none">
      <input type="number" id="custom_density" value="1.24" step="0.01" min="0.5" max="3"
        style="width:62px;padding:1px 4px;font-size:12px;background:#0d1117;border:1px solid #30363d;color:#c9d1d9;border-radius:4px"
        onchange="onMaterialChange()" oninput="onMaterialChange()">
      <span style="font-size:12px;color:#8b949e">g/cm³</span>
    </span>
  </h2>
  <div class="model-info show" id="modelinfo" style="display:block;margin-bottom:8px">Load a file to see its details</div>
  <div id="preview_param_hint" style="margin-bottom:6px"></div>
  <div id="section_progress" style="display:none;margin-bottom:8px">
    <div style="font-size:12px;color:#8b949e;margin-bottom:4px">Computing the projected cross-section, please wait...</div>
    <div class="progress active" style="display:block"></div>
  </div>
  <div style="position:relative">
    <button class="btn secondary" style="position:absolute;top:6px;right:6px;z-index:5;padding:2px 10px;font-size:11px" onclick="openZoom()" title="Open the first-layer preview at full size">⛶ Expand</button>
    <div id="section_svg" style="width:100%;min-height:120px;max-height:420px;background:#0d1117;border-radius:6px;overflow:hidden;display:flex;align-items:center;justify-content:center">
      <span style="color:#484f58;font-size:13px">Load a file to see the preview</span>
    </div>
  </div>
  <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap">
    <label class="lg-item" id="lg_item_projection" title="Click to show/hide this layer"><input type="checkbox" checked onchange="toggleLayer('projection',this.checked)" style="margin:0"> <span style="display:inline-block;width:10px;height:10px;background:#274568;border:1px solid #58a6ff;border-radius:2px"></span> Model projection</label>
    <label class="lg-item" id="lg_item_film" title="Film area, including filled holes"><input type="checkbox" checked onchange="toggleLayer('film',this.checked)" style="margin:0"> <span style="display:inline-block;width:10px;height:10px;background:#1f4b40;border:1px solid #3fb68b;border-radius:2px"></span> Film</label>
    <label class="lg-item" id="lg_item_exterior" title="Click to show/hide this layer"><input type="checkbox" checked onchange="toggleLayer('exterior',this.checked)" style="margin:0"> <span style="display:inline-block;width:10px;height:10px;background:#1e3a5c;border:1px solid #58a6ff;border-radius:2px"></span> Contact footprint</label>
    <label class="lg-item" id="lg_item_holes" title="Holes left open (not filmed)"><input type="checkbox" checked onchange="toggleLayer('holes',this.checked)" style="margin:0"> <span style="display:inline-block;width:10px;height:10px;background:#423365;border:1px solid #a371f7;border-radius:2px"></span> Holes</label>
  </div>
  <div id="section_extra"></div>
</div>

<!-- Action buttons (bottom of the right column) -->
<div class="card">
  <button class="btn" id="btnRun" onclick="doRun()" style="width:100%;margin-bottom:8px;padding:10px 18px;font-size:15px">🚀 Start</button>
  <div style="display:flex;gap:8px">

    <button class="btn secondary" id="btnSummary" onclick="generateBatchSummary()" style="flex:1;padding:7px 10px">📊 Batch summary sheet</button>
  </div>
  <div class="progress" id="progress"></div>
</div>

</div><!-- /col-right -->
</div><!-- /layout -->
</div>

<!-- Export preview dialog (summary sheet / log: shown first, download only if needed) -->
<div id="export_modal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,0.6);z-index:9998;align-items:center;justify-content:center">
  <div style="background:#161b22;border:1px solid #30363d;border-radius:8px;max-width:80vw;max-height:80vh;display:flex;flex-direction:column;padding:14px">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
      <strong id="export_title" style="color:#58a6ff">Export preview</strong>
      <span>
        <button class="btn secondary" style="padding:2px 10px;font-size:12px" onclick="downloadExport()">Download</button>
        <button class="btn secondary" style="padding:2px 10px;font-size:12px" onclick="closeExport()">Close</button>
      </span>
    </div>
    <pre id="export_content" style="flex:1;overflow:auto;background:#0d1117;border-radius:6px;padding:10px;font-size:12px;color:#c9d1d9;white-space:pre-wrap;word-break:break-all;max-height:60vh"></pre>
  </div>
</div>

<!-- Output folder picker (in-page dialog, themed; replaces the system dialog) -->
<div id="folder_modal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,0.6);z-index:9998;align-items:center;justify-content:center">
  <div class="fm-panel">
    <div class="fm-titlebar">
      <span class="fm-title"><span class="fm-ico"><svg viewBox="0 0 16 16" width="15" height="15"><path d="M1 4.5C1 3.11929 2.11929 2 3.5 2H5.58579C5.98361 2 6.36514 2.15804 6.64645 2.43934L8 3.79289L5.93934 5.85355C5.84557 5.94732 5.71839 6 5.58579 6H1V4.5ZM1 7V11.5C1 12.8807 2.11929 14 3.5 14H12.5C13.8807 14 15 12.8807 15 11.5V6.5C15 5.11929 13.8807 4 12.5 4H9.20711L6.64645 6.56066C6.36514 6.84197 5.98361 7 5.58579 7H1Z" fill="#f2b950"/></svg></span>Select output folder</span>
      <span class="fm-close" onclick="closeFolderModal()">✕</span>
    </div>
    <div class="fm-body">
      <div class="fm-tree" id="fm_tree"></div>
      <div class="fm-main">
        <div class="fm-crumbs" id="fm_crumbs"></div>
        <div class="fm-toolbar">
          <button id="fm_up" class="fm-tbtn" onclick="fmUp()"><span class="fm-ibox" style="margin-right:5px"><svg viewBox="0 0 16 16" width="13" height="13"><path d="M8.00001 14C7.58579 14 7.25001 13.6642 7.25001 13.25V4.46302L4.30894 7.75009C4.03274 8.05878 3.5586 8.08512 3.24991 7.80893C2.94122 7.53273 2.91488 7.05859 3.19108 6.7499L7.44107 1.9999C7.58335 1.84089 7.78663 1.75 8 1.75C8.21338 1.75 8.41666 1.84089 8.55894 1.9999L12.8089 6.7499C13.0851 7.05859 13.0588 7.53273 12.7501 7.80893C12.4414 8.08512 11.9673 8.05878 11.6911 7.75009L8.75001 4.46302V13.25C8.75001 13.6642 8.41422 14 8.00001 14Z" fill="currentColor"/></svg></span>Up</button>
          <button class="fm-tbtn" onclick="fmGoTop()"><span class="fm-ibox" style="margin-right:5px"><svg viewBox="0 0 16 16" width="13" height="13"><path d="M3.50098 2C2.67255 2 2.00098 2.67157 2.00098 3.5V10.4971C2.00098 11.3256 2.67255 11.9971 3.50098 11.9971H6.00012V13H4.49573C4.21959 13 3.99573 13.2239 3.99573 13.5C3.99573 13.7761 4.21959 14 4.49573 14H11.5001C11.7763 14 12.0001 13.7761 12.0001 13.5C12.0001 13.2239 11.7763 13 11.5001 13H10.0001V11.9971H12.501C13.3294 11.9971 14.001 11.3256 14.001 10.4971V3.5C14.001 2.67157 13.3294 2 12.501 2H3.50098ZM9.00012 11.9971V13H7.00012V11.9971H9.00012Z" fill="#58a6ff"/></svg></span>This PC</button>
          <button class="fm-tbtn" onclick="fmRefresh()"><span class="fm-ibox" style="margin-right:5px"><svg viewBox="0 0 16 16" width="13" height="13"><path d="M3.5 8C3.5 5.51472 5.51472 3.5 8 3.5C9.33213 3.5 10.5296 4.07854 11.3543 5H9.75C9.33579 5 9 5.33579 9 5.75C9 6.16421 9.33579 6.5 9.75 6.5H12.75C13.1642 6.5 13.5 6.16421 13.5 5.75V2.75C13.5 2.33579 13.1642 2 12.75 2C12.3358 2 12 2.33579 12 2.75V3.52793C10.9389 2.57829 9.53718 2 8 2C4.68629 2 2 4.68629 2 8C2 11.3137 4.68629 14 8 14C11.0248 14 13.5257 11.7624 13.9399 8.85192C13.9982 8.44184 13.7131 8.0621 13.303 8.00374C12.8929 7.94538 12.5132 8.23052 12.4548 8.6406C12.1444 10.8222 10.2675 12.5 8 12.5C5.51472 12.5 3.5 10.4853 3.5 8Z" fill="currentColor"/></svg></span>Refresh</button>
          <button class="fm-tbtn" onclick="fmMkdir()"><span class="fm-ibox" style="margin-right:5px"><svg viewBox="0 0 16 16" width="13" height="13"><path d="M1 4.5C1 3.11929 2.11929 2 3.5 2H5.58579C5.98361 2 6.36514 2.15804 6.64645 2.43934L8 3.79289L5.93934 5.85355C5.84557 5.94732 5.71839 6 5.58579 6H1V4.5ZM1 7V11.5C1 12.8807 2.11929 14 3.5 14H6.59971C6.21628 13.2499 6 12.4002 6 11.5C6 8.46243 8.46243 6 11.5 6C12.8296 6 14.0491 6.47182 15 7.25716V6.5C15 5.11929 13.8807 4 12.5 4H9.20711L6.64645 6.56066C6.36514 6.84197 5.98361 7 5.58579 7H1ZM16 11.5C16 13.9853 13.9853 16 11.5 16C9.01472 16 7 13.9853 7 11.5C7 9.01472 9.01472 7 11.5 7C13.9853 7 16 9.01472 16 11.5ZM12 9.5C12 9.22386 11.7761 9 11.5 9C11.2239 9 11 9.22386 11 9.5V11H9.5C9.22386 11 9 11.2239 9 11.5C9 11.7761 9.22386 12 9.5 12H11V13.5C11 13.7761 11.2239 14 11.5 14C11.7761 14 12 13.7761 12 13.5V12H13.5C13.7761 12 14 11.7761 14 11.5C14 11.2239 13.7761 11 13.5 11H12V9.5Z" fill="currentColor"/></svg></span>New folder</button>
          <span style="flex:1"></span>
          <span class="fm-hint">Double-click to open · Enter to choose</span>
        </div>
        <div class="fm-list" id="fm_list"></div>
      </div>
    </div>
    <div class="fm-pathrow">
      <label>Path</label>
      <input type="text" id="fm_path" placeholder="Type a path directly, e.g. D:\\prints" onkeydown="if(event.key==='Enter')fmConfirm()">
    </div>
    <div class="fm-footer">
      <span style="font-size:11px;color:#484f58" id="fm_selected_hint"></span>
      <span style="flex:1"></span>
      <span class="fm-syslink" onclick="pickOutputDirSystem()">Use system dialog…</span>
      <button class="btn secondary" style="padding:6px 14px" onclick="closeFolderModal()">Cancel</button>
      <button class="btn" style="padding:6px 16px" onclick="fmConfirm()">Select this folder</button>
    </div>
  </div>
</div>

<!-- Toast -->
<div class="toast" id="toast"></div>
<div id="toast_center"></div>

<!-- First-layer preview zoom overlay: zoom + drag to pan -->
<div id="zoom_overlay" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,0.78);z-index:1000;align-items:center;justify-content:center" onclick="if(event.target===this)closeZoom()">
  <div style="position:relative;width:70vw;height:80vh;background:#0d1117;border:1px solid #30363d;border-radius:10px;overflow:hidden">
    <div style="position:absolute;top:8px;right:12px;z-index:2;display:flex;gap:6px">
      <button class="btn secondary" onclick="zoomStep(1.25)" title="Zoom in">＋</button>
      <button class="btn secondary" onclick="zoomStep(0.8)" title="Zoom out">－</button>
      <button class="btn secondary" onclick="zoomReset()">Reset</button>
      <button class="btn secondary" onclick="closeZoom()">✕ Close</button>
    </div>
    <div style="position:absolute;bottom:8px;left:12px;font-size:11px;color:#484f58;z-index:2">Scroll to zoom · drag to pan</div>
    <div id="zoom_svg" style="width:100%;height:100%;cursor:grab;transform-origin:center center"
      onmousedown="zoomStart(event)" onwheel="zoomWheel(event)"></div>
  </div>
</div>

<!-- Per-file / batch parameter panel: initial values come from the current global settings
     (in single-file mode the file's own custom values) -->
<!-- The centered parameter dialog was removed: per-file settings are now an inline drop-down (toggleParamPanel) -->


<script>
// Global error handler: show errors on the page for easier debugging
window.onerror = function(msg, url, line, col, err) {
    const el = document.createElement('div');
    el.style.cssText = 'position:fixed;bottom:10px;left:10px;background:#f85149;color:#fff;padding:8px 14px;border-radius:6px;font-size:12px;z-index:9999;max-width:600px';
    el.textContent = `JS Error: ${msg} (line ${line})`;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 8000);
    return false;
};

// HTML escaping: any dynamic value spliced into innerHTML / insertAdjacentHTML
// (file names, folder names, server error messages, log lines) must pass through
// here first, so a maliciously named file/folder cannot inject HTML or script
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

// ═══════════════════════════════════════════════════════════
// Adhesion film switch: collapse/expand the film settings (they are meaningless when no film is generated)
document.getElementById('add_film').onchange = function() {
    const on = this.checked;
    document.getElementById('film_params').style.display = on ? '' : 'none';
    document.getElementById('film_hint').textContent = on ? '' : 'Unchecked = format conversion only (rotation still applies), no adhesion film';
};

// ═══════════════════════════════════════════════════════════
// Global state
// ═══════════════════════════════════════════════════════════
let fileQueue = [];  // [{file, serverPath, name, size, orientation}]
const MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024;  // matches backend MAX_UPLOAD_BYTES (2 GiB): oversized files are blocked client-side without uploading
const VALID_EXTS = ['.stl','.3mf','.obj','.ply','.gltf','.glb','.step','.stp','.iges','.igs','.dae','.off','.binvox'];

// ═══════════════════════════════════════════════════════════
// Toast notifications
// ═══════════════════════════════════════════════════════════
let _toastTimer = null, _toastCTimer = null;
// Validation blocks/errors (type='err') and important results (center=true) are shown in
// the middle of the screen: impossible to miss, no interruption.
// Routine progress messages still use the small strip in the top-right corner.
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
// File management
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
            toast('Unsupported format: ' + f.name, 'err');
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
    // drop this file's preview cache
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
            if (!f.tooLarge) { f.tooLarge = true; toast('File exceeds the 2 GiB limit, not uploaded: ' + f.name, 'err'); }
            continue;
        }
        try {
            const r = await fetch('/api/upload', {
                method: 'POST',
                headers: { 'X-Filename': encodeURIComponent(f.name) },
                body: f.file
            });
            const d = await r.json();
            if (d.error) { toast('Upload failed: ' + d.error, 'err'); continue; }
            f.serverPath = d.path;
            uploaded++;
            // prefetch model info right after upload (cached, so clicks are instant)
            fetchModelInfo(f);
            if (i === 0) selectFile(0);
        } catch (e) {
            toast('Upload error: ' + e.message + netHint(e), 'err');
        }
    }
    if (uploaded) toast(`${uploaded} file(s) loaded`, 'ok');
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
        // if this file is the selected one, refresh the panel right away
        if (fileQueue[selectedFileIdx] === f) displayModelInfo(f.info);
    } catch (e) {}
}

function netHint(e){
    if (e && (e.name === 'TypeError' || /fetch|NetworkError|network/i.test(e.message || '')))
        return ' | Cannot reach the local service: its console window may have been closed - double-click run.bat again, then refresh this page';
    return '';
}

let selectedFileIdx = -1;
let fileListCollapsed = false;

function toggleFileList() {
    fileListCollapsed = !fileListCollapsed;
    const collapsed = fileListCollapsed;
    const fl = document.getElementById('filelist');
    // collapsing does not hide the list, it just caps the height to the first 3 files;
    // expanding clears any height set by dragging
    fl.classList.toggle('collapsed', collapsed);
    if (!collapsed) fl.style.maxHeight = '';
    // the button stays visible in both states (fix: it used to vanish when collapsed)
    document.getElementById('collapse_bar2').style.display = (fileQueue.length > 0) ? '' : 'none';
    // keep label and colour in sync
    const txt = collapsed ? 'Expand all ▼' : 'Collapse ▲';
    const btn1 = document.getElementById('collapse_btn1');
    btn1.textContent = txt;
    // collapsed state: highlight the button in amber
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
    toast(`Orientation applied to ${count} file(s)`, 'ok');
}

// ═══ Per-file / batch setting overrides ═══
let _openParamIdx = -1;
let _paramMaxHSaved = null;  // list height before expanding custom settings (restored on close)
let _paramScrollSaved = null;  // list scroll position before expanding (restored on close)

// Raw values of the global settings (skip switches included, used to refill the panel)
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

// Effective settings for a file: global settings plus per-file overrides (skip values
// resolved from their switches), same shape as getCfg()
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

// Preview hint: does this file use custom settings?
function updateParamHint(f) {
    const el = document.getElementById('preview_param_hint');
    if (el) el.innerHTML = (f && f.params)
        ? '<span style="font-size:12px;color:#58a6ff">⚙ This file uses custom settings (the preview follows them)</span>'
        : '';
}

// Batch settings -> apply to selected files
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
    if (!count) { toast('Select the files to apply settings to first', 'err'); return; }
    toast(`Batch settings applied to ${count} file(s)` + (orient ? ' (orientation included)' : ''), 'ok');
    renderFileList();
    requestPreview();
}

// File search: jump to the next/previous match and select it
let _searchIdx = 0;
function jumpToFile(dir) {
    const q = document.getElementById('file_search').value.trim().toLowerCase();
    if (!q) { toast('Enter a filename keyword', 'err'); return; }
    const names = fileQueue.map(f => f.name.toLowerCase());
    if (!names.some(n => n.includes(q))) { toast('No matching files', 'err'); return; }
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
            toast(`Match ${rank}/${total}: ${fileQueue[idx].name}`, 'ok');
            return;
        }
    }
}

// Top-bar panels (Settings / Log): only one open at a time
function toggleTopPanel(name) {
    const map = {mem: 'top_mem_panel', log: 'top_log_panel'};
    for (const k in map) {
        const p = document.getElementById(map[k]);
        if (k === name) p.style.display = (p.style.display === 'none') ? 'block' : 'none';
        else p.style.display = 'none';
    }
    if (name === 'log' && document.getElementById('top_log_panel').style.display === 'block') pollLogs();
}

// Drag the handle under the list to resize it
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

// Small per-row settings summary: the settings actually used for that file
function paramSummary(f) {
    const c = effRunCfg(f);
    return `${c.thickness}mm · offset ${c.outward}mm · ${c.fill_holes ? 'holes filled' : 'holes open'} · ${c.mode === 'hull' ? 'hull' : 'edge'}${c.add_film ? '' : ' · convert only'}`;
}

// Per-file settings: inline drop-down panel (changes apply immediately, preview updates live)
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
        <label>Orientation</label>
        <select id="fp_orientation" style="width:auto" onchange="liveFileParam()">
          <option value="">Default orientation</option>
          <option value="original">As loaded</option>
          <option value="flip_180">Flip 180°</option>
          <option value="rot_x_90">Rotate X 90°</option>
          <option value="rot_x_-90">Rotate X -90°</option>
          <option value="rot_y_90">Rotate Y 90°</option>
          <option value="rot_y_-90">Rotate Y -90°</option>
        </select>
      </div>
      <div class="row"><label class="check"><input type="checkbox" id="fp_add_film" ${c.add_film ? 'checked' : ''} onchange="toggleFpFilm();liveFileParam()">Generate adhesion film</label></div>
      <div class="sub-params" id="fp_film_params" style="${c.add_film ? '' : 'display:none'}">
        <div class="sub-label">Film settings</div>
        <div class="row">
          <span class="pgroup">
            <label>Thickness</label><input type="number" id="fp_thickness" style="width:64px" step="0.05" min="0.05" max="5" value="${c.thickness}" onchange="liveFileParam()">
          </span>
          <span class="pgroup">
            <label>Outward offset</label><input type="number" id="fp_outward" style="width:64px" step="1" min="0" max="50" value="${c.outward}" onchange="liveFileParam()">
          </span>
        </div>
        <div class="row radio">
          <label>Outline mode</label>
          <label><input type="radio" name="fp_mode" value="hull" ${c.mode === 'hull' ? 'checked' : ''} onchange="liveFileParam()">Convex hull coverage</label>
          <label><input type="radio" name="fp_mode" value="edge" ${c.mode === 'edge' ? 'checked' : ''} onchange="liveFileParam()">Edge offset</label>
        </div>
        <div class="row">
          <label class="check"><input type="checkbox" id="fp_fill_holes" ${c.fill_holes ? 'checked' : ''} onchange="toggleFpFillHoles();liveFileParam()">Fill holes</label>
          <label class="check"><input type="checkbox" id="fp_boolean_union" ${c.boolean_union ? 'checked' : ''} onchange="liveFileParam()">Boolean union</label>
        </div>
        <div class="sub-params" id="fp_skip_params" style="${c.fill_holes ? '' : 'display:none'}">
          <div class="row">
            <span class="pgroup">
              <label class="check"><input type="checkbox" id="fp_skip_small_en" ${c.skip_small > 0 ? 'checked' : ''} onchange="liveFileParam()">Skip holes smaller than</label>
              <input type="number" id="fp_skip_small" value="${c.skip_small || 2}" step="0.5" min="0" style="width:60px" onchange="liveFileParam()">
              <span style="color:#484f58;font-size:11px">mm²</span>
            </span>
            <span class="pgroup">
              <label class="check"><input type="checkbox" id="fp_skip_large_en" ${c.skip_large > 0 ? 'checked' : ''} onchange="liveFileParam()">Skip holes larger than</label>
              <input type="number" id="fp_skip_large" value="${c.skip_large || 0}" step="10" min="0" style="width:60px" onchange="liveFileParam()">
              <span style="color:#484f58;font-size:11px">mm²</span>
            </span>
          </div>
        </div>
      </div>
      <div class="row">
        <label>Output folder</label>
        <input type="text" id="fp_outdir" value="${(f.params && f.params.output_dir) || ''}" placeholder="Empty = use the batch folder on the left" style="flex:1" onchange="liveFileParam()">
        <button class="btn secondary" onclick="openFolderModal('fp_outdir')">Browse...</button>
      </div>
      <div class="row">
        <label>Output format</label>
        <select id="fp_outfmt" style="width:auto" onchange="liveFileParam()">
          <option value="">Follow batch settings</option>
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
        <label>Filename pattern</label>
        <input type="text" id="fp_name_tmpl" value="${(f.params && f.params.out_name_fmt) || ''}" placeholder="Empty = name_filled.ext, or use the chip builder" style="flex:1" oninput="fpnmPreview()" onchange="liveFileParam()">
        <button class="btn secondary" id="fpnm_toggle_btn" onclick="toggleFpNameBuilder()">🧩 Filename builder</button>
      </div>
      <div id="fp_name_builder" style="display:none;background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:10px 12px;margin:-2px 0 10px">
        <div style="font-size:12px;color:#8b949e;margin-bottom:6px">Click the chips below to build the filename pattern you want:</div>
        <div style="margin-bottom:6px"><span style="font-size:12px;color:#58a6ff;margin-right:6px">Name</span><span class="nm-chips" id="fpnm_g1"></span></div>
        <div style="margin-bottom:6px"><span style="font-size:12px;color:#58a6ff;margin-right:6px">Settings</span><span class="nm-chips" id="fpnm_g2"></span></div>
        <div style="margin-bottom:8px"><span style="font-size:12px;color:#58a6ff;margin-right:6px">Symbols</span><span class="nm-chips" id="fpnm_g3"></span></div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <button class="btn secondary" style="padding:3px 12px;font-size:12px" onclick="fpnmUndo()">Undo</button>
          <button class="btn secondary" style="padding:3px 12px;font-size:12px" onclick="fpnmClear()">Clear</button>
          <span id="fpnm_preview" style="font-size:12px;color:#3fb68b;font-family:Consolas,monospace"></span>
        </div>
      </div>
      <div class="pm-btns">
        <button class="btn secondary" onclick="resetFileParams(${idx})">Reset to batch defaults</button>
        <button class="btn secondary" onclick="closeParamPanel()">Collapse</button>
      </div>`;
    rows[idx].after(div);
    document.getElementById('fp_orientation').value = f.orientation || '';
    document.getElementById('fp_outfmt').value = (f.params && f.params.output_fmt) || '';
    initFpNameBuilder();
    fpnmPreview();
    // Grow the list container to exactly fit this row plus the custom panel (this row
    // scrolls to the top), and restore the previous size when collapsed
    const fl = document.getElementById('filelist');
    if (fl) {
        if (_paramMaxHSaved === null) {
            _paramMaxHSaved = fl.style.maxHeight || getComputedStyle(fl).maxHeight;
            _paramScrollSaved = fl.scrollTop;
        }
        requestAnimationFrame(() => {
            const flR = fl.getBoundingClientRect();
            const rowR = rows[idx].getBoundingClientRect();
            fl.scrollTop += (rowR.top - flR.top);  // this row to the top, other rows scroll away
            fl.style.maxHeight = (rowR.height + div.offsetHeight + 14) + 'px';
            div.scrollIntoView({block: 'nearest'});
        });
    }
}

function closeParamPanel() {
    const p = document.getElementById('open_param_panel');
    if (p) p.remove();
    _openParamIdx = -1;
    // restore the container height and scroll position from before expanding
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

// Inline drop-down edit -> write straight into f.params and recompute the preview
// (the list is not rebuilt, so focus is never lost)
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
    // update only this row's summary and gear state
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
    const f = fileQueue[idx];
    // update the highlight
    document.querySelectorAll('.file-item').forEach((el, i) => {
        el.style.borderColor = (i === idx) ? '#58a6ff' : '';
        el.style.background = (i === idx) ? '#0d1b2a' : '';
    });
    // show model info: instant when cached, otherwise request it
    if (f && f.info) {
        displayModelInfo(f.info);
    } else if (f && f.serverPath) {
        displayModelInfo(null);
        fetchModelInfo(f);
    }
    // cross-section preview: instant on a cache hit, otherwise ask the backend
    // (customised files use their own settings in the cache key)
    if (f && f.serverPath) {
        const cfg = effRunCfg(f);
        const orient = f.orientation || 'original';
        const key = previewKey(f, cfg, orient);
        if (_previewCache[key]) {
            if (previewAbort) previewAbort.abort();  // cancel in-flight requests so a stale response cannot overwrite the cached preview
            _lastPreview = _previewCache[key];
            renderPreviewSVG(_lastPreview.section, _lastPreview.film_area, _lastPreview.bed_warning, _lastPreview.film_bounds, _lastPreview.model_area, _lastPreview.layer, _lastPreview.thickness);
            updateParamHint(f);
            return;
        }
    }
    requestPreview();
}

function fmtSize(bytes) {
    // adaptive file size units: B / KB / MB / GB / TB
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
    // show the search bar, resize handle and collapse button only when files are queued
    document.getElementById('file_search_bar').style.display = hasFiles ? 'flex' : 'none';
    document.getElementById('filelist_resize').style.display = hasFiles ? '' : 'none';
    document.getElementById('collapse_bar2').style.display = hasFiles ? '' : 'none';
    document.getElementById('file_count').textContent = hasFiles ? `(${fileQueue.length} files)` : '';
    // render the file list
    el.innerHTML = fileQueue.map((f, i) => {
        const ready = !!f.serverPath;
        const stateColor = ready ? '' : (f.tooLarge ? '#f85149' : '#d29922');
        const stateText = ready ? 'ready' : (f.tooLarge ? 'exceeds 2 GiB limit, not uploaded' : 'not ready (uploading)');
        const isSelected = (i === selectedFileIdx);
        const sizeText = f.size ? (f.size > 1048576 ? (f.size/1048576).toFixed(1)+' MB' : Math.round(f.size/1024)+' KB') : '';
        const gearBtn = `<span class="pm-gear${f.params ? ' on' : ''}" onclick="toggleParamPanel(${i});event.stopPropagation()" title="Set settings for this file only">⚙</span>`;
        const sumText = ready ? paramSummary(f) : '';
        return `<div class="file-item" onclick="selectFile(${i}, event)" style="cursor:pointer${isSelected ? ';border-color:#58a6ff;background:#0d1b2a' : ''}">
            <input type="checkbox" class="file-check"${f.checked !== false ? ' checked' : ''} onclick="event.stopPropagation()" onchange="fileQueue[${i}].checked=this.checked" title="Check the files to include in the run">
            <span class="name" style="color:${stateColor}" title="${esc(f.name)} (${stateText})">${esc(f.name)}</span>
            <span class="pm-sum" title="Settings currently used by this file">${sumText}</span>
            <span class="size" title="File size">${sizeText}</span>
            ${gearBtn}
            <span class="rm" onclick="removeFile(${i});event.stopPropagation()" title="Remove this file from the queue">×</span>
        </div>`;
    }).join('');
}

let previewAbort = null;

async function requestPreview() {
    // cancel the previous request
    if (previewAbort) previewAbort.abort();
    const ready = fileQueue.filter(f => f.serverPath);
    if (!ready.length) return;
    const f = (selectedFileIdx >= 0 && fileQueue[selectedFileIdx]) ? fileQueue[selectedFileIdx] : ready[0];
    const orient = f.orientation || 'original';
    const cfg = effRunCfg(f);  // customised files preview with their own settings
    updateParamHint(f);

    // show the progress bar
    document.getElementById('section_progress').style.display = '';
    document.getElementById('section_svg').innerHTML = '<span style="color:#484f58;font-size:13px">Computing...</span>';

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
            document.getElementById('section_svg').innerHTML = '<span style="color:#f85149;font-size:13px">Request failed' + (netHint(e) ? ': the local service may not be running - re-launch run.bat and refresh this page' : '') + '</span>';
        }
    }
}

// Legend layer visibility (kept across preview redraws)
let _layerVisible = { film: true, holes: true, projection: true, exterior: true };
function toggleLayer(name, on) {
    _layerVisible[name] = !!on;
    // sync the same layer in both the main preview and the zoom overlay
    document.querySelectorAll('.ff-layer').forEach(g => {
        if (g.getAttribute('data-layer') === name) g.style.display = on ? '' : 'none';
    });
}

function renderPreviewSVG(data, filmArea, bedWarning, filmBounds, modelArea, layerH, filmThickness) {
    const el = document.getElementById('section_svg');
    // guard: if the server failed (e.g. a GLTF without its bin buffer) the section is
    // missing — show a readable error instead of crashing the JS
    if (!data || !Array.isArray(data.model_projection) || !Array.isArray(data.film_regions)) {
        el.innerHTML = '';
        const pe = document.getElementById('preview_error');
        if (pe) { pe.textContent = 'Preview data missing: the model failed to load (missing companion files or a damaged file) — check the details'; pe.classList.add('show'); }
        return;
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
    // Four independent layers (each at 60% opacity so overlapping fills stay visible);
    // the legend checkboxes control visibility (_layerVisible).
    // Draw order (bottom -> top): film > holes > projection > contact footprint
    const lyr = (name, inner) => `<g class="ff-layer" data-layer="${name}" opacity="0.6"${_layerVisible[name] ? '' : ' style="display:none"'}>${inner}</g>`;
    // vector-effect="non-scaling-stroke" keeps strokes at a constant screen width instead
    // of scaling with the viewBox. On small or normalized-unit models (e.g. a 0.15 mm PLY)
    // the view box is only ~24 mm, so 1 user unit is ~37 px and a fixed stroke-width would
    // paint the film as a fat green ring.
    // Draw order (bottom -> top): film > holes > projection > contact footprint. The film
    // sits at the bottom and the blue cross-section on top stays crisp and readable.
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
    // Bottom cross-section = contact slice of the plate (manifold horizontal slice, holes
    // truly empty, outer loops CCW / holes CW with nonzero fill; overlapping parts are
    // filled as a union)
    let extS = '';
    if (data.model_exterior && data.model_exterior.length) {
        extS = `<path d="${toPath(data.model_exterior)}" fill="#1e3a5c" fill-rule="nonzero" stroke="#58a6ff" stroke-width="1.2" vector-effect="non-scaling-stroke"/>`;
    }
    svg += lyr('exterior', extS);
    svg += '</svg>';
    // First-layer area stats + film share/increase + film material (layer height is set in
    // the slicer, so no model weight is estimated here)
    let extra = '';
    const thickness = filmThickness || parseFloat(document.getElementById('thickness').value) || 0.1;
    const matLabel = getMatLabel();
    const density = getDensity();
    modelArea = modelArea || 0;
    if (filmArea > 0 || modelArea > 0) {
        const total = modelArea + filmArea;
        const pctTotal = total > 0 ? filmArea / total * 100 : 0;
        const gFilm = filmArea * thickness * density / 1000;
        // adaptive area precision: normalized-unit models (e.g. a 0.15 mm PLY) have areas
        // below 1 mm², so keep 3 decimals instead of rounding them to 0
        const fmtA = (v) => v < 1 ? v.toFixed(3) : v.toFixed(0);
        extra += `<div style="margin-top:4px;font-size:12px;color:#8b949e">First-layer total area: ${fmtA(total)} mm² (model ${fmtA(modelArea)} + film ${fmtA(filmArea)})</div>`;
        if (modelArea < 1e-3) {
            extra += `<div style="margin-top:2px;font-size:12px;color:#58a6ff">Film share: ${pctTotal.toFixed(1)}% (model area is tiny, the share is not meaningful)</div>`;
        } else {
            const pctModel = filmArea / modelArea * 100;
            extra += `<div style="margin-top:2px;font-size:12px;color:#58a6ff">Film share: ${pctTotal.toFixed(1)}% (equivalent to +${pctModel >= 100000 ? pctModel.toFixed(0) : pctModel.toFixed(1)}% of the model area)</div>`;
        }
        extra += `<div style="margin-top:2px;font-size:12px;color:#3fb68b">Film material: ${gFilm.toFixed(1)} g (at ${thickness} mm film thickness, ${matLabel})</div>`;
        if (modelArea < 1 && filmArea > 0) {
            extra += `<div style="margin-top:2px;font-size:12px;color:#d29922">⚠ The projected model area is tiny (${modelArea.toFixed(3)} mm²), so the model may not be in mm. Offsets are absolute millimetre values and are far too large for this model — scale the model first.</div>`;
        }
    }
    if (bedWarning) {
        extra += `<div style="margin-top:4px;font-size:12px;color:#f85149">⚠ ${bedWarning}</div>`;
    } else if (filmBounds) {
        extra += `<div style="margin-top:4px;font-size:12px;color:#8b949e">Overall film size: ${filmBounds[0].toFixed(1)} × ${filmBounds[1].toFixed(1)} mm</div>`;
    }
    el.innerHTML = svg;
    document.getElementById('section_extra').innerHTML = extra;
}

// First-layer preview zoom: zoom + drag to pan
let _zoom = { s: 1, x: 0, y: 0, dragging: false, lx: 0, ly: 0 };
function openZoom() {
    const svg = document.getElementById('section_svg').querySelector('svg');
    if (!svg) { toast('Generate a first-layer preview first', 'err'); return; }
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

// Material density table (g/cm³) for weight estimates
const MATERIALS = { PLA: 1.24, ABS: 1.04, PETG: 1.27, TPU: 1.21, PA: 1.14, PC: 1.20, PP: 0.90 };

function getDensity() {
    // density of the selected material (g/cm³); custom reads the input box
    const mat = document.getElementById('material_sel').value;
    if (mat === 'CUSTOM') {
        const d = parseFloat(document.getElementById('custom_density').value);
        return (isNaN(d) || d <= 0) ? 1.24 : d;
    }
    return MATERIALS[mat] || 1.24;
}

function getMatLabel() {
    const mat = document.getElementById('material_sel').value;
    return mat === 'CUSTOM' ? `Custom ${getDensity().toFixed(2)}` : mat;
}

// Cache the latest preview data so switching material refreshes the estimate without a request
let _lastPreview = null;

// Preview cache keyed by file + settings: switching away and back is instant
const _previewCache = {};
function previewKey(f, cfg, orient) {
    return [f.serverPath, orient, cfg.thickness, cfg.outward, cfg.fill_holes, cfg.mode, cfg.skip_small, cfg.skip_large,
            parseFloat(document.getElementById('bed_w').value) || 0, parseFloat(document.getElementById('bed_d').value) || 0].join('|');
}

function displayModelInfo(info) {
    const el = document.getElementById('modelinfo');
    if (!info) {
        el.innerHTML = '<span style="color:#484f58">Loading...</span>';
        return;
    }
    const matLabel = getMatLabel();
    const density = getDensity();
    let html = `<b>${esc(info.name)}</b><br>
        Size: ${info.extents[0]} × ${info.extents[1]} × ${info.extents[2]} mm<br>
        Surface area: ${info.area_cm2} cm²`;
    if (info.volume_cm3 !== null) {
        html += `<br>Volume: ${info.volume_cm3} cm³ &nbsp;|&nbsp; Est. material: ${(info.volume_cm3 * density).toFixed(1)} g (${matLabel})`;
    }
    html += `<br>Watertight: ${info.watertight ? '✓ Yes' : '✗ No'}`;
    el.innerHTML = html;
}

function onMaterialChange() {
    // show the density input for a custom material
    const isCustom = document.getElementById('material_sel').value === 'CUSTOM';
    document.getElementById('custom_density_wrap').style.display = isCustom ? 'inline-flex' : 'none';
    // recompute the weight estimate right away (cached model info, no request)
    const sf = (selectedFileIdx >= 0 && fileQueue[selectedFileIdx]) ? fileQueue[selectedFileIdx] : null;
    if (sf && sf.info) {
        displayModelInfo(sf.info);
    }
    // refresh the preview's material estimate too (cached preview data, no request)
    if (_lastPreview) renderPreviewSVG(_lastPreview.section, _lastPreview.film_area, _lastPreview.bed_warning, _lastPreview.film_bounds, _lastPreview.model_area, _lastPreview.layer, _lastPreview.thickness);
    // remember the choice (config_import only updates known keys, material is registered)
    fetch('/api/config_import', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ config: { material: document.getElementById('material_sel').value } })
    }).catch(() => {});
}

// ═══════════════════════════════════════════════════════════
// Settings collection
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
    // Round 66: whole-function fallback — fetch failure / non-JSON / missing
    // config / unmatched mode radio now shows a visible notice instead of
    // failing silently or throwing an uncaught exception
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
        // orientation now comes from the file list, it is no longer a global setting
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
        toast('Settings failed to load; using interface defaults' + netHint(e), 'err');
    }
}

// ═══════════════════════════════════════════════════════════
// Filename builder (chip composition)
// ═══════════════════════════════════════════════════════════
const NM_GROUPS = [
    { id: 'nm_g1', chips: [
        ['Base name', '{stem}'], ['Original filename', '{name}'], ['Extension', '{ext}'], ['Uppercase ext', '{EXT}'],
    ]},
    { id: 'nm_g2', chips: [
        ['Thickness', '{thickness}'], ['Offset', '{outward}'],
        ['Outline (hull/edge)', '{mode}'], ['Holes (filled/open)', '{holes}'],
    ]},
    { id: 'nm_g3', chips: [
        ['Underscore', '_'], ['Hyphen', '-'], ['Dot', '.'],
    ]},
];
let nmStack = [];  // length of each appended token, used by undo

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

// Live preview: render with the current form values and the first queued filename
// (same rules as render_out_name on the backend)
function nmPreview() {
    const p = document.getElementById('nm_preview');
    const tmpl = document.getElementById('outname_fmt').value.trim();
    const ext = document.getElementById('outfmt').value;
    if (!tmpl) { p.textContent = 'Empty = name_filled.' + ext; return; }
    let fname = (fileQueue && fileQueue.length) ? (fileQueue[0].name || '') : '';
    fname = fname.split(/[\\/]/).pop() || 'model.' + ext;
    const stem = fname.replace(/\.[^.]+$/, '');
    const map = {
        stem: stem, name: fname, ext: ext, EXT: ext.toUpperCase(),
        thickness: parseFloat(document.getElementById('thickness').value) || 0.1,
        outward: parseFloat(document.getElementById('outward').value) || 7,
        mode: ((document.querySelector('input[name=mode]:checked') || {}).value === 'hull') ? 'hull' : 'edge',
        holes: document.getElementById('fill_holes').checked ? 'filled' : 'open',
        union: document.getElementById('boolean_union').checked ? 'union' : 'multi',
        material: document.getElementById('material_sel').value,
        film: document.getElementById('add_film').checked ? 'film' : 'convert',
    };
    let out = tmpl;
    for (const k of Object.keys(map)) out = out.split('{' + k + '}').join(String(map[k]));
    for (const ch of '\\/:*?"<>|') out = out.split(ch).join('_');
    out = out.trim().replace(/^\.+/, '');
    if (!out) out = stem + '_filled.' + ext;
    if (!out.includes('.')) out += '.' + ext;
    p.textContent = 'Preview: ' + out;
}

// ── Same chip builder for the per-file panel (target input is fp_name_tmpl, values from that file) ──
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
    // expanding/collapsing the chip panel changes the custom panel height, so grow the file
    // list container too and keep the chips from being clipped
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
    if (!tmpl) { p.textContent = 'Empty = name_filled.' + ext; return; }
    let fname = (f && f.name) ? (f.name.split(/[\\/]/).pop() || ('model.' + ext)) : ('model.' + ext);
    const stem = fname.replace(/\.[^.]+$/, '');
    const c = f ? effRunCfg(f) : { thickness: 0.1, outward: 7, mode: 'hull', fill_holes: true, boolean_union: true, add_film: true };
    const map = {
        stem: stem, name: fname, ext: ext, EXT: ext.toUpperCase(),
        thickness: c.thickness, outward: c.outward,
        mode: (c.mode === 'hull') ? 'hull' : 'edge',
        holes: c.fill_holes ? 'filled' : 'open',
        union: c.boolean_union ? 'union' : 'multi',
        material: document.getElementById('material_sel').value,
        film: c.add_film ? 'film' : 'convert',
    };
    let out = tmpl;
    for (const k of Object.keys(map)) out = out.split('{' + k + '}').join(String(map[k]));
    for (const ch of '\\/:*?"<>|') out = out.split(ch).join('_');
    out = out.trim().replace(/^\.+/, '');
    if (!out) out = stem + '_filled.' + ext;
    if (!out.includes('.')) out += '.' + ext;
    p.textContent = 'Preview: ' + out;
}


// ═══════════════════════════════════════════════════════════
// Actions: generate / inspect
// ═══════════════════════════════════════════════════════════
async function doRun() {
    // only process checked files (the checkboxes start out all checked)
    const checks = Array.from(document.querySelectorAll('.file-check'));
    const ready = fileQueue.filter((f, i) => f.serverPath && checks[i] && checks[i].checked);
    if (!fileQueue.some(f => f.serverPath)) { toast('Select files first', 'err'); return; }
    if (!ready.length) { toast('Check the files to process first', 'err'); return; }
    const outdir = document.getElementById('outdir').value.trim();
    if (!outdir) { toast('Set an output folder first', 'err'); return; }
    const cfg = getCfg();
    let r, d;
    try {
        if (ready.length === 1) {
            // single file (custom overrides included)
            const f = ready[0];
            const fileCfg = effRunCfg(f);
            if (f.orientation) fileCfg.orientation = f.orientation;
            r = await fetch('/api/run', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ input: f.serverPath, output_dir: outdir, cfg: fileCfg })
            });
        } else {
            // batch: every file carries its own overrides (null = follow the global settings)
            const files = ready.map(f => ({ path: f.serverPath, orientation: f.orientation || cfg.orientation, params: f.params || null }));
            r = await fetch('/api/run_batch', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ files, output_dir: outdir, cfg })
            });
        }
        d = await r.json();
    } catch (e) {
        toast('Could not submit the job: ' + e.message + netHint(e), 'err');
        return;
    }
    if (d.error) { toast('Error: ' + d.error, 'err'); return; }
    _wasBusy = true;  // mark as running: even if it finishes within one poll interval the result is shown
    setBusy(true);
    toast(ready.length === 1 ? 'Generation started' : `Processing ${ready.length} files`, 'ok');
}

function setBusy(b) {
    document.getElementById('btnRun').disabled = b;
    document.getElementById('progress').classList.toggle('active', b);
}

// ═══════════════════════════════════════════════════════════
// Settings import / export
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
            // save straight to the server
            fetch('/api/config_import', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ config: c })
            }).then(() => { loadCfg(); toast('Settings imported', 'ok'); });
        } catch (err) { toast('Import failed: ' + err, 'err'); }
    };
    reader.readAsText(f);
};

// ═══════════════════════════════════════════════════════════
// Output folder picking: an in-page dialog by default (consistent theme, opens instantly,
// folders are clickable); the dialog keeps a "Use system dialog" entry (IFileOpenDialog,
// the same Windows interface used for import)
// ═══════════════════════════════════════════════════════════
let _fmCurrent = null;
let _fmParent = null;

function pickOutputDir() { openFolderModal('outdir'); }
// Collapse linkage: skipping holes is meaningless without hole filling (ring film), and
// film settings are meaningless without a film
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
        // the user cancelled the dialog: keep the current value
    } catch (e) {
        const path = prompt('Enter an output folder path:', cur);
        if (path) document.getElementById('outdir').value = path;
    }
}

// ── Fluent UI icons (Microsoft fluentui-system-icons 16px vectors, inline, no external deps) ──
// Single-colour icons only store the path d and are tinted per context; colour icons carry
// their own gradient defs (same style as Windows Explorer)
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
// Explorer-style tints for single-colour icons; anything not listed follows the text colour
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
    // Left navigation tree data: quick access + This PC drives (same as the Explorer sidebar)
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
        // highlight when the current path is this node or inside it (prefix match)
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
    grp('Quick access');
    (_fmTreeData.qa || []).forEach(item => {
        if (item.path === 'ThisPC') return;  // This PC gets its own group
        mkItem(item.icon || 'folder', item.name, item.path);
    });
    grp('This PC');
    if (cur === 'QuickAccess') {
        // highlight the group header when sitting at the quick access root
    }
    (_fmTreeData.pc || []).forEach(drv => mkItem('harddrive', drv.name, drv.path,
        (drv.meta || '').replace('Total ', '').replace(' GB', '')));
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
        if (!d.ok) { toast(d.error || 'Cannot read this folder', 'err'); return; }
        _fmCurrent = d.path;
        _fmParent = d.parent;
        fmSyncUpBtn();
        fmRenderTree();
        document.getElementById('fm_path').value = d.path;
        document.getElementById('fm_selected_hint').textContent = '';
        fmRenderCrumbs(d.path);
        fmRenderDirs(d);
    } catch (e) { toast('Failed to read folder: ' + e + netHint(e), 'err'); }
}
function fmRefresh() { if (_fmCurrent) fmGo(_fmCurrent); }
function fmUp() { if (_fmParent) fmGo(_fmParent); }
function fmGoTop() { fmGo('ThisPC'); }

function fmSyncUpBtn() {
    // grey out "Up" at the This PC top level (so it never looks broken)
    const up = document.getElementById('fm_up');
    if (up) {
        up.disabled = !_fmParent;
        up.style.opacity = _fmParent ? '1' : '0.35';
        up.style.cursor = _fmParent ? 'pointer' : 'default';
        up.title = _fmParent ? '' : 'Already at the top level (This PC)';
    }
}

async function fmMkdir() {
    const name = prompt('New folder name:', 'New folder');
    if (!name) return;
    try {
        const r = await fetch('/api/fs_mkdir', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ path: _fmCurrent, name })
        });
        const d = await r.json();
        if (!d.ok) { toast(d.error || 'Could not create the folder', 'err'); return; }
        fmRefresh();
    } catch (e) { toast('Create failed: ' + e + netHint(e), 'err'); }
}

function fmConfirm() {
    const p = document.getElementById('fm_path').value.trim();
    if (!p) { toast('Type or select a folder', 'err'); return; }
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
        box.appendChild(mkCrumb('Quick access', null, true, 'home'));
        return;
    }
    box.appendChild(mkCrumb('Quick access', 'QuickAccess', false, 'home'));
    box.appendChild(mkSep());
    if (path === 'ThisPC') {
        box.appendChild(mkCrumb('This PC', null, true, 'desktop'));
        return;
    }
    box.appendChild(mkCrumb('This PC', 'ThisPC', false, 'desktop'));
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
        dir.files >= 0 ? `${dir.files} item(s) · ${dir.mtime}` : (dir.mtime || ''),
        dir.path, () => fmGo(dir.path)));
    if (!d.dirs.length && !(d.drives && d.drives.length)) {
        list.innerHTML = '<div class="fm-empty">(No subfolders — type a path directly or create one)</div>';
    }
}

// ═══════════════════════════════════════════════════════════
// Log polling
// ═══════════════════════════════════════════════════════════
let _wasBusy = false;
async function pollLogs() {
    try {
        const r = await fetch('/api/logs');
        const logs = await r.json();
        if (logs.length) {
            const el = document.getElementById('log');
            logs.forEach(l => {
                let cls = '';
                if (l.includes('✅')) cls = 'ok';
                else if (l.includes('❌')) cls = 'err';
                else if (l.includes('Warning')) cls = 'warn';
                else if (l.startsWith('[') && l.includes(']')) cls = '';
                const timeMatch = l.match(/^\[\d{2}:\d{2}:\d{2}\]\s/);
                const time = timeMatch ? timeMatch[0] : '';
                const msg = timeMatch ? l.replace(timeMatch[0], '') : l;
                const timeHtml = time ? `<span class="time">${time}</span> ` : '';
                // insertAdjacentHTML only parses the new fragment; innerHTML+= would
                // re-parse the whole log every time
                el.insertAdjacentHTML('beforeend', cls
                    ? `${timeHtml}<span class="${cls}">${esc(msg)}</span>\n`
                    : `${timeHtml}${esc(msg)}\n`);
            });
            el.scrollTop = el.scrollHeight;
        }
        const s = await fetch('/api/status');
        const d = await s.json();
        if (d.busy) {
            setBusy(true);
            _wasBusy = true;
        } else if (_wasBusy) {
            // busy -> idle: the job just finished, show the result in the center of the screen
            // (consumed once on the server)
            setBusy(false);
            const r = d.last_result;
            if (r) toast((r.ok ? '✅ ' : '❌ ') + r.msg, r.ok ? 'ok' : 'err', true);
            _wasBusy = false;
        }
    } catch (e) {}
    setTimeout(pollLogs, 400);
}

// ═══════════════════════════════════════════════════════════
// Export preview dialog: render the content first, download only if needed
// ═══════════════════════════════════════════════════════════
let _exportData = { text: '', filename: 'export.txt', mime: 'text/plain', blob: null };

// A string opts is treated as the mime type (plain-text mode); {html:true} renders HTML;
// {blob} downloads a binary file (XLSX) while the preview shows the HTML content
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
    if (!_exportData.blob && !_exportData.text) { toast('Nothing to download', 'err'); return; }
    const blob = _exportData.blob
        || new Blob([_exportData.text], { type: _exportData.mime + ';charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = _exportData.filename;
    a.click();
    URL.revokeObjectURL(a.href);
}

// Log export: read the current log -> preview -> download if needed
function exportLog() {
    const text = document.getElementById('log').innerText.trim();
    if (!text) { toast('The log is empty', 'err'); return; }
    const ts = new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-');
    showExport('Log export preview', text, `firstcoat_log_${ts}.txt`);
}

// Batch summary sheet: collect the info of every uploaded file -> preview table -> CSV/XLSX download
async function generateBatchSummary() {
    const ready = fileQueue.filter(f => f.serverPath);
    if (!ready.length) { toast('Add some files first', 'err'); return; }
    toast(`Summarising ${ready.length} file(s)...`, 'ok');
    const matLabel = getMatLabel();
    const density = getDensity();
    const rows = [];
    for (const f of ready) {
        let info = f.info;  // prefer the info cached at upload, so nothing is requested twice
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
                info.watertight ? 'Yes' : 'No',
                f.params ? 'Custom' : 'Global']);
        } else {
            rows.push([f.name, '—', '—', '—', '—', f.params ? 'Custom' : 'Global']);
        }
    }
    // Real HTML table preview (units are in the headers, the material formula is footnoted); esc is the global one at the top of <script>
    const header = ['File name', 'Size (mm)', 'Volume (cm³)', 'Est. material (g)', 'Watertight', 'Settings source'];
    let html = '<table class="sum-table"><thead><tr>'
        + header.map(h => `<th>${h}</th>`).join('') + '</tr></thead><tbody>';
    rows.forEach(r => { html += '<tr>' + r.map(c => `<td>${esc(c)}</td>`).join('') + '</tr>'; });
    html += '</tbody></table>';
    html += `<p class="sum-note">Est. material (g) = volume (cm³) × current material density (${esc(matLabel)}, ${density} g/cm³), covering the model solid only, without the adhesion film;<br>`
        + 'Watertight: ✓ = the mesh is closed and prints normally; a settings source of "Custom" means this file uses its own settings that override the batch defaults.</p>';
    // XLSX download (generated on the backend: real table, unit headers, note row, auto column widths)
    let blob = null;
    try {
        const r = await fetch('/api/summary_xlsx', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ rows, material_label: `${matLabel} ${density} g/cm³` })
        });
        if (r.ok) blob = await r.blob();
    } catch (e) {}
    showExport(`Batch summary sheet (${rows.length} files)`, html, 'firstcoat_summary.xlsx',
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
    """Allow local drive paths only (e.g. C:\\xxx), plus 'ThisPC' and 'QuickAccess'
    (the quick-access root: same level as Desktop/Documents/Downloads/This PC).
    UNC network shares are rejected. Returns a normalized path or None"""
    import string
    if not isinstance(p, str):
        return None
    p = p.replace('/', '\\').strip()
    if p in ('', 'ThisPC', 'thispc'):
        return 'ThisPC'
    if p in ('QuickAccess', 'quickaccess'):
        return 'QuickAccess'
    if p.startswith('\\\\'):
        return None  # UNC network share
    p = p.rstrip('\\') or '\\'
    if len(p) >= 2 and p[0] in string.ascii_letters and p[1] == ':':
        return p + '\\'
    return None


def _is_managed_upload(p):
    """Input path ownership check: only accept files that /api/upload stored
    inside a %TEMP%\\firstcoat_* subdirectory.

    In the legitimate flow the frontend only holds serverPath values returned
    by uploads (unique mkdtemp subdirectories, round 55); hand-crafted local
    paths (e.g. ..\\.. pointing elsewhere on disk) are rejected. After the
    round-63 Origin check closed cross-site driving, this is the second line
    of defense: even if the frontend ever ships an XSS, an attacker could only
    touch this tool's own upload directory, never arbitrary disk files.
    realpath resolves symlinks on both sides; relpath across drives raises
    ValueError -> rejected.
    """
    if not isinstance(p, str) or not p:
        return False
    try:
        tmp_root = os.path.realpath(tempfile.gettempdir())
        rel = os.path.relpath(os.path.realpath(p), tmp_root)
    except (OSError, ValueError):
        return False
    if os.path.isabs(rel):
        return False  # cross-drive and other malformed shapes
    return rel.split(os.sep, 1)[0].startswith(UPLOAD_TMP_PREFIX)


def _host_header_ok(host_header):
    """Host header allowlist check: blocks DNS rebinding.

    Once the attacker re-points their own domain at 127.0.0.1, the
    attacker page and this local service share one origin (same host
    string and port): Origin equals Host by construction, so the
    round-63 _origin_allowed equality check passes on its own terms and
    the round-61 loopback binding plus Origin gate are bypassed
    together. Known precedents: JupyterLab CVE-2025-29924 (wildcard
    hole in the Host allowlist) and Jupyter MCP Server CVE-2026-24488
    (missing Host check, rebinding hijack). The standard fix is
    validating Host against an explicit allowlist (GitHub Security Blog
    "Localhost dangers: CORS and DNS rebinding"; CERT/CC VU#652514).

    This service binds to loopback only, so a legitimate Host can only
    be localhost / 127.0.0.1 / ::1, with or without a port. A missing
    Host header passes: HTTP/1.0 clients and non-browser tools (same
    stance as _origin_allowed allowing Origin-less requests). The
    hostname is matched without the port: rebinding must target this
    service port anyway, so the hostname list is the real boundary.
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
# Output folder dialog (the same Common Item Dialog used by the Open dialog)
# ═══════════════════════════════════════════════════════════
# Note: the file-import dialog is opened by the browser (Chrome), and browser security
# only exposes file contents, never folder paths, so the output folder has to be picked
# by a dialog opened from this server process.
# Primary path: call IFileOpenDialog(FOS_PICKFOLDERS) directly through ctypes — the same
# Windows interface as the import dialog (same engine, same look), in-process, no external
# dependency, near instant.
# Fallback: PowerShell + Add-Type(C#) calling the same interface (~1-2 s to start), used
# when ctypes fails. GUIDs/vtable taken from the .NET Framework source FileDialogNative.cs,
# cross-checked against pinvoke.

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
                        // an invalid initial folder just opens at the default location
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


def _pick_folder_powershell(title='Select output folder', init_dir=None):
    """Fallback: PowerShell + Add-Type(C#) calling IFileOpenDialog(FOS_PICKFOLDERS).
    Same Windows interface as the ctypes primary path, but it has to start PowerShell and
    compile the C# (~1-2 s). Paths travel as Base64 to avoid quoting and encoding issues.
    Returns the chosen path, None if the user cancelled; raises on failure so the caller
    can fall back."""
    if os.name != 'nt':
        raise RuntimeError('The folder dialog is only available on Windows')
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
        raise RuntimeError('Folder dialog failed: '
                           + out.stderr.decode('gbk', 'ignore').strip()[:300])
    token = out.stdout.decode('ascii', 'ignore').strip().splitlines()
    if not token:
        return None  # user cancelled or no output
    try:
        path = base64.b64decode(token[0]).decode('utf-8')
    except Exception:
        path = token[0]
    return path or None


def _pick_folder_ctypes(title='Select output folder', init_dir=None):
    """Primary path: call IFileOpenDialog(FOS_PICKFOLDERS) through ctypes to open a folder
    picker.

    Same Windows interface as the file import dialog (Common Item Dialog), created
    in-process with no PowerShell start-up or compile cost, so it opens near instantly.
    The vtable order and GUIDs match .NET Framework FileDialogNative.cs (production
    proven) and are cross-checked against pinvoke.
    Returns the chosen path, None if the user cancelled; raises on failure so the caller
    can fall back to the PowerShell path.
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

    # vtable order (including the three IUnknown entries) matches .NET Framework
    # FileDialogNative.cs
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
            raise RuntimeError(f'CoCreateInstance failed: 0x{hr & 0xFFFFFFFF:08x}')
        dlg = _Com(ptr, DlgVtbl)

        if init_dir:
            # initial folder: build an IShellItem with SHCreateItemFromParsingName, then SetFolder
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
                return None  # user cancelled
            raise RuntimeError(f'IFileOpenDialog::Show failed: 0x{hr & 0xFFFFFFFF:08x}')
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


def _pick_folder_dialog(title='Select output folder', init_dir=None):
    """Open the folder picker dialog (same Windows interface and look as the file import
    dialog).

    ctypes calling IFileOpenDialog directly is tried first (opens instantly); on failure it
    falls back to the PowerShell path, and if that fails too the front end falls back to
    manual input. Returns the chosen path, None if the user cancelled."""
    if os.name != 'nt':
        raise RuntimeError('The folder dialog is only available on Windows')
    try:
        return _pick_folder_ctypes(title, init_dir)
    except Exception:
        return _pick_folder_powershell(title, init_dir)


# ═══════════════════════════════════════════════════════════
# Batch summary XLSX export (real table, units in headers, auto column widths and row heights)
# ═══════════════════════════════════════════════════════════

def _disp_width(s):
    """Display width: CJK full-width characters count 2, everything else counts 1
    (used for auto column widths)"""
    return sum(2 if ord(ch) > 0x2E7F else 1 for ch in str(s))


def _build_summary_xlsx(rows, material_label=''):
    """Build the batch summary sheet as XLSX bytes.
    rows: [[file name, size mm, volume cm3, material g, watertight, settings source], ...]
    Column widths adapt to the widest displayed content, row heights are fixed."""
    import io
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError as e:
        raise RuntimeError(
            "The batch summary sheet needs openpyxl: for the portable edition make "
            "sure the runtime folder is intact, or run pip install openpyxl "
            "for source installs") from e

    headers = ['File name', 'Size (mm)', 'Volume (cm³)', 'Est. material (g)', 'Watertight', 'Settings source']
    thin = Side(style='thin', color='999999')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    center = Alignment(horizontal='center', vertical='center')

    wb = Workbook()
    ws = wb.active
    ws.title = 'Batch summary'

    # header
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='2B5B8A')
        cell.border = border
        cell.alignment = center
    ws.row_dimensions[1].height = 24  # header row height

    # data rows
    for r, row in enumerate(rows, 2):
        for c, val in enumerate(row, 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.border = border
            cell.alignment = center
        ws.row_dimensions[r].height = 20  # data row height

    # note row (material formula and friends)
    note_row = len(rows) + 2
    note = ('Note: Est. material (g) = volume (cm³) × current material density'
            + (f' ({material_label})' if material_label else '')
            + ', covering the model solid only, without the adhesion film; '
              'Watertight = whether the model mesh is closed (✓ closed = prints normally); '
              'a settings source of "Custom" means the file uses its own settings that override the batch defaults.')
    ws.cell(row=note_row, column=1, value=note).font = Font(color='666666', italic=True)
    ws.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=len(headers))

    # auto column width: the widest of header and data plus padding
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
# HTTP server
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
        # CSRF backstop: a malicious webpage can drive this server with a
        # Content-Type: text/plain JSON POST (CORS-safelisted, no preflight) -
        # without an Origin check the server parses and executes it anyway
        # (same attack shape as GHSA-66pg-h682-8cmf, 2026-10). This tool never
        # returns Access-Control-Allow-Origin, so a cross-origin page cannot
        # read the response, but execution alone is already harmful (CPU-bound
        # geometry work, writes to an arbitrary output_dir). Legitimate requests
        # come from this server's own page: the Origin host always matches the
        # Host header. Non-browser clients (curl / http.client / test scripts)
        # send no Origin header and pass through.
        origin = self.headers.get('Origin')
        if not origin:
            return True
        if origin == 'null':
            return False  # source-less pages such as file://
        try:
            netloc = urllib.parse.urlparse(origin).netloc
        except (TypeError, ValueError):
            return False
        host = (self.headers.get('Host') or '').strip().lower()
        return bool(netloc) and netloc.strip().lower() == host

    def do_GET(self):
        # Host allowlist up front: blocks DNS rebinding, see _host_header_ok;
        # GET /api/logs sends no ACAO, but a rebound same-origin page reads it
        # just fine.
        if not _host_header_ok(self.headers.get('Host')):
            self.close_connection = True
            self._json({"error": "Invalid Host header"}, status=403)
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
        # Host allowlist up front: blocks DNS rebinding (once the attacker
        # domain resolves to loopback the page is same-origin and the
        # Origin==Host equality in _origin_allowed passes on its own
        # terms), see _host_header_ok. The body is unread at this point,
        # so the connection cannot be reused after the rejection.
        if not _host_header_ok(self.headers.get('Host')):
            self.close_connection = True
            self._json({"error": "Invalid Host header"}, status=403)
            return
        # Same-origin gate up front: every state-changing endpoint (upload / run /
        # preview / folder listing) rejects a cross-origin Origin, see
        # _origin_allowed. The body is unread at this point, so the connection
        # cannot be reused after the rejection.
        if not self._origin_allowed():
            self.close_connection = True
            self._json({"error": "Cross-origin request rejected"}, status=403)
            return
        try:
            ln = int(self.headers.get('Content-Length', 0))
        except (TypeError, ValueError):
            self._json({"error": "Malformed request"})
            return
        if ln < 0:
            self._json({"error": "Malformed request"})
            return

        # ── File upload ──
        if self.path == '/api/upload':
            # Validate the size limit up front: an oversized Content-Length gets a 413
            # rejection without reading the body. close_connection is mandatory here —
            # the unread body makes the socket unreusable.
            if ln > MAX_UPLOAD_BYTES:
                self.close_connection = True
                self._json({"error": f"File exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB upload limit"}, status=413)
                return
            # keep the filename part only, so path separators cannot escape the temp folder
            raw_name = Path(urllib.parse.unquote(self.headers.get('X-Filename', 'upload.stl'))).name or 'upload.stl'
            # Isolate same-basename uploads in a unique subdir: two files from different
            # folders sharing a name would overwrite each other under the temp root — both
            # queue entries then share one serverPath, so preview/generation/cache key
            # (which includes the path) all cross-wire. mkdtemp gives a unique dir while
            # keeping the file name (output name derives from Path(inp).stem).
            tmp_path = os.path.join(tempfile.mkdtemp(prefix=UPLOAD_TMP_PREFIX), raw_name)
            # Stream to disk in chunks: a single rfile.read(ln) would load the whole
            # oversized file into memory (possible OOM); chunked writes keep memory
            # bounded to one chunk regardless of the declared size.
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
                self._json({"error": "Empty file"})
                return
            # warm the footprint cache in the background (default orientation and layer
            # height) so previews and generation hit it immediately
            threading.Thread(target=_warm_footprint, args=(tmp_path,), daemon=True).start()
            self._json({"ok": True, "path": tmp_path, "name": raw_name, "size": total})
            return

        # Other JSON endpoints: cap the request body too, so an oversized payload
        # cannot be loaded fully into memory
        if ln > MAX_JSON_BODY_BYTES:
            self.close_connection = True
            self._json({"error": "Request body too large"}, status=413)
            return
        body = json.loads(self.rfile.read(ln) or b'{}')

        # ── Single-file generation ──
        if self.path == '/api/run':
            inp = body.get('input', '')
            outdir = body.get('output_dir', '')
            cfg = body.get('cfg', {})
            # Input path ownership check (round 64): only accept files inside
            # this tool's upload directory; see _is_managed_upload.
            if not inp or not _is_managed_upload(inp):
                self._json({"error": "Input file must come from this tool's upload"}, status=403)
                return
            if not os.path.isfile(inp):
                self._json({"error": "File not found"})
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

        # ── Batch processing ──
        elif self.path == '/api/run_batch':
            files = body.get('files', [])
            outdir = body.get('output_dir', '')
            cfg = body.get('cfg', {})
            if not outdir:
                self._json({"error": "Please specify an output folder"})
                return
            # verify ownership and existence of every file (ownership: see _is_managed_upload)
            for f in files:
                fp = f.get('path', '')
                if not fp or not _is_managed_upload(fp):
                    self._json({"error": f"Input file must come from this tool's upload: {fp}"}, status=403)
                    return
                if not os.path.isfile(fp):
                    self._json({"error": f"File not found: {fp}"})
                    return
            r = app.run_batch(files, outdir, cfg)
            self._json(r)

        # ── Film cross-section preview (projection mode) ──
        elif self.path == '/api/preview_section':
            inp = body.get('input', '')
            orient = body.get('orientation', 'original')
            try:
                layer = max(0.2, float(body.get('thickness', 0.2)))
                outward = max(0.0, float(body.get('outward', 7.0)))
                skip_small = max(0.0, float(body.get('skip_small', 0) or 0))
                skip_large = max(0.0, float(body.get('skip_large', 0) or 0))
            except (TypeError, ValueError):
                self._json({"error": "Invalid setting values"})
                return
            fill_holes = body.get('fill_holes', True)
            mode = body.get('mode', 'hull')
            # Input path ownership check (round 64): same as /api/run; see _is_managed_upload
            if not inp or not _is_managed_upload(inp):
                self._json({"error": "Input file must come from this tool's upload"}, status=403)
                return
            if not os.path.isfile(inp):
                self._json({"error": "File not found"})
                return
            bed_w = max(0.0, float(body.get('bed_w', 0) or 0))
            bed_d = max(0.0, float(body.get('bed_d', 0) or 0))
            try:
                section = build_preview_section(inp, orient, layer, outward, fill_holes, mode, skip_small, skip_large, bed_w, bed_d)
                film_area = section.pop('film_area', 0)
                model_area = section.pop('model_area', 0)
                layer_h = section.pop('layer', 0.2)
                film_bounds = section.pop('film_bounds', None)
                bed_warning = section.pop('bed_warning', None)
                self._json({"ok": True, "section": section, "orientation": orient,
                            "film_area": film_area, "model_area": model_area, "layer": layer_h,
                            "film_bounds": film_bounds, "bed_warning": bed_warning})
            except Exception as e:
                # str(e) is empty for AssertionError and friends; fall back to the class name
                self._json({"error": str(e) or type(e).__name__})

        # ── Model info ──
        elif self.path == '/api/model_info':
            inp = body.get('input', '')
            # Input path ownership check (round 64): same as /api/run; see _is_managed_upload
            if not inp or not _is_managed_upload(inp):
                self._json({"error": "Input file must come from this tool's upload"}, status=403)
                return
            if not os.path.isfile(inp):
                self._json({"error": "File not found"})
                return
            self._json(app.model_info(inp))

        # ── Output folder dialog (system dialog fallback) ──
        elif self.path == '/api/pick_folder':
            try:
                p = _pick_folder_dialog('Select output folder', body.get('init_dir') or None)
                self._json({"ok": True, "path": p})  # path=null when cancelled
            except Exception as e:
                self._json({"error": str(e) or type(e).__name__})

        # ── In-page folder picker: list a folder (read-only, UNC network paths rejected) ──
        # path 'ThisPC' returns every local disk (the This PC view, lets you switch drives)
        elif self.path == '/api/fs_list':
            import ctypes
            import string
            p = _safe_local_path(body.get('path', ''))
            if not p:
                self._json({"error": "Invalid path, or network shares are not allowed"})
                return
            try:
                if p == 'QuickAccess':
                    # quick-access root: Desktop/Documents/Downloads/.../user home + This PC
                    # (same level), matching the Explorer hierarchy; network locations omitted
                    up = os.path.expandvars(r'%USERPROFILE%')
                    items = []
                    for label, sub, ico in [('Desktop', 'Desktop', 'desktop'),
                                            ('Documents', 'Documents', 'page'),
                                            ('Downloads', 'Downloads', 'download'),
                                            ('Pictures', 'Pictures', 'photo'),
                                            ('Music', 'Music', 'music'),
                                            ('Videos', 'Videos', 'video')]:
                        full = os.path.join(up, sub)
                        if os.path.isdir(full):
                            items.append({'name': label, 'path': full,
                                          'mtime': '', 'files': -1, 'icon': ico})
                    home = os.path.basename(up) or 'Home'
                    items.append({'name': home, 'path': up, 'mtime': '', 'files': -1,
                                  'icon': 'contact'})
                    items.append({'name': 'This PC', 'path': 'ThisPC',
                                  'mtime': 'All drives', 'files': -1, 'icon': 'desktop'})
                    self._json({"ok": True, 'path': 'QuickAccess', 'parent': None,
                                'dirs': items, 'drives': None})
                    return
                if p == 'ThisPC':
                    drives = []
                    for c in string.ascii_uppercase:
                        drv = f"{c}:\\"
                        dt = ctypes.windll.kernel32.GetDriveTypeW(drv)
                        # 3 = fixed disk, 4 = removable; both are listed, network/optical/no media are not
                        if dt not in (3, 4):
                            continue
                        total = ctypes.c_ulonglong()
                        free = ctypes.c_ulonglong()
                        ctypes.windll.kernel32.GetDiskFreeSpaceExW(
                            drv, ctypes.byref(total), None, ctypes.byref(free))
                        drives.append({
                            'name': ('Local Disk (' + c + '):' if dt == 3 else 'Removable Disk (' + c + '):'),
                            'path': drv,
                            'meta': f"Total {round(total.value / 1024**3, 1)} GB · Free {round(free.value / 1024**3, 1)} GB"})
                    # This PC has siblings (Desktop/Documents/Downloads...), so up = quick-access root
                    self._json({"ok": True, 'path': 'ThisPC', 'parent': 'QuickAccess',
                                'dirs': [], 'drives': drives})
                    return
                if not os.path.isdir(p):
                    self._json({"error": "Folder not found"})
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
                # a drive root goes up to This PC (drive switching); otherwise one level up
                parent = 'ThisPC' if len(p.rstrip('\\')) == 2 else os.path.dirname(p.rstrip('\\'))
                self._json({"ok": True, 'path': p, 'parent': parent,
                            'dirs': entries, 'drives': None})
            except Exception as e:
                self._json({"error": str(e) or type(e).__name__})

        # ── In-page folder picker: create a folder ──
        elif self.path == '/api/fs_mkdir':
            p = _safe_local_path(body.get('path', ''))
            name = (body.get('name') or '').strip()
            if not p or not name or '\\' in name or '/' in name or name in ('.', '..'):
                self._json({"error": "Invalid parameters"})
                return
            full = os.path.join(p, name)
            try:
                os.mkdir(full)
                self._json({"ok": True, 'path': full})
            except OSError as e:
                self._json({"error": str(e)})

        # ── Batch summary XLSX export ──
        elif self.path == '/api/summary_xlsx':
            rows = body.get('rows', [])
            if not rows:
                self._json({"error": "No data"})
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

        # ── Settings import ──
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
    """Remove leftover upload temp dirs (prefix firstcoat_) from %TEMP% at startup.

    /api/upload creates a unique mkdtemp subdir per upload and keeps the
    original file after generation (for re-runs/retries); previously only the
    OS %TEMP% cleanup removed them. Age is the newest mtime of the dir and its
    contents — anything within the threshold (possibly in use) is left alone;
    on Windows rmtree fails on read-only files (CPython issue 19643), so the
    onerror hook clears the read-only bit and retries; files locked by a
    process are skipped silently for the next startup. Never blocks startup.
    """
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
    print(f"FirstCoat v{VERSION} — First-Layer Adhesion Film Generator")
    print(f"Open your browser at: http://localhost:{PORT}")
    print(f"Press Ctrl+C to stop the server")
    _cleanup_stale_uploads()  # startup cleanup: upload temp dirs older than 24h
    try:
        httpd = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    except OSError as e:
        print(f"Port {PORT} is in use or could not be started: {e}")
        input("Press Enter to exit...")
        sys.exit(1)
    httpd.daemon_threads = True  # daemon worker threads so Ctrl+C exits cleanly
    webbrowser.open(f'http://localhost:{PORT}')
    httpd.serve_forever()


if __name__ == '__main__':
    main()
