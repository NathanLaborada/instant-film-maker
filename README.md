# Instant Film Maker

Turn ordinary photos into scanned-looking instant-film prints: white frame, faded film colours, grain, a crayon-style handwritten caption and white-pen doodles. Save them as ready-to-post Instagram carousel slides.

![Before and after: a plain photo turned into a tilted instant-film print on an Instagram slide, with doodles and a crayon caption](docs/example.jpg)

## Why

"Polaroid dump" posts look great, but making them by hand means editing every photo, placing it in a frame, writing a caption and doodling on it, one at a time. This tool gives a whole batch the same look so the carousel matches, and leaves you the fun part: choosing photos, writing captions and placing doodles.

## Features

- **Instant-film look**: lifted blacks, softer contrast, warm highlights, cool shadows, slight blur and grain
- **Physical texture**: clumpy mid-tone grain, darker uneven edges, fine scratches, dust and pressed-paper relief on the frame, with one strength setting (0 turns it off)
- **Etched skylines**: white-pen hatching traced along mountain ridges and other skylines, like hand-drawn photo-dump edits
- **Real Instax proportions**, picked automatically: wide for landscape photos, mini for portrait, square for square-ish
- **Crayon-style captions** and a small date on the top border, auto-sized to fit (Schoolbell font included)
- **Doodles**: white-pen stars, sparkles, suns, hearts and arrows. Click to place them, or let the tool put them in plain areas such as sky
- **Colour presets**: black-white, muted, natural, film, vivid, set per photo
- **Crop control**: drag the photo to choose which part stays in the frame
- **Instagram slides**: each print laid on a 1080 × 1350 (4:5) slide, slightly tilted with a soft shadow, numbered in carousel order
- **A window with a live preview** that fits itself to the screen; add photos by button, drag-and-drop, or dropping them on the app icon; reorder or remove them
- **iPhone `.heic` photos**, EXIF rotation fixes, and unreadable files are skipped without stopping the batch
- **A command-line version** for batches, plus a stand-alone Windows `.exe`

## Quick start

### Windows app (no Python needed)

Download `InstantFilmMaker.exe` from the [Releases page](https://github.com/NathanLaborada/instant-film-maker/releases) and double-click it. Windows SmartScreen may warn that the app is unrecognised because it isn't code-signed; click **More info → Run anyway**.

### From source

Requires **Python 3.9+**.

```bash
git clone https://github.com/NathanLaborada/instant-film-maker.git
cd instant-film-maker
pip install -r requirements.txt
python gui.py
```

On Windows, use `py` instead of `python` if `python` isn't on your PATH. On Linux, the window needs Tk: `sudo apt install python3-tk` (Debian/Ubuntu).

## Using the window

![The Instant Film Maker window: photo list and settings on the left, a tilted Instagram slide preview on the right](docs/gui.jpg)

1. **Add photos**: click **+ Add photos…** (or Ctrl+O, or click the empty preview), drag photos or whole folders from File Explorer onto the window, or drop them on the `.exe` icon. **Remove** (or the Delete key) takes one out; **▲ Up / ▼ Down** sets the carousel order, shown as the number before each name.
2. **Caption and date**: select a photo and type. Enter starts a second caption line. **Use for all** copies the date to every photo.
3. **Colour**: pick a level for this photo; **Use for all** copies it to every photo.
4. **Crop**: drag the photo in the preview to choose which part stays inside the frame.
5. **Doodles**: pick a doodle, then click the photo to place it. **Auto** replaces the doodles with three placed in plain areas; **Clear** removes them. **Etch skylines** hatches the photo's ridgelines in white pen (best on landscapes; photos without a clear skyline get nothing).
6. **Texture**: the slider sets scratches, dust, uneven edges and paper relief for every photo. All the way left turns it off.
7. **Instagram slides**: tick it to see and save each print on a 4:5 slide. Every photo gets its own tilt, and the tilt stays the same each time you save.
8. **Save all…** (Ctrl+S): choose a folder. A progress bar shows while it saves, then **Open folder** shows the results. Files are numbered in list order (`01_IMG_0412_polaroid.jpg`, `02_…`) so they upload in the right order.

Controls are grouped into **This photo**, **All photos** and **Export**; hover over any button for a short explanation. The preview resizes to fit the window, however big the photo is. It's drawn at a lower resolution than the saved files so it keeps up with typing. If the photos' folder has a `captions.txt` (see below), its captions are filled in automatically.

## Command line

```bash
python polaroid.py photos -o output --caption "ALASKA POLAROID DUMP :)" --date "august '26" --instagram --doodles
```

```text
IMG_0412.jpg -> output\IMG_0412_polaroid.jpg
IMG_0415.heic -> output\IMG_0415_polaroid.jpg
```

| Option | What it does | Default |
|---|---|---|
| `INPUTS` | One or more photos or folders of photos (`.jpg .jpeg .png .webp .tif .tiff .bmp`, plus `.heic .heif` with pillow-heif) | required |
| `-o`, `--out` | Folder for the finished files, saved as `<name>_polaroid.jpg` | `output` |
| `-c`, `--caption` | Caption for every photo that has none in `captions.txt` | none |
| `-d`, `--date` | Small text on the top border | none |
| `-s`, `--saturation` | Colour level: `black-white`, `muted`, `natural`, `film`, `vivid` | `film` |
| `--instagram` | Save as 1080 × 1350 slides with the print slightly tilted | off |
| `--doodles` | Add three doodles in plain areas such as sky | off |
| `--etch` | Hatch skylines and ridges in white pen | off |
| `-t`, `--texture` | Scratches, dust, uneven edges, paper relief: `0` off, `1` heavy | `0.6` |
| `--captions` | Path to a captions file | `captions.txt` next to the photos |
| `--font` | A `.ttf` / `.otf` handwriting font | see [Fonts](#fonts) |

The command line always centre-crops; use the window to move the crop or place doodles by hand.

### Different caption per photo

Create `captions.txt` in the same folder as the photos:

```text
# filename = caption      (lines starting with # are ignored)
IMG_0412.jpg = biiig thank you to Max for taking these :)
IMG_0415.jpg = RECOVERED PLASTIC\nTRICK SHOTS :)
```

`\n` forces a line break. Filenames are matched case-insensitively. Photos not listed fall back to `--caption`. The window reads this file too.

## Tuning the look

The film look lives in the `PRESET` dictionary at the top of [`polaroid.py`](polaroid.py):

| Key | Effect | Try |
|---|---|---|
| `saturation` | Colour intensity (1 = unchanged). Overridden by the colour level, whose values live in `SATURATION_PRESETS` | `0.85` muted, `1.2` punchy |
| `contrast` | Below 1 flattens the image like film | `0.85`–`1.0` |
| `fade` | Lifts black to grey for the washed-out look | `0` – `0.2` |
| `white_point` | Caps highlights so whites look like paper | `0.93` – `1.0` |
| `warm_highlights` | RGB added to bright areas | `(20, 8, -15)` warmer |
| `cool_shadows` | RGB added to dark areas | `(0, 0, 0)` to turn off |
| `softness` | Blur, scaled to image width | `0` for sharp |
| `grain` | Film grain strength | `0` off, `12` heavy |
| `texture` | Physical wear: clumpy grain, uneven edges, scratches, dust, paper relief. Overridden by `--texture` / the slider | `0` off, `1` heavy |

Other knobs just below it: `CRAYON = False` for clean pen lettering, `TILT` for how far slides turn the print, `DOODLE` for the doodle colour, `PAPER` / `INK` / `TABLE` colours, and `PX_PER_MM` for print resolution (default 20 → 2160 × 1720 for wide prints).

## Fonts

The repo includes [Schoolbell](https://fonts.google.com/specimen/Schoolbell) by Font Diner (Apache License 2.0, see [`fonts/LICENSE.txt`](fonts/LICENSE.txt)), so captions look the same on every computer. Captions use the first font found:

1. The file passed with `--font`
2. The first `.ttf` / `.otf` in the `fonts/` folder (Schoolbell, unless you swap it)
3. A handwriting font your OS already has: Ink Free (Windows), Noteworthy / Marker Felt (macOS), Comic Sans
4. Pillow's built-in font

The crayon texture is an effect applied on top, so it works with any font.

## How it works

Each photo goes through these steps in [`make_polaroid()`](polaroid.py):

1. **Crop to film size.** The photo's shape picks an Instax format, and `ImageOps.fit` crops it to that film's picture area (99 × 62 mm for wide). Its `centering` is the crop focus you set by dragging.
2. **Film look.** Saturation and contrast are adjusted, then a per-channel tone curve (one 256-entry lookup table per colour) does the fade and split toning in a single pass: `out = fade + x·(white_point − fade) + warm·x² + cool·(1 − x)²`. The squared terms keep the warm tint in the highlights and the cool tint in the shadows. A slight blur and zero-mean grain finish it.
3. **Wear** (the texture setting). Coarse noise is added mostly in the mid-tones, where real film grain shows. The edges are darkened and warmed through a mask whose strength varies along each side, like unevenly spread developer. Hairline scratches (a light line with a dark lip beside it, running roughly along the film path), dust specks and a few fibres are drawn on top. Positions come from a generator seeded by the file name, so the preview and the saved file match.
4. **Etch (optional).** A 160 × 200 greyscale copy of the photo is searched column by column for the strongest bright-to-dark step: where sky meets land. Neighbouring columns that agree become a ridge line, and short slanted pen strokes are hung below it.
5. **Doodles.** Each doodle is a few pen strokes computed from simple geometry (a 10-point star, the parametric heart curve, rays for the sun and sparkle) and drawn in white. Auto-placement shrinks an edge-detected copy of the photo to an 8 × 6 grid, picks the calmest cells, favours the top where the sky usually is, and keeps doodles apart.
6. **Print.** The photo goes onto off-white paper with its own faint texture (plus a pressed-fibre relief that grows with the texture setting) and a thin edge line. Captions are rendered on a transparent layer, shrunk until they fit in two lines, then turned one degree.
7. **Crayon.** The text's alpha mask is thickened (`MaxFilter`), its edges roughened (blur + noise + re-threshold), then multiplied by sideways-stretched noise that leaves gaps like wax skipping over paper.
8. **Slide (optional).** The print is scaled onto a 1080 × 1350 background, turned up to ±3° (seeded by the filename, so it's repeatable) and given a blurred drop shadow.

The window ([`gui.py`](gui.py)) is a thin tkinter layer over the same functions. Its preview re-renders at a smaller scale that fits the window, and maps clicks and drags back onto the photo to place doodles and move the crop.

## Building the .exe

```bash
pip install pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed --name InstantFilmMaker --specpath build --add-data "<full path to repo>/fonts;fonts" --collect-all tkinterdnd2 --collect-all pillow_heif gui.py
```

The app appears in `dist/` (about 40 MB, since it carries Python, Pillow and the font). Use `;` in `--add-data` on Windows and `:` on macOS/Linux. `build/` and `dist/` are git-ignored; the `.exe` is published on the Releases page.

## Tests

```bash
python test_polaroid.py
```

Covers frame sizes for all three formats, the tone curve, colour presets, crayon lettering at every text size, crop focus, every doodle, auto-placement, texture on/off, skyline etching, slide layout, saving, `.heic` (when pillow-heif is installed) and the captions file. The checks are plain `test_*` functions, so `pytest` collects them too.

## Known limitations

- Doodles are a fixed set of shapes; free-hand drawing (like tracing around mountains) still needs a drawing app.
- Doodles are placed at a fixed size, and clicking in the tilted slide view is accurate to within the 3° tilt.
- The `.exe` is Windows-only and unsigned. On macOS or Linux, run from source.

## Tech stack

Python 3 · Pillow · tkinter · pillow-heif and tkinterdnd2 (optional) · PyInstaller (for the .exe)

## License

MIT — see [LICENSE](LICENSE). The bundled Schoolbell font is Apache 2.0 — see [fonts/LICENSE.txt](fonts/LICENSE.txt).
