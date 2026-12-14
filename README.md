![FirstCoat — First-Layer Adhesion Film Generator](assets/banner.png)

**FirstCoat — First-Layer Adhesion Film Generator**
Adds a thin adhesion membrane under your model's first layer — a raft replacement
with a smooth bottom, zero Z-height penalty, warp resistance and collapse-proof supports.

[🇺🇸 English](README.md) · [🇨🇳 中文](README.zh-CN.md) · [📖 User Guide](docs/USAGE.en-US.md) · [💡 Design Notes](docs/DESIGN.zh-CN.md)

---

## Why a film beats a raft

1. **Thin** — 0.1 mm by default: your part's Z height stays exact.
2. **Warp resistant** — the film pulls evenly in all directions under stress, so
   parts stay put and stop curling.
3. **Supports survive** — supports land on the film instead of bare plate and
   stop collapsing.
4. **Smooth bottoms** — the film is part of the model; nothing to peel off.

![How the film works](docs/images/concept_film_principle_zh-CN.png)

*Concept art: the membrane sits under the part and distributes stress symmetrically*

## Before & after

First-layer preview from the tool: the top image shows the raw model projection (blue),
the bottom one shows the generated adhesion film overlaid (green).

**Before (model projection only)**

![Before](docs/screenshots/zh-CN_04_preview_layers_off.png)

**After (film overlay, all four layers on)**

![After](docs/screenshots/zh-CN_03_preview_layers.png)

Drop the generated file into Cura, PrusaSlicer or Bambu Studio: the first layer
outlines the whole film and infills it — raft-like adhesion without any of the drawbacks.

## Real slicer test (Cura 5.13)

Test model: RobotArm mechanism assembly (3.4.stl, 176×165×25mm — gears, linkages and brackets). Printer: Voron Trident 300; material: Generic ABS (1.75mm); profile: Fast - 0.2mm (0.2mm layer height); **supports enabled, support brim disabled, build-plate adhesion type = none** (so skirt/brim cannot confuse the comparison).

All shots below are real Cura 5.13 layer-view captures at layer 1, viewed from a near-top-down angle tilted ~15° (fit-to-window zoom inside Cura).

**Original first layer (full view)**

![Original first layer](docs/images/slicer_firstlayer_original_zh-CN.png)

**After FirstCoat (full view)**

![First layer with film](docs/images/slicer_firstlayer_filled_zh-CN.png)

**Close-ups (Cura's own zoom, layer 1)**

Original first layer close-up:

![Original first layer close-up](docs/images/slicer_firstlayer_original_closeup_zh-CN.png)

First layer with film close-up (infill covers the whole film, holes are filled, red outline = film edge):

![First layer with film close-up](docs/images/slicer_firstlayer_filled_closeup_zh-CN.png)

**Measured Cura estimates across film thicknesses**:

| Version | Film thickness | Print time | Filament weight | Filament length |
|---|---|---|---|---|
| Original model (no film) | — | 4h 14m | 60 g | 22.50 m |
| 1-layer preset | 0.1 mm | 4h 08m | 58 g | 22.10 m |
| 2-layer preset | 0.2 mm | 4h 35m | 62 g | 23.59 m |

**About the material delta (measured findings)**:

- **0.1 mm film (1-layer preset)**: estimate is essentially identical to the original (within ±0.4 m, i.e. slicer sampling / display rounding). The 0.1 mm film sits below the first layer's sampling plane (layer height 0.2mm), so the slicer does not extrude anything extra for it.
- **0.2 mm film (2-layer preset)**: a clear, measurable delta (+1.09 m of filament, +21 min) — the outer ring and hole fills are fully sliced.

**Conclusion**: choose a film thickness ≥ your layer height (here 0.2mm layers → at least the 2-layer / 0.2mm preset), otherwise the slicer "absorbs" the film and it provides no adhesion. The actual material delta depends on the model's bottom outline and the chosen film thickness — generate the file and verify in your slicer.

Note: the Z height is unchanged with or without the film — the film sits inside the model's bottom face, so **Z height does not change at all**.

## Features

- **13 input formats**: STL / 3MF / OBJ / PLY / GLTF / GLB / OFF / DAE / BINVOX / STEP (.step / .stp) / IGES (.iges / .igs)
- **7 output formats**: STL / 3MF / OBJ / PLY / GLTF / OFF / DAE

> **Why 13 inputs but 7 outputs?** Input goes through one shared "read → triangulate" pipeline, so broad coverage is cheap; each output format needs its own writer and geometry-fidelity validation. More output formats (and a unified input/output format list) are planned for future releases.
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

**Main UI**

![Main UI](docs/screenshots/zh-CN_02_files_loaded.png)

**Filename builder**

![Filename builder](docs/screenshots/en-US_04_filename_builder.png)

**Batch summary sheet**

![Batch summary sheet](docs/screenshots/zh-CN_10_batch_summary.png)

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
| **🇺🇸 English** | [FirstCoat-v1.0.1-win64-full-en-US.zip](https://github.com/YG-Spark-Lab/first-coat/releases/latest/download/FirstCoat-v1.0.1-win64-full-en-US.zip) | [FirstCoat-v1.0.1-win64-STL-only-en-US.zip](https://github.com/YG-Spark-Lab/first-coat/releases/latest/download/FirstCoat-v1.0.1-win64-STL-only-en-US.zip) |
| **🇨🇳 中文** | [FirstCoat-v1.0.1-win64-full-zh-CN.zip](https://github.com/YG-Spark-Lab/first-coat/releases/latest/download/FirstCoat-v1.0.1-win64-full-zh-CN.zip) | [FirstCoat-v1.0.1-win64-STL-only-zh-CN.zip](https://github.com/YG-Spark-Lab/first-coat/releases/latest/download/FirstCoat-v1.0.1-win64-STL-only-zh-CN.zip) |

> Most people want the **full edition**. The **STL-only edition** only narrows the
> tool down to STL input and STL output — the interface hides the other formats and
> the format picker offers STL alone. It ships the *same* bundled Python runtime, so
> it is not a smaller download: measured on v1.0.1 it is 75,847 bytes larger than
> the full edition, because the longer folder name is recorded twice in each of the
> 9,456 archive entries. Pick it for simplicity, not for size.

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

## Why I built this

I'm a 3D printing hobbyist — and a fairly new programmer. When I first got my
printer, I couldn't get ABS to work no matter how I tuned it: prints warped off
the plate, and shrinkage dragged supports down with them.

![Concept art: ABS shrinkage warps a large flat print up off the plate](docs/images/concept_warping_zh-CN.png)

My workaround was a
"brute force" trick — print everything on a thick raft. It worked until peel-off
time: rafts are painful to remove, they ruin the bottom finish, and leftover bits
shift your part's Z height.

![Concept art: prying a print off a thick raft — rough bottom and Z-shifting residue](docs/images/concept_raft_pain_zh-CN.png)

Then it clicked: **if a raft solves adhesion, why not
replace it with a proper first-layer adhesion film?** FirstCoat ("first coat") is
that idea turned into a tool — months of trial and error, solidified into one click.

## Roadmap

- [ ] Nightly build channel
- [ ] More output formats (STEP export, etc.)
- [ ] Linux / macOS support
- [ ] Auto-orient integration

(Only things I'll actually work on — no empty promises.)

## Contributing

I'm a relatively new developer, so the code has room to grow. You're welcome to:

- Open an [Issue](.github/ISSUE_TEMPLATE/) (please attach the model file and the log)
- Submit a Pull Request (run the `tests/` regression suite first)

Dev setup: Python 3.11+, `pip install -r requirements.txt`, then `python firstcoat.py`.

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
