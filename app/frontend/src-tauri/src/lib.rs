//! Nexus desktop shell (Tauri v2).
//!
//! The Rust middle layer deliberately stays thin in this phase: it hosts the
//! webview that renders the React UI and hosts the FastAPI backend as a
//! separate process. Command handlers can be layered in on top of the
//! `invoke` bridge in later phases without changing the frontend contract.

/// Launch the Tauri application.
#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .run(tauri::generate_context!())
        .expect("error while running the Nexus desktop application");
}
