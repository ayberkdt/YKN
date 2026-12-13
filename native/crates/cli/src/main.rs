#![forbid(unsafe_code)]
use std::io::{self, Read};
fn main() -> io::Result<()> {
    let Some(root) = std::env::args().nth(1) else {
        eprintln!("usage: ykn-cli WORKSPACE < request.json");
        std::process::exit(2)
    };
    let mut body = String::new();
    io::stdin()
        .take(64 * 1024 * 1024 + 1)
        .read_to_string(&mut body)?;
    let reply = ykn_service::request_untrusted(&root, &body);
    println!("{reply}");
    if let Some(code) = ykn_service::exit_code(&reply) {
        std::process::exit(code)
    }
    Ok(())
}
