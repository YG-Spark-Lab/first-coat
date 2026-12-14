# FirstCoat User Guide (English)

> FirstCoat v1.0.0 — First-Layer Adhesion Film Generator
> Applies to `firstcoat_en.py` (English UI) and `firstcoat.py` (Chinese UI). Both builds are feature-identical; only the interface language differs.

---

## Contents

1. [What It Is](#1-what-it-is)
2. [Quick Start](#2-quick-start)
3. [Interface at a Glance](#3-interface-at-a-glance)
4. [Files Panel](#4-files-panel)
5. [Batch Settings Panel](#5-batch-settings-panel)
6. [First-Layer Preview](#6-first-layer-preview)
7. [Running a Job](#7-running-a-job)
8. [Batch Summary Sheet](#8-batch-summary-sheet)
9. [Remember & Settings](#9-remember--settings)
10. [Log](#10-log)
11. [Filename Builder](#11-filename-builder)
12. [Per-File Custom Settings](#12-per-file-custom-settings)
13. [Supported Input / Output Formats](#13-supported-input--output-formats)
14. [Convert-Only Mode](#14-convert-only-mode)
15. [Orientation Presets](#15-orientation-presets)
16. [FAQ](#16-faq)
17. [How It Works](#17-how-it-works)

---

## 1. What It Is

In one line: **FirstCoat grows a thin film (0.1 mm by default) under your model's footprint so the first layer grabs the bed — no raft required.**

First, what it is *not*: it is not a slicer. It does not slice, does not produce G-code, does not estimate print time. What it hands back is still a **model file** (STL / 3MF / OBJ, etc.). Drop that into your usual slicer, slice as normal, print as normal.

### Why bother (it replaces rafts)

When a part won't stick, lifts at the corners, or peels off halfway through the first layer, the reflex is to turn on a raft. Rafts work, but they cost you:

| The raft problem | What FirstCoat does instead |
| --- | --- |
| A thick slab — usually several layers, 0.6 mm or more — that eats filament | One thin film, 0.1 mm by default, so material use is a rounding error |
| Has to be pried or cut off, leaving a rough waffle texture on the bottom | Thin enough to peel off cleanly; the bottom face stays flatter |
| Lifts the whole part, so your Z stack-up changes | The film *is* part of the model, so the added height equals the film thickness — known and predictable |
| You re-enable and re-tune raft settings in the slicer every single time | Bake it in once, turn rafts off in the slicer, done |
| Raft footprint is always a rectangle, unrelated to the part | The film follows the actual footprint — convex hull or edge-following, your call |

The idea is simple: the real problem is *not enough contact area on layer one*. So fix only that layer, instead of shimming the entire part up onto a slab.

### How it runs

FirstCoat is a **local web tool**: it spins up a small server on your own machine and uses your browser as the UI.

- Start: double-click `run.bat` (or run `python firstcoat_en.py` from a terminal)
- URL: **http://127.0.0.1:18790** — the browser usually opens on its own; if not, type it in
- Stop: close the console window, or hit `Ctrl+C` in it

Everything is computed locally. Models never leave your machine.

---

## 2. Quick Start

Five steps gets you through the first job:

1. **Double-click `run.bat`.**
   A console window appears with the version and the local URL. If it complains about missing dependencies the first time, run `install.bat` once (see [FAQ](#16-faq)).
2. **Open the browser.**
   It normally jumps to `http://127.0.0.1:18790` automatically. Otherwise open it yourself.
3. **Drag your model into the dashed box at the top left.**
   Multiple files at once is fine; you can also click the box to open a file dialog. Names show up amber while uploading and turn white once ready.
4. **Tune the settings and watch the first-layer preview on the right.**
   Most jobs only need two numbers: `Thickness` and `Outward offset`. The green shape in the preview is exactly what will be printed.
5. **Set an output folder, then hit `🚀 Start`.**
   The output folder is mandatory — pick one with `Browse...` (e.g. `D:\prints`). The button greys out and a progress bar runs while working; a result notice pops up dead centre when it's done, and the folder opens automatically if "Open folder when done" is ticked.

> Tip: the preview is live. Changing thickness, offset, or contour mode recomputes it. Any file + settings combination you've already previewed is cached, so flipping back and forth is instant.

---

## 3. Interface at a Glance

Two columns:

```
┌──────────────────────────────┬──────────────────────────────┐
│  Files                       │  First-layer preview         │
│  (drop zone, queue, search)  │  (model info + 2D section)   │
├──────────────────────────────┼──────────────────────────────┤
│  Batch settings              │  Start / Batch summary sheet │
│  (orientation, film, output) │                              │
└──────────────────────────────┴──────────────────────────────┘
```

Top right of the page there are two small buttons that open floating panels (only one at a time):

- **⚙ Remember & settings**: remember mode, open folder when done, export/import settings
- **📋 Log**: live log, export, clear

Below 900 px wide the columns stack vertically and the right column stops sticking to the top.

---

## 4. Files Panel

### 4.1 Adding files

- **Drag and drop** from Explorer onto the dashed box. The upload starts on release.
- **Click** the box to open the system file dialog (multi-select works).
- Formats listed in the UI: **STL / 3MF / OBJ / PLY / GLTF / GLB / STEP / IGES / DAE / OFF / BINVOX** (full table in [section 13](#13-supported-input--output-formats)).
- An unsupported extension gets rejected immediately with a red toast and never enters the queue.
- The panel header shows the queue count, e.g. `(6 files)`.

> About uploads: each file is copied into the system temp folder before processing. **Your originals are never modified or moved.** Every file goes into its own private temp subfolder, so same-named files never interfere with each other and can safely share one queue. Single files are capped at 2 GiB: anything larger is never uploaded and shows up flagged in red in the list.

### 4.2 What each row shows

Left to right:

| Element | Meaning |
| --- | --- |
| Checkbox | Whether the file takes part in the job. All ticked by default; `Start` only processes ticked files |
| File name | Amber = still uploading (not ready, skipped). Red = over the 2 GiB limit (never uploaded). White = ready. Hover for the full name |
| Settings summary | The settings **actually in effect** for this file, e.g. `0.1mm · offset 7mm · holes filled · hull`; customised files also show `· convert only` style tags |
| File size | Auto-scaled B / KB / MB |
| ⚙ gear | Opens the **per-file settings panel** (see [section 12](#12-per-file-custom-settings)). Blue = this file already has custom settings |
| × | Removes the file from the queue (the file on disk is untouched) |

Clicking anywhere on the row selects the file — the model info and preview on the right switch to it.

### 4.3 Search and select-all

Appears above the list once files exist:

- **Select all**: one click to tick or untick everything.
- **Search box**: type a keyword and press Enter to jump to the next match, or use `Next ▾` / `Previous ▴`.
- The matched row scrolls into view and flashes; the toast reports the rank, e.g. `Match 2/5: bracket_v2.stl`.
- No match at all gives you "No matching file".

### 4.4 Resizing and collapsing the list

- The list scrolls on its own and shows a handful of rows by default.
- The grey handle under the list can be **dragged up or down** to change how many rows are visible at once.
- `Collapse ▲` / `Expand all ▼` folds the list down to the first few rows. The button turns amber while collapsed so the state is obvious.

### 4.5 Model info panel

Model info lives at the top of the **First-layer preview** card on the right (it fills in as soon as a file is selected):

- File name
- Size: X × Y × Z (mm)
- Surface area (cm²)
- Volume (cm³) and **estimated material** (volume × the selected material density, e.g. 1.24 g/cm³ for PLA)
- Watertight: `✓ Yes` / `✗ No`

Volume is only reported when the mesh is watertight — volume of an open mesh is meaningless, so it's simply omitted. Use this panel as a quick sanity check: odd dimensions usually mean the model isn't in millimetres, and a "No" next to watertight is a hint that downstream steps may struggle.

---

## 5. Batch Settings Panel

Everything here is the **default** used by files without their own settings. When you're happy with a set of values and want specific files to inherit them, hit **`Apply to selected files`** at the bottom.

### 5.1 Settings reference

| Setting | Default | Range | What it does |
| --- | --- | --- | --- |
| Orientation | Not set (keep each file's current orientation) | Not set / As loaded / Flip 180° / Rotate X ±90° / Rotate Y ±90° | Repositions the model before the footprint is taken. See [section 15](#15-orientation-presets) |
| Generate adhesion film | Ticked | On / Off | Off = **format conversion only** (rotation still applies); the film settings block collapses |
| Thickness (mm) | **0.1** | 0.05 – 5, step 0.05 | Film height in Z. Thin = less material, cleaner peel. Thick = stronger bite, but more likely to squeeze a little flashing out at the edges. 0.1 mm roughly matches a typical first layer, so film and model fuse into one piece. **Note: film thickness should be ≥ your slicer's layer height** (e.g. ≥ 0.2 mm for 0.2 mm layers) — a thinner film is "absorbed" by the slicer without real extrusion and provides no extra adhesion (see the Cura test in the README) |
| Outward offset (mm) | **7** | 0 – 50, step 1 | How far the film extends past the model outline. 0 = flush with the outline; 7 mm is a sensible "enough grip, not ridiculous" value |
| Contour mode | Convex hull coverage | Convex hull coverage / Edge offset | See 5.2 |
| Fill holes | Ticked | On / Off | See 5.3 |
| Skip holes smaller than | Off (field pre-filled with 2) | ≥ 0, step 0.5, mm² | Only active when Fill holes is on. Holes **under** this area stay open, which is how you protect screw and dowel holes |
| Skip holes larger than | Off (field pre-filled with 0) | ≥ 0, step 10, mm² | Holes **over** this area stay open — handy for bores you'll tap, thread, or pass a cable through |
| Boolean union (single body) | Ticked | On / Off | Merges model and film into one solid. Off = model + film as multiple bodies |
| Output folder | Empty (required) | Any local folder | Where finished files land, e.g. `D:\prints` |
| Filename pattern | Empty | See [section 11](#11-filename-builder) | Empty = `name_filled.ext` |
| Format | STL | STL / 3MF / OBJ / PLY / GLTF / OFF / DAE | Output file format |
| Bed W / D (mm) | Empty | ≥ 0, step 10 | Empty or 0 = no check. When set, the preview warns if the film overhangs the bed — it never blocks the job |
| Apply to selected files | — | — | Copies this whole set of values (plus orientation, if a concrete option is chosen) onto every ticked file |

### 5.2 Convex hull vs edge offset

- **Convex hull coverage (hull)**
  The whole footprint outline is straightened into a convex polygon, then offset outward. You get one big continuous boundary that also bridges concave regions (the inside corner of an L-bracket, for example).
  Good for: compact, regular shapes where you want one unbroken sheet of film and the simplest possible first-layer toolpath.

- **Edge offset (edge)**
  The real outline is offset outward by a fixed distance, so the film follows the part's shape with mitred (sharp) corners.
  Good for: long, thin, forked, or heavily cut-out parts, where a hull would blanket a lot of empty air.

### 5.3 Fill holes: solid sheet vs ring

- **Ticked (default):** the film covers the entire offset boundary, **including the area directly under the model**. You get one continuous sheet. On layer one the slicer just runs the outer perimeter and fills inward — fewer travels and retractions. The trade-off is that holes in the bottom face get sealed for that print (unless you explicitly keep them open with the skip options below).
- **Unticked:** the film becomes a **ring** — the outer edge is the offset boundary, and the inner edge is cut away where the model actually touches the bed. Nothing under the part, just a band of film gripping the plate. Good when the bottom has large openings, or when you simply don't want film under the part.

> In short: Fill holes = wall-to-wall carpet. No fill = a strip of tape around the perimeter.

### 5.4 Skip small / skip large holes

Both only appear when **Fill holes** is ticked, because in ring mode there's nothing under the part to seal anyway.

- **Skip holes smaller than N mm²** — the classic use case is **screw holes, dowel holes, locating pins**. Once a 0.1 mm film caps one of those, a screw bottoms out or the assembly sits a hair off. Enter `2` (mm²) and tick it: anything under 2 mm² stays open.
- **Skip holes larger than N mm²** — keeps **big openings** open (cut-outs, cable pass-throughs). Anything above the threshold stays unfilmed.
- With both on, you're filming only the middle band of hole sizes and leaving both extremes open.
- The unit is **area in mm²**, not diameter. It's judged on the hole's actual area in the bottom cross-section.

### 5.5 Boolean union (single body)

- **Ticked (default):** the model and film are genuinely merged into one **single solid**. The slicer sees one object and won't treat the film as a separate part.
- **Unticked:** no geometric merge — the model and the film stay as separate shells (multiple bodies). Skipping the boolean is a little faster, but some slicers will flag "multiple objects".
- If the boolean fails (occasionally with rough meshes), FirstCoat **falls back automatically** to multi-body and writes `Boolean union failed (...), falling back to multi-body` in the log. A failure never wastes the whole run.

### 5.6 Output folder

- Required. Hitting `Start` with it empty is blocked with "Please specify an output folder".
- `Browse...` opens an **in-page folder picker** that matches the theme:
  - Left tree: Quick access (Desktop, Documents, Downloads, Pictures, Music, Videos, your home folder) + This PC (all local and removable drives, with capacity)
  - Toolbar: `Up`, `This PC`, `Refresh`, `New folder`
  - The path field accepts a pasted path; Enter confirms
  - Double-click a folder to enter it, Enter to pick the current one
  - `Use system dialog…` at the bottom falls back to the native Windows picker
- UNC network shares (`\\server\share`) are rejected in the in-page picker; use the system dialog if you need one.
- The last folder you picked is remembered and reopened next time.

### 5.7 Filename pattern / format / bed size

- **Filename pattern:** empty = `name_filled.ext`. For anything else click `🧩 Filename builder` — see [section 11](#11-filename-builder).
- **Format:** STL by default. Switch to 3MF if that's what your slicer prefers; this is also where you go for pure format conversion.
- **Bed W / D:** once filled in, the preview measures how wide and deep the film ends up and shows a red warning if it overhangs, e.g. `Film exceeds the build plate: width 235.4mm > bed 220mm`. **It's advisory only** — nothing stops the job, since you can still place the part diagonally.

### 5.8 Apply to selected files

Copies the current batch values (orientation, generate film, thickness, offset, contour mode, fill holes, skip thresholds, boolean union, output folder, output format) onto **every ticked file**. Orientation is copied only if the dropdown holds a concrete option; with "Not set" each file keeps whatever it had.

Afterwards the gears on those rows turn blue (custom settings present) and the row summaries update. With nothing ticked you get "Please tick the files to apply to first".

---

## 6. First-Layer Preview

This is where you decide whether the settings look right.

### 6.1 When it computes

- Automatically on file selection, and again whenever thickness, offset, contour mode, fill holes, skip thresholds, or bed size change.
- The first computation is the slow one (load, slice the bottom, union the footprint). Each file + settings combination is cached, so returning to it is instant.
- While working it shows "Computing..." with a progress bar underneath.
- If the file uses per-file settings, a blue line appears above the preview: `⚙ This file uses custom settings (the preview follows them)`.

### 6.2 The four layers

Four clickable pills under the drawing toggle layer visibility (view only — they never change the output). All four are drawn semi-transparent, stacked bottom to top as: film → holes → projection → bottom section.

| Layer | Colour | Meaning |
| --- | --- | --- |
| Model projection | Dark blue | The whole model silhouetted onto the bed (including areas the film covers) |
| Film | Green | The actual film area, **including holes that got filled** |
| Bottom section | Bright blue | The model's **true contact cross-section** at bed height (only material that really touches the plate; overhangs never appear) |
| Holes | Purple | Holes deliberately left open, i.e. not covered by film |

How to read it: a green band wider than the blue is expected — that's the offset. Purple inside the green means that hole was skipped and stays open. No green at all means the settings wiped the film out (usually too small an offset, or an empty projection) — check the log.

### 6.3 Area statistics

Under the drawing:

- **First-layer total area**: `model xx mm² + film xx mm²`
- **Film share**: percentage of the total, with an "equivalent to +xx% of the model area" note (this gets huge on thin-walled parts — that's normal)
- **Film material**: `film area × thickness × density`, e.g. `1.8 g (at 0.1 mm film thickness, PLA)`
- **Overall film size**: the XY bounding box, `xx × xx mm`
- **Bed overhang warning** (red): only when bed W/D is set and the film exceeds it
- **Unit warning** (amber): if the projected model area is under 1 mm², it warns that the model probably isn't in millimetres. Absolute offsets like 7 mm become enormous relative to such a model, so scale it to mm first

### 6.4 Material selector

The dropdown in the preview header drives the material estimate:

| Material | Density |
| --- | --- |
| PLA | 1.24 g/cm³ |
| ABS | 1.04 g/cm³ |
| PETG | 1.27 g/cm³ |
| TPU | 1.21 g/cm³ |
| Nylon PA | 1.14 g/cm³ |
| PC | 1.20 g/cm³ |
| PP | 0.90 g/cm³ |
| Custom material… | Enter your own, 0.5 – 3 g/cm³ |

Switching recomputes the model info and film material immediately from cache (no re-slicing). The choice is remembered.

### 6.5 Zooming in

`⛶ Expand` at the top right of the drawing opens a full-screen view:

- Scroll to zoom, drag with the left button to pan
- `＋` / `－` / `Reset` / `✕ Close` in the corner
- Clicking the dark backdrop also closes it

Fine details — especially whether a small hole is open or sealed — are worth checking at full size.

---

## 7. Running a Job

The `🚀 Start` button sits at the bottom of the right column.

### 7.1 Three checks before it runs

1. No files at all → "Please select a file first"
2. Files present but none ticked → "Please tick the files to process"
3. Output folder empty → "Please specify an output folder"

Failures show as a red notice in the centre of the screen (much harder to miss than the corner toast), never as a silent no-op.

### 7.2 While it runs

- Only **ticked files** are processed.
- **One** ticked: single-file path, using that file's effective settings.
- **Several** ticked: batch path, one by one, each carrying its own overrides (custom settings where present, batch settings otherwise).
- During the run the button greys out, the progress bar animates, and the log streams line by line (load, vertex count, region count, hole count, offset, film area, output path).
- Jobs are **serialised** — one at a time.

### 7.3 When it finishes

- A centre-screen notice: `✅ Generated: bracket_filled.stl`, or `❌ Generation failed: reason`, or for batches `Batch finished: N succeeded, M failed`.
- With "Open folder when done" ticked, Explorer opens on the output folder.
- With remember mode on, the settings are written to disk.

---

## 8. Batch Summary Sheet

`📊 Batch summary sheet` builds a table for **every uploaded file in the queue**, previews it in a dialog, and lets you download it.

| Column | Meaning |
| --- | --- |
| File name | Original filename |
| Size (mm) | X × Y × Z |
| Volume (cm³) | Only for watertight meshes, otherwise `—` |
| Est. material (g) | Volume × current material density |
| Watertight | Yes / No |
| Settings source | `Global` = follows batch settings; `Custom` = this file has its own overrides |

The note underneath spells out that **the material estimate covers the model solid only, without the adhesion film**, and that "Custom" means the file overrides the batch defaults.

`Download` and `Close` sit top right of the dialog. The download is a real Excel file, `firstcoat_summary.xlsx`, with unit-bearing headers, the explanation row, and auto-fitted column widths and row heights — good enough to paste straight into a quote or a handover sheet.

> Note: the summary covers **all uploaded files**, ticked or not. To narrow it down, `×` the ones you don't want out of the queue first.

---

## 9. Remember & Settings

Click `⚙ Remember & settings` at the top right.

### 9.1 Remember settings (auto-save)

- Ticked by default.
- After each job, the current settings are written to `firstcoat_settings.json` next to the app, and restored on next launch.
- Unticked: settings live only for this session; closing the window reverts to whatever was last saved.

### 9.2 Open folder when done

- Ticked by default.
- Explorer opens on the output folder after a successful job. For batches it opens the shared output folder.
- Turn it off if you're firing off dozens of files and don't want windows popping up.

### 9.3 Export / import settings

- **Export settings...** saves the current on-screen values as `firstcoat_profile.json` in your browser's download folder. Plain JSON — readable and editable by hand.
- **Import settings...** loads a JSON file, updates only the keys the app knows (unknown keys are ignored), then refreshes the UI. Importable fields: thickness, offset, contour mode, fill holes, boolean union, skip thresholds, orientation, output format, material, output folder, filename pattern, bed W/D, remember mode, open folder when done.
- Typical uses: hand a dialled-in profile to a colleague, or keep one profile per material or per printer.

### 9.4 Where the settings file lives

`firstcoat_settings.json` sits in the app folder, next to `firstcoat_en.py`. It stores **batch settings** only — not the file queue, and not per-file custom settings (those are session-scoped and vanish when the queue is cleared).

---

## 10. Log

Click `📋 Log` at the top right.

- Polled live: lines append while a job runs and the view auto-scrolls to the bottom.
- Each line is timestamped `[HH:MM:SS]` and colour-coded: grey for info, green for success, red for errors, amber for warnings, blue for key milestones.
- `Export`: previews the current log in a dialog, then downloads it as `firstcoat_log_HH-MM-SS.txt`.
- `Clear`: empties the on-screen log (new lines keep coming).

Nine times out of ten, debugging a failed run starts here: read the last `❌` line, then walk back up through the region / hole / film-area numbers to see where it went sideways.

---

## 11. Filename Builder

If you'd rather not memorise syntax, click `🧩 Filename builder`. Three rows of chips appear — **Name / Settings / Symbols**. Clicking a chip appends its placeholder to the pattern field; `Undo` steps back one chip, `Clear` wipes it, and the green preview on the right shows the resulting filename live.

### 11.1 Placeholders

| Placeholder | Chip label | Value | Example |
| --- | --- | --- | --- |
| `{stem}` | Base name | Original filename without extension | `bracket` |
| `{name}` | Original filename | Original filename with extension | `bracket.stl` |
| `{ext}` | Extension | **Output** format extension, no dot | `stl` |
| `{EXT}` | Uppercase ext | Same, uppercased | `STL` |
| `{thickness}` | Thickness | Current thickness, trailing zeros trimmed (0.10 → 0.1) | `0.1` |
| `{outward}` | Offset | Current offset (7.0 → 7) | `7` |
| `{mode}` | Contour | `hull` or `edge` | `hull` |
| `{holes}` | Holes | `filled` or `open` | `filled` |
| `{union}` | — | `union` or `multi` | `union` |
| `{material}` | — | Selected material name | `PLA` |
| `{film}` | — | `film` (film generated) or `convert` (conversion only) | `film` |

The symbol row gives you `_`, `-`, and `.` as one-click separators.

> The builder only exposes 8 chips (`{stem}` `{name}` `{ext}` `{EXT}` `{thickness}` `{outward}` `{mode}` `{holes}`). `{union}`, `{material}`, and `{film}` have no chip — type them straight into the pattern field and they work the same.

> Heads-up: `{ext}` is the **output** format (the Format dropdown), not the input extension. Converting `a.step` to STL with `{stem}_{ext}` yields `a_stl`.

### 11.2 Rendering rules

- Empty or fully cleared → falls back to `name_filled.ext`.
- Numeric placeholders use `%g`, so you never get `0.10` or `7.0`.
- Characters Windows forbids in filenames — `\ / : * ? " < > |` — become `_`, which also blocks path traversal.
- Leading dots are stripped (no accidental hidden files); if the result contains no dot at all, `.{ext}` is appended.

### 11.3 Examples

| Pattern | Input `bracket.stl`, thickness 0.1 / offset 7 / hull / filled / union / PLA / film, output STL | Result |
| --- | --- | --- |
| *(empty)* | — | `bracket_filled.stl` |
| `{stem}_{thickness}mm_{film}` | — | `bracket_0.1mm_film.stl` |
| `{stem}_{mode}_{holes}_{outward}mm` | — | `bracket_hull_filled_7mm.stl` |
| `{stem}-{material}-{thickness}` | — | `bracket-PLA-0.1.stl` |
| `film/{stem}_{EXT}` | `/` becomes `_` | `film_bracket_STL.stl` |
| `{name}_{thickness}` | `{name}` includes the extension | `bracket.stl_0.1.stl` |

> Recommendation: `{name}` carries the original extension, so you can end up with two dots (`bracket.stl_0.1.stl`). Unless you specifically want to record the source format, `{stem}` reads cleaner.

---

## 12. Per-File Custom Settings

Real batches always contain an odd one out: this part needs its screw holes kept open, that one only needs converting, another has to land in a different folder. Every file can carry its own settings.

### 12.1 Opening the panel

Click the **⚙ gear** on the file's row. A settings panel expands inline beneath that row (not a dialog — the list temporarily grows to fit it).

### 12.2 How it relates to batch settings

One rule: **empty = follow the batch, filled in = override.**

| Panel field | Behaviour when left alone |
| --- | --- |
| Orientation | `Default orientation` = whatever the batch assigned this file (or as loaded) |
| Generate adhesion film | Independent toggle; on or off both apply |
| Thickness / offset / contour mode / fill holes / boolean union / skip thresholds | Pre-filled with the values currently in effect; only what you change gets overridden |
| Output folder | Empty = use the batch folder on the left; filled = this file goes elsewhere |
| Output format | `Follow batch settings` = use the batch format; picking a format overrides it |
| Filename pattern | Empty = `name_filled.ext`; the `🧩 Filename builder` is available here too |

Careful: the moment you open the panel and change anything, the whole file is marked as using custom settings (gear turns blue), and **all** of its film values then come from the panel rather than the batch. If you want some fields to keep following the batch, type the current batch values into them.

### 12.3 Live updates

- Edits apply **immediately**: the row summary updates and the first-layer preview recomputes with this file's new settings.
- Two buttons at the bottom:
  - **Reset to batch defaults** — wipes the file's custom settings entirely, back to following the batch (gear turns grey) and closes the panel.
  - **Collapse** — closes the panel but keeps your changes.

### 12.4 When to reach for it

- One part in a batch must **keep its screw holes**: give it its own `Skip holes smaller than 2 mm²`.
- One part needs **conversion only** (a customer wants STEP → STL without a film): untick Generate adhesion film for just that file.
- Mixed materials or machines: point one file at a different output folder or format.
- One part needs **flipping before filming**: set orientation per file.

---

## 13. Supported Input / Output Formats

### 13.1 Input

| Format | Extension | Notes |
| --- | --- | --- |
| STL | `.stl` | The workhorse; triangle mesh |
| 3MF | `.3mf` | Multiple geometries inside a scene are merged into one body |
| OBJ | `.obj` | Triangulated or polygonal mesh |
| PLY | `.ply` | Watch the units — some PLY files are metre-scale or normalised, which triggers the "tiny area" warning |
| GLTF | `.gltf` | Needs its `.bin` buffer alongside in the same folder; missing buffer = load failure |
| GLB | `.glb` | Single-file GLTF with the buffer embedded |
| OFF | `.off` | Simple text mesh format |
| DAE / COLLADA | `.dae` | Requires `pycollada` |
| BINVOX | `.binvox` | Voxel format, see 13.3 |
| STEP | `.step` / `.stp` | CAD solid, see 13.2 |
| IGES | `.iges` / `.igs` | CAD surfaces, see 13.2 |

### 13.2 STEP / IGES get meshed first

STEP and IGES hold **exact CAD geometry**, not triangles, so they can't be sliced directly. FirstCoat meshes them with the OCC kernel (`cadquery-ocp`) using a **0.1 mm linear deflection**, then runs the normal pipeline.

- 0.1 mm matches what slicers typically export, so faceting is invisible in practice.
- The conversion is **one-way**: the output is a mesh, not exact CAD any more.
- IGES is "loose" by nature (surfaces exported independently, shared edges not continuous), which produces T-shaped cracks if meshed naively. FirstCoat therefore **sews** the surfaces first, with a tolerance that scales to the model and escalates on retry. If sewing fails it falls back to meshing the raw shapes, which can leave a non-watertight mesh.
- Dependencies: `cadquery-ocp-novtk` + `cadquery==2.5.1` (already in `requirements.txt`). Without them, STEP/IGES loading errors out.

### 13.3 BINVOX is a voxel rebuild

BINVOX stores **voxel occupancy**, not surfaces. FirstCoat parses the standard header itself (trimesh can't read files written to spec) and converts voxels into a surface mesh; where diagonal voxel contact would create a non-manifold surface, it rebuilds with marching cubes (`scikit-image`) to guarantee watertightness.

- Consequently, output detail is **limited by the voxel resolution** — whatever the original model had was already lost at voxelisation time.
- Good for: voxel sculpts, CT reconstructions, or when a voxel file is all you were given.

### 13.4 Output

| Format | Notes |
| --- | --- |
| STL | Default. Maximum compatibility; nearly every slicer eats it |
| 3MF | Small files, carries unit information; preferred by PrusaSlicer / Bambu Studio / Orca |
| OBJ | Text format, easy to inspect in DCC tools |
| PLY | General-purpose mesh/point format |
| GLTF | For web preview and rendering |
| OFF | Simple mesh, good for data exchange |
| DAE | COLLADA, for animation / 3D package interchange |

Output format only affects how the file is written, never how the film is generated. Writing is driven by the file extension, so a hand-typed extension in the pattern (without `{ext}`) can produce a file whose name disagrees with its contents — end the pattern with `{ext}` / `{EXT}`, or leave it empty.

---

## 14. Convert-Only Mode

Untick **Generate adhesion film** and the whole film settings block folds away. What's left is: **change format, and optionally rotate.**

The pipeline is deliberately blunt: load → apply orientation (if set) → export in the chosen format. No footprint slicing, no film maths, no booleans — considerably faster than a full job.

Good for:

- Suppliers handed you STEP, 3MF, or DAE and your slicer only reads STL.
- A model only sits correctly at `Rotate X 90°` — bake the rotation in and stop fighting it in the slicer.
- Straight bulk format normalisation.
- Sanity-checking whether a file loads at all: a successful conversion proves the file itself is fine.

The row summary shows `· convert only` and the preview computes with no film (film area 0), so don't expect a green shape in this mode.

---

## 15. Orientation Presets

Orientation means: **reposition the model first, then take the footprint from whatever now faces down.** Plenty of exports don't have the intended bottom face pointing at the bed.

| Preset | What actually happens | When to use it |
| --- | --- | --- |
| As loaded / Original | Nothing | The model is already sitting correctly |
| Flip 180° | 180° about Z | The part is mirrored in XY (the other hand of a pair, aligning symmetric parts) |
| Rotate X 90° | +90° about X | The part was exported lying down and needs standing up, or vice versa |
| Rotate X -90° | −90° about X | Same, opposite direction |
| Rotate Y 90° | +90° about Y | Standing up about the other horizontal axis |
| Rotate Y -90° | −90° about Y | Same, opposite direction |

Things worth knowing:

- **Rotation is about the origin**, so the model's Z minimum changes. FirstCoat re-derives the bed height automatically (it takes the height where most components bottom out, so one sunken component can't drag the slice plane off).
- To see what the new bottom face looks like, just change the orientation and read the first-layer preview — no need to generate first.
- The batch Orientation dropdown has a "Not set (keep each file's current orientation)" option, which leaves every file untouched. To explicitly clear a previously set rotation, choose "As loaded".
- Per-file orientation lives in the gear panel (`Default orientation` = don't override).

---

## 16. FAQ

### Q1. "Port in use" or the page won't open?

The default port is **18790**. When it's taken, the console prints `Port 18790 is in use or could not start: ...` and waits for Enter before exiting.

- Most common cause: a previous window never closed and the server is still running. **Check the taskbar for another FirstCoat console** — if it's there, just use it (`http://127.0.0.1:18790` should load).
- To change ports, set the `FF_PORT` environment variable (e.g. `set FF_PORT=18791`) before launching, then browse to `http://127.0.0.1:18791`. This is also how you run the English and Chinese builds side by side.
- If some other app owns 18790, changing the port is the path of least resistance.

### Q2. Missing dependencies / instant crash on launch?

If the console says `Missing dependencies: numpy, trimesh, ...` and then asks you to press Enter, the Python environment is incomplete.

1. Double-click **`install.bat`**. It will:
   - detect a usable Python (system Python first, bundled `runtime\python.exe` as fallback);
   - verify that `numpy / trimesh / shapely / manifold3d` all import;
   - install from `requirements.txt` if anything is missing (via the Tsinghua mirror first, falling back to PyPI);
   - create shortcuts.
2. Then double-click `run.bat` again.

> The English and Chinese builds share the same dependency set — install once, both work.

### Q3. "Bundled runtime missing"?

`run.bat` logic: **use the system Python if there is one, otherwise the bundled `runtime\python.exe`.**

- No `runtime` folder *and* no usable system Python → `install.bat` fails with `No usable Python available!` and exits.
- Fix: install Python 3 (tick "Add Python to PATH"), or copy the `runtime` folder back into the app directory.
- If a system Python exists but lacks dependencies, `run.bat` still launches with it and then complains — run `install.bat` so the bundled runtime gets its dependencies (or `pip install -r requirements.txt` yourself).

### Q4. A job failed — how do I debug it?

Open the **log** (`📋 Log` at the top right); the last `❌` line is the reason. Common cases:

| Symptom / log line | Cause | Fix |
| --- | --- | --- |
| `Film area is 0, check your settings` | Offset too small, or with Fill holes off the model's bottom fills the offset boundary and the ring gets eaten entirely | Increase the offset; tick Fill holes; or switch to Convex hull coverage |
| `No film generated` | Every candidate polygon is under 1 mm² — usually a units problem | Heed the amber unit warning; scale the model to mm |
| `Boolean union failed (...), falling back to multi-body` | Poor or non-manifold mesh that manifold can't process | It already fell back and the result is usable; if it bugs you, untick Boolean union |
| `Warning: extrude failed ...` in the log | Degenerate triangles from triangulating a complex polygon with holes | Retries automatically with a fallback path; repeated failures mean simplify the model or switch contour mode |
| `File not found` | Temp file was cleaned up, or a stale queue entry | Remove the file from the queue and drop it in again |
| Preview says "preview data missing: model load failed" | GLTF without its `.bin`, DAE without `pycollada`, or a corrupt file | Supply the companion file / install the dependency / use an STL export |
| Nothing happens for a long time | Big model: first-time slicing plus the footprint union is CPU-bound | Wait; or validate settings on a small model before batching |

Two general moves: **untick Boolean union** and retry (plenty of failures are boolean-related), and **get one file working end-to-end** before running the batch.

### Q5. Where did my output files go?

Into the **output folder** you set, named according to the filename pattern (default `name_filled.ext`).

- With "Open folder when done" ticked, Explorer pops to that folder when the job ends.
- Batches: each file can use its own output folder (set in the per-file panel); otherwise the batch folder is used.
- A non-existent output folder is created automatically.
- Your input files are never modified — outputs are always **new** files.

### Q6. Where do dropped files get uploaded to?

A copy goes into the **system temp folder** for processing: each file gets its own private `firstcoat_` subfolder (original filename preserved, same-name files never collide). The original stays put. After you clear the queue and close the app, the temp copy may linger for a while; on next startup the app automatically removes leftover temp folders older than 24 hours, and the OS takes care of the rest.

### Q7. Why is the green area so much bigger than my part?

That's the outward offset. The default 7 mm gives the corners extra grip. On a tiny part (say 20 mm) 7 mm looks enormous — drop it to 2–3 mm. On a large flat part (200 mm+) 7 mm may not be enough; try 10–15 mm.

### Q8. Why isn't "Skip holes smaller than" doing anything?

All three conditions must hold:

1. **Fill holes** is ticked (in ring mode the option is hidden, since there's nothing under the part to seal);
2. The **Skip holes smaller than** checkbox is ticked (typing a number alone does nothing);
3. The hole's area really is **below** the threshold, and it actually intersects the film region (holes buried inside the solid part aren't in the film area and aren't treated specially).

### Q9. The film sealed my screw holes — how do I stop that?

Tick **Skip holes smaller than** and set roughly `2` (mm²). Check the preview: sealed holes turn green (part of the film), kept holes show in the purple Holes layer. Nudge the threshold until the purple rings sit exactly over your screw holes.

### Q10. The slicer reports "multiple objects"?

Either the boolean union fell back to multi-body (look for the fallback line in the log) or you disabled it. Multi-body prints fine; some slicers just mention it. Re-run the union, or try a different output format such as 3MF.

### Q11. How do I launch the English build?

Double-click `run_en.bat`. It runs `firstcoat_en.py` with a fully English UI and identical functionality. Both builds share the keys in `firstcoat_settings.json`; if you run them simultaneously, give each its own `FF_PORT`.

---

## 17. How It Works

For the curious. The pipeline:

```
Load mesh → find bed height → extract bottom footprint → offset to a boundary
          → 2D boolean → extrude the film → boolean union (optional) → export
```

**1. Loading**

- Ordinary meshes (STL/3MF/OBJ/PLY/GLTF/GLB/OFF/DAE) go through `trimesh.load(..., force='mesh')`, which merges multi-geometry scenes into a single `Trimesh`.
- STEP / IGES are meshed by the OCC kernel via `cadquery-ocp` (0.1 mm linear deflection).
- BINVOX is parsed from the standard header into a voxel grid, with a marching-cubes rebuild when the surface would be non-manifold.

**2. Finding the bed height**

A model can be an assembly, and individual components may sag below or float above the rest. FirstCoat takes the **height where most components bottom out** (the mode within a tolerance) as `plate_z` instead of the global minimum, so the slice plane never misses components that are actually on the bed. That's what the log line `Bed height xx (model min yy, sunken parts avoided)` refers to.

**3. Extracting the bottom footprint**

Two complementary sources:

- **Projection union**: every triangle at that height is projected to XY and unioned with `shapely`, producing the top-down outline plus holes. More robust than ring tracing on complex assemblies (overlapping components, thin walls) — no self-intersections, no dropped parts.
- **Real section**: `manifold3d` slices a horizontal plane just above `plate_z`, giving the **true contact region** (floating components simply aren't there, holes are genuinely void). If this fails, the projection outline is used instead.

**4. Offsetting**

- Hull mode: `unary_union(outlines).convex_hull.buffer(outward)`
- Edge mode: `buffer(outward, join_style=2, mitre_limit=5.0)` — mitred, sharp corners preserved

**5. 2D boolean (this is what defines the film shape)**

- Fill holes: the offset boundary becomes the whole film, then the skipped holes (area threshold plus an intersection test with the film) are subtracted.
- No fill: `offset boundary − true contact region`, giving the ring.

**6. Extruding to 3D**

- Main path: `trimesh.creation.extrude_polygon(polygon, thickness)`, translated to `plate_z`.
- If the result isn't watertight, `manifold3d` repairs it once; if that fails, it re-extrudes after filtering degenerate triangles (earcut triangulation of complex polygons with holes produces zero-area faces, and those are the usual source of non-manifold walls).

**7. Boolean union**

- `trimesh.boolean.union([model, merged films], engine='manifold')`. All film pieces are concatenated first, then unioned with the model once — multi-mesh unions are where things get flaky.
- Afterwards it calls `split()` and drops negative-volume shells (the sealed air pockets created when the film caps a hole in the model's bottom) so the output is a clean solid. The log reports either `merged into a single solid (N faces)` or `N bodies (independent, non-touching parts are normal)`.

**8. Export**

The output file extension decides the writer (`Trimesh.export`).

**Performance notes**

- **Three cache levels**: raw mesh (parsed once per path) → footprint (keyed by path + orientation + slice height) → front-end preview (keyed by path + all settings). Re-running a previewed combination is nearly instant.
- **Upload warm-up**: as soon as a file is uploaded, a background thread precomputes the footprint at the default orientation, so your first preview hits cache.
- **Concurrency**: `ThreadingHTTPServer` serves requests, but generation jobs are **serialised** behind a `busy` flag. Concurrent loads of the same file are lock-protected to avoid duplicate parsing.
- **Slice height**: derived internally as `max(0.2, thickness)`. It's an implementation detail — it affects which height the outline is sampled at, never the output film thickness.

---

*This guide is written against the actual UI and endpoints of `firstcoat_en.py` / `firstcoat.py`. If you change the source, update this document too.*
