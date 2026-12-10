"""Point-and-click version: add photos, set caption, date, colour, crop and doodles for each, watch the
preview, save.

Run: python gui.py
"""
import os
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


# Colours: warm paper for the controls, a dark "light table" behind the print so it stands out.
BG, FIELD, LINE = "#f3efe7", "#fffdf8", "#ddd5c6"
INK, MUTED = "#2a2d42", "#8a8274"
ACCENT, ACCENT_DARK = "#d9603b", "#b94e2e"
STAGE = "#34302c"
FONT = ("Segoe UI", 10)


class Tip:
    """Hover hint for a widget, shown after a short pause."""
    def __init__(self, widget, text):
        self.widget, self.text, self.win, self.job = widget, text, None, None
        widget.bind("<Enter>", lambda e: self.schedule(), add="+")
        widget.bind("<Leave>", lambda e: self.hide(), add="+")
        widget.bind("<ButtonPress>", lambda e: self.hide(), add="+")

    def schedule(self):
        self.job = self.widget.after(450, self.show)

    def show(self):
        w = self.widget
        self.win = tk.Toplevel(w)
        self.win.wm_overrideredirect(True)
        self.win.geometry(f"+{w.winfo_rootx() + 8}+{w.winfo_rooty() + w.winfo_height() + 4}")
        tk.Label(self.win, text=self.text, bg=INK, fg="white", font=("Segoe UI", 9), padx=8, pady=4,
                 wraplength=260, justify="left").pack()

    def hide(self):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.win:
            self.win.destroy()
            self.win = None


class App(BaseTk):
    def __init__(self):
        super().__init__()
        self.title("Instant Film Maker")
        self.geometry(f"{int(self.winfo_screenwidth() * 0.8)}x{int(self.winfo_screenheight() * 0.8)}")
        self.configure(bg=BG)
        self.setup_style()
        self.font = polaroid.find_font()
        self.photos = []   # paths, in list (= carousel) order
        self.text = {}     # path -> settings dict, see add_paths()
        self.thumbs = {}   # path -> downsized copy, so previews stay fast
        self.current = None
        self.pending = None
        self.view = None   # how the last preview maps back onto the photo; see render_preview()
        self.press = None  # mouse-down state for click-vs-drag on the preview
        self.saved_to = None

        side = ttk.Frame(self, padding=(16, 12, 16, 12))
        side.pack(side="left", fill="y")
        ttk.Label(side, text="Instant Film Maker", style="Title.TLabel").pack(anchor="w")
        ttk.Label(side, text="Scanned instant-film prints for your photo dump", style="Hint.TLabel").pack(anchor="w")

        # Export sits at the bottom so it is always visible, however tall the window is.
        bottom = ttk.Frame(side)
        bottom.pack(side="bottom", fill="x")
        self.section(bottom, "EXPORT")
        self.instagram = tk.BooleanVar(value=False)
        self.tip(ttk.Checkbutton(bottom, text="Instagram slides (4:5, tilted print)", variable=self.instagram,
                                 command=self.render_preview), "Lay each print on a 1080 × 1350 slide with a slight tilt "
                                                              "and a soft shadow, ready for a carousel.").pack(anchor="w")
        row = self.row(bottom)  # Save, plus Open folder beside it once something is saved (same height, so
        row.pack_configure(pady=(8, 4))  # the panel never grows and pushes other controls out of view)
        self.save_btn = ttk.Button(row, text="Save all…", style="Accent.TButton", command=self.save_all)
        self.tip(self.save_btn, "Save every photo, numbered in list order so the carousel uploads in order. (Ctrl+S)")
        self.save_btn.pack(side="left", fill="both", expand=True)
        self.open_btn = self.tip(ttk.Button(row, text="Open folder", command=self.open_folder),
                                 "Show the saved prints in File Explorer.")
        self.progress = ttk.Progressbar(bottom, mode="determinate")
        hint = "Add or drop photos to start." if DND_FILES else "Add photos to start."
        self.status = ttk.Label(bottom, text=hint, style="Hint.TLabel")
        self.status.pack(anchor="w", pady=(4, 0))

        head = self.section(side, "PHOTOS")
        self.count = ttk.Label(head, text="", style="Section.TLabel")
        self.count.pack(side="right")
        row = self.row(side)
        self.tip(self.button(row, "+ Add photos…", self.add_photos), "Choose photos, or drag them onto the window. (Ctrl+O)")
        self.tip(self.button(row, "Remove", self.remove_selected), "Take the selected photo out of the list. (Delete)")
        self.listbox = tk.Listbox(side, width=34, height=5, exportselection=False, font=FONT, bg=FIELD, fg=INK,
                                  selectbackground=ACCENT, selectforeground="white", activestyle="none", relief="flat",
                                  highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)
        self.listbox.pack(fill="both", expand=True, pady=(6, 4))
        self.listbox.bind("<<ListboxSelect>>", lambda e: self.show_selected())
        self.listbox.bind("<Delete>", lambda e: self.remove_selected())
        row = self.row(side)
        self.tip(self.button(row, "▲ Up", lambda: self.move(-1)), "Move earlier in the carousel.")
        self.tip(self.button(row, "▼ Down", lambda: self.move(1)), "Move later in the carousel.")

        self.section(side, "THIS PHOTO")
        row = self.row(side)
        ttk.Label(row, text="Caption").pack(side="left")
        ttk.Label(row, text="Enter = new line", style="Hint.TLabel").pack(side="right")
        self.caption = tk.Text(side, width=34, height=2, wrap="word", font=FONT, bg=FIELD, fg=INK, relief="flat",
                               highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT, padx=6, pady=4,
                               insertbackground=INK)
        self.caption.pack(fill="x", pady=(2, 6))
        self.date = ttk.Entry(self.field(side, "Date"), width=14)
        self.date.pack(side="left", fill="x", expand=True)
        self.tip(self.button(self.date.master, "Use for all", lambda: self.copy_to_all("date"), expand=False),
                 "Put this date on every photo.")
        for field in (self.caption, self.date):
            field.bind("<KeyRelease>", lambda e: self.store_text())
        self.colour = ttk.Combobox(self.field(side, "Colour"), state="readonly", values=list(polaroid.SATURATION_PRESETS), width=12)
        self.colour.pack(side="left", fill="x", expand=True)
        self.colour.bind("<<ComboboxSelected>>", lambda e: self.set_value("colour", self.colour.get()))
        self.tip(self.button(self.colour.master, "Use for all", lambda: self.copy_to_all("colour"), expand=False),
                 "Use this colour level on every photo.")
        self.doodle = ttk.Combobox(self.field(side, "Doodle"), state="readonly", values=[NO_DOODLE, *polaroid.STICKERS], width=8)
        self.doodle.set(NO_DOODLE)
        self.doodle.pack(side="left", fill="x", expand=True)
        self.tip(self.doodle, "Pick a doodle, then click the photo to place it.")
        self.tip(self.button(self.doodle.master, "Auto", self.auto_doodles, expand=False),
                 "Replace the doodles with three placed in plain areas, such as sky.")
        self.tip(self.button(self.doodle.master, "Clear", lambda: self.set_value("stickers", []), expand=False),
                 "Remove this photo's doodles.")
        self.etch = tk.BooleanVar(value=False)
        self.tip(ttk.Checkbutton(side, text="Etch skylines (white-pen hatching)", variable=self.etch,
                                 command=lambda: self.set_value("etch", self.etch.get())),
                 "Trace ridges and skylines with white pen strokes. Best on landscapes; photos without "
                 "a clear skyline stay as they are.").pack(anchor="w", pady=(6, 0))
        hint = ttk.Label(side, text="Drag the photo to move the crop · click it to place a doodle", style="Hint.TLabel")
        hint.pack(anchor="w", pady=(4, 0))

        self.section(side, "ALL PHOTOS")
        row = self.row(side)
        ttk.Label(row, text="Texture").pack(side="left")
        self.texture_value = ttk.Label(row, style="Hint.TLabel")
        self.texture_value.pack(side="right")
        self.texture = tk.DoubleVar(value=polaroid.PRESET["texture"])
        self.tip(ttk.Scale(side, from_=0, to=1, variable=self.texture, command=lambda v: self.on_texture()),
                 "Scratches, dust, uneven edges and paper relief. All the way left turns it off.").pack(fill="x")
        self.on_texture(preview=False)

        # The preview is placed (not packed) inside the area, so its size never pushes the window around;
        # it is re-rendered to fit whenever the area changes size.
        self.area = ttk.Frame(self, style="Stage.TFrame")
        self.area.pack(side="right", fill="both", expand=True)
        self.area.bind("<Configure>", lambda e: self.schedule_preview())
        # With no image the preview label shows its text instead: the empty-window hint, which opens the picker.
        drop = "Drop photos here\n\nor click to choose them (Ctrl+O)" if DND_FILES else "Click to choose photos (Ctrl+O)"
        self.preview = tk.Label(self.area, bd=0, highlightthickness=0, cursor="hand2", bg=STAGE, text=drop,
                                fg="#bdb3a4", font=("Segoe UI", 14), justify="center")
        self.preview.place(relx=0.5, rely=0.5, anchor="center")
        self.preview.bind("<ButtonPress-1>", self.on_press)
        self.preview.bind("<B1-Motion>", self.on_drag)
        self.preview.bind("<ButtonRelease-1>", self.on_release)
        if DND_FILES:
            for widget in (self.listbox, self.area, self.preview):
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>", lambda e: self.add_paths(self.tk.splitlist(e.data)))
        for key, action in (("<Control-o>", self.add_photos), ("<Control-s>", self.save_all)):
            self.bind(key, lambda e, a=action: a())
            self.caption.bind(key, lambda e, a=action: (a(), "break")[1])  # Text would otherwise insert a line
        self.update_idletasks()  # never shrink the window so far that the controls get cut off
        for label in (hint, self.status):  # wrap long text at the panel's width
            label.config(wraplength=side.winfo_reqwidth() - 32)
        self.minsize(side.winfo_reqwidth() + 300, side.winfo_reqheight())

    def setup_style(self):
        s = ttk.Style(self)
        s.theme_use("clam")  # the one built-in theme that takes custom colours everywhere
        s.configure(".", background=BG, foreground=INK, font=FONT, bordercolor=LINE, lightcolor=BG, darkcolor=BG,
                    troughcolor=LINE, focuscolor=ACCENT, selectbackground=ACCENT, selectforeground="white")
        s.configure("TButton", padding=(8, 4), background=FIELD, bordercolor=LINE)
        s.map("TButton", background=[("pressed", "#e6ded0"), ("active", "#efe9de")])
        s.configure("Accent.TButton", background=ACCENT, foreground="white", bordercolor=ACCENT_DARK,
                    font=("Segoe UI Semibold", 11), padding=(10, 8))
        s.map("Accent.TButton", background=[("pressed", ACCENT_DARK), ("active", ACCENT_DARK)])
        s.configure("TEntry", fieldbackground=FIELD, padding=5)
        s.configure("TCombobox", fieldbackground=FIELD, background=FIELD, arrowcolor=INK, padding=4)
        s.map("TCombobox", fieldbackground=[("readonly", FIELD)], selectbackground=[("readonly", FIELD)],
              selectforeground=[("readonly", INK)])
        self.option_add("*TCombobox*Listbox.background", FIELD)
        self.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.option_add("*TCombobox*Listbox.font", FONT)
        px = self.winfo_fpixels("1p")  # widget parts are sized in pixels, so scale them with the display
        s.configure("TCheckbutton", indicatorsize=round(11 * px), indicatormargin=(0, 0, round(5 * px), 0))
        s.configure("TCheckbutton", indicatorbackground=FIELD, indicatorforeground="white", upperbordercolor=LINE,
                    lowerbordercolor=LINE)
        s.map("TCheckbutton", background=[("active", BG)], indicatorbackground=[("selected", ACCENT)],
              upperbordercolor=[("selected", ACCENT_DARK)], lowerbordercolor=[("selected", ACCENT_DARK)])
        s.configure("TCombobox", arrowsize=round(10 * px))
        s.configure("Horizontal.TScale", background=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT, bordercolor=ACCENT_DARK,
                    troughcolor=LINE, gripcount=0, sliderlength=round(14 * px), sliderthickness=round(14 * px))
        s.map("Horizontal.TScale", background=[("active", ACCENT_DARK)])
        s.configure("TProgressbar", background=ACCENT, troughcolor=LINE, lightcolor=ACCENT, darkcolor=ACCENT, thickness=6)
        s.configure("Title.TLabel", font=("Segoe UI Semibold", 17))
        s.configure("Section.TLabel", foreground=MUTED, font=("Segoe UI Semibold", 9))
        s.configure("Hint.TLabel", foreground=MUTED, font=("Segoe UI", 9))
        s.configure("Stage.TFrame", background=STAGE)
        s.configure("TSeparator", background=LINE)

    @staticmethod
    def row(parent):
        frame = ttk.Frame(parent)
        frame.pack(fill="x")
        return frame

    @staticmethod
    def section(parent, title):
        """A small grey heading with a rule, starting a group of controls. Returns the heading row."""
        head = ttk.Frame(parent)
        head.pack(fill="x", pady=(16, 6))
        ttk.Label(head, text=title, style="Section.TLabel").pack(side="left")
        ttk.Separator(head).pack(side="left", fill="x", expand=True, padx=(8, 8), pady=(2, 0))
        return head

    def field(self, parent, label):
        """A row with a fixed-width label on the left; returns the row for the control(s)."""
        row = self.row(parent)
        row.pack_configure(pady=2)
        ttk.Label(row, text=label, width=7).pack(side="left")
        return row

    @staticmethod
    def button(parent, text, command, expand=True):
        b = ttk.Button(parent, text=text, command=command)
        b.pack(side="left", fill="x", expand=expand, padx=(4, 0) if not expand else 0)
        return b

    @staticmethod
    def tip(widget, text):
        Tip(widget, text)
        return widget

    def on_texture(self, preview=True):
        self.texture_value.config(text="off" if self.texture.get() < 0.01 else f"{self.texture.get():.0%}")
        if preview:
            self.schedule_preview(delay=120)

    def refresh_list(self):
        """Redraw the photo list with carousel numbers."""
        self.listbox.delete(0, "end")
        for i, p in enumerate(self.photos, 1):
            self.listbox.insert("end", f" {i:02d}   {p.name}")
        n = len(self.photos)
        self.count.config(text=f"{n} photo{'' if n == 1 else 's'}" if n else "")
        self.preview.config(cursor="fleur" if n else "hand2")

    def open_folder(self):
        if self.saved_to and hasattr(os, "startfile"):
            os.startfile(self.saved_to)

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
        self.refresh_list()
        if self.photos:  # keep the photo being edited selected; otherwise show the first
            self.select(self.photos.index(self.current) if self.current in self.photos else 0)

    def remove_selected(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        i = sel[0]
        p = self.photos.pop(i)
        del self.text[p]
        self.thumbs.pop(p, None)
        self.refresh_list()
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
        self.refresh_list()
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
        self.status.config(text=f"Photo {self.photos.index(p) + 1} of {len(self.photos)} · {fmt} print")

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
        if not self.photos:  # the empty preview is a big "choose photos" button
            self.add_photos()
            return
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
        self.open_btn.pack_forget()
        self.progress.config(maximum=len(self.photos), value=0)
        self.progress.pack(fill="x", pady=(2, 2), before=self.status)
        self.save_btn.state(["disabled"])
        for i, p in enumerate(self.photos, 1):
            self.status.config(text=f"Saving {i} of {len(self.photos)}: {p.name}…")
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
            self.progress.config(value=i)
        self.save_btn.state(["!disabled"])
        self.progress.pack_forget()
        self.saved_to = out
        self.status.config(text=f"Saved {saved} print{'' if saved == 1 else 's'} to {out}")
        if saved and hasattr(os, "startfile"):
            self.open_btn.pack(side="left", fill="y", padx=(6, 0))
        if failed:
            messagebox.showwarning("Some photos were skipped", "\n".join(failed))


if __name__ == "__main__":
    app = App()
    app.add_paths(sys.argv[1:])  # photos dropped onto the .exe icon, or passed on the command line
    app.mainloop()
