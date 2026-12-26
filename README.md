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

The "Adjust my body" sliders can save to a Google Sheet through a small Apps Script web app
(`sheets/body_settings.gs`). Open the sheet, go to Extensions > Apps Script, paste the file,
save, deploy as a web app (Execute as: Me, Who has access: Anyone),
then paste the `/exec` URL into the page and choose a passphrase there; the first passphrase used locks the sheet. Nothing secret is stored in this repo:
the URL and passphrase live only in your browser.
