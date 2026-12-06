use serde_json::{Value, json};
use std::{
    env,
    io::Write,
    path::PathBuf,
    process::{Command, Stdio},
};

pub const OPS: &[(&str, &str)] = &[
    (
        "inspect",
        "List recipe assets, coverage, views and original media requirements",
    ),
    (
        "scan",
        "Find a complete matching original set in a local folder by size and SHA-256",
    ),
    ("thumbnail", "Read a mapped asset as RGB pixels or text"),
    ("export", "Export a mapped asset to a new local file"),
    (
        "preview-import",
        "Validate a replacement and show its changed bytes, views and preview",
    ),
    (
        "build",
        "Apply validated edits and write a new NXC and companion NXCR",
    ),
];

pub fn home() -> PathBuf {
    let binary = env::current_exe()
        .expect("executable path")
        .parent()
        .unwrap()
        .to_owned();
    #[cfg(target_os = "macos")]
    if binary.file_name().is_some_and(|name| name == "MacOS") {
        return binary.with_file_name("Resources");
    }
    binary
}

pub fn catalogue() -> Vec<PathBuf> {
    let root = home().join("catalogue");
    let mut paths: Vec<_> = walkdir::WalkDir::new(root)
        .max_depth(3)
        .into_iter()
        .flatten()
        .map(|entry| entry.into_path())
        .filter(|p| p.extension().is_some_and(|e| e == "nxcr"))
        .collect();
    paths.sort();
    paths
}

pub fn call(op: &str, mut args: Value) -> Result<Value, String> {
    if !OPS.iter().any(|x| x.0 == op) {
        return Err(format!("Unknown operation {op}"));
    }
    if !args.is_object() {
        return Err("Expected an argument object".into());
    }
    args["op"] = json!(op);
    let root = home();
    let mut cmd = if let Some(prog) = env::var_os("NXC_WORKBENCH_ENGINE") {
        Command::new(prog)
    } else {
        let worker = format!("nxc-codec{}", env::consts::EXE_SUFFIX);
        Command::new(root.join("codec").join("nxc-codec").join(worker))
    };
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    let mut child = cmd
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Could not start the packaged codec: {e}"))?;
    child
        .stdin
        .take()
        .unwrap()
        .write_all(args.to_string().as_bytes())
        .map_err(|e| e.to_string())?;
    let output = child.wait_with_output().map_err(|e| e.to_string())?;
    if !output.status.success() {
        return Err(String::from_utf8_lossy(&output.stderr).trim().to_owned());
    }
    let reply: Value = serde_json::from_slice(&output.stdout)
        .map_err(|e| format!("Invalid codec response: {e}"))?;
    if reply["ok"] == true {
        Ok(reply["result"].clone())
    } else {
        Err(reply["error"].as_str().unwrap_or("Codec failed").into())
    }
}

pub fn args(values: impl Iterator<Item = String>) -> Result<Value, String> {
    let mut args = json!({"originals":[], "edits":{}});
    let mut values = values;
    while let Some(key) = values.next() {
        let value = values.next().ok_or(format!("Missing value for {key}"))?;
        match key.as_str() {
            "--original" => args["originals"].as_array_mut().unwrap().push(json!(value)),
            "--edit" => {
                let (id, path) = value.split_once('=').ok_or("Use --edit ASSET=FILE")?;
                if args["edits"].get(id).is_some() {
                    return Err(format!("Repeated edit for {id}"));
                }
                args["edits"][id] = json!(path);
            }
            "--recipe" | "--patch" | "--folder" | "--file" | "--asset" | "--output" => {
                args[&key[2..]] = json!(value)
            }
            _ => return Err(format!("Unknown argument {key}")),
        }
    }
    Ok(args)
}
