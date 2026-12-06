"""Point-and-click version: add photos, type a caption and date for each, watch the preview, save.

Run: python gui.py
"""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageOps, ImageTk

import polaroid

MAX_PREVIEW_PX_PER_MM = 12  # preview never renders bigger than this (~1300 px wide) so typing stays snappy
PHOTO_TYPES = [("Photos", " ".join(f"*{e}" for e in sorted(polaroid.EXTS))), ("All files", "*.*")]

try:  # crisp text on scaled Windows displays instead of a blurry stretched window
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except (AttributeError, OSError):
    pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Instant Film Maker")
        self.geometry(f"{int(self.winfo_screenwidth() * 0.8)}x{int(self.winfo_screenheight() * 0.8)}")
        self.font = polaroid.find_font()
        self.photos = []   # paths, in list order
        self.text = {}     # path -> {"caption": str, "date": str}
        self.thumbs = {}   # path -> downsized copy, so previews stay fast
        self.current = None
        self.pending = None

        side = ttk.Frame(self, padding=10)
        side.pack(side="left", fill="y")
        row = ttk.Frame(side)
        row.pack(fill="x")
        ttk.Button(row, text="Add photos…", command=self.add_photos).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Remove photo", command=self.remove_selected).pack(side="left", fill="x", expand=True)
        self.listbox = tk.Listbox(side, width=30, height=8, exportselection=False)
        self.listbox.pack(fill="both", expand=True, pady=8)
        self.listbox.bind("<<ListboxSelect>>", lambda e: self.show_selected())
        self.listbox.bind("<Delete>", lambda e: self.remove_selected())

        ttk.Label(side, text="Caption (Enter = new line)").pack(anchor="w")
        self.caption = tk.Text(side, width=30, height=3, wrap="word", font=("Segoe UI", 10))
        self.caption.pack(fill="x")
        ttk.Label(side, text="Date (top border)").pack(anchor="w", pady=(8, 0))
        self.date = ttk.Entry(side)
        self.date.pack(fill="x")
        ttk.Button(side, text="Use this date for all photos", command=self.date_to_all).pack(fill="x", pady=(4, 0))
        for field in (self.caption, self.date):
            field.bind("<KeyRelease>", lambda e: self.store_fields())

        ttk.Label(side, text="Colour (all photos)").pack(anchor="w", pady=(8, 0))
        self.saturation = ttk.Combobox(side, state="readonly", values=list(polaroid.SATURATION_PRESETS))
        self.saturation.set("film")
        self.saturation.pack(fill="x")
        self.saturation.bind("<<ComboboxSelected>>", lambda e: self.render_preview())

        ttk.Button(side, text="Save all…", command=self.save_all).pack(fill="x", pady=(16, 0))
        self.status = ttk.Label(side, text="Add photos to start.", wraplength=260)
        self.status.pack(anchor="w", pady=8)

        # The preview is placed (not packed) inside the area, so its size never pushes the window around;
        # it is re-rendered to fit whenever the area changes size.
        self.area = ttk.Frame(self)
        self.area.pack(side="right", fill="both", expand=True, padx=10, pady=10)
        self.area.bind("<Configure>", lambda e: self.schedule_preview())
        self.preview = ttk.Label(self.area)
        self.preview.place(relx=0.5, rely=0.5, anchor="center")
        self.update_idletasks()  # never shrink the window so far that the controls get cut off
        self.minsize(side.winfo_reqwidth() + 300, side.winfo_reqheight())

    def add_photos(self):
        for p in map(Path, filedialog.askopenfilenames(title="Choose photos", filetypes=PHOTO_TYPES)):
            if p in self.text:
                continue
            caps = polaroid.read_captions(p.parent / "captions.txt")  # prefill if the folder has one
            self.text[p] = {"caption": caps.get(p.name.lower(), ""), "date": ""}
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
        self.render_preview()

    def store_fields(self):
        if self.current is None:
            return
        self.text[self.current] = {"caption": self.caption.get("1.0", "end-1c"), "date": self.date.get()}
        self.schedule_preview()

    def schedule_preview(self):
        if self.pending:  # wait for a pause in typing or resizing before re-rendering
            self.after_cancel(self.pending)
        self.pending = self.after(250, self.render_preview)

    def date_to_all(self):
        for t in self.text.values():
            t["date"] = self.date.get()
        self.status.config(text=f"Date set on all {len(self.text)} photos.")

    def preset(self):
        return dict(polaroid.PRESET, saturation=polaroid.SATURATION_PRESETS[self.saturation.get()])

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
        thumb = self.thumbs[p]
        # pick the biggest print size that fits the space the window gives the preview
        fw, fh = polaroid.FORMATS[polaroid.pick_format(*thumb.size)][:2]
        fit = min(self.area.winfo_width() / fw, self.area.winfo_height() / fh)
        t = self.text[p]
        img = polaroid.make_polaroid(thumb, t["caption"], t["date"], self.font, self.preset(),
                                     px_per_mm=max(2, min(MAX_PREVIEW_PX_PER_MM, int(fit))))
        self.tk_img = ImageTk.PhotoImage(img)  # keep a reference or Tk shows nothing
        self.preview.config(image=self.tk_img)
        self.status.config(text=f"Showing {p.name}")

    def save_all(self):
        if not self.photos:
            messagebox.showinfo("Nothing to save", "Add some photos first.")
            return
        out = filedialog.askdirectory(title="Save prints to…")
        if out:
            self.save_to(Path(out))

    def save_to(self, out):
        saved, failed = 0, []
        preset = self.preset()
        for p in self.photos:
            self.status.config(text=f"Saving {p.name}…")
            self.update_idletasks()
            t = self.text[p]
            try:
                polaroid.render_file(p, out, t["caption"], t["date"], self.font, preset)
                saved += 1
            except OSError as e:
                failed.append(f"{p.name}: {e}")
        self.status.config(text=f"Saved {saved} print(s) to {out}")
        if failed:
            messagebox.showwarning("Some photos were skipped", "\n".join(failed))


if __name__ == "__main__":
    App().mainloop()
