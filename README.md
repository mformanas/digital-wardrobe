# Digital wardrobe

An interactive wardrobe: a catalog of clothes cleaned up from flat photos, and a 3D fitting room where the garments are draped on a fitted 3D body.

Open `index.html` through any static web server, or turn on **GitHub Pages** for this repo (Settings → Pages → Deploy from a branch → `main` / root).

## What's here
- `index.html`, `style.css`, `app.js` — the site (three.js from a CDN, no build step)
- `data/wardrobe.json` — the catalog
- `assets/catalog/` — front/back images, original photo and digitally ironed versions
- `assets/models/` — 3D body and draped garments (glTF binary)
- `pipeline/` — the Python / Blender scripts that made the assets

## Pipeline (all open source)
1. **Cutouts** — rembg with BiRefNet, EXIF orientation, white balance from the sheet, edge clean-up (`process.py`, `hanger_pre.py`, `catalog.py`)
2. **Digital ironing** — removes crease and wrinkle shading, keeps weave, stitching and prints (`iron.py`)
3. **3D body** — Anny parametric body (NAVER Labs, Apache-2.0) fitted to silhouettes from a turnaround video, constrained to height and weight (`fit_body.py`, `export_body.py`)
4. **3D garments** — front/back sewing patterns at real size from the photos, sewn and draped with Blender cloth via the `bpy` module (`build_patterns.py`, `drape.py`)

Status: all five pieces are in 3D. Jeans and both tees are first versions; hoodie and jacket are drafts still being refined.

## Saving body settings to Google Sheets

The "Adjust my body" sliders save to a Google Sheet through a small Apps Script web app
(`sheets/body_settings.gs`). The web app address is in `data/wardrobe.json` (`sheetUrl`), so the page
connects, loads and saves by itself. There is no passphrase for now, so anyone with the address could
read or change the saved rows. Saved per row: part widths, body type, height, weight and estimates.

## Poses and skin tone

The bodies and garments are skinned to the Anny skeleton, so the fitting room can pose them
(relaxed with arms down by default, walking, hands on hips, arms crossed, or the original scan pose).
`pipeline/poses.py` solves each pose, `pipeline/joint_shifts.py` records how joints move with each body slider,
and `pipeline/rig_export.py` writes `data/rig_v1.json`, `data/rig_v2.json` and one `*.skin.bin` per model
(4 bone indices and 4 weights per vertex, one byte each). Garment weights are copied from the nearest body
vertices and smoothed over the garment, so clothes bend with the body but keep the folds of their original drape.
Skin tone is a colour picker on the page; it and the pose save to the Google Sheet with the other settings.

Try-on uses the adjustable body too. Garments were draped on the first body, so `pipeline/garment_fit.py` records, for each
garment vertex, its nearest body points (`*.fit.bin`); the page moves each garment by the difference between the two
bodies there and by every body slider's change, so the clothes follow the body you set.

## Catalog on hangers (3D)

Catalog pieces hang on a wooden hanger in 3D. `pipeline/hang_newton.py` re-meshes the garment's sewing pattern
(about 1 cm triangles), joins front and back at the seams and hangs it on the hanger with Newton's Style3D garment
solver (open source, Apache-2.0). `pipeline/hang_scene.py` textures it in Blender, `pipeline/hang_render.py` renders the
card images and `pipeline/hang_export.py` writes `assets/models/<id>_hanger.glb`, which the catalog opens in a 3D viewer.
