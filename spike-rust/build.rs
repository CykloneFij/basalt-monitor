// Embed the house icon on Windows builds only; harmless no-op elsewhere.
fn main() {
    let os = std::env::var("CARGO_CFG_TARGET_OS").unwrap_or_default();
    if os == "windows" {
        let mut res = winres::WindowsResource::new();
        res.set_icon("icon.ico");
        if res.compile().is_err() {
            println!("cargo:warning=icon embed failed; exe ships without one");
        }
    }
}
