"""Point-and-click version: add photos, type a caption and date for each, watch the preview, save.

Run: python gui.py
"""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageOps, ImageTk

import polaroid

PREVIEW_PX_PER_MM = 6  # small, fast render for the live preview; saving uses full size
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
        # tk scaling is 1.33 px/pt at 100% display scaling; grow the preview with the display
        self.preview_px_per_mm = round(PREVIEW_PX_PER_MM * float(self.tk.call("tk", "scaling")) / 1.333)
        self.font = polaroid.find_font()
        self.photos = []   # paths, in list order
        self.text = {}     # path -> {"caption": str, "date": str}
        self.thumbs = {}   # path -> downsized copy, so previews stay fast
        self.current = None
        self.pending = None

        side = ttk.Frame(self, padding=10)
        side.pack(side="left", fill="y")
        ttk.Button(side, text="Add photos…", command=self.add_photos).pack(fill="x")
        self.listbox = tk.Listbox(side, width=30, height=8, exportselection=False)
        self.listbox.pack(fill="both", expand=True, pady=8)
        self.listbox.bind("<<ListboxSelect>>", lambda e: self.show_selected())

        ttk.Label(side, text="Caption (Enter = new line)").pack(anchor="w")
        self.caption = tk.Text(side, width=30, height=3, wrap="word", font=("Segoe UI", 10))
        self.caption.pack(fill="x")
        ttk.Label(side, text="Date (top border)").pack(anchor="w", pady=(8, 0))
        self.date = ttk.Entry(side)
        self.date.pack(fill="x")
        ttk.Button(side, text="Use this date for all photos", command=self.date_to_all).pack(fill="x", pady=(4, 0))
        for field in (self.caption, self.date):
            field.bind("<KeyRelease>", lambda e: self.store_fields())

        ttk.Button(side, text="Save all…", command=self.save_all).pack(fill="x", pady=(16, 0))
        self.status = ttk.Label(side, text="Add photos to start.", wraplength=220)
        self.status.pack(anchor="w", pady=8)

        self.preview = ttk.Label(self, anchor="center")
        self.preview.pack(side="right", fill="both", expand=True, padx=10, pady=10)

    def add_photos(self):
        for p in map(Path, filedialog.askopenfilenames(title="Choose photos", filetypes=PHOTO_TYPES)):
            if p in self.text:
                continue
            caps = polaroid.read_captions(p.parent / "captions.txt")  # prefill if the folder has one
            self.text[p] = {"caption": caps.get(p.name.lower(), ""), "date": ""}
            self.photos.append(p)
            self.listbox.insert("end", p.name)
        if self.photos and self.current is None:
            self.listbox.selection_set(0)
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
        if self.pending:  # wait for a pause in typing before re-rendering
            self.after_cancel(self.pending)
        self.pending = self.after(250, self.render_preview)

    def date_to_all(self):
        for t in self.text.values():
            t["date"] = self.date.get()
        self.status.config(text=f"Date set on all {len(self.text)} photos.")

    def render_preview(self):
        self.pending = None
        p = self.current
        if p is None:
            return
        try:
            if p not in self.thumbs:
                with Image.open(p) as im:
                    im = ImageOps.exif_transpose(im)
                    im.thumbnail((1000, 1000))
                    self.thumbs[p] = im.convert("RGB")
            t = self.text[p]
            img = polaroid.make_polaroid(self.thumbs[p], t["caption"], t["date"], self.font,
                                         px_per_mm=self.preview_px_per_mm)
        except OSError as e:
            self.preview.config(image="")
            self.status.config(text=f"Can't open {p.name}: {e}")
            return
        self.tk_img = ImageTk.PhotoImage(img)  # keep a reference or Tk shows nothing
        self.preview.config(image=self.tk_img)
        self.status.config(text=f"{p.name} (preview is lower resolution than the saved print)")

    def save_all(self):
        if not self.photos:
            messagebox.showinfo("Nothing to save", "Add some photos first.")
            return
        out = filedialog.askdirectory(title="Save prints to…")
        if out:
            self.save_to(Path(out))

    def save_to(self, out):
        saved, failed = 0, []
        for p in self.photos:
            self.status.config(text=f"Saving {p.name}…")
            self.update_idletasks()
            t = self.text[p]
            try:
                polaroid.render_file(p, out, t["caption"], t["date"], self.font)
                saved += 1
            except OSError as e:
                failed.append(f"{p.name}: {e}")
        self.status.config(text=f"Saved {saved} print(s) to {out}")
        if failed:
            messagebox.showwarning("Some photos were skipped", "\n".join(failed))


if __name__ == "__main__":
    App().mainloop()
