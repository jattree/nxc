"""File-picker interface for the offline asset editor."""
from io import BytesIO
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from asset_editor import Project, RECIPE, find_recipe


class Editor:
    def __init__(self, root, recipe):
        self.root = root
        self.recipe = recipe
        self.project = None
        self.edits = {}
        root.title("NXC asset editor")
        frame = ttk.Frame(root, padding=16)
        frame.grid(sticky="nsew")
        self.title = ttk.Label(frame, text="Open an original game and its NXC patch.")
        self.title.grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Button(frame, text="Open game and patch…", command=self.open_files).grid(row=1, column=0, sticky="w", pady=8)
        self.section = ttk.Combobox(frame, state="disabled", width=18)
        self.section.grid(row=2, column=0, sticky="ew")
        self.section.bind("<<ComboboxSelected>>", lambda _: self.select_section())
        self.export_button = ttk.Button(frame, text="Export all…", state="disabled", command=lambda: self.attempt(self.export_all))
        self.export_button.grid(row=1, column=2, sticky="e")
        self.choice = ttk.Combobox(frame, state="disabled", width=28)
        self.choice.grid(row=2, column=1, columnspan=2, sticky="ew")
        self.choice.bind("<<ComboboxSelected>>", lambda _: self.preview())
        self.view = ttk.Label(frame, anchor="center", padding=8)
        self.view.grid(row=3, column=0, columnspan=3, pady=8)
        self.actions = []
        for column, (label, callback) in enumerate([
                ("Export…", self.export), ("Import edit…", self.import_edit), ("Save NXC as…", self.save)]):
            button = ttk.Button(frame, text=label, command=lambda f=callback: self.attempt(f), state="disabled")
            button.grid(row=4, column=column, padx=2)
            self.actions.append(button)
        self.status = ttk.Label(frame, text="")
        self.status.grid(row=5, column=0, columnspan=3, pady=8, sticky="w")
        root.protocol("WM_DELETE_WINDOW", lambda: root.destroy() if self.discard() else None)

    def attempt(self, fn):
        try:
            fn()
        except (ValueError, OSError) as exc:
            messagebox.showerror("NXC asset editor", str(exc), parent=self.root)

    def discard(self):
        return not self.edits or messagebox.askyesno("Unsaved edits", "Discard the imported edits?", parent=self.root)

    def open_files(self):
        if not self.discard():
            return
        game = filedialog.askopenfilename(title="Open the original Ocean 128K snapshot", filetypes=[("Spectrum snapshot", "*.z80 *.Z80")])
        if game:
            patch = filedialog.askopenfilename(title="Open its NXC patch", filetypes=[("NXC patch", "*.nxc *.NXC")])
            if patch:
                recipe = self.recipe
                if not recipe and not Path(patch).with_suffix(".nxcr").is_file():
                    recipe = filedialog.askopenfilename(title="Select the matching contributor recipe",
                                                       filetypes=[("Contributor recipe", "*.nxcr *.json")])
                    if not recipe:
                        return
                self.attempt(lambda: self.load(game, patch, recipe))

    def load(self, game, patch, recipe=None):
        self.project = Project(game, patch, recipe or self.recipe or find_recipe(patch))
        self.edits.clear()
        groups = list(dict.fromkeys(a.get("group", "assets") for a in self.project.assets.values()))
        self.section.configure(values=groups, state="readonly")
        self.section.current(0)
        self.select_section()
        self.export_button.configure(state="normal")
        self.title.configure(text=f'{self.project.title} · {Path(patch).name}')
        for button in self.actions:
            button.configure(state="normal")
        self.status.configure(text="Unsupported assets: " + ", ".join(sorted(self.project.unavailable)) if self.project.unavailable else "")
        self.preview()

    def select_section(self):
        self.ids = [key for key, asset in self.project.assets.items()
                    if asset.get("group", "assets") == self.section.get()]
        self.choice.configure(values=[self.project.assets[key]["label"] for key in self.ids], state="readonly")
        self.choice.current(0)
        self.preview()

    def export_all(self):
        folder = filedialog.askdirectory(title="Choose an empty folder for all editable assets")
        if folder:
            self.project.export_all(folder, self.edits)
            self.status.configure(text=f"Exported {len(self.project.assets)} assets to {folder}")

    def selection(self):
        key = self.ids[self.choice.current()]
        return key, self.project.assets[key]

    def preview(self):
        key, asset = self.selection()
        self.actions[1].configure(state="disabled" if asset.get("access") == "preview" else "normal")
        data = self.edits.get(key, self.project.asset_bytes(asset))
        if asset["type"] in ("text", "table", "dialogue", "map"):
            lines = self.project.text(asset, data).splitlines()
            self.view.configure(image="", text="\n".join(line[:80] for line in lines[:8]))
        else:
            image = self.project.image(asset, data)
            pixels = BytesIO()
            image.convert("RGB").save(pixels, format="PPM")
            self.photo = tk.PhotoImage(data=pixels.getvalue(), format="PPM")
            factor = max(1, min(6, 600 // image.width, 320 // image.height))
            if image.width > 600 or image.height > 320:
                scale = max((image.width + 599) // 600, (image.height + 319) // 320)
                self.photo = self.photo.subsample(scale)
            else:
                self.photo = self.photo.zoom(factor)
            self.view.configure(image=self.photo, text="")

    def filetype(self):
        kind = self.selection()[1]["type"]
        return {"text": ("Text", "*.txt"), "table": ("CSV table", "*.csv"), "map": ("CSV map", "*.csv"), "dialogue": ("Text", "*.txt")}.get(kind, ("PNG image", "*.png"))

    def export(self):
        key, _ = self.selection()
        ext = self.filetype()[1][1:]
        path = filedialog.asksaveasfilename(initialfile=self.project.assets[key].get("file", key + ext), defaultextension=ext, filetypes=[self.filetype()])
        if path:
            self.project.export(key, path, self.edits.get(key))
            self.status.configure(text=f"Exported {Path(path).name}")

    def import_edit(self):
        key, _ = self.selection()
        path = filedialog.askopenfilename(filetypes=[self.filetype()])
        if path:
            self.edits[key] = self.project.read_edit(key, path)
            self.preview()
            self.status.configure(text=f"Imported {Path(path).name}. Save NXC to keep the edit.")

    def save(self):
        path = filedialog.asksaveasfilename(initialfile="WTSS-edited.nxc", defaultextension=".nxc", filetypes=[("NXC patch", "*.nxc")])
        if path:
            self.project.save(self.edits, path)
            self.load(self.project.original, path, None if self.project.is_nxcr else self.project.recipe_path)
            self.status.configure(text=f"Saved and reopened {Path(path).name}")


def launch(recipe, original=None, patch=None):
    root = tk.Tk()
    editor = Editor(root, recipe)
    if original is None and patch is None:
        folder = Path(recipe or RECIPE).parent
        if (folder / "WTSS.z80").is_file() and (folder / "WTSS.nxc").is_file():
            original, patch = folder / "WTSS.z80", folder / "WTSS.nxc"
    if original and patch:
        editor.attempt(lambda: editor.load(original, patch))
    root.mainloop()
