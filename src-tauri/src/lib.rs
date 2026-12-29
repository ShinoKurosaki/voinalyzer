use std::net::TcpListener;
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;
use tauri::{Manager, RunEvent, State};

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

#[cfg(target_os = "windows")]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

struct EngineState {
    url: String,
    child: Mutex<Option<Child>>,
}

fn pick_local_port() -> u16 {
    if let Ok(listener) = TcpListener::bind("127.0.0.1:18765") {
        if let Ok(addr) = listener.local_addr() {
            return addr.port();
        }
    }
    TcpListener::bind("127.0.0.1:0")
        .ok()
        .and_then(|l| l.local_addr().ok())
        .map(|a| a.port())
        .unwrap_or(18765)
}

fn find_sidecar_exe() -> Option<PathBuf> {
    let exe_dir = std::env::current_exe().ok()?.parent()?.to_path_buf();
    let candidates = [
        exe_dir.join("voinalyzer-engine.exe"),
        exe_dir.join("voinalyzer-engine-x86_64-pc-windows-msvc.exe"),
        exe_dir.join("voinalyzer-engine"),
        // Dev fallback inside src-tauri/binaries
        PathBuf::from("binaries/voinalyzer-engine-x86_64-pc-windows-msvc.exe"),
        PathBuf::from("src-tauri/binaries/voinalyzer-engine-x86_64-pc-windows-msvc.exe"),
    ];
    candidates.into_iter().find(|p| p.exists())
}

fn spawn_engine(port: u16) -> Option<Child> {
    let port_str = port.to_string();

    if let Some(bin_path) = find_sidecar_exe() {
        let mut cmd = Command::new(bin_path);
        cmd.args(["--host", "127.0.0.1", "--port", &port_str]);
        #[cfg(target_os = "windows")]
        cmd.creation_flags(CREATE_NO_WINDOW);
        if let Ok(child) = cmd.spawn() {
            return Some(child);
        }
    }

    // Fallback for `tauri dev`: invoke local project virtualenv directly
    let venv_candidates = [
        PathBuf::from("../.venv/Scripts/python.exe"),
        PathBuf::from(".venv/Scripts/python.exe"),
        PathBuf::from("../.venv/bin/python"),
        PathBuf::from(".venv/bin/python"),
    ];
    for py in venv_candidates {
        if py.exists() {
            let mut cmd = Command::new(py);
            cmd.args([
                "-m",
                "voinalyzer.sidecar_main",
                "--host",
                "127.0.0.1",
                "--port",
                &port_str,
            ]);
            #[cfg(target_os = "windows")]
            cmd.creation_flags(CREATE_NO_WINDOW);
            if let Ok(child) = cmd.spawn() {
                return Some(child);
            }
        }
    }

    None
}

fn terminate_engine(child_lock: &Mutex<Option<Child>>) {
    if let Ok(mut guard) = child_lock.lock() {
        if let Some(mut child) = guard.take() {
            let pid = child.id();
            #[cfg(target_os = "windows")]
            {
                // Kill entire PyInstaller parent+child tree cleanly without console flash
                let _ = Command::new("taskkill")
                    .args(["/F", "/T", "/PID", &pid.to_string()])
                    .creation_flags(CREATE_NO_WINDOW)
                    .status();
            }
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

#[tauri::command]
fn get_engine_url(state: State<EngineState>) -> String {
    state.url.clone()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let port = pick_local_port();
    let url = format!("http://127.0.0.1:{}", port);
    let child = spawn_engine(port);

    let app = tauri::Builder::default()
        .manage(EngineState {
            url,
            child: Mutex::new(child),
        })
        .invoke_handler(tauri::generate_handler![get_engine_url])
        .build(tauri::generate_context!())
        .expect("error while building Voinalyzer desktop shell");

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            if let Some(state) = app_handle.try_state::<EngineState>() {
                terminate_engine(&state.child);
            }
        }
    });
}
