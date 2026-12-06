mod core;
mod gui;
mod mcp;
const HELP: &str = "NXC Workbench 0.1.0\n  gui [--recipe FILE] [--original FILE ...]\n  mcp  (JSON-RPC over stdio)\n  inspect --recipe FILE [--original FILE ...]\n  scan --recipe FILE --folder DIR\n  thumbnail --asset ID | export --asset ID --file NEW | preview-import --asset ID --file EDIT\n  build --output NEW.nxc --edit ID=FILE [--edit ID=FILE ...]\n  Asset and build commands take --recipe FILE and --original FILE for each required medium.\n  The same-stem .nxc is used unless --patch FILE is given.";
fn main() {
    let mut values = std::env::args().skip(1);
    let op = values.next().unwrap_or_else(|| "gui".into());
    let result = match op.as_str() {
        "--help" | "-h" | "help" => {
            println!("{HELP}");
            Ok(())
        }
        "--version" => {
            println!("{}", env!("CARGO_PKG_VERSION"));
            Ok(())
        }
        "mcp" | "--mcp" => mcp::serve(),
        _ => core::args(values).and_then(|args| {
            if op == "gui" {
                gui::launch(args)
            } else {
                core::call(&op, args).map(|v| println!("{v}"))
            }
        }),
    };
    if let Err(e) = result {
        eprintln!("{}", serde_json::json!({"error":e}));
        std::process::exit(1);
    }
}
