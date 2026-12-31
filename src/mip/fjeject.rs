//! 試作 `ENOMOTO_MIP_FJ_EJECT=1` (既定は切。analysis/fjeject_20261231、利用者の承認 2026-12-31): FJ2 ([`super::fj`]) が局所最適 (良い変数がない) に
//! 着いたとき、違反行から「クリークの表をたどる手」を試す。1 つの文字を立てるとぶつかる文字をまとめて下ろし、それで悪くなった行を同じ手で直していく
//! ([`super::localmip::ejmove::Ej::chain`]。数え上げは analysis/chaincnt_20261231 の腕 `f2`)。点数は FJ と同じ重み付きの違反量の減りで、正のときだけ当てる。
//!
//! - **呼ぶ量**: 局所最適から次の局所最適までを 1 区切りとし、違反行の数の最少の更新 (解が出た後は最良の解の更新の回数) ÷ 手間を、この手を試した区切りと
//!   試さなかった区切り (重みを上げて跳ぶだけ) で比べる。この手に使ってよい手間は「ほかの手間 × min(1, 成果 ÷ 手間 の比)」まで。回数や段数の上限は置かない。
//!   区切りの前後の差で数えないのは、重みを上げた後の揺れ戻りまで成果に見えるから。比べは表ができてから始める (最初の急な減りは比べに入れない)
//! - **手間**: 探しに触った非零は秒にそろえて ([`UNIT`]) FJ の手間に足す。止める条件・手間の時計はそのまま効く
//! - **表**: 問題ごとに 1 つ ([`Cache`])。FJ がその問題に使った手間が、表を作る手間 ([`BUILD`] × 非零) を越えてから作り、作った手間もこの手の側に数える

use super::clique::CliqueGraph;
use super::localmip::{ejmove::Ej, ChainView};
use super::problem::MipProblem;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, OnceLock};

pub(crate) fn on() -> bool {
    env_def!("ENOMOTO_MIP_FJ_EJECT", "0").is_some_and(|v| v == "1")
}

/// 探しの 1 手間 (触った非零 1 つ) の秒 ÷ FJ の跳びの 1 手間の秒、表を作る非零 1 つの秒 ÷ FJ の跳びの 1 手間の秒 (実測、README の 2 節)
const UNIT: f64 = 5.0;
const BUILD: f64 = 8.0;

/// [`MipProblem`] に付ける表の置き場所。写しには引き継がない (写した後に行が変わりうる)
#[derive(Default)]
pub(crate) struct Cache {
    /// この問題の FJ が使った手間 (表を作るまで)
    seen: AtomicU64,
    tab: OnceLock<Table>,
}

impl std::fmt::Debug for Cache {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("Cache")
    }
}

impl Clone for Cache {
    fn clone(&self) -> Self {
        Self::default()
    }
}

struct Table {
    size: (usize, usize),
    /// 0-1 列がなければ `None` (1 列ずつの連鎖になる)
    g: Option<Arc<CliqueGraph>>,
    bin: Arc<Vec<bool>>,
}

/// FJ2 の 1 回の呼び出しの間の状態
pub(super) struct Eject<'a> {
    p: &'a MipProblem,
    nnz: u64,
    ej: Option<Ej>,
    /// この手の側の手間 (FJ の単位)
    own: u64,
    /// 最後に `seen` に足した所
    mark: u64,
    /// 今の区切り: (この手を試したか, 始めの手間)
    cur: Option<(bool, u64)>,
    /// 表ができてからの (違反行の最少, 最良の解の更新の回数)
    best: Option<(usize, u64)>,
    /// 区切りの (最少の更新の量, 手間): 試さなかった・試した
    gain: [(f64, f64); 2],
    pub tries: u64,
    pub ok: u64,
    secs: f64,
    build: f64,
    raw: u64,
}

impl<'a> Eject<'a> {
    pub fn new(p: &'a MipProblem, nnz: u64) -> Self {
        Eject { p, nnz, ej: None, own: 0, mark: 0, cur: None, best: None, gain: [(0.0, 0.0); 2], tries: 0, ok: 0, secs: 0.0, build: 0.0, raw: 0 }
    }

    /// 局所最適に着いた (違反行の数のここまでの最少 `least`、最良の解の更新 `sols` 回、FJ の手間 `effort`)。区切りを閉じ、この手を試してよければ
    /// その手間の上限を返す
    pub fn local(&mut self, viol: usize, least: usize, sols: u64, effort: u64) -> Option<u64> {
        if self.ej.is_some() {
            if let (Some((k, e0)), Some((l0, s0))) = (self.cur.take(), self.best) {
                if least == 0 && l0 > 0 {
                    // 解が出た: 成果の単位が変わるので比べ直す
                    self.gain = [(0.0, 0.0); 2];
                } else {
                    let g = &mut self.gain[usize::from(k)];
                    g.0 += (l0 - least) as f64 + (sols - s0) as f64;
                    g.1 += (effort - e0) as f64;
                }
            }
            self.best = Some((least, sols));
            self.cur = Some((false, effort));
        }
        if viol == 0 {
            return None;
        }
        let [b, a] = self.gain;
        let share = if a.1 == 0.0 || b.1 == 0.0 { 1.0 } else { ((a.0 + 1.0) / a.1 / ((b.0 + 1.0) / b.1)).min(1.0) };
        let lim = ((effort - self.own) as f64 * share) as u64;
        (self.own < lim).then_some(lim)
    }

    /// 表を用意する。まだ見合わないか、表がなければ偽。作った手間 (FJ の単位) を `add` に足す
    fn ready(&mut self, effort: u64, add: &mut u64, halt: &dyn Fn() -> bool) -> bool {
        if self.ej.is_some() {
            return true;
        }
        let c = &self.p.fj_eject;
        if c.tab.get().is_none() {
            let cost = (BUILD * self.nnz as f64) as u64;
            let seen = c.seen.fetch_add(effort - self.mark, Ordering::Relaxed) + effort - self.mark;
            self.mark = effort;
            if seen < cost {
                return false;
            }
            let p = self.p;
            let t0 = std::time::Instant::now();
            let bin: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0).collect();
            let g = if bin.iter().any(|&b| b) {
                let Some(g) = CliqueGraph::build_with_stop(p.n, &p.rows, &p.row_lo, &p.row_up, &bin, &p.col_lo, &p.col_up, &p.conflict_edges, halt) else { return false };
                Some(Arc::new(g))
            } else {
                None
            };
            let _ = c.tab.set(Table { size: (p.n, p.m), g, bin: Arc::new(bin) });
            self.build = t0.elapsed().as_secs_f64();
            *add += cost;
        }
        let t = c.tab.get().unwrap();
        let same = t.size == (self.p.n, self.p.m);
        let bin = if same { t.bin.clone() } else { Arc::new(vec![false; self.p.n]) };
        self.ej = Some(Ej::new("k", t.g.clone().filter(|_| same), None, bin, u64::MAX));
        true
    }

    /// 違反行 `r` からの手。返すのは (当てる手, FJ の手間に足す分)。`lim` は [`Eject::local`] の上限
    pub fn propose<V: ChainView>(&mut self, s: &mut V, r: usize, effort: u64, lim: u64, halt: &dyn Fn() -> bool) -> (Option<Vec<(usize, f64)>>, u64) {
        let mut add = 0u64;
        let mut mv = None;
        if self.ready(effort, &mut add, halt) && self.own + add < lim {
            let t0 = super::fjeject::debug().then(std::time::Instant::now);
            let e = self.ej.as_mut().unwrap();
            let o0 = e.own.get();
            e.host = o0 + ((lim - self.own - add) as f64 / UNIT) as u64;
            mv = e.chain(s, r, 64, halt);
            let d = e.own.get() - o0;
            self.raw += d;
            add += (UNIT * d as f64) as u64;
            self.tries += 1;
            self.ok += u64::from(mv.is_some());
            if let Some(c) = self.cur.as_mut() {
                c.0 = true;
            }
            self.secs += t0.map_or(0.0, |t| t.elapsed().as_secs_f64());
        }
        self.own += add;
        (mv, add)
    }

    /// 呼び出しの終わり: 表がまだなら、使った手間を問題に残す (次の呼び出しで見合うかを見る)
    pub fn finish(&self, effort: u64) {
        if self.p.fj_eject.tab.get().is_none() {
            self.p.fj_eject.seen.fetch_add(effort - self.mark, Ordering::Relaxed);
        }
    }

    /// 計測の 1 行 (`ENOMOTO_MIP_FJ_DEBUG`)
    pub fn report(&self, effort: u64, secs: f64) {
        let [b, a] = self.gain;
        let host = effort - self.own;
        eprintln!(
            "MIP:   FJ2 eject: hit {}/{}, own {} of effort {effort}, search {:.3}s ({:.1} ns/nz), build {:.3}s ({:.1} ns/nz), jumps {:.3}s ({:.1} ns/effort), records per 1e6 effort {:.3} with / {:.3} without",
            self.ok, self.tries, self.own, self.secs, 1e9 * self.secs / self.raw.max(1) as f64, self.build, 1e9 * self.build / self.nnz.max(1) as f64,
            secs - self.secs - self.build, 1e9 * (secs - self.secs - self.build) / host.max(1) as f64, 1e6 * a.0 / a.1.max(1.0), 1e6 * b.0 / b.1.max(1.0)
        );
    }
}

fn debug() -> bool {
    env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some()
}
