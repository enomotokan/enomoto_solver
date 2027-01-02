//! 診断 `r`: 足す行を `ENOMOTO_MIP_FORMUP_ROWS=<ファイル>` から読む (Python で作った行を「効かなければ外れるカット」として渡す比べ用。既定の候補ではない)。
//!
//! 列の番号は根の LP の問題 (前処理の後) のもの。その問題は `ENOMOTO_MIP_FORMUP_DUMP=<ファイル>` で MPS に書き出し、標準エラーに出る見出しの 1 行
//! `n m 非零 Σ|費用|` をファイルの 1 行目に置く。走ごとに前処理が変わることがあるので、見出しが今の問題と合わなければ全部捨てる。
//! 2 行目からは 1 行に 1 本、`右辺 列:係数 列:係数 …` (Σ 係数·x ≥ 右辺)。行の正しさはここでは確かめない
use super::super::problem::MipProblem;
use super::Row;

pub(super) struct Data(Vec<Row>);

/// 問題の見出し
fn sign(p: &MipProblem) -> String {
    format!("{} {} {} {:.9e}", p.n, p.m, p.nnz, p.cost.iter().map(|c| c.abs()).sum::<f64>())
}

/// 読んだ行。見出しが合わない・読めない行があれば訳を返す
fn parse(text: &str, p: &MipProblem) -> Result<Vec<Row>, String> {
    let mut it = text.lines().filter(|l| !l.trim().is_empty());
    let (head, want) = (it.next().unwrap_or("").trim(), sign(p));
    if head != want {
        return Err(format!("the problem differs: file [{head}], here [{want}]"));
    }
    it.enumerate()
        .map(|(k, l)| {
            let bad = || format!("bad row {}", k + 1);
            let mut w = l.split_whitespace();
            let b: f64 = w.next().and_then(|v| v.parse().ok()).filter(|b: &f64| b.is_finite()).ok_or_else(bad)?;
            let mut c = w
                .map(|t| {
                    let (j, a) = t.split_once(':')?;
                    let (j, a) = (j.parse::<usize>().ok()?, a.parse::<f64>().ok()?);
                    (j < p.n && a.is_finite()).then_some((j, a))
                })
                .collect::<Option<Vec<_>>>()
                .ok_or_else(bad)?;
            c.sort_unstable_by_key(|t| t.0);
            (!c.is_empty() && c.windows(2).all(|t| t[0].0 != t[1].0)).then_some(Row { c, b }).ok_or_else(bad)
        })
        .collect()
}

impl Data {
    pub(super) fn new(p: &MipProblem) -> Option<Self> {
        if let Some(f) = env_str!("ENOMOTO_MIP_FORMUP_DUMP").filter(|f| !std::path::Path::new(f).exists()) {
            super::super::dump_mps(p, f);
            eprintln!("MIP: FORMUP r: wrote {f}, head [{}]", sign(p));
        }
        let f = env_str!("ENOMOTO_MIP_FORMUP_ROWS")?;
        match std::fs::read_to_string(f).map_err(|e| e.to_string()).and_then(|t| parse(&t, p)) {
            Ok(r) => {
                eprintln!("MIP: FORMUP r: read {} rows from {f}", r.len());
                (!r.is_empty()).then_some(Data(r))
            }
            Err(e) => {
                eprintln!("MIP: FORMUP r: all rows dropped ({e})");
                None
            }
        }
    }

    pub(super) fn rows(&self, x: &[f64]) -> Vec<Row> {
        self.0.iter().filter(|r| r.b - r.c.iter().map(|&(j, a)| a * x[j]).sum::<f64>() > 1e-6 * (1.0 + r.b.abs())).cloned().collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_only_rows_for_this_problem() {
        let p = MipProblem::from_rows(vec![0.0; 2], vec![1.0; 2], vec![1.0, -2.0], 0.0, 1.0, vec![true; 2], vec![vec![(0, 1.0), (1, 1.0)]], vec![1.0], vec![f64::INFINITY]);
        let h = sign(&p);
        let r = parse(&format!("{h}\n1.5 1:2 0:1\n\n"), &p).unwrap();
        assert_eq!(r, vec![Row { c: vec![(0, 1.0), (1, 2.0)], b: 1.5 }]);
        assert_eq!(Data(r.clone()).rows(&[0.5, 0.0]), r);
        assert!(Data(r).rows(&[1.0, 1.0]).is_empty());
        for t in ["3 1 2 3e0\n1 0:1".to_string(), format!("{h}\n1 2:1"), format!("{h}\n1 0:1 0:2"), format!("{h}\nx 0:1"), format!("{h}\n1")] {
            assert!(parse(&t, &p).is_err(), "{t}");
        }
    }
}
