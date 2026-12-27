//! 診断 `ENOMOTO_MIP_RANKDIAG=1` (道筋は変えない。analysis/acfix_20261226 の 9 節): 強分枝の前の「擬似費用の点数の順」と「推論などの点数の順」が、
//! 強分枝で測った成果の順とどれだけ合うかを数える。退化の度合いの代わりに予測の当たりで重みを決める案 (w = max(0, τ_推論 − τ_擬似費用) / (1 − τ_擬似費用)) の見込みを見る。
//!
//! - 組: 同じノードで強分枝した候補の 2 つずつ。成果が同じ組は数えない。
//! - τ = (向きが合った組 − 逆の組) / 組の数。予測が同点の組は 0 と数える。
//! - 成果 `g`: 両側とも閉じなかった候補どうしの、子の伸びの積。
//! - 成果 `c`: 閉じた側 (打ち切り・実行不能) の数を先に比べ、同じなら閉じなかった側の伸び (両側なら積) を比べる。
//! - 予測: `pc` 擬似費用の見積もりの積、`inf` 推論の数の積、`oth` 推論・打ち切り・衝突の項の和 (退化の重み w = 1 のときの点数から擬似費用を除いたもの)。
//! - 最初の 50 組・200 組を越えたノードの終わりと、最後の値を出す。
//!
//! 注意: 強分枝するのは観測の少ない列が中心なので、擬似費用の当たりは木全体より低めに出うる。

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_RANKDIAG").is_some_and(|v| v != "0")
}

/// 予測の数 (`pc`・`inf`・`oth`)
const NP: usize = 3;

/// 1 つの成果の数え: 組の数と、予測ごとの (合った組 − 逆の組)
#[derive(Clone, Copy, Default)]
struct Tally {
    n: u64,
    s: [i64; NP],
}

#[derive(Clone, Default)]
pub(crate) struct RankDiag {
    /// このノードの (列, 強分枝の前の予測)
    pred: crate::fixhash::HashMap<usize, [f64; NP]>,
    /// このノードで強分枝した候補の (予測, 閉じた側の数, 伸び)
    ev: Vec<([f64; NP], u8, f64)>,
    now: [Tally; 2],
    /// 50 組・200 組を越えたときの値
    snap: [[Option<Tally>; 2]; 2],
    nodes: u64,
}

fn cmp(a: f64, b: f64) -> i64 {
    if (a - b).abs() <= 1e-9 * a.abs().max(b.abs()) { 0 } else if a > b { 1 } else { -1 }
}

impl RankDiag {
    /// ノードの始め: 候補の予測を控える (前のノードが途中で抜けていれば、その分を先に数える)
    pub(crate) fn begin(&mut self, pred: impl Iterator<Item = (usize, [f64; NP])>) {
        self.flush();
        self.pred.clear();
        self.pred.extend(pred);
    }

    /// 候補 `j` の強分枝の結果
    pub(crate) fn push(&mut self, j: usize, gains: [f64; 2], cut: [bool; 2]) {
        let Some(&p) = self.pred.get(&j) else { return };
        let g = |k: usize| gains[k].max(1e-6);
        let v = match (cut[0], cut[1]) {
            (true, true) => 0.0,
            (true, false) => g(1),
            (false, true) => g(0),
            _ => g(0) * g(1),
        };
        self.ev.push((p, cut[0] as u8 + cut[1] as u8, v));
    }

    fn flush(&mut self) {
        if self.ev.len() >= 2 {
            self.nodes += 1;
            for (i, a) in self.ev.iter().enumerate() {
                for b in &self.ev[..i] {
                    let g = cmp(a.2, b.2);
                    let c = if a.1 != b.1 { if a.1 > b.1 { 1 } else { -1 } } else { g };
                    for (t, o) in [(0, if a.1 == 0 && b.1 == 0 { g } else { 0 }), (1, c)] {
                        if o != 0 {
                            self.now[t].n += 1;
                            for k in 0..NP {
                                self.now[t].s[k] += o * cmp(a.0[k], b.0[k]);
                            }
                        }
                    }
                }
            }
            for (m, lim) in [50u64, 200].into_iter().enumerate() {
                for t in 0..2 {
                    if self.snap[m][t].is_none() && self.now[t].n >= lim {
                        self.snap[m][t] = Some(self.now[t]);
                    }
                }
            }
        }
        self.ev.clear();
    }

    /// 最後の行 (JSON)。値は [組の数, 合った組 − 逆の組 (pc, inf, oth)] で、スレッドをまたいで足せる
    pub(crate) fn line(&mut self, tid: usize, restarts: usize, r: f64) -> String {
        self.flush();
        let f = |t: Option<Tally>| t.map_or("null".to_string(), |t| format!("[{},{},{},{}]", t.n, t.s[0], t.s[1], t.s[2]));
        format!(
            "RANKDIAG {{\"tid\":{tid},\"restarts\":{restarts},\"nodes\":{},\"r\":{r:.4},\"g\":[{},{},{}],\"c\":[{},{},{}]}}",
            self.nodes, f(self.snap[0][0]), f(self.snap[1][0]), f(Some(self.now[0])), f(self.snap[0][1]), f(self.snap[1][1]), f(Some(self.now[1]))
        )
    }
}
