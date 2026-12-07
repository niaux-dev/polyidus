//! A Rust app calling the Polyidus render worker in a separate process (spike).
//! The worker is started once and kept; each request is one JSON line in, one out.
use serde_json::{json, Value};
use std::io::{BufRead, BufReader, Write};
use std::process::{Command, Stdio};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let (worker, out) = (&args[0], &args[1]);
    let mut child = Command::new("python3")
        .args([worker.as_str(), "serve"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()?;
    let mut stdin = child.stdin.take().unwrap();
    let mut stdout = BufReader::new(child.stdout.take().unwrap());
    for (n, path) in args[2..].iter().enumerate() {
        for format in ["svg", "png", "pdf"] {
            let stem = std::path::Path::new(path).file_name().unwrap().to_str().unwrap().replace(".mneme.json", "");
            let req = json!({"id": n, "path": path, "preset": "hep", "format": format,
                             "out": format!("{out}/{stem}-hep.{format}")});
            writeln!(stdin, "{req}")?;
            let mut line = String::new();
            stdout.read_line(&mut line)?;
            let resp: Value = serde_json::from_str(&line)?;
            println!("{stem}.{format}: ok={} {} ms sha256={:.12}", resp["ok"], resp["ms"], resp["sha256"].as_str().unwrap_or("-"));
        }
    }
    drop(stdin);
    child.wait()?;
    Ok(())
}
