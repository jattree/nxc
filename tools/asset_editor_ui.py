"""File-picker interface for the offline asset editor."""
import tkinter as tk
from io import BytesIO
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from asset_editor import RECIPE, Project, find_recipe
from wtss_recipe import load_json


class Editor:
    def __init__(self, root, recipe):
        self.root = root
        self.recipe = recipe
        self.project = None
        self.edits = {}
        root.title("NXC asset editor")
        frame = ttk.Frame(root, padding=16)
        frame.grid(sticky="nsew")
        self.title = ttk.Label(frame, text="Open a contributor recipe or its NXC patch.")
        self.title.grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Button(frame, text="Open recipe or patch…", command=self.open_files).grid(row=1, column=0, sticky="w", pady=8)
        self.attach = ttk.Button(frame, text="Attach originals…", command=self.attach_files, state="disabled")
        self.attach.grid(row=1, column=1, sticky="w")
        self.variant = ttk.Combobox(frame, state="readonly", width=52)
        self.variant.bind("<<ComboboxSelected>>", lambda _: self.show_variant())
        self.details = ttk.Label(frame, justify="left", wraplength=650)
        self.section = ttk.Combobox(frame, state="disabled", width=18)
        self.section.grid(row=4, column=0, sticky="ew")
        self.section.bind("<<ComboboxSelected>>", lambda _: self.select_section())
        self.export_button = ttk.Button(frame, text="Export all assets…", state="disabled", command=lambda: self.attempt(self.export_all))
        self.export_button.grid(row=1, column=2, sticky="e")
        self.choice = ttk.Combobox(frame, state="disabled", width=28)
        self.choice.grid(row=4, column=1, columnspan=2, sticky="ew")
        self.choice.bind("<<ComboboxSelected>>", lambda _: self.preview())
        self.view = ttk.Label(frame, anchor="center", padding=8)
        self.view.grid(row=5, column=0, columnspan=3, pady=8)
        self.actions = []
        for column, (label, callback) in enumerate([
                ("Export…", self.export), ("Import edit…", self.import_edit), ("Save NXC as…", self.save)]):
            button = ttk.Button(frame, text=label, command=lambda f=callback: self.attempt(f), state="disabled")
            button.grid(row=6, column=column, padx=2)
            self.actions.append(button)
        self.status = ttk.Label(frame, text="")
        self.status.grid(row=7, column=0, columnspan=3, pady=8, sticky="w")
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
        path = filedialog.askopenfilename(title="Open a contributor recipe or NXC patch",
                                          filetypes=[("Contributor files", "*.nxcr *.nxc"), ("All files", "*")])
        if not path:
            return
        path = Path(path)
        patch = path.with_suffix(".nxc") if path.suffix.lower() == ".nxcr" else path
        recipe = path if path.suffix.lower() == ".nxcr" else patch.with_suffix(".nxcr")
        if not patch.is_file():
            picked = filedialog.askopenfilename(title="Select the matching patch", filetypes=[("NXC patch", "*.nxc *.NXC")])
            if not picked:
                return
            patch = Path(picked)
        if not recipe.is_file():
            picked = filedialog.askopenfilename(title="Select the matching recipe", filetypes=[("Recipes", "*.nxcr *.json")])
            if not picked:
                return
            recipe = Path(picked)
        self.attempt(lambda: self.open_pair(patch, recipe))

    def open_pair(self, patch, recipe):
        doc = load_json(Path(recipe).read_bytes())
        originals = None
        if doc.get("recipe_id") == "nxc.wtss.ocean" or doc.get("format") != "NXCR":
            originals = filedialog.askopenfilename(title="Select the matching original", filetypes=[("Snapshot", "*.z80 *.Z80")])
            if not originals:
                return
        self.load(originals, patch, recipe)

    def attach_files(self):
        if not self.discard():
            return
        paths = filedialog.askopenfilenames(title="Select original files from one release",
                    filetypes=[("Spectrum games", "*.z80 *.sna *.tap *.tzx *.Z80 *.SNA *.TAP *.TZX"), ("All files", "*")])
        if paths:
            self.attempt(lambda: self.load(paths, self.project.input_patch, self.project.recipe_path))

    def load(self, game, patch, recipe=None):
        project = Project(game, patch, recipe or self.recipe or find_recipe(patch))
        self.project = project
        self.edits.clear()
        self.title.configure(text=project.title)
        self.root.title(f"NXC asset editor · {project.title}")
        self.status.configure(text="")
        if hasattr(project, "views"):
            self.variant_ids = list(project.views)
            labels = []
            for v in project.views.values():
                name = " + ".join(s["name"] for s in v["sets"]) or ("Original game" if v["base"] == "plain" else "Enhanced build")
                if len(v["targets"]) < len(project.recipe["targets"]):
                    name += " (" + ", ".join(v["targets"]) + ")"
                labels.append(name)
            self.variant.configure(values=labels)
            first = next((item["view"] for item in project.assets.values()), "base")
            self.variant.current(self.variant_ids.index(first) if first in self.variant_ids else 0)
            self.variant.grid(row=2, column=0, columnspan=3, sticky="ew")
            self.details.grid(row=3, column=0, columnspan=3, sticky="w", pady=8)
            self.attach.configure(state="normal")
        else:
            self.variant.grid_remove()
            self.details.grid_remove()
            self.attach.configure(state="disabled")
            self.status.configure(text="Unsupported assets · " + ", ".join(sorted(project.unavailable)) if project.unavailable else "")
        self.show_variant()

    def show_variant(self):
        project = self.project
        self.visible = list(project.assets)
        if hasattr(project, "views"):
            vid = self.variant_ids[self.variant.current()]
            self.details.configure(text=project.overview(vid))
            self.visible = [k for k in self.visible if project.for_view(project.assets[k], vid)]
        groups = list(dict.fromkeys(project.assets[k].get("group", "assets") for k in self.visible))
        self.section.configure(values=groups, state="readonly" if groups else "disabled")
        if groups:
            self.section.current(0)
        else:
            self.section.set("")
        self.select_section()
        self.export_button.configure(state="normal" if project.game and project.assets else "disabled")
        self.actions[2].configure(state="normal" if self.edits else "disabled")

    def select_section(self):
        self.ids = [key for key in self.visible if self.project.assets[key].get("group", "assets") == self.section.get()]
        self.choice.configure(values=[self.project.assets[key]["label"] for key in self.ids],
                              state="readonly" if self.ids else "disabled")
        if self.ids:
            self.choice.current(0)
        else:
            self.choice.set("")
        if self.ids and self.project.game:
            self.actions[0].configure(state="normal")
            self.preview()
        else:
            for button in self.actions[:2]:
                button.configure(state="disabled")
            self.view.configure(image="", text="")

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
            if asset.get("codec") == "nxc.nzs.backdrop-tiles@1":
                from PIL import Image
                tiles = image.height // 16
                sheet = Image.new("RGB", (128, 16 * ((tiles + 7) // 8)))
                for i in range(tiles):
                    sheet.paste(image.crop((0, i*16, 16, (i+1)*16)), ((i%8)*16, (i//8)*16))
                image = sheet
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
            self.actions[2].configure(state="normal")
            self.preview()
            self.status.configure(text=f"Imported {Path(path).name}. Save NXC to keep the edit.")

    def save(self):
        path = filedialog.asksaveasfilename(initialfile=self.project.input_patch.stem + "-edited.nxc", defaultextension=".nxc", filetypes=[("NXC patch", "*.nxc")])
        if path:
            self.project.save(self.edits, path)
            self.load(self.project.original, path, Path(path).with_suffix(".nxcr") if self.project.is_nxcr else self.project.recipe_path)
            self.status.configure(text=f"Saved and reopened {Path(path).name}")


def launch(recipe, original=None, patch=None):
    root = tk.Tk()
    editor = Editor(root, recipe)
    if original is None and patch is None and recipe is None:
        folder = Path(recipe or RECIPE).parent
        if (folder / "WTSS.z80").is_file() and (folder / "WTSS.nxc").is_file():
            original, patch = folder / "WTSS.z80", folder / "WTSS.nxc"
    if recipe and not patch:
        patch = Path(recipe).with_suffix(".nxc")
    if patch:
        editor.attempt(lambda: editor.load(original, patch, recipe))
    root.mainloop()
