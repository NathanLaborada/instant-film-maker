"""Self-check. Run: python test_polaroid.py  (pytest also picks it up)."""
import tempfile
from pathlib import Path

from PIL import Image

import polaroid as p


def test_frame_sizes_and_layout():
    s = p.PX_PER_MM
    for size, fmt in [((1600, 1000), "wide"), ((900, 1200), "mini"), ((1000, 1000), "square")]:
        out = p.make_polaroid(Image.new("RGB", size, (200, 30, 30)), caption="HELLO :)", font_path=p.find_font())
        fw, fh, pw, ph, top = p.FORMATS[fmt]
        assert out.size == (fw * s, fh * s), (fmt, out.size)
        r, g, b = out.getpixel((out.width // 2, top * s + ph * s // 2))  # photo centre keeps its red
        assert r > 150 and g < 90, (fmt, (r, g, b))
        corner = out.getpixel((3, 3))  # border stays paper-coloured
        assert all(abs(c - k) < 20 for c, k in zip(corner, p.PAPER)), corner
        strip = out.crop((0, (top + ph) * s + 5, out.width, out.height)).convert("L")
        assert strip.getextrema()[0] < 100, "caption ink missing from bottom strip"


def test_film_look_fades_blacks_and_caps_whites():
    flat = dict(p.PRESET, grain=0, softness=0)
    black = p.film_look(Image.new("RGB", (8, 8), (0, 0, 0)), flat).getpixel((0, 0))
    white = p.film_look(Image.new("RGB", (8, 8), (255, 255, 255)), flat).getpixel((0, 0))
    assert min(black) > 5, black
    assert white[2] < 250 and white[0] > white[2], white  # capped and warm


def test_preview_scale_and_render_file():
    small = p.make_polaroid(Image.new("RGB", (1600, 1000)), px_per_mm=6)  # GUI preview size
    assert small.size == (108 * 6, 86 * 6), small.size
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "shot.png"
        Image.new("RGB", (900, 1200), (90, 140, 200)).save(src)
        dest = p.render_file(src, d, caption="cap", date="aug")
        assert dest.name == "shot_polaroid.jpg" and Image.open(dest).size == (54 * p.PX_PER_MM, 86 * p.PX_PER_MM)


def test_crayon_and_saturation_presets():
    for size in (10, 30, 100):  # small sizes once crashed Pillow; every size must still leave ink
        mask = Image.new("L", (200, 80))
        mask.paste(255, (20, 20, 180, 60))
        out = p.crayon(mask, size)
        assert out.size == mask.size and 0 < out.getextrema()[1], size
    flat = dict(p.PRESET, grain=0, softness=0)
    red = Image.new("RGB", (8, 8), (200, 40, 40))
    spread = {k: (lambda c: max(c) - min(c))(p.film_look(red, dict(flat, saturation=v)).getpixel((0, 0)))
              for k, v in p.SATURATION_PRESETS.items()}
    assert spread["black-white"] < 30 < spread["muted"] < spread["natural"] < spread["vivid"], spread


def test_crop_focus_doodles_slides_heic():
    tall = Image.new("RGB", (1000, 2000), (20, 20, 220))
    tall.paste((220, 20, 20), (0, 0, 1000, 1000))  # top half red, bottom half blue
    box = p.photo_box("square", 4)
    centre = ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
    top = p.make_polaroid(tall, fmt="square", px_per_mm=4, focus=(0.5, 0.0)).getpixel(centre)
    bottom = p.make_polaroid(tall, fmt="square", px_per_mm=4, focus=(0.5, 1.0)).getpixel(centre)
    assert top[0] > top[2] and bottom[2] > bottom[0], (top, bottom)  # focus picks which end survives

    black = Image.new("RGB", (400, 300))
    for kind in p.STICKERS:  # every doodle draws white ink near where it was put
        drawn = p.draw_stickers(black, [(kind, 0.5, 0.5, 0.3)]).crop((100, 50, 300, 250))
        assert drawn.convert("L").getextrema()[1] > 200, kind
    auto = p.auto_stickers(Image.new("RGB", (600, 400), (90, 150, 220)), seed="x")
    assert len(auto) == 3 and all(0 < x < 1 and 0 < y < 1 and k in p.STICKERS for k, x, y, _ in auto), auto

    slide, (cx, cy) = p.post_layout(p.make_polaroid(Image.new("RGB", (1600, 1000), (200, 30, 30)), px_per_mm=6))
    assert slide.size == p.POST_SIZE
    r, g, b = slide.getpixel((cx, cy))
    assert r > 150 and g < 90, (r, g, b)  # the print's photo sits at the reported centre

    if ".heic" in p.EXTS:  # only when pillow-heif is installed
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "phone.heic"
            Image.new("RGB", (800, 600), (40, 160, 90)).save(src)
            assert Image.open(p.render_file(src, d, instagram=True)).size == p.POST_SIZE


def test_texture_and_etch():
    from PIL import ImageStat
    grey = Image.new("RGB", (600, 400), (128, 128, 128))
    assert p.wear(grey, 0) is grey  # texture 0 = untouched
    worn = p.wear(grey, 1, seed="a")
    assert worn.size == grey.size and ImageStat.Stat(worn.convert("L")).stddev[0] > 3
    assert worn.getpixel((1, 1))[0] < 120  # developer edges come out darker
    smooth, rough = (ImageStat.Stat(p.paper((300, 200), t).convert("L")).stddev[0] for t in (0, 1))
    assert rough > smooth + 1, (smooth, rough)

    sky = Image.new("RGB", (800, 500), (40, 70, 40))
    sky.paste((170, 200, 240), (0, 0, 800, 200))  # bright sky over dark land: one skyline at y = 0.4
    strokes = p.etch_strokes(sky)
    assert len(strokes) > 10 and all(abs(y - 0.4) < 0.03 for _, y in strokes[0]), strokes[0][:3]
    assert p.etch_strokes(Image.new("RGB", (800, 500), (90, 90, 90))) == []  # nothing to trace
    out = p.make_polaroid(sky, fmt="wide", px_per_mm=4, etch=True, preset=dict(p.PRESET, texture=0))
    assert out.size == (108 * 4, 86 * 4)


def test_read_captions():
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "captions.txt"
        f.write_text("# comment\nIMG_1.JPG = LAKE DAY :)\nb.png = line one\\nline two\nno equals sign\n", encoding="utf-8")
        caps = p.read_captions(f)
    assert caps == {"img_1.jpg": "LAKE DAY :)", "b.png": "line one\nline two"}, caps


if __name__ == "__main__":
    test_frame_sizes_and_layout()
    test_film_look_fades_blacks_and_caps_whites()
    test_preview_scale_and_render_file()
    test_crayon_and_saturation_presets()
    test_crop_focus_doodles_slides_heic()
    test_texture_and_etch()
    test_read_captions()
    print("all checks passed")
