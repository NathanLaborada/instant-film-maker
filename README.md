# Instant Film Maker

Turn a folder of ordinary photos into scanned-looking instant-film prints — white frame, faded film colours, grain, and a handwritten caption — with one command.

![Before and after: a plain photo turned into an instant-film print with a handwritten caption](docs/example.jpg)

## Why

"Polaroid dump" posts look great, but making them by hand means editing every photo, placing it in a frame, and writing a caption, one at a time. This script applies the same look to a whole batch so every print matches, and you keep the creative part (choosing photos, writing captions, adding doodles if you want).

## Features

- Instant-film colour preset: lifted blacks, softer contrast, warm highlights, cool shadows, slight blur and grain
- Real Instax proportions, picked automatically: **wide** for landscape photos, **mini** for portrait, **square** for square-ish
- Handwritten caption in a wax-crayon style on the bottom strip, auto-sized and wrapped to fit, tilted slightly
- Optional small date line on the top border (`august '26`)
- Colour presets: black-white, muted, natural, film, vivid
- Per-photo captions from a simple `captions.txt` file
- A simple window with a live preview that fits itself to the window: add or remove photos, type a caption and date for each, and see the print update
- Fixes phone photo rotation (EXIF) and skips unreadable files without stopping the batch
- One dependency: [Pillow](https://python-pillow.org/)

## Quick start

Requires **Python 3.9+**.

```bash
git clone https://github.com/NathanLaborada/instant-film-maker.git
cd instant-film-maker
pip install -r requirements.txt
```

### Using the window

```bash
python gui.py
```

![The Instant Film Maker window: photo list, caption and date boxes on the left, live preview on the right](docs/gui.jpg)

1. Click **Add photos…** and pick one or more photos. Added the wrong one? Select it and click **Remove photo** (or press Delete).
2. Click a photo in the list, then type its **caption** (press Enter for a second line) and **date**. The preview updates as you type.
3. **Use this date for all photos** copies the date to every photo in the list.
4. Pick a **Colour** level for the batch: `black-white`, `muted`, `natural`, `film` (default) or `vivid`.
5. Click **Save all…**, choose a folder, and every photo is saved there as a full-size `<name>_polaroid.jpg`.

The preview resizes to fit the window, however big the original photo is; drag the window larger for a bigger preview. It's drawn at a lower resolution than the saved print so it keeps up with typing. If the photos' folder has a `captions.txt` (see below), its captions are filled in automatically.

### Using the command line

Put your photos in a folder (say `photos/`), then:

```bash
python polaroid.py photos -o output --caption "ALASKA POLAROID DUMP :)" --date "august '26"
```

```text
IMG_0412.jpg -> output\IMG_0412_polaroid.jpg
IMG_0415.jpg -> output\IMG_0415_polaroid.jpg
```

On Windows, use `py` instead of `python` if `python` isn't on your PATH. On Linux, the window needs Tk: `sudo apt install python3-tk` (Debian/Ubuntu).

## Usage

```text
python polaroid.py INPUTS... [-o OUT] [-c CAPTION] [-d DATE] [-s SATURATION] [--captions FILE] [--font FONT]
```

| Option | What it does | Default |
|---|---|---|
| `INPUTS` | One or more photos or folders of photos (`.jpg .jpeg .png .webp .tif .tiff .bmp`) | required |
| `-o`, `--out` | Folder for the finished prints, saved as `<name>_polaroid.jpg` | `output` |
| `-c`, `--caption` | Caption for every photo that has none in `captions.txt` | none |
| `-d`, `--date` | Small text on the top border | none |
| `-s`, `--saturation` | Colour level: `black-white`, `muted`, `natural`, `film`, `vivid` | `film` |
| `--captions` | Path to a captions file | `captions.txt` next to the photos |
| `--font` | A `.ttf` / `.otf` handwriting font | see [Fonts](#fonts) |

### Different caption per photo

Create `captions.txt` in the same folder as the photos:

```text
# filename = caption      (lines starting with # are ignored)
IMG_0412.jpg = biiig thank you to Max for taking these :)
IMG_0415.jpg = RECOVERED PLASTIC\nTRICK SHOTS :)
```

`\n` forces a line break. Filenames are matched case-insensitively. Photos not listed fall back to `--caption`.

### Single photos

```bash
python polaroid.py beach.jpg sunset.png -o prints
```

## Tuning the preset

The whole look lives in the `PRESET` dictionary at the top of [`polaroid.py`](polaroid.py):

| Key | Effect | Try |
|---|---|---|
| `saturation` | Colour intensity (1 = unchanged). Overridden by `--saturation` / the Colour dropdown, whose levels live in `SATURATION_PRESETS` | `0.85` muted, `1.2` punchy |
| `contrast` | Below 1 flattens the image like film | `0.85`–`1.0` |
| `fade` | Lifts black to grey for the washed-out look | `0` – `0.2` |
| `white_point` | Caps highlights so whites look like paper | `0.93` – `1.0` |
| `warm_highlights` | RGB added to bright areas | `(20, 8, -15)` warmer |
| `cool_shadows` | RGB added to dark areas | `(0, 0, 0)` to turn off |
| `softness` | Blur, scaled to image width | `0` for sharp |
| `grain` | Film grain strength | `0` off, `12` heavy |

Set `CRAYON = False` for clean pen lettering instead of crayon. Frame colour (`PAPER`), caption ink colour (`INK`) and output resolution (`PX_PER_MM`, default 20 → 2160 × 1720 for wide prints) are constants just below it.

## Fonts

Captions use the first handwriting font found, in this order:

1. The file passed with `--font`
2. The first `.ttf` / `.otf` in a `fonts/` folder next to `polaroid.py`
3. A handwriting font your OS already has: **Ink Free** (Windows), **Noteworthy** / **Marker Felt** (macOS), Comic Sans
4. Pillow's built-in font (works, but doesn't look handwritten)

On Linux, or for a different style, download a free handwriting font such as [Caveat](https://fonts.google.com/specimen/Caveat), [Gochi Hand](https://fonts.google.com/specimen/Gochi+Hand) or [Permanent Marker](https://fonts.google.com/specimen/Permanent+Marker) and drop the `.ttf` into `fonts/`.

## How it works

Each photo goes through three steps in [`make_polaroid()`](polaroid.py):

1. **Crop to film size.** The photo's aspect ratio picks an Instax format, and the photo is centre-cropped to that film's picture area (e.g. 99 × 62 mm for wide).
2. **Film look.** Saturation and contrast are adjusted with `ImageEnhance`, then a per-channel tone curve (one 256-entry lookup table per colour) does the fade and the split toning in a single pass: `out = fade + x·(white_point − fade) + warm·x² + cool·(1 − x)²`. The squared terms confine the warm tint to highlights and the cool tint to shadows. A slight blur and zero-mean Gaussian grain finish it.
3. **Print.** The photo is pasted onto off-white paper with its own faint texture, given a thin edge line, and the caption is rendered on a transparent layer — shrunk until it fits in two lines — then rotated one degree and composited onto the bottom strip.
4. **Crayon.** Before compositing, the caption's alpha mask is thickened (`MaxFilter`), its edges roughened (blur + noise + re-threshold), and multiplied by sideways-stretched noise that leaves gaps like wax skipping over paper. It works on any font, so no special crayon font is needed.

## Tests

```bash
python test_polaroid.py
```

Checks frame sizes for all three formats, that the photo keeps its colour, that the border stays paper-coloured, that the caption is drawn, the tone curve, the small preview size, saving a file, the crayon effect at every text size, the colour presets, and the captions file parser. The checks are plain `test_*` functions, so `pytest` collects them too if you have it.

## Known limitations

- Photos are centre-cropped, so a subject at the very edge of a wide photo can be cut off.
- Hand-drawn doodles (stars, sparkles, outlines traced around mountains) aren't generated; add them afterwards in any drawing app.
- iPhone `.heic` files aren't read — export as JPEG first.
- Apart from the colour level, one look at a time; to keep several looks, copy the `PRESET` dictionary.

## Tech stack

Python 3 · Pillow · tkinter (built into Python) for the window

## License

MIT — see [LICENSE](LICENSE).
