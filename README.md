<p align="center">
  <img src="assets/banner.png" alt="FirstCoat — First-Layer Adhesion Film Generator" width="900">
</p>

<p align="center">
  <strong>FirstCoat — First-Layer Adhesion Film Generator</strong><br>
  Adds a thin adhesion membrane under your model's first layer — a raft replacement
  with a smooth bottom, zero Z-height penalty, warp resistance and collapse-proof supports.
</p>

<p align="center">
  <a href="README.md">🇺🇸 English</a> · <a href="README.zh-CN.md">🇨🇳 中文</a> ·
  <a href="docs/USAGE.en-US.md">📖 User Guide</a> ·
  <a href="docs/DESIGN.zh-CN.md">💡 Design Notes</a>
</p>

---

## Why I built this

I'm a 3D printing hobbyist — and a fairly new programmer.

When I first got my printer, I couldn't get ABS to work no matter how I tuned it.
Prints warped off the plate, and supported parts were the worst: shrinkage would
drag the supports down with them.

<p align="center">
  <img src="docs/images/concept_warping_zh-CN.png" alt="Warping and collapsed supports" width="600"><br>
  <sub>Concept art: ABS shrinkage curls the corners up and drags supports down</sub>
</p>

After a long search with no good answer, I fell back on a "brute force" trick:
print everything on a thick raft.

It worked — until peel-off time. Rafts are painful to remove, they ruin the bottom
finish, and any leftover bits shift your part's Z height.

I lived with that for a long time. Then one day it clicked: **if a raft solves
adhesion, why not replace it with a proper first-layer adhesion film?**

FirstCoat ("first coat") is that idea turned into a tool — months of trial and
error, solidified into one click.

<p align="center">
  <img src="docs/images/concept_raft_pain_zh-CN.png" alt="Raft pain" width="600"><br>
  <sub>Concept art: thick rafts are hard to peel, roughen the bottom, and add Z height when residue remains</sub>
</p>

### Why a film beats a raft

1. **Thin** — 0.1 mm by default: your part's Z height stays exact.
2. **Warp resistant** — the film pulls evenly in all directions under stress, so
   parts stay put and stop curling.
3. **Supports survive** — supports land on the film instead of bare plate and
   stop collapsing.
4. **Smooth bottoms** — the film is part of the model; nothing to peel off.

<p align="center">
  <img src="docs/images/concept_film_principle_zh-CN.png" alt="How the film works" width="600"><br>
  <sub>Concept art: the membrane sits under the part and distributes stress symmetrically</sub>
</p>

## Before & after

Left: raw first-layer projection (blue). Right: the generated adhesion film (green).

<p align="center">
  <img src="docs/screenshots/zh-CN_04_preview_layers_off.png" alt="Before" width="420">
  <img src="docs/screenshots/zh-CN_03_preview_layers.png" alt="After" width="420"><br>
  <sub>First-layer preview: model projection only (top) vs. film overlay with all four layers on (bottom)</sub>
</p>

Drop the generated file into Cura, PrusaSlicer or Bambu Studio: the first layer
outlines the whole film and infills it — raft-like adhesion without any of the drawbacks.

## Real slicer test (Cura 5.13)

First-layer slice comparison for the same model (M1, 70×45×18mm):

All shots below are real Cura 5.13 layer-view captures at layer 1 (0.2mm layer height, stock Fast - 0.2mm profile):

| Original model | After FirstCoat |
|---|---|
| <img src="docs/images/slicer_firstlayer_original_zh-CN.png" width="440"> | <img src="docs/images/slicer_firstlayer_filled_zh-CN.png" width="440"> |
| First layer covers only the model bottom (70×45mm) | First layer covers the whole film (84×59mm, 7mm offset) |
| ~55 min / 12 g / 4.50 m of filament | ~55 min / 12 g / 4.50 m of filament (the film adds only ~0.5 g) |

Close-ups (Cura's own zoom, layer 1):

| Original first layer | First layer with film |
|---|---|
| <img src="docs/images/slicer_firstlayer_original_closeup_zh-CN.png" width="440"> | <img src="docs/images/slicer_firstlayer_filled_closeup_zh-CN.png" width="440"> |
| First-layer infill stops at the model outline; holes stay empty | Infill covers the entire film, holes are filled by the film, cyan ring = film edge |

Note both are 18.0mm tall — the film sits inside the model's bottom face, so
**Z height does not change at all**.

## Features

- **13 input formats**: STL / 3MF / OBJ / PLY / GLTF / GLB / OFF / DAE / BINVOX / STEP / IGES
- **7 output formats**: STL / 3MF / OBJ / PLY / GLTF / OFF / DAE
- **First-layer preview** with four toggleable layers (model projection, film,
  contact footprint, holes) and live area stats
- **Two outline modes**: convex hull coverage / edge offset (equal distance)
- **Fill holes** — full-coverage or ring film, with skip-by-size to protect screw holes
- **Boolean union** — film and model merge into a single body (manifold3d engine)
- **Batch processing** — many files at once, per-file parameter overrides
- **Filename builder** — 11 placeholders for output naming
- **Convert-only mode** — format conversion without generating a film
- **Orientation presets** — as-is / flip 180° / ±90° about X·Y
- **Batch summary sheet** — parameters, areas and timings in one table, XLSX export
- **Settings memory** — parameter recall, config export/import
- **Portable edition** — bundled Python runtime: unzip and double-click

## Screenshots

<p align="center">
  <img src="docs/screenshots/zh-CN_02_files_loaded.png" alt="Main UI" width="900">
</p>

<p align="center">
  <img src="docs/screenshots/en-US_04_filename_builder.png" alt="Filename builder" width="600">
  <img src="docs/screenshots/zh-CN_10_batch_summary.png" alt="Batch summary sheet" width="600">
</p>

More in [docs/screenshots/](docs/screenshots/).

## How it works

```
load model → extract bottom cross-section (triangle projection union)
→ offset outline (hull / edge) → extrude film → boolean union (single body) → export
```

Powered by trimesh (meshes), shapely (polygons) and manifold3d (booleans).
See the [technical overview](docs/USAGE.en-US.md).

## Supported formats

| Direction | Formats |
|---|---|
| Input | STL / 3MF / OBJ / PLY / GLTF / GLB / OFF / DAE / BINVOX / STEP / IGES |
| Output | STL / 3MF / OBJ / PLY / GLTF / OFF / DAE |

Notes: STEP/IGES are CAD solids, tessellated at 0.1 mm linear deviation;
BINVOX is voxel-rebuilt, with up to half-a-voxel of inherent quantization error.

## Download

| | Full edition (13 input formats) | STL-only edition |
|---|---|---|
| **🇺🇸 English** | [FirstCoat-v1.0.0-win64-full-en-US.zip](releases/latest) | [FirstCoat-v1.0.0-win64-STL-only-en-US.zip](releases/latest) |
| **🇨🇳 中文** | [FirstCoat-v1.0.0-win64-full-zh-CN.zip](releases/latest) | [FirstCoat-v1.0.0-win64-STL-only-zh-CN.zip](releases/latest) |

> Most people want the **full edition**; if you only need STL → STL,
> the **STL-only edition** is smaller and simpler.

## Quick start

1. Download the zip that fits and extract it;
2. Double-click `run.bat` (English: `run_en.bat`) — your browser opens `http://127.0.0.1:18790`;
3. Drag in your model, tweak the parameters, hit **Start**;
4. Slice the result as usual and print.

Full parameter reference: [User Guide](docs/USAGE.en-US.md).

## FAQ / Known issues

- **Port in use / page won't open?** The default port is 18790. Most often a previous command-window is still running — check the taskbar for another FirstCoat window and reuse it; for a real conflict, set the `FF_PORT` environment variable to a different port before launching.
- **BINVOX accuracy?** Voxel formats have an inherent half-voxel error. When voxels touch only at edges/corners (non-manifold), the tool automatically rebuilds via marching cubes and trims back to the exact bounding box — error ≤ half a voxel, a format-specific limit.
- **STEP/IGES accuracy?** CAD solids are tessellated with the OCC kernel at 0.1 mm linear deviation (the same precision slicers commonly use), keeping volume error within ±0.5%; loose IGES surfaces are sewn first automatically.
- **"No cross-section found" on generation?** The model may be too small (normalized units) or poorly oriented — try a different orientation preset, or check that the mesh is watertight.
- **Windows only?** The portable zips ship a win64 runtime; the code itself is cross-platform, and Linux/macOS support is on the roadmap.

## Roadmap

- [ ] Nightly build channel
- [ ] More output formats (STEP export, etc.)
- [ ] Linux / macOS support
- [ ] Auto-orient integration

(Only things I'll actually work on — no empty promises.)

## Contributing

I'm a relatively new developer, so the code has room to grow. You're welcome to:

- Open an [Issue](/.github/ISSUE_TEMPLATE/) (please attach the model file and the log)
- Submit a Pull Request (run the `tests/` regression suite first)

Dev setup: Python 3.10+, `pip install -r requirements.txt`, then `python firstcoat.py`.

## Acknowledgments

- [trimesh](https://github.com/mikedh/trimesh), [shapely](https://github.com/shapely/shapely),
  [manifold3d](https://github.com/elalish/manifold3d), [cadquery](https://github.com/cadquery/cadquery) — the geometry engine stack
- Years of raft/warping wisdom from the 3D printing community
- Everyone patient enough to review a newcomer's work

## License

[MIT](LICENSE) — Copyright (c) 2026 YG-Spark-Lab

Contact: [YG-Spark-Lab](https://github.com/YG-Spark-Lab) (GitHub issues, or email 296967331+YG-Spark-Lab@users.noreply.github.com)

---

> I'm still learning as I go. If something feels rough, please bear with me —
> and feel free to help make it better. 🙏
