"""Turn photos into scanned instant-film prints: film look, white frame, handwritten caption.

Usage:
    python polaroid.py photos/ -o output/ --caption "LAKE DAY :)" --date "august '26"
"""
import argparse
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent

# The look. Every value is safe to tweak; see README "Tuning the preset".
PRESET = {
    "saturation": 1.08,               # 1 = unchanged
    "contrast": 0.92,                 # below 1 = flatter, like instant film
    "fade": 0.09,                     # lifts the blacks; 0 = none, 0.2 = very washed out
    "white_point": 0.97,              # caps the highlights so whites look like paper, not screen
    "warm_highlights": (14, 6, -10),  # R, G, B added to the brightest tones
    "cool_shadows": (-6, 4, 12),      # R, G, B added to the darkest tones
    "softness": 0.7,                  # blur radius per 1000 px of width; 0 = sharp
    "grain": 7,                       # film grain strength; 0 = off
}

# Named saturation levels for --saturation and the GUI dropdown. "film" is the PRESET default.
SATURATION_PRESETS = {"black-white": 0.0, "muted": 0.75, "natural": 1.0, "film": 1.08, "vivid": 1.35}
CRAYON = True  # captions look like wax crayon; False = clean pen lines

# Real Instax film sizes in mm: frame width, frame height, photo width, photo height, top border.
FORMATS = {
    "wide": (108, 86, 99, 62, 7),
    "square": (72, 86, 62, 62, 7),
    "mini": (54, 86, 46, 62, 7),
}
PX_PER_MM = 20  # wide prints come out 2160 x 1720
PAPER = (243, 240, 232)
EDGE = (205, 200, 190)
INK = (38, 42, 66)
EXTS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"}
SYSTEM_FONTS = ("Inkfree.ttf", "Noteworthy.ttc", "MarkerFelt.ttc", "comic.ttf")


def pick_format(width, height):
    ratio = width / height
    return "wide" if ratio > 1.2 else "mini" if ratio < 0.85 else "square"


def add_noise(img, strength):
    """Add zero-mean grain. effect_noise is centred on 128, so offset=-128 keeps brightness."""
    noise = Image.effect_noise(img.size, strength).convert("RGB")
    return ImageChops.add(img, noise, offset=-128)


def film_look(img, p=PRESET):
    img = ImageEnhance.Color(img).enhance(p["saturation"])
    img = ImageEnhance.Contrast(img).enhance(p["contrast"])
    lut = []  # one 256-entry curve per channel: fade + split toning
    for warm, cool in zip(p["warm_highlights"], p["cool_shadows"]):
        for v in range(256):
            x = v / 255
            out = 255 * (p["fade"] + x * (p["white_point"] - p["fade"])) + warm * x * x + cool * (1 - x) ** 2
            lut.append(max(0, min(255, round(out))))
    img = img.point(lut)
    if p["softness"]:
        img = img.filter(ImageFilter.GaussianBlur(p["softness"] * img.width / 1000))
    if p["grain"]:
        img = add_noise(img, p["grain"])
    return img


def find_font(path=None):
    """A user font, else a .ttf/.otf in ./fonts, else a handwriting font the OS already has."""
    if path:
        return str(path)
    bundled = sorted(f for f in (HERE / "fonts").glob("*") if f.suffix.lower() in {".ttf", ".otf"})
    if bundled:
        return str(bundled[0])
    for name in SYSTEM_FONTS:
        try:
            ImageFont.truetype(name, 10)
            return name
        except OSError:
            pass
    return None  # Pillow's built-in font: readable, not handwritten


def load_font(path, size):
    return ImageFont.truetype(path, size) if path else ImageFont.load_default(size)


def wrap(text, font, width):
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split():
            trial = f"{line} {word}".strip()
            if line and font.getlength(trial) > width:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
    return lines


def crayon(mask, size):
    """Turn a crisp text mask into wax crayon on paper: thicker, rough-edged, with gaps where the wax skips."""
    w, h = mask.size
    thick = (size // 24) | 1  # odd filter size, grows with the font; 1 (no thickening) for small text
    if thick >= 3:  # MaxFilter(1) hard-crashes Pillow (divide by zero), so small text skips thickening
        mask = mask.filter(ImageFilter.MaxFilter(thick))
    rough = ImageChops.add(mask.filter(ImageFilter.GaussianBlur(thick * 0.35)), Image.effect_noise((w, h), 25), offset=-128)
    mask = rough.point(lambda v: 255 if v > 128 else 0)
    # paper tooth: noise stretched sideways reads as streaks of wax
    tooth = Image.effect_noise((max(1, w // 2), h), 60).resize((w, h), Image.BILINEAR)
    tooth = tooth.point(lambda v: 0 if v < 60 else 170 if v < 95 else 255)
    return ImageChops.multiply(mask, tooth)


def handwrite(frame, text, box, font_path, align="center", max_lines=2, angle=-1.0, scale=0.3):
    """Write text inside box, shrinking until it fits, tilted slightly like a pen caption.
    scale = starting font size as a fraction of the box height."""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    size = int(bh * scale)
    while True:
        font = load_font(font_path, size)
        lines = wrap(text, font, bw)
        line_h = int(size * 1.15)
        if (len(lines) <= max_lines and len(lines) * line_h <= bh * 0.85) or size <= 12:
            break
        size = int(size * 0.9)
    layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    top = (bh - len(lines) * line_h) // 2
    for i, line in enumerate(lines):
        x = (bw - draw.textlength(line, font=font)) / 2 if align == "center" else 0
        draw.text((x, top + i * line_h), line, font=font, fill=INK)
    if CRAYON:
        layer.putalpha(crayon(layer.getchannel("A"), size))
    layer = layer.rotate(angle, resample=Image.BICUBIC)
    frame.paste(layer, (x0, y0), layer)


def make_polaroid(photo, caption="", date="", font_path=None, preset=PRESET, fmt=None, px_per_mm=PX_PER_MM):
    photo = ImageOps.exif_transpose(photo).convert("RGB")  # phones store rotation in EXIF
    fw, fh, pw, ph, top = FORMATS[fmt or pick_format(*photo.size)]
    s = px_per_mm  # lower it for fast previews
    frame = add_noise(Image.new("RGB", (fw * s, fh * s), PAPER), 3)  # faint paper texture
    x0, y0 = (fw - pw) * s // 2, top * s
    x1, y1 = x0 + pw * s, y0 + ph * s
    frame.paste(film_look(ImageOps.fit(photo, (pw * s, ph * s), Image.LANCZOS), preset), (x0, y0))
    ImageDraw.Draw(frame).rectangle([x0 - 2, y0 - 2, x1 + 1, y1 + 1], outline=EDGE, width=2)
    if caption:
        handwrite(frame, caption, (x0, y1, x1, fh * s), font_path)
    if date:
        handwrite(frame, date, (x0, 0, x1, y0), font_path, align="left", max_lines=1, angle=0, scale=0.45)
    return frame


def render_file(path, out_dir, caption="", date="", font_path=None, preset=PRESET):
    """Make the print for one photo file and save it as <name>_polaroid.jpg in out_dir."""
    with Image.open(path) as im:
        result = make_polaroid(im, caption, date, font_path, preset)
    dest = Path(out_dir) / f"{Path(path).stem}_polaroid.jpg"
    result.save(dest, quality=92)
    return dest


def read_captions(path):
    """Lines of `filename = caption`. `#` starts a comment, `\\n` in a caption is a line break."""
    caps = {}
    if path and path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                name, text = line.split("=", 1)
                caps[name.strip().lower()] = text.strip().replace("\\n", "\n")
    return caps


def main(argv=None):
    ap = argparse.ArgumentParser(description="Turn photos into instant-film prints.")
    ap.add_argument("inputs", nargs="+", type=Path, help="photos, or folders of photos")
    ap.add_argument("-o", "--out", type=Path, default=Path("output"), help="output folder (default: output)")
    ap.add_argument("-c", "--caption", default="", help="caption for photos not listed in captions.txt")
    ap.add_argument("-d", "--date", default="", help="small text on the top border, e.g. \"august '26\"")
    ap.add_argument("--captions", type=Path, help="captions file (default: captions.txt beside the photos)")
    ap.add_argument("--font", help="path to a .ttf or .otf handwriting font")
    ap.add_argument("-s", "--saturation", choices=SATURATION_PRESETS, default="film", help="colour level (default: film)")
    args = ap.parse_args(argv)
    preset = dict(PRESET, saturation=SATURATION_PRESETS[args.saturation])

    photos = []
    for p in args.inputs:
        if p.is_dir():
            photos += sorted(f for f in p.iterdir() if f.suffix.lower() in EXTS)
        elif p.is_file():
            photos.append(p)
        else:
            print(f"Not found: {p}", file=sys.stderr)
    if not photos:
        sys.exit("No photos found.")

    font = find_font(args.font)
    if font is None:
        print("No handwriting font found; using Pillow's default. See README > Fonts.", file=sys.stderr)
    args.out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for f in photos:
        caption = read_captions(args.captions or f.parent / "captions.txt").get(f.name.lower(), args.caption)
        try:
            print(f"{f.name} -> {render_file(f, args.out, caption, args.date, font, preset)}")
        except OSError as e:  # unreadable or unsupported file: skip it, keep the batch going
            print(f"Skipped {f.name}: {e}", file=sys.stderr)
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
