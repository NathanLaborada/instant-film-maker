"""Turn photos into scanned instant-film prints: film look, white frame, handwritten caption.

Usage:
    python polaroid.py photos/ -o output/ --caption "LAKE DAY :)" --date "august '26"
"""
import argparse
import math
import random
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
    "texture": 0.6,                   # physical wear: clumpy grain, uneven edges, scratches, dust, paper tooth; 0 = off, 1 = heavy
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
STICKERS = ("star", "sparkle", "sun", "heart", "arrow")
DOODLE = (250, 250, 244)  # white-pen doodle colour
POST_SIZE = (1080, 1350)  # Instagram portrait slide, 4:5
TABLE = (228, 224, 216)   # slide background behind the print
TILT = 3.0                # max degrees a print is turned on a slide

try:  # optional: iPhone .heic photos
    from pillow_heif import register_heif_opener
    register_heif_opener()
    EXTS |= {".heic", ".heif"}
except ImportError:
    pass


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


def wear(img, amount, seed=""):
    """Physical wear on a print's photo: grain that clumps in the mid-tones, darker uneven edges where the
    developer spread, fine etched scratches, dust and a few fibres. amount 0 = off, 1 = heavy.
    Marks are placed relative to the image size, so a preview and the full print match for the same seed."""
    if amount <= 0:
        return img
    w, h = img.size
    rnd = random.Random(seed)
    # clumpy grain, strongest in the mid-tones, like real film
    clump = Image.effect_noise((w // 2 + 1, h // 2 + 1), 22 * amount).resize((w, h), Image.BICUBIC)
    mids = img.convert("L").point(lambda v: int(255 * (1 - abs(v - 140) / 140) ** 0.8))
    grain = Image.composite(clump, Image.new("L", (w, h), 128), mids)
    img = ImageChops.add(img, Image.merge("RGB", (grain,) * 3), offset=-128)

    # developer spread: edges go darker and warmer, unevenly along each side
    gw, gh = 64, 48
    edge = Image.new("L", (gw, gh))
    edge.putdata([int(255 * max(0.0, 1 - min(x + .5, gw - x - .5, y + .5, gh - y - .5) / 6) ** 2)
                  for y in range(gh) for x in range(gw)])
    blotch = Image.new("L", (7, 5))
    blotch.putdata([rnd.randint(70, 255) for _ in range(35)])
    edge = ImageChops.multiply(edge.resize((w, h), Image.BICUBIC), blotch.resize((w, h), Image.BICUBIC))
    tinted = ImageChops.multiply(img, Image.new("RGB", (w, h), (190, 170, 140)))
    img = Image.composite(tinted, img, edge.point(lambda v: int(v * min(1.0, amount * 1.2))))

    # scratches cut into the emulsion: a light line with a dark lip beside it; dust; fibres
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    px = max(1, round(w / 1500))
    for _ in range(round(16 * amount)):
        x, y = rnd.random() * w, rnd.uniform(-0.2, 0.9) * h
        a = math.radians(90 + rnd.uniform(-12, 12))  # roller scratches run along the film path
        length, drift = rnd.uniform(0.1, 0.6) * h, rnd.uniform(-0.01, 0.01) * w
        pts = [(x + t * length * math.cos(a) + drift * t * t, y + t * length * math.sin(a)) for t in (i / 10 for i in range(11))]
        alpha = rnd.randint(50, 130)
        draw.line([(u + px, v) for u, v in pts], fill=(20, 15, 10, alpha // 2), width=px)
        draw.line(pts, fill=(255, 252, 240, alpha), width=px)
    for _ in range(round(110 * amount)):
        x, y, r = rnd.random() * w, rnd.random() * h, rnd.uniform(0.4, 1.6) * px
        shade = (255, 252, 240) if rnd.random() < 0.6 else (25, 20, 15)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=shade + (rnd.randint(70, 170),))
    for _ in range(round(4 * amount)):
        x, y, a = rnd.random() * w, rnd.random() * h, rnd.uniform(0, 2 * math.pi)
        pts = [(x, y)]
        for _ in range(14):  # a hair wanders as it lies
            a += rnd.uniform(-0.5, 0.5)
            x, y = x + math.cos(a) * w * 0.004, y + math.sin(a) * w * 0.004
            pts.append((x, y))
        draw.line(pts, fill=(30, 25, 20, 110), width=px)
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def paper(size, amount):
    """Off-white card with a faint pressed-fibre relief that grows with amount (the texture setting)."""
    frame = add_noise(Image.new("RGB", size, PAPER), 3)
    if amount <= 0:
        return frame
    fibres = Image.effect_noise((size[0] // 3, size[1] // 3), 30).resize(size, Image.BICUBIC)
    lit = ImageChops.subtract(fibres, ImageChops.offset(fibres, 2, 2), offset=128)  # lit from the top-left; offset wraps, so no edge seam
    relief = lit.point(lambda v: int(128 + (v - 128) * 0.3 * amount))
    return ImageChops.add(frame, Image.merge("RGB", (relief,) * 3), offset=-128)


def etch_strokes(photo, seed=""):
    """White-pen hatching along the photo's skylines (bright above, darker below), like the hand-etched
    mountain ridges in photo-dump posts. Returns pen strokes as lists of (x, y) in 0-1 photo coordinates."""
    cols, rows = 160, 200
    small = photo.convert("L").resize((cols, rows), Image.BOX).filter(ImageFilter.GaussianBlur(1))
    px = small.load()
    ridge = []
    for c in range(cols):  # the strongest bright-to-dark step going down each column, in the top 80%
        step, r = max((px[c, r - 3] - px[c, r + 3], r) for r in range(4, int(rows * 0.8)))
        ridge.append(r if step > 28 else None)
    runs, run = [], []
    for c, r in enumerate(ridge + [None]):  # split into runs: a jump means a different edge
        if r is not None and (not run or abs(r - run[-1][1]) <= 5):
            run.append((c, r))
            continue
        if len(run) >= cols // 8:  # short runs are stray edges, not skylines
            runs.append(run)
        run = [(c, r)] if r is not None else []
    rnd = random.Random(seed)
    aspect = photo.width / photo.height
    strokes = []
    for run in runs:
        ys = [r for _, r in run]
        ys = [sum(ys[max(0, i - 1):i + 2]) / len(ys[max(0, i - 1):i + 2]) for i in range(len(ys))]  # light smoothing
        line = [((c + 0.5) / cols, (y + 0.5) / rows) for (c, _), y in zip(run, ys)]
        strokes.append(line)
        x, end = line[0][0] + 0.01, line[-1][0]
        while x < end:  # hatching hangs below the ridge, slanted like quick pen strokes
            i = min(int(x * cols - line[0][0] * cols), len(line) - 1)
            y = line[i][1] + 0.012
            length = rnd.uniform(0.04, 0.1)
            a = math.radians(rnd.uniform(55, 70))
            strokes.append([(x, y), (x - length * math.cos(a) / aspect, y + length * math.sin(a))])
            x += rnd.uniform(0.011, 0.016)
    return strokes


def draw_etch(img, strokes):
    """Draw etch_strokes() on a photo in the same white pen as the doodles."""
    if not strokes:
        return img
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    w, h = img.size
    for stroke in strokes:
        draw.line([(x * w, y * h) for x, y in stroke], fill=DOODLE + (225,), width=max(1, round(h * 0.004)), joint="curve")
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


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


def sticker_strokes(kind, cx, cy, r):
    """Pen strokes (lists of points) for one doodle of radius r centred on (cx, cy)."""
    if kind == "star":
        return [[(cx + r * (1 if i % 2 == 0 else 0.42) * math.sin(i * math.pi / 5),
                  cy - r * (1 if i % 2 == 0 else 0.42) * math.cos(i * math.pi / 5)) for i in range(11)]]
    if kind == "sparkle":  # 8 rays from a gap in the middle, alternating long and short
        return [[(cx + r * 0.35 * math.cos(a), cy + r * 0.35 * math.sin(a)),
                 (cx + r * (1 if i % 2 == 0 else 0.6) * math.cos(a), cy + r * (1 if i % 2 == 0 else 0.6) * math.sin(a))]
                for i, a in enumerate(i * math.pi / 4 for i in range(8))]
    if kind == "sun":
        ring = [(cx + 0.5 * r * math.cos(i * math.pi / 12), cy + 0.5 * r * math.sin(i * math.pi / 12)) for i in range(25)]
        return [ring] + [[(cx + 0.68 * r * math.cos(a), cy + 0.68 * r * math.sin(a)),
                          (cx + r * math.cos(a), cy + r * math.sin(a))] for a in (i * math.pi / 5 for i in range(10))]
    if kind == "heart":  # the classic parametric heart curve
        pts = []
        for i in range(41):
            t = i / 40 * 2 * math.pi
            x = 16 * math.sin(t) ** 3
            y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
            pts.append((cx + x * r / 17, cy - y * r / 17))
        return [pts]
    # arrow: a curved stroke with a two-line head
    curve = [(cx - r + 1.6 * r * u, cy + 0.5 * r - 0.9 * r * math.sin(u * math.pi * 0.8)) for u in (i / 20 for i in range(21))]
    (xa, ya), (xb, yb) = curve[-2], curve[-1]
    a = math.atan2(yb - ya, xb - xa)
    return [curve] + [[(xb + 0.35 * r * math.cos(a + s * 2.6), yb + 0.35 * r * math.sin(a + s * 2.6)), (xb, yb)] for s in (1, -1)]


def draw_stickers(img, stickers):
    """Draw white-pen doodles on a photo. Each sticker is (kind, x, y, size): x and y run 0-1 across the photo,
    size is the radius as a fraction of the photo height."""
    if not stickers:
        return img
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    w, h = img.size
    for kind, x, y, size in stickers:
        r = size * h
        for stroke in sticker_strokes(kind, x * w, y * h, r):
            draw.line(stroke, fill=DOODLE + (235,), width=max(1, round(r * 0.09)), joint="curve")
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def auto_stickers(photo, n=3, seed=""):
    """Choose n doodles for the plainest parts of an (already cropped) photo, favouring the top, usually sky."""
    cols, rows = 8, 6
    detail = photo.convert("L").filter(ImageFilter.FIND_EDGES).resize((cols, rows), Image.BOX)
    rnd = random.Random(seed)
    cells = sorted((detail.getpixel((c, r)) + r * 6 + rnd.random(), c, r) for r in range(rows) for c in range(cols))
    chosen = []
    for _, c, r in cells:
        if all(abs(c - c2) > 1 or abs(r - r2) > 1 for c2, r2 in chosen):  # keep doodles apart
            chosen.append((c, r))
        if len(chosen) == n:
            break
    out = []
    for c, r in chosen:
        size = rnd.uniform(0.07, 0.11)
        mx, my = size * 1.2 * photo.height / photo.width, size * 1.2  # keep the whole doodle inside the photo
        out.append((rnd.choice(STICKERS), min(max((c + 0.5) / cols, mx), 1 - mx), min(max((r + 0.5) / rows, my), 1 - my), size))
    return out


def photo_box(fmt, s):
    """Where the photo sits on a print of this format at s px/mm: (left, top, right, bottom)."""
    fw, fh, pw, ph, top = FORMATS[fmt]
    x0 = (fw - pw) * s // 2
    return x0, top * s, x0 + pw * s, top * s + ph * s


def make_polaroid(photo, caption="", date="", font_path=None, preset=PRESET, fmt=None, px_per_mm=PX_PER_MM,
                  focus=(0.5, 0.5), stickers=(), etch=False, seed=""):
    """Build one print. focus picks which part of the photo survives the crop: (0, 0) keeps the top-left,
    (0.5, 0.5) the centre. stickers is a list for draw_stickers(), or "auto" to place three doodles.
    etch=True hatches the skylines in white pen. seed fixes where scratches and dust land (use the file name)."""
    photo = ImageOps.exif_transpose(photo).convert("RGB")  # phones store rotation in EXIF
    fmt = fmt or pick_format(*photo.size)
    fw, fh = FORMATS[fmt][:2]
    s = px_per_mm  # lower it for fast previews
    x0, y0, x1, y1 = photo_box(fmt, s)
    pic = ImageOps.fit(photo, (x1 - x0, y1 - y0), Image.LANCZOS, centering=focus)
    if stickers == "auto":
        stickers = auto_stickers(pic, seed=f"{photo.size}{caption}")
    texture = preset.get("texture", 0)
    frame = paper((fw * s, fh * s), texture)
    look = wear(film_look(pic, preset), texture, seed)
    if etch:
        look = draw_etch(look, etch_strokes(pic, seed))
    frame.paste(draw_stickers(look, stickers), (x0, y0))
    ImageDraw.Draw(frame).rectangle([x0 - 2, y0 - 2, x1 + 1, y1 + 1], outline=EDGE, width=2)
    if caption:
        handwrite(frame, caption, (x0, y1, x1, fh * s), font_path)
    if date:
        handwrite(frame, date, (x0, 0, x1, y0), font_path, align="left", max_lines=1, angle=0, scale=0.45)
    return frame


def post_scale(print_size):
    """How much a print is resized to sit on an Instagram slide with a margin around it."""
    return min(POST_SIZE[0] * 0.84 / print_size[0], POST_SIZE[1] * 0.84 / print_size[1])


def post_layout(print_img, seed=""):
    """Lay a print on a 4:5 Instagram slide, turned a little with a soft shadow, like a photo on a table.
    The same seed always gives the same tilt. Returns the slide and the print's centre (x, y) on it."""
    rnd = random.Random(seed)
    k = post_scale(print_img.size)
    p = print_img.resize((round(print_img.width * k), round(print_img.height * k)), Image.LANCZOS).convert("RGBA")
    p = p.rotate(rnd.uniform(-TILT, TILT), resample=Image.BICUBIC, expand=True)  # expand keeps the centre
    cx, cy = POST_SIZE[0] // 2 + rnd.randint(-12, 12), POST_SIZE[1] // 2 + rnd.randint(-12, 12)
    x, y = cx - p.width // 2, cy - p.height // 2
    slide = add_noise(Image.new("RGB", POST_SIZE, TABLE), 4)
    pad = 40  # room for the blur to fade out
    shadow = Image.new("L", (p.width + 2 * pad, p.height + 2 * pad), 0)
    shadow.paste(p.getchannel("A").point(lambda v: int(v * 0.45)), (pad, pad))
    shadow = shadow.filter(ImageFilter.GaussianBlur(16))
    slide.paste(Image.new("RGB", shadow.size, (60, 50, 40)), (x - pad + 6, y - pad + 14), shadow)
    slide.paste(p, (x, y), p)
    return slide, (cx, cy)


def render_file(path, out_dir, name=None, instagram=False, **options):
    """Make the print for one photo file and save it in out_dir as `name` (default <photo>_polaroid.jpg).
    instagram=True lays it on a 1080 x 1350 slide. Other options go to make_polaroid()."""
    options.setdefault("seed", Path(path).name)
    with Image.open(path) as im:
        result = make_polaroid(im, **options)
    if instagram:
        result = post_layout(result, seed=Path(path).name)[0]
    dest = Path(out_dir) / (name or f"{Path(path).stem}_polaroid.jpg")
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
    ap.add_argument("--instagram", action="store_true", help="save as 1080x1350 Instagram slides, print slightly tilted")
    ap.add_argument("--doodles", action="store_true", help="add three white-pen doodles in plain areas such as sky")
    ap.add_argument("--etch", action="store_true", help="hatch skylines and ridges in white pen")
    ap.add_argument("-t", "--texture", type=float, default=PRESET["texture"],
                    help=f"scratches, dust, uneven edges, paper relief: 0 = off, 1 = heavy (default: {PRESET['texture']})")
    args = ap.parse_args(argv)
    preset = dict(PRESET, saturation=SATURATION_PRESETS[args.saturation], texture=args.texture)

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
            dest = render_file(f, args.out, instagram=args.instagram, caption=caption, date=args.date, font_path=font,
                               preset=preset, stickers="auto" if args.doodles else (), etch=args.etch)
            print(f"{f.name} -> {dest}")
        except OSError as e:  # unreadable or unsupported file: skip it, keep the batch going
            print(f"Skipped {f.name}: {e}", file=sys.stderr)
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
