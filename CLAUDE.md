# Handoff: Instant Film Maker

Read this first in any new session. User-facing docs are in README.md; this file is for whoever works on the code next.

## What it is

A Python CLI (`polaroid.py`) plus a tkinter window (`gui.py`) that turn photos into scanned instant-film prints: film colour preset + white Instax-style frame + handwritten caption (and optional date on the top border). Only dependency: Pillow >= 10.1.

## Target look (the brief)

Modelled on an Instagram "polaroid dump" carousel the user shared: Instax-wide prints, scanned on off-white paper; faded film colours (lifted blacks, warm highlights, slightly teal shadows, deep blue skies, grain, soft focus); dark-ink handwritten captions on the bottom strip (often caps, ending in ":)"); a small date like "august '26" on the top border. The originals also had hand-drawn white-pen doodles (stars, sun, sparkles, line shading traced over mountains) — those were deliberately NOT automated (see below).

## Decisions already made (don't re-litigate without the user)

- **No background removal.** The "background" the user wanted turned out to be the film frame, not a replaced backdrop, so `rembg`/AI cut-outs were dropped.
- **Pillow only.** Tone curve via `Image.point` LUT, grain via `Image.effect_noise` + `ImageChops.add(offset=-128)`. No numpy, no OpenCV.
- **One preset** as a dict (`PRESET`) at the top of the file. Multiple named presets / JSON preset files were skipped until a second look is actually needed.
- **Format by aspect ratio**: >1.2 wide, <0.85 mini, else square; photo is centre-cropped (`ImageOps.fit`). Fixed output scale `PX_PER_MM = 20`.
- **Fonts aren't bundled** (licensing + no downloads without asking). Lookup order: `--font` → `fonts/*.ttf|otf` → OS fonts (Ink Free on Windows) → Pillow default.
- **GUI is tkinter** (stdlib, no new dependency). Caption and date are stored per photo; "Use this date for all photos" copies the date. The preview renders with `make_polaroid(..., px_per_mm=6 × display scaling)` and a 1000px thumbnail, debounced 250 ms, because a full-size render takes ~0.5 s. The process is DPI-aware on Windows so text is crisp; the window sizes itself to its contents (a fixed geometry got cut off at 150% scaling).
- **Doodles not generated.** User picked "build it" over "include doodle stickers". Hand-traced shading can't be faked convincingly.

## Files

| File | Role |
|---|---|
| `polaroid.py` | The engine: `film_look`, `make_polaroid`, `handwrite`, `render_file` (shared by CLI and GUI), `read_captions`, CLI `main` |
| `gui.py` | tkinter window: photo list, caption/date fields, live preview, Save all. Only imports from `polaroid.py` |
| `test_polaroid.py` | Plain-assert self-check; `python test_polaroid.py` must print `all checks passed` |
| `docs/example.jpg` | README before/after. Made from a synthetic Pillow-drawn lake scene, not a real photo |
| `docs/gui.jpg` | README screenshot of the window |
| `README.md`, `LICENSE` (MIT, NathanLaborada), `.gitignore`, `requirements.txt` | Repo hygiene |

## Verify after any change

```bash
python test_polaroid.py
python polaroid.py <some photos> -o output --caption "TEST :)" --date "august '26"
```

Then actually look at an output image — the tests check layout, not taste. For GUI changes, run `python gui.py`, add photos, type, switch photos and save; there is no committed GUI test (it needs a display).

## Possible next steps (only if the user asks)

1. **Doodle stickers**: a few transparent PNGs (stars, sun, sparkles, arrows) placed in low-detail corners, usually the sky.
2. **Several named presets** + `--preset NAME` flag.
3. **HEIC support** for iPhone photos: optional `pillow-heif` with `register_heif_opener()`.
4. GUI extras: drag-and-drop photos, sliders for the `PRESET` values, reordering the list.
5. Replace `docs/example.jpg` with a real photo if the user provides one they're happy to publish.

## State at handoff (2026-12-06)

- Built and tested on Windows, Python 3.12, Pillow 12.3.
- Public on GitHub: https://github.com/NathanLaborada/instant-film-maker (branch `main`, description and topics set).
