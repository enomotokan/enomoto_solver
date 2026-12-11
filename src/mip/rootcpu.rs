//! 診断 `ENOMOTO_MIP_ROOTCPU_DIAG` (既定は切、analysis/rootpar2_20261211 の段 0): 根の段 (前処理の後、木に入るまで) に、
//! どのスレッドがどれだけ CPU を使ったかを数える。解き方は変えない (`/proc/self` を読むだけ)。
//! - 求解器を作ったとき ([`mark`] の `pre`) と木に入るとき (`tree`) に、プロセス全体の CPU 秒 (終わったスレッドの分も含む) と、
//!   生きているスレッドごとの CPU 秒 (名前ごとに足す) を書き出す
//! - 名前のないスレッドは、作ったスレッドの名前 (たいてい `python3`) を受け継ぐので、根の段で働く主なスレッドには名前を付けてある
//!   (`e-` で始まる名前。名前を付けても動きは変わらない)
//! - CPU 秒は `/proc/self/stat`・`/proc/self/task/*/stat` の utime + stime (時計の刻みは 100 Hz とみなす)

/// 診断が入っているか
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_ROOTCPU_DIAG").is_some()
}

/// `/proc/.../stat` の 1 行から (名前, CPU 秒) を読む
fn parse_stat(s: &str) -> Option<(String, f64)> {
    let (a, b) = (s.find('(')?, s.rfind(')')?);
    let name = s[a + 1..b].to_string();
    let f: Vec<&str> = s[b + 2..].split_whitespace().collect();
    // ')' の後の最初の欄が 3 番目 (state)。utime は 14 番目、stime は 15 番目
    let ut: f64 = f.get(11)?.parse().ok()?;
    let st: f64 = f.get(12)?.parse().ok()?;
    Some((name, (ut + st) / 100.0))
}

/// プロセス全体の CPU 秒と、生きているスレッドの名前ごとの CPU 秒 (多い順)
pub(crate) fn snapshot() -> (f64, Vec<(String, f64, usize)>) {
    let total = std::fs::read_to_string("/proc/self/stat").ok().and_then(|s| parse_stat(&s)).map_or(f64::NAN, |x| x.1);
    let mut by: std::collections::BTreeMap<String, (f64, usize)> = std::collections::BTreeMap::new();
    if let Ok(rd) = std::fs::read_dir("/proc/self/task") {
        for e in rd.flatten() {
            if let Some((n, c)) = std::fs::read_to_string(e.path().join("stat")).ok().and_then(|s| parse_stat(&s)) {
                let x = by.entry(n).or_insert((0.0, 0));
                x.0 += c;
                x.1 += 1;
            }
        }
    }
    let mut v: Vec<(String, f64, usize)> = by.into_iter().map(|(n, (c, k))| (n, c, k)).collect();
    v.sort_by(|a, b| b.1.total_cmp(&a.1));
    (total, v)
}

/// 時点 `tag` の数えを 1 行書く (`ROOTCPU: {tag} wall {..} cpu {..} threads {名前: 秒 (本数), ...}`)。`wall` は外側の求解の入口からの秒
pub(crate) fn mark(tag: &str, wall: f64) {
    let (total, v) = snapshot();
    let th: Vec<String> = v.iter().map(|(n, c, k)| format!("\"{n}\": [{c:.2}, {k}]")).collect();
    eprintln!("ROOTCPU: {tag} wall {wall:.3} cpu {total:.2} threads {{{}}}", th.join(", "));
}

#[cfg(test)]
mod tests {
    #[test]
    fn parse_stat_reads_name_and_cpu() {
        let s = "123 (e-tree w) S 1 2 3 4 5 6 7 8 9 10 250 50 0 0 20 0 1 0";
        let (n, c) = super::parse_stat(s).unwrap();
        assert_eq!(n, "e-tree w");
        assert!((c - 3.0).abs() < 1e-9);
    }
}
