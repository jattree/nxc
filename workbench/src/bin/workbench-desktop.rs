#![cfg_attr(windows, windows_subsystem = "windows")]
fn main() {
    let path = std::env::current_exe()
        .expect("launcher path")
        .with_file_name(if cfg!(windows) {
            "nxc-workbench.exe"
        } else {
            "nxc-workbench"
        });
    let mut cmd = std::process::Command::new(path);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    if let Err(e) = cmd.arg("gui").args(std::env::args_os().skip(1)).spawn() {
        rfd::MessageDialog::new()
            .set_title("NXC Workbench")
            .set_description(e.to_string())
            .show();
    }
}
