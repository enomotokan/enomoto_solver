//! src に std の HashMap・HashSet (鍵のハッシュの種がプロセスごとの乱数) が戻っていないかを確かめる
//! (analysis/det1tfg_20261222 の 8 節)。`crate::fixhash` の型を使う。自前の BuildHasher を渡す所 (IdentityU64Hasher) と、
//! 型の引数で BuildHasher を受ける関数 (`hm_entries`) は除く。

use std::path::Path;

fn walk(dir: &Path, out: &mut Vec<String>) {
    for e in std::fs::read_dir(dir).unwrap() {
        let p = e.unwrap().path();
        if p.is_dir() {
            walk(&p, out);
        } else if p.extension().is_some_and(|x| x == "rs") && !p.ends_with("fixhash.rs") {
            let s = std::fs::read_to_string(&p).unwrap();
            for (i, ln) in s.lines().enumerate() {
                let t = ln.trim_start();
                if t.starts_with("//") || ln.contains("IdentityU64Hasher") || ln.contains("HashMap<K, V, S>") {
                    continue;
                }
                let full = ln.contains("std::collections::HashMap") || ln.contains("std::collections::HashSet");
                let used = t.starts_with("use std::collections::") && (ln.contains("HashMap") || ln.contains("HashSet"));
                if full || used {
                    out.push(format!("{}:{}: {}", p.display(), i + 1, t));
                }
            }
        }
    }
}

#[test]
fn no_std_hashmap_in_src() {
    let mut bad = Vec::new();
    walk(&Path::new(env!("CARGO_MANIFEST_DIR")).join("src"), &mut bad);
    assert!(bad.is_empty(), "std の HashMap・HashSet は crate::fixhash の型にする (種を固定し、回す順を走りごとに変えない):\n{}", bad.join("\n"));
}
