"""Point-and-click version: add photos, set caption, date, colour, crop and doodles for each, watch the
preview, save.

Run: python gui.py
"""
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageOps, ImageTk

import polaroid

MAX_PREVIEW_PX_PER_MM = 12  # preview never renders bigger than this (~1300 px wide) so typing stays snappy
SLIDE_PREVIEW_PX_PER_MM = 8
PHOTO_TYPES = [("Photos", " ".join(f"*{e}" for e in sorted(polaroid.EXTS))), ("All files", "*.*")]
NO_DOODLE = "none"

try:  # optional: drag photos in from File Explorer
    from tkinterdnd2 import DND_FILES, TkinterDnD
    BaseTk = TkinterDnD.Tk
except ImportError:
    DND_FILES, BaseTk = None, tk.Tk

try:  # crisp text on scaled Windows displays instead of a blurry stretched window
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except (AttributeError, OSError):
    pass


class App(BaseTk):
    def __init__(self):
        super().__init__()
        self.title("Instant Film Maker")
        self.geometry(f"{int(self.winfo_screenwidth() * 0.8)}x{int(self.winfo_screenheight() * 0.8)}")
        self.font = polaroid.find_font()
        self.photos = []   # paths, in list (= carousel) order
        self.text = {}     # path -> settings dict, see new_settings()
        self.thumbs = {}   # path -> downsized copy, so previews stay fast
        self.current = None
        self.pending = None
        self.view = None   # how the last preview maps back onto the photo; see render_preview()
        self.press = None  # mouse-down state for click-vs-drag on the preview

        side = ttk.Frame(self, padding=10)
        side.pack(side="left", fill="y")
        row = self.row(side)
        ttk.Button(row, text="Add photos…", command=self.add_photos).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Remove photo", command=self.remove_selected).pack(side="left", fill="x", expand=True)
        self.listbox = tk.Listbox(side, width=32, height=6, exportselection=False)
        self.listbox.pack(fill="both", expand=True, pady=(8, 2))
        self.listbox.bind("<<ListboxSelect>>", lambda e: self.show_selected())
        self.listbox.bind("<Delete>", lambda e: self.remove_selected())
        row = self.row(side)
        ttk.Button(row, text="▲ Move up", command=lambda: self.move(-1)).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="▼ Move down", command=lambda: self.move(1)).pack(side="left", fill="x", expand=True)

        ttk.Label(side, text="Caption (Enter = new line)").pack(anchor="w", pady=(10, 0))
        self.caption = tk.Text(side, width=32, height=3, wrap="word", font=("Segoe UI", 10))
        self.caption.pack(fill="x")
        ttk.Label(side, text="Date (top border)").pack(anchor="w", pady=(8, 0))
        row = self.row(side)
        self.date = ttk.Entry(row)
        self.date.pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Use for all", command=lambda: self.copy_to_all("date")).pack(side="left")
        for field in (self.caption, self.date):
            field.bind("<KeyRelease>", lambda e: self.store_text())

        ttk.Label(side, text="Colour").pack(anchor="w", pady=(8, 0))
        row = self.row(side)
        self.colour = ttk.Combobox(row, state="readonly", values=list(polaroid.SATURATION_PRESETS), width=14)
        self.colour.pack(side="left", fill="x", expand=True)
        self.colour.bind("<<ComboboxSelected>>", lambda e: self.set_value("colour", self.colour.get()))
        ttk.Button(row, text="Use for all", command=lambda: self.copy_to_all("colour")).pack(side="left")

        ttk.Label(side, text="Doodle: pick one, then click the photo").pack(anchor="w", pady=(8, 0))
        row = self.row(side)
        self.doodle = ttk.Combobox(row, state="readonly", values=[NO_DOODLE, *polaroid.STICKERS], width=10)
        self.doodle.set(NO_DOODLE)
        self.doodle.pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Auto", command=self.auto_doodles).pack(side="left")
        ttk.Button(row, text="Clear", command=lambda: self.set_value("stickers", [])).pack(side="left")
        self.etch = tk.BooleanVar(value=False)
        ttk.Checkbutton(side, text="Etch skylines (white-pen hatching)", variable=self.etch,
                        command=lambda: self.set_value("etch", self.etch.get())).pack(anchor="w", pady=(6, 0))
        ttk.Label(side, text="Drag the photo to choose what the crop keeps.", foreground="#666").pack(anchor="w", pady=(6, 0))

        ttk.Label(side, text="Texture: scratches, dust, paper (all photos)").pack(anchor="w", pady=(8, 0))
        self.texture = tk.DoubleVar(value=polaroid.PRESET["texture"])
        ttk.Scale(side, from_=0, to=1, variable=self.texture, command=lambda v: self.schedule_preview()).pack(fill="x")

        self.instagram = tk.BooleanVar(value=False)
        ttk.Checkbutton(side, text="Instagram slides (4:5, tilted print)", variable=self.instagram,
                        command=self.render_preview).pack(anchor="w", pady=(10, 0))
        ttk.Button(side, text="Save all…", command=self.save_all).pack(fill="x", pady=(8, 0))
        hint = "Add or drop photos to start." if DND_FILES else "Add photos to start."
        self.status = ttk.Label(side, text=hint, wraplength=280)
        self.status.pack(anchor="w", pady=8)

        # The preview is placed (not packed) inside the area, so its size never pushes the window around;
        # it is re-rendered to fit whenever the area changes size.
        self.area = ttk.Frame(self)
        self.area.pack(side="right", fill="both", expand=True, padx=10, pady=10)
        self.area.bind("<Configure>", lambda e: self.schedule_preview())
        self.preview = tk.Label(self.area, bd=0, highlightthickness=0, cursor="fleur")
        self.preview.place(relx=0.5, rely=0.5, anchor="center")
        self.preview.bind("<ButtonPress-1>", self.on_press)
        self.preview.bind("<B1-Motion>", self.on_drag)
        self.preview.bind("<ButtonRelease-1>", self.on_release)
        if DND_FILES:
            for widget in (self.listbox, self.area, self.preview):
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>", lambda e: self.add_paths(self.tk.splitlist(e.data)))
        self.update_idletasks()  # never shrink the window so far that the controls get cut off
        self.minsize(side.winfo_reqwidth() + 300, side.winfo_reqheight())

    @staticmethod
    def row(parent):
        frame = ttk.Frame(parent)
        frame.pack(fill="x")
        return frame

    # ---- photo list -------------------------------------------------------------------------------
    def add_photos(self):
        self.add_paths(filedialog.askopenfilenames(title="Choose photos", filetypes=PHOTO_TYPES))

    def add_paths(self, paths):
        files = []
        for p in map(Path, paths):  # a dropped folder brings in the photos inside it
            files += sorted(f for f in p.iterdir() if f.suffix.lower() in polaroid.EXTS) if p.is_dir() else [p]
        for p in files:
            if p in self.text:
                continue
            caps = polaroid.read_captions(p.parent / "captions.txt")  # prefill if the folder has one
            self.text[p] = {"caption": caps.get(p.name.lower(), ""), "date": "", "colour": "film",
                            "focus": (0.5, 0.5), "stickers": [], "etch": False}
            self.photos.append(p)
            self.listbox.insert("end", p.name)
        if self.photos and self.current is None:
            self.select(0)

    def remove_selected(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        i = sel[0]
        p = self.photos.pop(i)
        del self.text[p]
        self.thumbs.pop(p, None)
        self.listbox.delete(i)
        self.current = None
        if self.photos:
            self.select(min(i, len(self.photos) - 1))
        else:
            self.caption.delete("1.0", "end")
            self.date.delete(0, "end")
            self.preview.config(image="")
            self.status.config(text="Add photos to start.")

    def move(self, step):
        sel = self.listbox.curselection()
        if not sel or not 0 <= sel[0] + step < len(self.photos):
            return
        i, j = sel[0], sel[0] + step
        self.photos[i], self.photos[j] = self.photos[j], self.photos[i]
        name = self.listbox.get(i)
        self.listbox.delete(i)
        self.listbox.insert(j, name)
        self.select(j)

    def select(self, i):
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(i)
        self.show_selected()

    def show_selected(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        self.current = self.photos[sel[0]]
        t = self.text[self.current]
        self.caption.delete("1.0", "end")
        self.caption.insert("1.0", t["caption"])
        self.date.delete(0, "end")
        self.date.insert(0, t["date"])
        self.colour.set(t["colour"])
        self.etch.set(t["etch"])
        self.render_preview()

    # ---- per-photo settings -----------------------------------------------------------------------
    def store_text(self):
        if self.current is not None:
            self.text[self.current].update(caption=self.caption.get("1.0", "end-1c"), date=self.date.get())
            self.schedule_preview()

    def set_value(self, key, value):
        if self.current is not None:
            self.text[self.current][key] = value
            self.render_preview()

    def copy_to_all(self, key):
        if self.current is None:
            return
        for t in self.text.values():
            t[key] = self.text[self.current][key]
        self.status.config(text=f"{key.capitalize()} set on all {len(self.text)} photos.")

    def auto_doodles(self):
        if self.current is None or self.view is None:
            return
        t = self.text[self.current]
        x0, y0, x1, y1 = self.view["box"]
        cropped = ImageOps.fit(self.thumbs[self.current], (x1 - x0, y1 - y0), centering=t["focus"])
        self.set_value("stickers", polaroid.auto_stickers(cropped, seed=f"{self.current.name}{len(t['stickers'])}"))

    def preset_for(self, t):
        return dict(polaroid.PRESET, saturation=polaroid.SATURATION_PRESETS[t["colour"]], texture=self.texture.get())

    # ---- preview ----------------------------------------------------------------------------------
    def schedule_preview(self, delay=250):
        if self.pending:  # wait for a pause in typing, resizing or dragging before re-rendering
            self.after_cancel(self.pending)
        self.pending = self.after(delay, self.render_preview)

    def render_preview(self):
        self.pending = None
        p = self.current
        if p is None:
            return
        try:
            if p not in self.thumbs:
                with Image.open(p) as im:
                    im = ImageOps.exif_transpose(im)
                    im.thumbnail((1400, 1400))
                    self.thumbs[p] = im.convert("RGB")
        except OSError as e:
            self.preview.config(image="")
            self.status.config(text=f"Can't open {p.name}: {e}")
            return
        thumb, t = self.thumbs[p], self.text[p]
        fmt = polaroid.pick_format(*thumb.size)
        fw, fh = polaroid.FORMATS[fmt][:2]
        aw, ah = self.area.winfo_width(), self.area.winfo_height()
        slide = self.instagram.get()
        # biggest print size that fits the space the window gives the preview
        ppm = SLIDE_PREVIEW_PX_PER_MM if slide else max(2, min(MAX_PREVIEW_PX_PER_MM, int(min(aw / fw, ah / fh))))
        img = polaroid.make_polaroid(thumb, t["caption"], t["date"], self.font, self.preset_for(t), fmt=fmt,
                                     px_per_mm=ppm, focus=t["focus"], stickers=t["stickers"], etch=t["etch"], seed=p.name)
        # remember how screen pixels map back to the print, for clicks and drags on the preview
        self.view = {"g": 1.0, "k": 1.0, "c": (img.width / 2, img.height / 2), "size": img.size,
                     "box": polaroid.photo_box(fmt, ppm), "thumb": thumb.size}
        if slide:
            out, centre = polaroid.post_layout(img, seed=p.name)
            g = min(aw / out.width, ah / out.height, 1.0)
            self.view.update(g=g, k=polaroid.post_scale(img.size), c=centre)
            img = out.resize((max(1, round(out.width * g)), max(1, round(out.height * g))), Image.LANCZOS)
        self.tk_img = ImageTk.PhotoImage(img)  # keep a reference or Tk shows nothing
        self.preview.config(image=self.tk_img)
        self.status.config(text=f"Showing {p.name}")

    def to_photo(self, x, y):
        """Screen point on the preview -> (0-1, 0-1) across the photo. Ignores the slide tilt (at most 3°)."""
        v = self.view
        px = (x / v["g"] - v["c"][0]) / v["k"] + v["size"][0] / 2
        py = (y / v["g"] - v["c"][1]) / v["k"] + v["size"][1] / 2
        x0, y0, x1, y1 = v["box"]
        return (px - x0) / (x1 - x0), (py - y0) / (y1 - y0)

    def on_press(self, e):
        if self.current is not None and self.view is not None:
            self.press = {"x": e.x, "y": e.y, "focus": self.text[self.current]["focus"], "dragged": False}

    def on_drag(self, e):
        if not self.press:
            return
        if abs(e.x - self.press["x"]) + abs(e.y - self.press["y"]) > 4:
            self.press["dragged"] = True
        if not self.press["dragged"]:
            return
        # How far the mouse moved, as a fraction of the photo, turned into a change of crop focus.
        nx0, ny0 = self.to_photo(self.press["x"], self.press["y"])
        nx1, ny1 = self.to_photo(e.x, e.y)
        tw, th = self.view["thumb"]
        x0, y0, x1, y1 = self.view["box"]
        aspect = (x1 - x0) / (y1 - y0)
        fx, fy = self.press["focus"]
        if tw / th > aspect:  # photo wider than the frame: only sideways moves change anything
            crop = th * aspect
            fx -= (nx1 - nx0) * crop / (tw - crop)
        elif tw / th < aspect:
            crop = tw / aspect
            fy -= (ny1 - ny0) * crop / (th - crop)
        self.text[self.current]["focus"] = (min(max(fx, 0.0), 1.0), min(max(fy, 0.0), 1.0))
        self.schedule_preview(delay=60)

    def on_release(self, e):
        press, self.press = self.press, None
        if not press or press["dragged"] or self.doodle.get() == NO_DOODLE:
            return
        x, y = self.to_photo(e.x, e.y)
        if 0 <= x <= 1 and 0 <= y <= 1:
            t = self.text[self.current]
            self.set_value("stickers", t["stickers"] + [(self.doodle.get(), x, y, 0.09)])

    # ---- saving -----------------------------------------------------------------------------------
    def save_all(self):
        if not self.photos:
            messagebox.showinfo("Nothing to save", "Add some photos first.")
            return
        out = filedialog.askdirectory(title="Save prints to…")
        if out:
            self.save_to(Path(out))

    def save_to(self, out):
        saved, failed = 0, []
        for i, p in enumerate(self.photos, 1):
            self.status.config(text=f"Saving {p.name}…")
            self.update_idletasks()
            t = self.text[p]
            try:  # numbered names keep the carousel order when uploading
                polaroid.render_file(p, out, name=f"{i:02d}_{p.stem}_polaroid.jpg", instagram=self.instagram.get(),
                                     caption=t["caption"], date=t["date"], font_path=self.font,
                                     preset=self.preset_for(t), focus=t["focus"], stickers=t["stickers"],
                                     etch=t["etch"])
                saved += 1
            except OSError as e:
                failed.append(f"{p.name}: {e}")
        self.status.config(text=f"Saved {saved} print(s) to {out}")
        if failed:
            messagebox.showwarning("Some photos were skipped", "\n".join(failed))


if __name__ == "__main__":
    app = App()
    app.add_paths(sys.argv[1:])  # photos dropped onto the .exe icon, or passed on the command line
    app.mainloop()
