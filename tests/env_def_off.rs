//! 既定が切 (`"0"`・`"off"`) の `env_def!` を「`None` でない = 入」と読む間違いを防ぐ。
//! `env_def!` は変数がないと既定の文字列をそのまま返す (`Some("0")`) ので、`.is_some()` では既定が入になる
//! (2026-12-25 に試作 `ENOMOTO_MIP_PACKALNS` で起きた。analysis/packalns_20261225/README.md)。

use std::path::{Path, PathBuf};

/// 値を比べずに返している所のうち、既定の形を決めている途中なので今は許すもの (2026-12-25、HEAD5 の判断待ち)
const PENDING: [&str; 1] = ["ENOMOTO_MIP_ALNS_ARMS"];

fn rs_files(d: &Path, out: &mut Vec<PathBuf>) {
    for e in std::fs::read_dir(d).unwrap() {
        let p = e.unwrap().path();
        if p.is_dir() {
            rs_files(&p, out);
        } else if p.extension().is_some_and(|x| x == "rs") {
            out.push(p);
        }
    }
}

/// `text` の中の、既定が切なのに直後で値を比べて (`.is_some_and(`) いない `env_def!` の変数の名前
fn bad_uses(text: &str) -> Vec<String> {
    let mut v = Vec::new();
    // 注釈の行は見ない
    let code: String = text.lines().filter(|l| !l.trim_start().starts_with("//")).collect::<Vec<_>>().join("\n");
    for part in code.split("env_def!(").skip(1) {
        let Some(end) = part.find(')') else { continue };
        let args: Vec<&str> = part[..end].split(',').map(|a| a.trim().trim_matches('"')).collect();
        if args.len() < 2 || !matches!(args[1], "0" | "off") {
            continue;
        }
        if !part[end + 1..].trim_start().starts_with(".is_some_and(") {
            v.push(args[0].to_string());
        }
    }
    v
}

#[test]
fn env_def_off_is_compared_by_value() {
    let mut files = Vec::new();
    rs_files(&Path::new(env!("CARGO_MANIFEST_DIR")).join("src"), &mut files);
    let bad: Vec<String> = files
        .iter()
        .flat_map(|f| bad_uses(&std::fs::read_to_string(f).unwrap()).into_iter().map(move |n| format!("{}: {n}", f.display())))
        .filter(|s| !PENDING.iter().any(|p| s.ends_with(p)))
        .collect();
    assert!(bad.is_empty(), "既定が切の env_def! は `.is_some_and(|v| v == \"1\")` のように値で比べる: {bad:?}");
}

#[test]
fn bad_uses_finds_the_mistake() {
    assert_eq!(bad_uses("env_def!(\"A\", \"0\").is_some()"), ["A"]);
    assert_eq!(bad_uses("env_def!(\"A\", \"off\")\n}"), ["A"]);
    assert_eq!(bad_uses("env_def!(\"A\", \"0\")\n    .is_some()"), ["A"]);
    assert!(bad_uses("env_def!(\"A\", \"0\").is_some_and(|v| v == \"1\")").is_empty());
    assert!(bad_uses("env_def!(\"A\", \"1\").is_some()").is_empty());
}
