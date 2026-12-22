# FirstCoat — First-Layer Adhesion Film Generator v1.7.0

**FirstCoat** is a locally-running web tool: it reads mesh models (STL / 3MF / OBJ / PLY / GLTF / GLB / DAE / OFF / BINVOX / STEP / STP / IGES / IGS input) and automatically generates a ~0.1 mm thin adhesion film on the bottom face, replacing the raft in slicing software. The film is merged with the model into a single solid body, ready for your slicer.

## Why an adhesion film

- **Warping**: PETG/ABS/ASA often warp at the first layer; rafts help but waste material and hurt bottom quality.
- **Rafts are thick**: 2–4 mm of wasted material and lost bottom precision.
- **First-layer film**: thickens only the first layer, keeps the bottom flat, and usually adds just a few percent of material.

## How it works

1. Slice the model 0.5×layer-height above the bottom face to get the footprint outline (including holes);
2. Expand the outline (convex-hull coverage or offset-along-contour), with optional hole filling/skipping;
3. Extrude a flat solid of the set thickness, boolean-union it with the model, and export a single watertight mesh (STL / 3MF / OBJ / PLY / GLTF / OFF / DAE output).

## Features

- **Batch processing**: drag in multiple models with shared parameters;
- **Two contour modes**: convex hull (robust) / offset along edges (keeps shape);
- **Hole control**: fill holes, or skip small/large holes by area threshold;
- **Boolean union (single body)**: film and model merge into one solid;
- **Orientation presets**: flip 180°, rotate ±90° about X/Y — no CAD prep needed;
- **Convert-only mode**: uncheck "generate film" for bed-orientation rotation only;
- **Output control**: custom output directory, filename template, build-plate size check.

## Requirements

- **Windows portable**: extract and run — bundled Python runtime, no dependencies to install;
- **From source**: Python 3.10+, `pip install -r requirements.txt`, then `python firstcoat.py`.

## Quick start

1. Extract the portable ZIP to any folder (avoid special characters in the path);
2. Double-click `run.bat` — your browser opens `http://127.0.0.1:18790`;
3. Drag model files into the upload area, or click to browse;
4. Set film parameters (defaults: 0.1 mm thickness, 7 mm outward, convex hull);
5. Choose an output directory and click **Start**;
6. Grab `原名_filled.<ext>` (ext follows the chosen output format) from the output folder and slice it.

## License

MIT License. Copyright (c) 2026 YG-Spark-Lab.
