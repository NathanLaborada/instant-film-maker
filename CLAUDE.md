# Handoff: Instant Film Maker

Read this first in any new session. User-facing docs are in README.md; this file is for whoever works on the code next.

## What it is

A Python engine + CLI (`polaroid.py`) and a tkinter window (`gui.py`) that turn photos into scanned instant-film prints: film colour preset, white Instax-style frame, crayon-style handwritten caption and date, optional white-pen doodles, optional Instagram 4:5 slide layout. Also shipped as a Windows `.exe` built with PyInstaller.

## Target look (the brief)

Modelled on an Instagram "polaroid dump" carousel the user shared: Instax-wide prints scanned on off-white paper; faded film colours (lifted blacks, warm highlights, slightly teal shadows, deep blue skies, grain, soft focus); dark handwritten captions on the bottom strip; a small date like "august '26" on the top border; white-pen doodles (stars, sun, sparkles, arrows) drawn over the photos.

## Decisions already made (don't re-litigate without the user)

- **No background removal.** The "background" the user wanted was the film frame.
- **Pillow does the imaging.** Tone curve via `Image.point` LUT, grain via `Image.effect_noise` + `ImageChops.add(offset=-128)`. No numpy/OpenCV.
- **Optional deps stay optional.** `pillow-heif` (HEIC) and `tkinterdnd2` (drag-and-drop) are try-imported; the app works without them. The user approved installing both, plus PyInstaller and the Schoolbell font, on 2026-12-06.
- **Font**: Schoolbell (Font Diner, Apache 2.0) is bundled in `fonts/` with its licence, so `find_font()` picks it first everywhere. Lookup order: `--font` → `fonts/*.ttf|otf` → OS fonts (Ink Free…) → Pillow default.
- **Crayon is an effect, not a font** (`crayon()`): thicken mask, roughen edges, multiply by stretched noise. `CRAYON = False` turns it off.
- **Format by aspect ratio**: >1.2 wide, <0.85 mini, else square. Crop = `ImageOps.fit(centering=focus)`; the GUI sets focus by dragging, the CLI always centres.
- **Doodles** are computed pen strokes (`sticker_strokes`), not image assets. Stored per photo as `(kind, x, y, size)` with x, y in 0–1 across the photo and size = radius / photo height. `auto_stickers` picks calm cells of an 8×6 edge-detail grid, biased to the top, kept apart and inside the photo. The GUI's **Auto** button replaces existing doodles.
- **Texture** (`wear` on the photo, `paper` for the frame): `PRESET["texture"]` 0–1 (default 0.6), `--texture` in the CLI, a global slider in the GUI; 0 gives the old clean output. Clumpy mid-tone grain, uneven darker developer edges, scratches with a dark lip, dust, fibres, pressed-fibre relief on the frame. Marks are seeded by `make_polaroid(seed=)`, which `render_file` and the GUI preview both set to the file name so preview and save match.
- **Etch** (`etch_strokes` / `draw_etch`) is what the user meant by "etching" (2026-12-10): the white-pen hatching along mountain ridges in the reference post. Per-column strongest bright-to-dark step in the top 80%, runs of ≥ 1/8 width become ridge lines with slanted hatches below. Opt-in: `--etch`, per-photo checkbox. Photos without a clear skyline get no strokes.
- **Instagram slides** (`post_layout`): 1080×1350, print scaled by `post_scale()` (84% margin), tilted ±`TILT`° seeded by the photo filename (repeatable), blurred drop shadow. The tilt only exists on slides; plain prints stay straight "scans".
- **Saturation**: `SATURATION_PRESETS` (black-white 0, muted .75, natural 1, film 1.08, vivid 1.35). Per photo in the GUI, global `-s` in the CLI. Black-white keeps the split tone, so it reads slightly toned.
- **GUI**: per-photo settings dict `{caption, date, colour, focus, stickers, etch}`; "Use for all" buttons copy date / colour. Save numbers files `01_…` in list order for carousel upload. Photos passed on argv (dropped on the .exe icon) are added at start.
- **GUI style** (2026-12-10): ttk `clam` theme recoloured (warm paper panel, orange accent `ACCENT`, dark `STAGE` behind the preview), sections PHOTOS / THIS PHOTO / ALL PHOTOS / EXPORT, `Tip` hover hints, Ctrl+O / Ctrl+S, numbered list (`refresh_list`), progress bar and Open folder after saving. Widget part sizes (checkbox, slider, arrows) are scaled by `winfo_fpixels('1p')` because clam sizes them in pixels. The empty-state hint is the preview label's own `text` (a separate placed label left an unpainted ghost on Windows after `place_forget`). Open folder sits beside Save so the panel never grows: when the side panel is taller than the window, `pack` squeezes the last-packed controls (the texture slider) out of view.
- **Preview fits the window**: the preview `tk.Label` is `place`d in an area frame, re-rendered on `<Configure>` at `px_per_mm = min(area / format mm)` capped at 12 (slides render at 8, then scale to fit), from a 1400px thumbnail, debounced. `self.view` records how screen pixels map back to the photo (`to_photo()`); it ignores the ≤3° slide tilt. The process is DPI-aware; `minsize` = side panel's requested size.

## Gotchas

- `ImageFilter.MaxFilter(1)` hard-crashes the interpreter (Windows "int divide by zero", exit code 127, no traceback). `crayon()` only thickens when the filter size is ≥ 3; a test covers small sizes.
- When a Python crash kills the process, buffered `print` output is lost. Use `python -u -X faulthandler` to see where it died.
- In onefile PyInstaller builds, `polaroid.HERE` resolves inside `sys._MEIPASS`, which is why `--add-data "<abs path>/fonts;fonts"` makes `find_font()` work unchanged. With `--specpath build`, relative `--add-data` paths would resolve against `build/`, so pass an absolute path.

## Files

| File | Role |
|---|---|
| `polaroid.py` | Engine: `film_look`, `wear`, `paper`, `etch_strokes` / `draw_etch`, `crayon`, `handwrite`, `sticker_strokes` / `draw_stickers` / `auto_stickers`, `photo_box`, `make_polaroid`, `post_scale` / `post_layout`, `render_file` (shared by CLI and GUI), `read_captions`, CLI `main` |
| `gui.py` | tkinter window; only imports from `polaroid.py` |
| `test_polaroid.py` | Plain-assert self-check; `python test_polaroid.py` must print `all checks passed` |
| `fonts/` | Schoolbell-Regular.ttf + its Apache licence |
| `docs/example.jpg`, `docs/gui.jpg` | README images, made from a synthetic Pillow-drawn lake scene, not a real photo |
| `README.md`, `LICENSE` (MIT, NathanLaborada), `.gitignore`, `requirements.txt` | Repo hygiene. `build/`, `dist/`, `*.spec` are ignored |

## Verify after any change

```bash
python test_polaroid.py
python polaroid.py <some photos> -o output --caption "TEST :)" --date "august '26" --instagram --doodles
python gui.py <some photos>
```

Then look at the output: the tests check layout, not taste. There is no committed GUI test (it needs a display); during development, GUI behaviour was checked by a throwaway script that drove `App` directly (calling `add_paths`, `on_press` / `on_drag` / `on_release` with fake events, `save_to`) and grabbed screenshots with `ImageGrab`. For the .exe, launch it with a photo argument and a `captions.txt` beside the photo to see the bundled font render.

## Rebuilding the .exe

See README "Building the .exe". The output is `dist/InstantFilmMaker.exe` (~40 MB). It goes on a GitHub Release, never in git.

## Possible next steps (only if the user asks)

1. Doodle size control and drag-to-move / right-click-to-delete for single doodles (currently: place, auto, or clear all).
2. Free-hand pen tool for tracing outlines like the reference post.
3. Undo, and saving/loading a session (per-photo settings to JSON).
4. Code-signing the .exe to avoid the SmartScreen warning (needs a certificate, which costs money).
5. Replace the README images with a real photo the user is happy to publish.

## State at handoff (2026-12-06)

- Built and tested on Windows 11, Python 3.12, Pillow 12.3, pillow-heif 1.9, tkinterdnd2 0.7, PyInstaller 6.22.
- Public on GitHub: https://github.com/NathanLaborada/instant-film-maker (branch `main`).
- Released v1.0.0 with InstantFilmMaker.exe attached: https://github.com/NathanLaborada/instant-film-maker/releases/tag/v1.0.0
