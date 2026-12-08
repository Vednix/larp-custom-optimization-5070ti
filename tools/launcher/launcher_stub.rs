#![windows_subsystem = "windows"]

//! Lightweight native Windows GUI launcher stub for Larp-Launcher.exe.
//! Pinnable directly to the Windows Taskbar, spawns no console window,
//! prefers a 64-bit Python interpreter with `blake3`, and launches larp_launcher.py.

use std::env;
use std::ffi::OsStr;
use std::os::windows::ffi::OsStrExt;
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[link(name = "user32")]
unsafe extern "system" {
    fn MessageBoxW(hwnd: isize, text: *const u16, caption: *const u16, utype: u32) -> i32;
}

fn to_wide(s: &str) -> Vec<u16> {
    OsStr::new(s).encode_wide().chain(Some(0)).collect()
}

fn show_error(title: &str, msg: &str) {
    let t = to_wide(title);
    let m = to_wide(msg);
    unsafe {
        MessageBoxW(0, m.as_ptr(), t.as_ptr(), 0x10); // MB_ICONERROR
    }
}

fn find_script(exe_dir: &Path) -> Option<PathBuf> {
    let candidates = [
        exe_dir.join("larp_launcher.py"),
        exe_dir.join("tools").join("launcher").join("larp_launcher.py"),
    ];
    candidates.into_iter().find(|p| p.is_file())
}

/// Checks if a Python command runs 64-bit Python, and optionally has `blake3` (or local blake3_deps).
fn probe_python(cmd: &str, pre_args: &[&str], require_blake3: bool) -> bool {
    let code = if require_blake3 {
        "import sys, struct, blake3; sys.exit(0 if struct.calcsize('P')==8 else 1)"
    } else {
        "import sys, struct; sys.exit(0 if struct.calcsize('P')==8 else 1)"
    };
    Command::new(cmd)
        .args(pre_args)
        .args(["-c", code])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .creation_flags(CREATE_NO_WINDOW)
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
}

/// Resolves pythonw.exe next to a working python executable when possible.
fn resolve_pythonw(cmd: &str, pre_args: &[&str]) -> Option<(String, Vec<String>)> {
    let out = Command::new(cmd)
        .args(pre_args)
        .args(["-c", "import sys; print(sys.executable)"])
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .ok()?;
    if !out.status.success() {
        return None;
    }
    let exe_str = String::from_utf8_lossy(&out.stdout).trim().to_string();
    if exe_str.is_empty() {
        return None;
    }
    let p = PathBuf::from(&exe_str);
    let pyw = p.with_file_name("pythonw.exe");
    if pyw.is_file() {
        Some((pyw.to_string_lossy().into_owned(), Vec::new()))
    } else {
        Some((exe_str, Vec::new()))
    }
}

fn find_best_python() -> Option<(String, Vec<String>)> {
    let probes: &[(&str, &[&str])] = &[
        ("py", &["-3-64"]),
        ("py", &["-3.11-64"]),
        ("py", &["-3.12-64"]),
        ("py", &["-3.13-64"]),
        ("python", &[]),
        ("py", &["-3"]),
    ];
    // Pass 1: 64-bit Python with blake3 installed
    for &(cmd, args) in probes {
        if probe_python(cmd, args, true) {
            if let Some(res) = resolve_pythonw(cmd, args) {
                return Some(res);
            }
        }
    }
    // Pass 2: any 64-bit Python
    for &(cmd, args) in probes {
        if probe_python(cmd, args, false) {
            if let Some(res) = resolve_pythonw(cmd, args) {
                return Some(res);
            }
        }
    }
    // Pass 3: fallback to pyw/pythonw directly
    for &(cmd, args) in &[("pyw", &["-3"][..]), ("pythonw", &[][..]), ("python", &[][..])] {
        if Command::new(cmd)
            .args(args)
            .arg("--version")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .creation_flags(CREATE_NO_WINDOW)
            .status()
            .map(|s| s.success())
            .unwrap_or(false)
        {
            return Some((
                cmd.to_string(),
                args.iter().map(|s| s.to_string()).collect(),
            ));
        }
    }
    None
}

fn main() {
    let exe_path = match env::current_exe() {
        Ok(p) => p,
        Err(e) => {
            show_error("LARP Launcher", &format!("Failed to locate executable: {e}"));
            return;
        }
    };
    let exe_dir = exe_path.parent().unwrap_or_else(|| Path::new("."));
    let script = match find_script(exe_dir) {
        Some(p) => p,
        None => {
            show_error(
                "LARP Launcher",
                "larp_launcher.py not found next to Larp-Launcher.exe (or in tools\\launcher\\).",
            );
            return;
        }
    };
    let (py_exe, py_args) = match find_best_python() {
        Some(v) => v,
        None => {
            show_error(
                "LARP Launcher — Python 64-bit Required",
                "Python 3.10+ (64-bit) was not found on PATH.\n\nInstall Python 64-bit from https://www.python.org/downloads/windows/ and check 'Add python.exe to PATH'.",
            );
            return;
        }
    };

    let mut cmd = Command::new(&py_exe);
    cmd.args(&py_args)
        .arg(&script)
        .arg(exe_dir)
        .current_dir(exe_dir)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    if !py_exe.to_ascii_lowercase().ends_with("pythonw.exe")
        && !py_exe.to_ascii_lowercase().ends_with("pyw.exe")
    {
        cmd.creation_flags(CREATE_NO_WINDOW);
    }

    if let Err(e) = cmd.spawn() {
        show_error("LARP Launcher", &format!("Failed to start larp_launcher.py: {e}"));
    }
}
