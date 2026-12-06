use crate::core;
use eframe::egui::{self, Color32, TextureHandle};
use serde_json::{Value, json};
use std::{
    collections::BTreeMap,
    path::PathBuf,
    sync::mpsc::{Receiver, channel},
};

struct Workbench {
    logo: TextureHandle,
    recipes: Vec<PathBuf>,
    filter: String,
    args: Value,
    info: Value,
    asset: String,
    status: String,
    pending: Option<(String, Receiver<Result<Value, String>>)>,
    texture: Option<TextureHandle>,
    text: String,
    view: String,
    edits: BTreeMap<String, PathBuf>,
    candidate: Option<PathBuf>,
    temp: tempfile::TempDir,
}
impl Workbench {
    fn start(&mut self, ctx: &egui::Context, op: &str, args: Value) {
        let (tx, rx) = channel();
        self.pending = Some((op.into(), rx));
        self.status = format!("Working · {op}");
        let op = op.to_owned();
        let wake = ctx.clone();
        std::thread::spawn(move || {
            let _ = tx.send(core::call(&op, args));
            wake.request_repaint();
        });
    }
    fn inspect(&mut self, ctx: &egui::Context) {
        self.info = Value::Null;
        self.asset.clear();
        self.view.clear();
        self.texture = None;
        self.text.clear();
        self.start(ctx, "inspect", self.args.clone());
    }
    fn request_asset(&mut self, ctx: &egui::Context) {
        self.texture = None;
        self.text.clear();
        if !self.asset.is_empty() && self.info["verified"] == true {
            let mut a = self.args.clone();
            a["asset"] = json!(self.asset);
            if let Some(p) = self.edits.get(&self.asset) {
                a["file"] = json!(p);
                self.start(ctx, "preview-import", a);
            } else {
                self.start(ctx, "thumbnail", a);
            }
        }
    }
    fn image(&mut self, ctx: &egui::Context, v: &Value) {
        self.text = v["text"].as_str().unwrap_or("").into();
        self.texture = None;
        if let Some(hex) = v["rgb"].as_str() {
            let size = [
                v["width"].as_u64().unwrap_or(0) as usize,
                v["height"].as_u64().unwrap_or(0) as usize,
            ];
            let bytes: Vec<_> = hex
                .as_bytes()
                .chunks_exact(2)
                .filter_map(|p| u8::from_str_radix(std::str::from_utf8(p).ok()?, 16).ok())
                .collect();
            if size[0] * size[1] * 3 == bytes.len() && !bytes.is_empty() {
                self.texture = Some(ctx.load_texture(
                    "asset",
                    egui::ColorImage::from_rgb(size, &bytes),
                    egui::TextureOptions::NEAREST,
                ));
            }
        }
    }
    fn poll(&mut self, ctx: &egui::Context) {
        let Some((op, rx)) = &self.pending else {
            return;
        };
        let Ok(result) = rx.try_recv() else { return };
        let op = op.clone();
        self.pending = None;
        let v = match result {
            Ok(v) => v,
            Err(e) => {
                self.status = e;
                self.candidate = None;
                return;
            }
        };
        self.status = String::new();
        match op.as_str() {
            "inspect" => {
                self.info = v;
                if let Some(item) = self.info["assets"].as_array().and_then(|a| a.first()) {
                    self.asset = item["id"].as_str().unwrap_or("").into();
                }
                self.request_asset(ctx);
            }
            "scan" => {
                if let Some(first) = v["matches"].as_array().and_then(|a| a.first()) {
                    self.args["originals"] = first["originals"].clone();
                    self.inspect(ctx);
                } else {
                    self.status = "No complete matching media set found in that folder.".into();
                }
            }
            "thumbnail" => self.image(ctx, &v),
            "preview-import" => {
                if let Some(file) = self.candidate.take() {
                    self.edits.insert(self.asset.clone(), file);
                }
                self.image(ctx, &v["preview"]);
                let views = v["views"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .filter_map(Value::as_str)
                    .collect::<Vec<_>>()
                    .join(", ");
                self.status = format!(
                    "{} of {} storage bytes changed · views: {}",
                    v["changed_bytes"], v["storage_bytes"], views
                );
            }
            "export" => self.status = format!("Exported {}", v["file"].as_str().unwrap_or("")),
            "build" => {
                self.status = format!(
                    "Saved {} and its companion recipe.",
                    v["patch"].as_str().unwrap_or("")
                )
            }
            _ => {}
        }
    }
    fn open(&mut self, ctx: &egui::Context, path: PathBuf) {
        if !self.edits.is_empty()
            && rfd::MessageDialog::new()
                .set_title("Switch recipe?")
                .set_description("Discard staged edits and open another recipe?")
                .set_buttons(rfd::MessageButtons::YesNo)
                .show()
                != rfd::MessageDialogResult::Yes
        {
            return;
        }
        self.args = json!({"recipe":path,"originals":[]});
        self.edits.clear();
        self.inspect(ctx);
    }
    fn controls(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        if ui.button("Open recipe…").clicked() {
            if let Some(p) = rfd::FileDialog::new()
                .add_filter("NXCR", &["nxcr"])
                .pick_file()
            {
                self.open(ctx, p);
            }
        }
        if self.args["recipe"].is_null() {
            return;
        }
        if ui.button("Find originals in folder…").clicked() {
            if let Some(folder) = rfd::FileDialog::new().pick_folder() {
                let mut a = self.args.clone();
                a["folder"] = json!(folder);
                self.start(ctx, "scan", a);
            }
        }
    }
    fn assets(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        ui.heading(self.info["title"].as_str().unwrap_or("Select a recipe"));
        if self.info.is_null() {
            return;
        }
        if self.info["verified"] != true {
            ui.label("Find your original media to preview, export and build.");
            ui.collapsing("Accepted original media", |ui| {
                for t in self.info["targets"]
                    .as_object()
                    .into_iter()
                    .flatten()
                    .map(|(_, v)| v)
                {
                    for file in t["files"].as_array().into_iter().flatten() {
                        ui.label(file["name"].as_str().unwrap_or(""));
                    }
                    ui.separator();
                }
            });
        }
        let views = self.info["views"].as_object().unwrap();
        egui::ComboBox::from_label("View")
            .selected_text(if self.view.is_empty() {
                "All views"
            } else {
                &self.view
            })
            .show_ui(ui, |ui| {
                ui.selectable_value(&mut self.view, String::new(), "All views");
                for k in views.keys() {
                    ui.selectable_value(&mut self.view, k.clone(), k);
                }
            });
        if let Some(v) = views.get(&self.view) {
            ui.collapsing("Mapping coverage", |ui| {
                for (cat, status) in v["coverage"].as_object().into_iter().flatten() {
                    ui.label(format!("{cat} · {}", status.as_str().unwrap_or("")));
                }
            });
        }
        let assets = self.info["assets"].as_array().unwrap();
        let active = views.get(&self.view).and_then(|v| v["sets"].as_array());
        let items: Vec<_> = assets
            .iter()
            .filter(|a| {
                self.view.is_empty()
                    || a["view"] == self.view
                    || active.is_some_and(|sets| {
                        a["owner"].is_number() && sets.iter().any(|s| s["stream"] == a["owner"])
                    })
            })
            .collect();
        if items.is_empty() {
            ui.label("This view has no mapped assets available.");
            return;
        }
        let mut chosen = self.asset.clone();
        if !items.iter().any(|a| a["id"] == chosen) {
            chosen = items[0]["id"].as_str().unwrap().into();
        }
        egui::ComboBox::from_id_salt("assets")
            .width(320.)
            .selected_text(
                items
                    .iter()
                    .find(|a| a["id"] == chosen)
                    .and_then(|a| a["label"].as_str())
                    .unwrap_or("Choose asset"),
            )
            .show_ui(ui, |ui| {
                for a in &items {
                    ui.selectable_value(
                        &mut chosen,
                        a["id"].as_str().unwrap().into(),
                        a["label"].as_str().unwrap(),
                    );
                }
            });
        let meta = (*items.iter().find(|a| a["id"] == chosen).unwrap()).clone();
        if chosen != self.asset {
            self.asset = chosen;
            self.request_asset(ctx);
            return;
        }
        ui.label(format!(
            "{}   ·   {}   ·   {}",
            meta["kind"].as_str().unwrap(),
            self.asset,
            meta["access"].as_str().unwrap()
        ));
        ui.separator();
        let verified = self.info["verified"] == true && meta["supported"] == true;
        ui.horizontal_wrapped(|ui| {
            if ui
                .add_enabled(verified, egui::Button::new("Export original asset…"))
                .clicked()
            {
                if let Some(path) = rfd::FileDialog::new()
                    .set_file_name(meta["file"].as_str().unwrap())
                    .save_file()
                {
                    let mut a = self.args.clone();
                    a["asset"] = json!(self.asset);
                    a["file"] = json!(path);
                    self.start(ctx, "export", a);
                }
            }
            if ui
                .add_enabled(
                    verified && meta["access"] == "editable",
                    egui::Button::new("Import edit…"),
                )
                .clicked()
            {
                if let Some(path) = rfd::FileDialog::new().pick_file() {
                    match tempfile::NamedTempFile::new_in(self.temp.path())
                        .and_then(|f| f.keep().map_err(|e| e.error))
                    {
                        Ok((_, copy)) => match std::fs::copy(path, &copy) {
                            Ok(_) => {
                                let mut a = self.args.clone();
                                a["asset"] = json!(self.asset);
                                a["file"] = json!(copy);
                                self.candidate = Some(copy);
                                self.start(ctx, "preview-import", a);
                            }
                            Err(e) => self.status = e.to_string(),
                        },
                        Err(e) => self.status = e.to_string(),
                    }
                }
            }
            if ui
                .add_enabled(
                    self.edits.contains_key(&self.asset),
                    egui::Button::new("Discard edit"),
                )
                .clicked()
            {
                self.edits.remove(&self.asset);
                self.request_asset(ctx);
            }
        });
        if let Some(tex) = &self.texture {
            let size = tex.size_vec2();
            let scale = (ui.available_width() / size.x)
                .min((ui.available_height() - 18.) / size.y)
                .clamp(0.1, 5.);
            ui.image((tex.id(), size * scale));
        } else if !self.text.is_empty() {
            egui::ScrollArea::vertical().show(ui, |ui| {
                ui.monospace(&self.text);
            });
        }
    }
}
impl eframe::App for Workbench {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        self.poll(ctx);
        let idle = self.pending.is_none();
        egui::TopBottomPanel::top("top").show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.image((self.logo.id(), egui::vec2(52., 35.)));
                ui.heading(
                    egui::RichText::new("NXC Workbench").color(Color32::from_rgb(201, 239, 83)),
                );
                ui.add_enabled_ui(idle, |ui| {
                    ui.horizontal(|ui| self.controls(ui, ctx));
                });
            });
        });
        egui::TopBottomPanel::bottom("status").show(ctx, |ui| {
            ui.horizontal_wrapped(|ui| {
                let n = self.edits.len();
                if ui
                    .add_enabled(
                        idle && n > 0,
                        egui::Button::new(format!("Build NXC… ({n} staged)")),
                    )
                    .clicked()
                {
                    if let Some(path) = rfd::FileDialog::new()
                        .set_file_name("My patch.nxc")
                        .save_file()
                    {
                        let mut a = self.args.clone();
                        a["edits"] = json!(self.edits);
                        a["output"] = json!(path);
                        self.start(ctx, "build", a);
                    }
                }
                ui.label(&self.status);
                if !idle {
                    ui.spinner();
                }
            });
        });
        egui::SidePanel::left("games")
            .default_width(235.)
            .resizable(true)
            .show(ctx, |ui| {
                ui.heading("Games");
                ui.add(egui::TextEdit::singleline(&mut self.filter).hint_text("Filter titles"));
                let filter = self.filter.to_lowercase();
                let mut selected = None;
                egui::ScrollArea::vertical().show(ui, |ui| {
                    for p in &self.recipes {
                        let stem = p.file_stem().unwrap().to_string_lossy();
                        let title = if stem == "WTSS" {
                            "Where Time Stood Still"
                        } else {
                            stem.split(" (").next().unwrap_or(&stem)
                        };
                        if (title.to_lowercase().contains(&filter)
                            || stem.to_lowercase().contains(&filter))
                            && ui
                                .add_enabled(
                                    idle,
                                    egui::SelectableLabel::new(
                                        self.args["recipe"].as_str() == p.to_str(),
                                        title,
                                    ),
                                )
                                .on_hover_text(stem.as_ref())
                                .clicked()
                        {
                            selected = Some(p.clone());
                        }
                    }
                });
                if let Some(p) = selected {
                    self.open(ctx, p);
                }
            });
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.add_enabled_ui(idle, |ui| self.assets(ui, ctx));
        });
    }
}
pub fn launch(mut args: Value) -> Result<(), String> {
    let recipes = core::catalogue();
    if args["recipe"].is_null() {
        if let Some(p) = recipes
            .iter()
            .find(|p| p.to_string_lossy().contains("New Zealand Story"))
        {
            args["recipe"] = json!(p);
        }
    }
    let temp = tempfile::tempdir().map_err(|e| e.to_string())?;
    let options = eframe::NativeOptions {
        #[cfg(windows)]
        renderer: eframe::Renderer::Wgpu,
        #[cfg(windows)]
        wgpu_options: {
            let mut setup = eframe::egui_wgpu::WgpuSetupCreateNew::default();
            setup.instance_descriptor.backends = wgpu::Backends::DX12;
            eframe::egui_wgpu::WgpuConfiguration {
                wgpu_setup: setup.into(),
                ..Default::default()
            }
        },
        viewport: egui::ViewportBuilder::default().with_inner_size([1030., 695.]),
        ..Default::default()
    };
    eframe::run_native(
        "NXC Workbench",
        options,
        Box::new(move |cc| {
            let mut palette = egui::Visuals::dark();
            palette.panel_fill = Color32::from_rgb(22, 28, 22);
            palette.override_text_color = Some(Color32::from_rgb(251, 250, 220));
            palette.selection.bg_fill = Color32::from_rgb(62, 85, 46);
            cc.egui_ctx.set_visuals(palette);
            let logo = cc.egui_ctx.load_texture(
                "Fogjaw",
                egui::ColorImage::from_rgba_unmultiplied([52, 35], include_bytes!("fogjaw.rgba")),
                egui::TextureOptions::NEAREST,
            );
            let mut app = Workbench {
                logo,
                recipes,
                filter: String::new(),
                args,
                info: Value::Null,
                asset: String::new(),
                view: String::new(),
                status: String::new(),
                pending: None,
                texture: None,
                text: String::new(),
                edits: BTreeMap::new(),
                candidate: None,
                temp,
            };
            if !app.args["recipe"].is_null() {
                app.inspect(&cc.egui_ctx);
            }
            Ok(Box::new(app))
        }),
    )
    .map_err(|e| e.to_string())
}
