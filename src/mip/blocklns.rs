//! 試作 `ENOMOTO_MIP_BLOCKLNS` (既定は切、analysis/blocklns_20261211): 違反を許した状態から回す、行の塊に沿った fix-and-optimize / LNS。
//!
//! 時間割の国際競技会 ITC 2019 で優勝した fix-and-optimize (1 クラス分・1 日分の列だけを自由にしたサブ MIP を巡回で解く) を、
//! 名前のない MPS から行の型だけで塊を作る形に一般化したもの (reports/分野特有の解法の汎用化.md の 1 位、
//! research_notes/分野特有の解法の汎用化/scheduling.md)。
//!
//! - 行の型: 0-1 列だけで係数がそろう行のうち、Σ = 1 の行を「事象」(どれか 1 つを選ぶ)、Σ ≤ k (k ≥ 1) の行を「資源」(packing・cardinality) とする。
//! - 塊の軸 (閾値は置かない):
//!   - `A` (事象の閉包): 資源の行 1 本ごとに、その行に列を持つ事象の列の全部。時間割なら「クラス c・時限 t」の行からクラス c の全部の授業の列が、
//!     「教員 T・時限 t」の行から教員 T の列が出る (同じ事象の集まりになる行は 1 つにまとめる)。
//!   - `B` (資源のつながり): 資源の行だけで列をつないだ連結成分。時間割なら同じ時限 (1 日の上限の行があれば同じ日) の列の集まりになる。
//!   - `C` (行のつながり): 違反した行から行と列を交互に幅優先でたどる (ALNS-CP の `graph_cst` と同じたどり方)。事象・資源の行がない問題でも使える。
//! - 1 回の手: 軸を A → B → C の順に巡り (使えない軸は飛ばす)、違反した行 (なければ乱数の行) を種に、その軸の塊の列を自由にして、
//!   それ以外の整数列を今の値に固定したサブ MIP を解く。自由な整数列の数の上限は軸ごとの難しさ d (ALNS-CP と同じ CP-SAT の
//!   `AdaptiveParameterValue`、初めは塊 1 つ分) × 動ける整数列の数で、解き切ったら上げ、時間・ノードで止まったら下げる。
//!   - 暫定解がない間 (違反の段): 自由な列に触れる行にはみ出しの列 (費用 1/行の係数の最大の絶対値) を足し、「はみ出しの和 + λ × 目的」を
//!     最小にする (λ = 1/(1 + 自由な列の目的の幅の和) で、はみ出しを先に減らす)。今の点 (はみ出しを含む) はサブ MIP の実行可能解なので、
//!     ヒントとして渡す (サブ MIP の根の FJ2 の出発点、`SUBMIP_HINT`)。違反の和が 0 になれば解。
//!   - 暫定解がある間 (改善の段): はみ出しの列を足さず、最良の解から同じ塊を自由にして、打ち切り値を最良の解の目的値にしたサブ MIP を解く。
//! - 出発点: FJ・Local-MIP の違反の少ない割り当て (4T の FJ のスレッドでは混ぜる形の Local-MIP の今の点、1T では Local-MIP を 1 切れ回した点)。
//!   違反の段で軸を 2 巡しても違反が減らなければ、Local-MIP の点の違反行がより少ないときにそこへ移る ([`BlockLns::stalled`])。
//! - 呼ぶ所: 4T は根の間、FJ・Local-MIP のスレッド (PRECHAIN の worker と [`super::heuristics::fj_lmip_mix`]) の 3 本目の腕、木に入ってからは主のスレッドの
//!   木のノードで 1T と同じ貯えから。1T は暫定解がない間、根のカットのラウンドの合間・根の発見法の 1 本ごと・根の終わり・木のノードで、
//!   取り分 s = (ヒューリスティクス役の割合 0.25) × (違反か目的を減らした回 + 1)/(回した回 + 2) の貯えから回す ([`super::solver::Solver::blk_tick`])。

use std::borrow::Cow;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Instant;

use super::alns_cp::Adaptive;
use super::problem::MipProblem;
use super::solver::{MipParams, MipStatus};

const NONE: u32 = u32::MAX;
/// 軸の数 (A・B・C)
pub(crate) const NAXIS: usize = 3;
const AXIS_NAMES: [&str; NAXIS] = ["A", "B", "C"];

/// `ENOMOTO_MIP_BLOCKLNS` (既定は切)。値の文字は今は見ない (`0`・`off` 以外で入)
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_BLOCKLNS").is_some_and(|v| v != "0" && v != "off")
}

/// 1 手ごとの記録を出すか (`ENOMOTO_MIP_BLOCKLNS_LOG`)
fn log_on() -> bool {
    env_str!("ENOMOTO_MIP_BLOCKLNS_LOG").is_some()
}

/// 全スレッドの合計 (軸ごとに 手, 解き切った, 違反か目的を減らした, 解を出した, 秒 × 1e3)
static STATS: [AtomicU64; NAXIS * 5] = [const { AtomicU64::new(0) }; NAXIS * 5];

fn stat_add(axis: usize, k: usize, v: u64) {
    STATS[axis * 5 + k].fetch_add(v, Ordering::Relaxed);
}

/// 合計を 1 行で出す
pub(crate) fn summary(tag: &str) {
    let g = |a: usize, k: usize| STATS[a * 5 + k].load(Ordering::Relaxed);
    let s: Vec<String> = (0..NAXIS)
        .map(|a| format!("{} moves {} solved {} better {} found {} secs {:.2}", AXIS_NAMES[a], g(a, 0), g(a, 1), g(a, 2), g(a, 3), g(a, 4) as f64 * 1e-3))
        .collect();
    eprintln!("BLOCKLNS summary ({tag}): {}", s.join(" | "));
}

/// 0-1 列だけで係数がそろう行なら、Σx の (下限, 上限)
fn unit_row(q: &MipProblem, i: usize, lo: &[f64], up: &[f64]) -> Option<(f64, f64)> {
    let r = &q.rows[i];
    let a0 = r.first()?.1;
    if a0 == 0.0 {
        return None;
    }
    for &(j, a) in r {
        if !(q.is_int[j] && lo[j] >= -1e-9 && up[j] <= 1.0 + 1e-9) || (a - a0).abs() > 1e-12 * a0.abs() {
            return None;
        }
    }
    let (l, u) = if a0 > 0.0 { (q.row_lo[i] / a0, q.row_up[i] / a0) } else { (q.row_up[i] / a0, q.row_lo[i] / a0) };
    Some((l, u))
}

/// 行の型で作った塊 (モジュールの説明)
pub(crate) struct Blocks {
    /// 事象 (Σ = 1 の行) の列
    ev_cols: Vec<Vec<u32>>,
    /// 列 → 事象 (事象に入らない列は空)
    col_ev: Vec<Vec<u32>>,
    /// 軸 A の塊 → 事象、事象 → 軸 A の塊
    a_ev: Vec<Vec<u32>>,
    ev_a: Vec<Vec<u32>>,
    /// 軸 B: 列 → 連結成分 (資源の行に入らない列は NONE)、成分 → 列
    b_comp: Vec<u32>,
    b_cols: Vec<Vec<u32>>,
    pub(crate) n_event: usize,
    pub(crate) n_resource: usize,
}

impl Blocks {
    pub(crate) fn detect(q: &MipProblem, lo: &[f64], up: &[f64]) -> Blocks {
        let (n, m) = (q.n, q.m);
        let mut ev_cols: Vec<Vec<u32>> = Vec::new();
        let mut res_rows: Vec<usize> = Vec::new();
        let mut col_ev: Vec<Vec<u32>> = vec![Vec::new(); n];
        for i in 0..m {
            let Some((l, u)) = unit_row(q, i, lo, up) else { continue };
            if (l - 1.0).abs() < 1e-9 && (u - 1.0).abs() < 1e-9 {
                let e = ev_cols.len() as u32;
                for &(j, _) in &q.rows[i] {
                    col_ev[j].push(e);
                }
                ev_cols.push(q.rows[i].iter().map(|&(j, _)| j as u32).collect());
            } else if u.is_finite() && u >= 1.0 - 1e-9 && l <= 1e-9 && q.rows[i].len() >= 2 {
                res_rows.push(i);
            }
        }
        // 軸 A: 資源の行ごとに、列を持つ事象の集まり (同じ集まりは 1 つ)
        let mut a_ev: Vec<Vec<u32>> = Vec::new();
        let mut ev_a: Vec<Vec<u32>> = vec![Vec::new(); ev_cols.len()];
        if !ev_cols.is_empty() {
            let mut seen: std::collections::HashSet<Vec<u32>> = std::collections::HashSet::new();
            let mut mark = vec![false; ev_cols.len()];
            for &i in &res_rows {
                let mut evs: Vec<u32> = Vec::new();
                for &(j, _) in &q.rows[i] {
                    for &e in &col_ev[j] {
                        if !mark[e as usize] {
                            mark[e as usize] = true;
                            evs.push(e);
                        }
                    }
                }
                for &e in &evs {
                    mark[e as usize] = false;
                }
                if evs.is_empty() {
                    continue;
                }
                evs.sort_unstable();
                if seen.insert(evs.clone()) {
                    let b = a_ev.len() as u32;
                    for &e in &evs {
                        ev_a[e as usize].push(b);
                    }
                    a_ev.push(evs);
                }
            }
        }
        // 軸 B: 資源の行だけで列をつないだ連結成分
        let mut parent: Vec<u32> = (0..n as u32).collect();
        fn find(p: &mut [u32], mut x: u32) -> u32 {
            while p[x as usize] != x {
                p[x as usize] = p[p[x as usize] as usize];
                x = p[x as usize];
            }
            x
        }
        let mut in_res = vec![false; n];
        for &i in &res_rows {
            let r = &q.rows[i];
            let j0 = r[0].0 as u32;
            for &(j, _) in r {
                in_res[j] = true;
                let (a, b) = (find(&mut parent, j0), find(&mut parent, j as u32));
                if a != b {
                    parent[a as usize] = b;
                }
            }
        }
        let mut b_comp = vec![NONE; n];
        let mut b_cols: Vec<Vec<u32>> = Vec::new();
        let mut root_id: std::collections::HashMap<u32, u32> = std::collections::HashMap::new();
        for j in 0..n {
            if !in_res[j] {
                continue;
            }
            let r = find(&mut parent, j as u32);
            let id = *root_id.entry(r).or_insert_with(|| {
                b_cols.push(Vec::new());
                (b_cols.len() - 1) as u32
            });
            b_comp[j] = id;
            b_cols[id as usize].push(j as u32);
        }
        Blocks { n_event: ev_cols.len(), n_resource: res_rows.len(), ev_cols, col_ev, a_ev, ev_a, b_comp, b_cols }
    }

    /// 軸が使えるか (A は 2 つ以上の塊、B は 2 つ以上の成分、C はいつも)
    /// 試作 `ENOMOTO_MIP_LCGPRIMAL` の `a` (腕 4 の壊し方、Gzxc の案): 軸 `axis` (0 = A、1 = B) の乱数の塊から始めて、隣の塊
    /// (A は同じ事象を共有する塊、B はほかの乱数の成分) へ広げ、`free` な列を `want` 個まで集める。`below(k)` は 0〜k−1 の乱数。
    /// [`BlockLns::pick`] の軸 A・B と同じたどり方 (種の行はなく、始めの塊を乱数で選ぶ)
    pub(crate) fn grow(&self, axis: usize, want: usize, free: &dyn Fn(usize) -> bool, below: &mut dyn FnMut(usize) -> usize) -> Vec<usize> {
        let mut out: Vec<usize> = Vec::new();
        let mut taken: std::collections::HashSet<usize> = std::collections::HashSet::new();
        let shuffle = |v: &mut Vec<u32>, below: &mut dyn FnMut(usize) -> usize| {
            for i in (1..v.len()).rev() {
                let k = below(i + 1);
                v.swap(i, k);
            }
        };
        let mut push = |j: usize, out: &mut Vec<usize>| {
            if out.len() < want && free(j) && taken.insert(j) {
                out.push(j);
            }
        };
        if axis == 0 {
            let nb = self.a_ev.len();
            if nb == 0 {
                return out;
            }
            let mut seen_b = vec![false; nb];
            let mut order: Vec<u32> = (0..nb as u32).collect();
            shuffle(&mut order, below);
            let mut queue: std::collections::VecDeque<u32> = std::collections::VecDeque::new();
            let mut oi = 0usize;
            while out.len() < want {
                let b = match queue.pop_front() {
                    Some(b) => b,
                    None => {
                        // たどり尽くした: まだ見ていない塊を乱数の順に 1 つ
                        while oi < order.len() && seen_b[order[oi] as usize] {
                            oi += 1;
                        }
                        if oi >= order.len() {
                            break;
                        }
                        seen_b[order[oi] as usize] = true;
                        order[oi]
                    }
                };
                let mut evs = self.a_ev[b as usize].clone();
                shuffle(&mut evs, below);
                let mut next: Vec<u32> = Vec::new();
                for &e in &evs {
                    for &j in &self.ev_cols[e as usize] {
                        push(j as usize, &mut out);
                    }
                    for &b2 in &self.ev_a[e as usize] {
                        if !seen_b[b2 as usize] {
                            seen_b[b2 as usize] = true;
                            next.push(b2);
                        }
                    }
                }
                shuffle(&mut next, below);
                queue.extend(next);
            }
        } else {
            let nc = self.b_cols.len();
            let mut comps: Vec<u32> = (0..nc as u32).collect();
            shuffle(&mut comps, below);
            for &c in &comps {
                if out.len() >= want {
                    break;
                }
                let mut cols = self.b_cols[c as usize].clone();
                shuffle(&mut cols, below);
                for &j in &cols {
                    push(j as usize, &mut out);
                }
            }
        }
        out
    }

    pub(crate) fn axis_ok(&self, a: usize) -> bool {
        match a {
            0 => self.a_ev.len() >= 2,
            1 => self.b_cols.len() >= 2,
            _ => true,
        }
    }

    /// 軸の塊の列の数の平均
    fn mean_size(&self, a: usize) -> f64 {
        match a {
            0 => {
                let tot: usize = self.a_ev.iter().map(|b| b.iter().map(|&e| self.ev_cols[e as usize].len()).sum::<usize>()).sum();
                tot as f64 / self.a_ev.len().max(1) as f64
            }
            _ => {
                let tot: usize = self.b_cols.iter().map(|c| c.len()).sum();
                tot as f64 / self.b_cols.len().max(1) as f64
            }
        }
    }
}

/// 1 手の結果 (`better` のほかは記録用)
#[allow(dead_code)]
pub(crate) struct Move {
    pub axis: usize,
    pub freed: usize,
    pub status: MipStatus,
    /// 違反の段で違反を減らした・改善の段で目的を良くした
    pub better: bool,
    pub secs: f64,
}

/// 塊の大近傍探索の状態 (モジュールの説明)
pub(crate) struct BlockLns<'a> {
    q: Cow<'a, MipProblem>,
    lo: Vec<f64>,
    up: Vec<f64>,
    pub(crate) blocks: Blocks,
    free: Vec<bool>,
    nfree: usize,
    axes: Vec<usize>,
    d: [Adaptive; NAXIS],
    turn: usize,
    /// 行の係数の最大の絶対値 (はみ出しの単位)
    scale: Vec<f64>,
    /// 今の点 (違反の段) と、その活動量・違反の和・違反行の数・目的値
    x: Vec<f64>,
    has_x: bool,
    act: Vec<f64>,
    viol: f64,
    nviol: usize,
    obj: f64,
    /// 最良の実行可能解
    pub(crate) best: Option<(f64, Vec<f64>)>,
    rng: u64,
    /// 最後に違反・目的を減らしてからの手の数
    since: usize,
    pub(crate) moves: u64,
    pub(crate) hits: u64,
    buf_taken: Vec<bool>,
}

impl<'a> BlockLns<'a> {
    /// 塊を作る。動ける整数列がなければ None
    pub(crate) fn new(q: Cow<'a, MipProblem>, lo: &[f64], up: &[f64], seed: u64) -> Option<Self> {
        let t0 = Instant::now();
        let n = q.n;
        let free: Vec<bool> = (0..n).map(|j| q.is_int[j] && lo[j] < up[j]).collect();
        let nfree = free.iter().filter(|&&b| b).count();
        if nfree == 0 || q.m == 0 {
            return None;
        }
        let blocks = Blocks::detect(&q, lo, up);
        let axes: Vec<usize> = (0..NAXIS).filter(|&a| blocks.axis_ok(a)).collect();
        let mean_row = q.nnz as f64 / q.m.max(1) as f64;
        let mut d = [Adaptive::new(); NAXIS];
        for a in 0..NAXIS {
            let size = if a < 2 && blocks.axis_ok(a) { blocks.mean_size(a) } else { mean_row };
            d[a] = Adaptive::with_value(size.max(1.0) / nfree as f64);
        }
        let scale: Vec<f64> = q.rows.iter().map(|r| r.iter().map(|&(_, a)| a.abs()).fold(0.0, f64::max).max(1e-12)).collect();
        if log_on() || env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() {
            eprintln!(
                "BLOCKLNS: {} events, {} resource rows, axis A {} blocks (mean {:.1} columns), axis B {} components (mean {:.1} columns), axes {:?}, free integer columns {nfree} ({:.2}s)",
                blocks.n_event,
                blocks.n_resource,
                blocks.a_ev.len(),
                blocks.mean_size(0),
                blocks.b_cols.len(),
                blocks.mean_size(1),
                axes.iter().map(|&a| AXIS_NAMES[a]).collect::<Vec<_>>(),
                t0.elapsed().as_secs_f64()
            );
        }
        let m = q.m;
        Some(BlockLns {
            lo: lo.to_vec(),
            up: up.to_vec(),
            blocks,
            free,
            nfree,
            axes,
            d,
            turn: 0,
            scale,
            x: Vec::new(),
            has_x: false,
            act: vec![0.0; m],
            viol: f64::INFINITY,
            nviol: usize::MAX,
            obj: f64::INFINITY,
            best: None,
            rng: seed | 1,
            since: 0,
            moves: 0,
            hits: 0,
            buf_taken: vec![false; n],
            q,
        })
    }

    pub(crate) fn rand(&mut self) -> u64 {
        self.rng ^= self.rng << 13;
        self.rng ^= self.rng >> 7;
        self.rng ^= self.rng << 17;
        self.rng
    }

    fn rand_below(&mut self, k: usize) -> usize {
        (self.rand() % k.max(1) as u64) as usize
    }

    fn shuffle<T>(&mut self, v: &mut [T]) {
        for i in (1..v.len()).rev() {
            let j = self.rand_below(i + 1);
            v.swap(i, j);
        }
    }

    pub(crate) fn problem(&self) -> &MipProblem {
        &self.q
    }

    pub(crate) fn bounds(&self) -> (&[f64], &[f64]) {
        (&self.lo, &self.up)
    }

    pub(crate) fn has_point(&self) -> bool {
        self.has_x
    }

    pub(crate) fn nviol(&self) -> usize {
        self.nviol
    }

    /// 違反の段で、軸を 2 巡しても違反が減っていない
    pub(crate) fn stalled(&self) -> bool {
        self.since >= 2 * self.axes.len().max(1)
    }

    fn row_viol(&self, i: usize, a: f64) -> f64 {
        let q = &self.q;
        let (l, u) = (q.row_lo[i], q.row_up[i]);
        let tol = |b: f64| 1e-6 + 1e-9 * b.abs();
        let v = if a > u + tol(u) {
            a - u
        } else if a < l - tol(l) {
            l - a
        } else {
            0.0
        };
        v / self.scale[i]
    }

    fn eval(&mut self) {
        let q = &self.q;
        let (mut viol, mut nv) = (0.0, 0usize);
        for i in 0..q.m {
            let a: f64 = q.rows[i].iter().map(|&(j, c)| c * self.x[j]).sum();
            self.act[i] = a;
        }
        for i in 0..q.m {
            let v = self.row_viol(i, self.act[i]);
            if v > 0.0 {
                viol += v;
                nv += 1;
            }
        }
        self.viol = viol;
        self.nviol = nv;
        self.obj = q.objective(&self.x);
    }

    /// 出発点を置く (違反の段。整数列は丸め、境界に収める)
    pub(crate) fn set_point(&mut self, x: &[f64]) {
        if x.len() != self.q.n {
            return;
        }
        self.x = (0..self.q.n)
            .map(|j| {
                let v = if self.q.is_int[j] { x[j].round() } else { x[j] };
                v.clamp(self.lo[j], self.up[j])
            })
            .collect();
        self.has_x = true;
        self.since = 0;
        self.eval();
    }

    /// 実行可能解を受け取る (改善の段に入る、またはより良い解に替える)。良ければ真
    pub(crate) fn offer_solution(&mut self, x: &[f64]) -> bool {
        if x.len() != self.q.n {
            return false;
        }
        let z = self.q.objective(x);
        if self.best.as_ref().is_none_or(|(bz, _)| z < *bz - 1e-9 * bz.abs().max(1.0)) {
            self.best = Some((z, x.to_vec()));
            return true;
        }
        false
    }

    /// 軸 `axis` で、行 `seeds` (この順) を種に自由にする整数列 (最大 `target` 個)。たどり尽くしても足りなければ、乱数の塊 (C は乱数の行からの
    /// たどり直し) で埋める
    fn pick(&mut self, axis: usize, seeds: &[usize], target: usize) -> Vec<usize> {
        let mut out: Vec<usize> = Vec::new();
        let mut taken = std::mem::take(&mut self.buf_taken);
        let free = std::mem::take(&mut self.free);
        let push = |j: usize, out: &mut Vec<usize>, taken: &mut Vec<bool>| {
            if free[j] && !taken[j] && out.len() < target {
                taken[j] = true;
                out.push(j);
            }
        };
        match axis {
            0 => {
                // 種の行の列が入る事象を含む塊から、事象を介して隣の塊へ (種ごとに塊を乱数の順)
                let nb = self.blocks.a_ev.len();
                let mut seen_b = vec![false; nb];
                let mut queue: Vec<u32> = Vec::new();
                for &r in seeds {
                    let mut mine: Vec<u32> = Vec::new();
                    for &(j, _) in &self.q.rows[r] {
                        for &e in &self.blocks.col_ev[j] {
                            for &b in &self.blocks.ev_a[e as usize] {
                                if !seen_b[b as usize] {
                                    seen_b[b as usize] = true;
                                    mine.push(b);
                                }
                            }
                        }
                    }
                    self.shuffle(&mut mine);
                    queue.extend(mine);
                }
                let mut k = 0;
                let mut rest: Option<Vec<u32>> = None;
                while out.len() < target {
                    if k >= queue.len() {
                        // たどり尽くした: まだ見ていない塊を乱数の順に 1 つ足す
                        if rest.is_none() {
                            let mut v: Vec<u32> = (0..nb as u32).filter(|&b| !seen_b[b as usize]).collect();
                            self.shuffle(&mut v);
                            rest = Some(v);
                        }
                        let r = rest.as_mut().unwrap();
                        let mut nxt = None;
                        while let Some(b) = r.pop() {
                            if !seen_b[b as usize] {
                                nxt = Some(b);
                                break;
                            }
                        }
                        let Some(b) = nxt else { break };
                        seen_b[b as usize] = true;
                        queue.push(b);
                    }
                    let b = queue[k] as usize;
                    k += 1;
                    let mut evs = self.blocks.a_ev[b].clone();
                    self.shuffle(&mut evs);
                    let mut next: Vec<u32> = Vec::new();
                    for &e in &evs {
                        for &j in &self.blocks.ev_cols[e as usize] {
                            push(j as usize, &mut out, &mut taken);
                        }
                        for &b2 in &self.blocks.ev_a[e as usize] {
                            if !seen_b[b2 as usize] {
                                seen_b[b2 as usize] = true;
                                next.push(b2);
                            }
                        }
                    }
                    self.shuffle(&mut next);
                    queue.extend(next);
                }
            }
            1 => {
                // 種の行の列を先に、次に種の行の列の成分、足りなければ乱数の成分
                let nc = self.blocks.b_cols.len();
                let mut seen_c = vec![false; nc];
                let mut comps: Vec<u32> = Vec::new();
                for &r in seeds {
                    let mut mine: Vec<u32> = Vec::new();
                    for &(j, _) in &self.q.rows[r] {
                        let c = self.blocks.b_comp[j];
                        if c != NONE {
                            push(j, &mut out, &mut taken);
                            if !seen_c[c as usize] {
                                seen_c[c as usize] = true;
                                mine.push(c);
                            }
                        }
                    }
                    self.shuffle(&mut mine);
                    comps.extend(mine);
                }
                let mut rest: Vec<u32> = (0..nc as u32).filter(|&c| !seen_c[c as usize]).collect();
                self.shuffle(&mut rest);
                comps.extend(rest);
                for &c in &comps {
                    if out.len() >= target {
                        break;
                    }
                    let mut cols = self.blocks.b_cols[c as usize].clone();
                    self.shuffle(&mut cols);
                    for &j in &cols {
                        push(j as usize, &mut out, &mut taken);
                    }
                }
            }
            _ => {
                // 種の行から、行と列を交互に幅優先 (全部の種から同時に、各段は乱数の順)。尽きたら乱数の行からたどり直す
                let (n, m) = (self.q.n, self.q.m);
                let mut seen_r = vec![false; m];
                let mut seen_c = vec![false; n];
                let mut level: Vec<usize> = Vec::new();
                for &r in seeds {
                    if !seen_r[r] {
                        seen_r[r] = true;
                        level.push(r);
                    }
                }
                let mut tries = 0usize;
                while out.len() < target {
                    if level.is_empty() {
                        // 尽きた: まだ見ていない行から 1 本 (見つからなければ終わり)
                        let mut found = None;
                        while tries < m {
                            tries += 1;
                            let r = self.rand_below(m);
                            if !seen_r[r] {
                                found = Some(r);
                                break;
                            }
                        }
                        let Some(r) = found else { break };
                        seen_r[r] = true;
                        level.push(r);
                    }
                    let mut next_cols: Vec<usize> = Vec::new();
                    for &r in &level {
                        let mut cols: Vec<usize> = self.q.rows[r].iter().map(|&(j, _)| j).collect();
                        self.shuffle(&mut cols);
                        for j in cols {
                            push(j, &mut out, &mut taken);
                            if !seen_c[j] {
                                seen_c[j] = true;
                                next_cols.push(j);
                            }
                        }
                    }
                    self.shuffle(&mut next_cols);
                    let mut next: Vec<usize> = Vec::new();
                    for j in next_cols {
                        for &(r, _) in &self.q.cols[j] {
                            if !seen_r[r] {
                                seen_r[r] = true;
                                next.push(r);
                            }
                        }
                    }
                    self.shuffle(&mut next);
                    level = next;
                }
            }
        }
        for &j in &out {
            taken[j] = false;
        }
        self.buf_taken = taken;
        self.free = free;
        out
    }

    /// 自由な整数列 `fr` のサブ MIP (モジュールの説明)。返り値: (問題, サブの列 → 元の列 (はみ出しの列は NONE), ヒント, 元の目的に戻す (λ, 定数))
    fn build(&self, fr: &[usize], base: &[f64], slack: bool) -> (MipProblem, Vec<u32>, Vec<f64>, f64) {
        let q = &*self.q;
        let n = q.n;
        let mut sub_of = vec![NONE; n];
        let mut cols: Vec<u32> = Vec::new();
        for &j in fr {
            sub_of[j] = cols.len() as u32;
            cols.push(j as u32);
        }
        // 自由な整数列に触れる行、その行の動ける連続列、その連続列に触れる行
        let mut in_k = vec![false; q.m];
        let mut rows_k: Vec<usize> = Vec::new();
        for &j in fr {
            for &(i, _) in &q.cols[j] {
                if !in_k[i] {
                    in_k[i] = true;
                    rows_k.push(i);
                }
            }
        }
        let nk1 = rows_k.len();
        for t in 0..nk1 {
            let i = rows_k[t];
            for &(j, _) in &q.rows[i] {
                if !q.is_int[j] && self.lo[j] < self.up[j] && sub_of[j] == NONE {
                    sub_of[j] = cols.len() as u32;
                    cols.push(j as u32);
                    for &(i2, _) in &q.cols[j] {
                        if !in_k[i2] {
                            in_k[i2] = true;
                            rows_k.push(i2);
                        }
                    }
                }
            }
        }
        let nsub = cols.len();
        // λ: 自由な列の目的の幅の和で割る (はみ出しを先に減らす)
        let lam = if slack {
            let w: f64 = cols
                .iter()
                .map(|&j| {
                    let j = j as usize;
                    let span = if (self.up[j] - self.lo[j]).is_finite() { self.up[j] - self.lo[j] } else { 1.0 + base[j].abs() };
                    q.cost[j].abs() * span
                })
                .sum();
            1.0 / (1.0 + w)
        } else {
            1.0
        };
        let mut col_lo: Vec<f64> = cols.iter().map(|&j| self.lo[j as usize]).collect();
        let mut col_up: Vec<f64> = cols.iter().map(|&j| self.up[j as usize]).collect();
        let mut cost: Vec<f64> = cols.iter().map(|&j| lam * q.cost[j as usize]).collect();
        let mut is_int: Vec<bool> = cols.iter().map(|&j| q.is_int[j as usize]).collect();
        let mut hint: Vec<f64> = cols.iter().map(|&j| base[j as usize]).collect();
        let mut map = cols.clone();
        let mut rows: Vec<Vec<(usize, f64)>> = Vec::with_capacity(rows_k.len());
        let mut row_lo: Vec<f64> = Vec::with_capacity(rows_k.len());
        let mut row_up: Vec<f64> = Vec::with_capacity(rows_k.len());
        for &i in &rows_k {
            let mut r: Vec<(usize, f64)> = Vec::new();
            let mut cst = 0.0;
            let mut act = 0.0;
            for &(j, a) in &q.rows[i] {
                if sub_of[j] != NONE {
                    r.push((sub_of[j] as usize, a));
                } else {
                    cst += a * base[j];
                }
                act += a * base[j];
            }
            let (l, u) = (q.row_lo[i] - cst, q.row_up[i] - cst);
            if slack {
                let w = 1.0 / self.scale[i];
                if u.is_finite() {
                    let s = col_lo.len();
                    r.push((s, -1.0));
                    col_lo.push(0.0);
                    col_up.push(f64::INFINITY);
                    cost.push(w);
                    is_int.push(false);
                    hint.push((act - q.row_up[i]).max(0.0));
                    map.push(NONE);
                }
                if l.is_finite() {
                    let s = col_lo.len();
                    r.push((s, 1.0));
                    col_lo.push(0.0);
                    col_up.push(f64::INFINITY);
                    cost.push(w);
                    is_int.push(false);
                    hint.push((q.row_lo[i] - act).max(0.0));
                    map.push(NONE);
                }
            }
            r.sort_unstable_by_key(|e| e.0);
            rows.push(r);
            row_lo.push(l);
            row_up.push(u);
        }
        // 元の目的に戻す定数: 固定した列の目的 (改善の段では打ち切り値を元の目的の単位にする)
        let fixed_obj: f64 = q.offset + (0..n).filter(|&j| sub_of[j] == NONE).map(|j| q.cost[j] * base[j]).sum::<f64>();
        let offset = if slack { 0.0 } else { fixed_obj };
        let _ = nsub;
        let sub = MipProblem::from_rows(col_lo, col_up, cost, offset, q.sense_sign, is_int, rows, row_lo, row_up);
        (sub, map, hint, lam)
    }

    /// 1 手 (サブ MIP の時間の上限 `secs`)。新しい最良の実行可能解を出したら Some
    pub(crate) fn step(&mut self, secs: f64, seed: u64) -> (Option<Vec<f64>>, Option<Move>) {
        let improve = self.best.is_some();
        if !improve && !self.has_x {
            let x0: Vec<f64> = (0..self.q.n).map(|j| if self.lo[j].is_finite() { self.lo[j] } else if self.up[j].is_finite() { self.up[j] } else { 0.0 }).collect();
            self.set_point(&x0);
        }
        if self.axes.is_empty() || secs <= 0.0 {
            return (None, None);
        }
        let axis = self.axes[self.turn % self.axes.len()];
        self.turn += 1;
        let base: Vec<f64> = if improve { self.best.as_ref().unwrap().1.clone() } else { self.x.clone() };
        // 種の行: 違反の段は違反した行の全部 (乱数の順)、改善の段は乱数の行 1 本
        let seeds: Vec<usize> = if improve {
            vec![self.rand_below(self.q.m)]
        } else {
            let mut vr: Vec<usize> = (0..self.q.m).filter(|&i| self.row_viol(i, self.act[i]) > 0.0).collect();
            if vr.is_empty() {
                vr.push(self.rand_below(self.q.m));
            }
            self.shuffle(&mut vr);
            vr
        };
        let target = ((self.d[axis].value * self.nfree as f64).ceil() as usize).clamp(1, self.nfree);
        let fr = self.pick(axis, &seeds, target);
        if fr.is_empty() {
            return (None, None);
        }
        let t0 = Instant::now();
        let (sub, map, hint, _lam) = self.build(&fr, &base, !improve);
        let mut params = MipParams::submip_base(secs, 500, seed);
        params.rel_gap = 1e-4;
        params.abs_gap = 1e-6;
        params.cutoff = if improve {
            let z = self.best.as_ref().unwrap().0;
            z - 1e-9 * z.abs().max(1.0)
        } else {
            f64::INFINITY
        };
        if !improve {
            super::SUBMIP_HINT.with(|s| *s.borrow_mut() = Some(hint));
        }
        let r = super::solve_problem(&sub, params, true);
        super::SUBMIP_HINT.with(|s| *s.borrow_mut() = None);
        let secs_used = t0.elapsed().as_secs_f64();
        let solved = matches!(r.status, MipStatus::Optimal | MipStatus::Infeasible);
        if solved {
            self.d[axis].increase();
        } else {
            self.d[axis].decrease();
        }
        self.moves += 1;
        stat_add(axis, 0, 1);
        stat_add(axis, 1, solved as u64);
        stat_add(axis, 4, (secs_used * 1e3) as u64);
        let mut found = None;
        let mut better = false;
        if let Some(y) = r.x {
            let mut x = base.clone();
            for (s, &j) in map.iter().enumerate() {
                if j != NONE {
                    let j = j as usize;
                    let v = if self.q.is_int[j] { y[s].round() } else { y[s] };
                    x[j] = v.clamp(self.lo[j], self.up[j]);
                }
            }
            if improve {
                let z = self.q.objective(&x);
                if self.q.is_feasible(&x, 1e-6) && z < self.best.as_ref().unwrap().0 - 1e-9 * z.abs().max(1.0) {
                    self.best = Some((z, x.clone()));
                    better = true;
                    found = Some(x);
                }
            } else {
                let (v0, z0) = (self.viol, self.obj);
                let old = std::mem::replace(&mut self.x, x);
                self.eval();
                let tol = 1e-9 * (1.0 + v0.abs());
                if self.viol < v0 - tol {
                    better = true;
                } else if !(self.viol <= v0 + tol && self.obj <= z0 + 1e-9 * z0.abs().max(1.0)) {
                    // 悪くなった (時間で止まった) 点は捨てる
                    self.x = old;
                    self.eval();
                }
                if self.nviol == 0 && self.q.is_feasible(&self.x, 1e-6) {
                    let x = self.x.clone();
                    self.best = Some((self.q.objective(&x), x.clone()));
                    found = Some(x);
                    better = true;
                }
            }
        }
        if better {
            self.hits += 1;
            self.since = 0;
            stat_add(axis, 2, 1);
        } else {
            self.since += 1;
        }
        if found.is_some() {
            stat_add(axis, 3, 1);
        }
        if log_on() {
            eprintln!(
                "BLOCKLNS: {} axis {} freed {}/{} rows {} d {:.4} {:?} {:.2}s viol {:.3e} ({} rows) obj {:.6e} better {better} found {}",
                if improve { "improve" } else { "repair" },
                AXIS_NAMES[axis],
                fr.len(),
                self.nfree,
                sub.m,
                self.d[axis].value,
                r.status,
                secs_used,
                self.viol,
                self.nviol,
                self.best.as_ref().map_or(self.obj, |b| b.0),
                found.is_some()
            );
        }
        (found, Some(Move { axis, freed: fr.len(), status: r.status, better, secs: secs_used }))
    }
}

/// 1 スレッドの状態 ([`super::solver::Solver::blk_tick`])
pub(crate) struct T1 {
    lns: Option<BlockLns<'static>>,
    /// 使った秒・回した回・違反か目的を減らした回・前の 1 回の秒
    used: f64,
    n: u64,
    hits: u64,
    last: f64,
}

impl<'a, L: super::lp_api::MipLp> super::solver::Solver<'a, L> {
    /// 試作 `ENOMOTO_MIP_BLOCKLNS` の 1 スレッドの口 (根の終わりと木のノード)。暫定解がない間だけ、取り分
    /// s = (ヒューリスティクス役の割合 `ENOMOTO_T_MIP_HEUR_ROLE_FRAC`、0.25) × (違反か目的を減らした回 + 1)/(回した回 + 2) の貯え
    /// (s × 求解の始めからの秒 − 使った秒) が前の 1 回の秒以上たまったら、貯えの全部を使って手を続ける。最初の 1 回は、出発点を作るため
    /// 貯えの半分まで Local-MIP を回す (違反の少ない割り当て。Local-MIP が解を出せばそれを暫定解に試す)。
    pub(super) fn blk_tick(&mut self) {
        // 2 スレッド以上では、根の間は FJ・Local-MIP のスレッド (PRECHAIN) の 3 本目の腕が受け持つので、木に入ってから (FJ のスレッドが止まった後)
        // 主のスレッドだけで同じ貯えから回す
        let par_ok = self.nodes > 1 && self.fj_thread.is_none() && self.pool_tid == 0;
        if !on() || self.params.submip || self.snap.is_some() || self.incumbent.is_some() || self.params.restarts > 0 || (super::solver::mip_threads() != 1 && !par_ok) {
            return;
        }
        let now = self.start.elapsed().as_secs_f64();
        let frac = tunable!("ENOMOTO_T_MIP_HEUR_ROLE_FRAC", 0.25, f64);
        if self.blk1t.is_none() {
            let (q, lo, up) = match &self.orig {
                Some(o) => ((**o).clone(), o.col_lo.clone(), o.col_up.clone()),
                None => (self.p.clone(), self.dom.lo.clone(), self.dom.up.clone()),
            };
            let seed = self.rng ^ 0xB10C_4C45_5F31_5400;
            let lns = BlockLns::new(Cow::Owned(q), &lo, &up, seed);
            self.blk1t = Some(Box::new(T1 { lns, used: 0.0, n: 0, hits: 0, last: 0.0 }));
        }
        let secs_left = self.secs_left();
        let rng = self.rng;
        let Some(t1) = self.blk1t.as_mut() else { return };
        if t1.lns.is_none() {
            return;
        }
        let share = frac * (t1.hits as f64 + 1.0) / (t1.n as f64 + 2.0);
        let left = (share * now - t1.used).min(secs_left);
        if left <= 0.0 || left < t1.last {
            return;
        }
        let t0 = Instant::now();
        let mut sols: Vec<Vec<f64>> = Vec::new();
        let mut hit = false;
        {
            let lns = t1.lns.as_mut().unwrap();
            if !lns.has_point() {
                let seed = lns.rand() ^ 0x6A09_E667_F3BC_C909;
                let q = lns.problem();
                let (lo, up) = lns.bounds();
                let mut pt = None;
                if let Some(mut lm) = super::localmip::LocalMip::new(q, lo, up, seed, true) {
                    lm.run(Instant::now() + std::time::Duration::from_secs_f64(0.5 * left), None, &|_| {});
                    if let Some(x) = lm.res.best.clone() {
                        sols.push(x);
                    }
                    pt = Some(lm.point().0.to_vec());
                }
                if let Some(x) = pt {
                    lns.set_point(&x);
                }
            }
            let mut k = 0u64;
            while sols.is_empty() {
                let rem = left - t0.elapsed().as_secs_f64();
                if rem <= 0.0 {
                    break;
                }
                let (f, mv) = lns.step(rem, rng.wrapping_add(k.wrapping_mul(0xD1B5_4A32_D192_ED03)));
                k += 1;
                match mv {
                    None => break,
                    Some(m) => hit |= m.better,
                }
                if let Some(x) = f {
                    sols.push(x);
                }
            }
        }
        let el = t0.elapsed().as_secs_f64();
        let t1 = self.blk1t.as_mut().unwrap();
        t1.used += el;
        t1.last = el;
        t1.n += 1;
        t1.hits += hit as u64;
        let (n, h) = (t1.n, t1.hits);
        let mut acc = false;
        for x in sols.into_iter().rev() {
            self.heur_label = "BLOCKLNS";
            acc = self.try_incumbent(x);
            self.heur_label = "";
            if acc {
                break;
            }
        }
        if self.params.verbose || log_on() {
            eprintln!(
                "BLOCKLNS (1T): run {n} ({h} better) {el:.2}s (allowance {left:.2}s, share {share:.3}), accepted {acc}, incumbent {:?} ({:.2}s)",
                self.incumbent.as_ref().map(|(z, _)| *z),
                self.start.elapsed().as_secs_f64()
            );
        }
        if acc {
            summary("1T");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 3 授業 × 3 時限、授業ごとに Σ_t x[l,t] = 1、時限ごとに Σ_l x[l,t] ≤ 1 (授業 0・1 は同じ教員なので時限ごとに ≤ 1 は同じ形)。
    fn tiny() -> MipProblem {
        let n = 9;
        let idx = |l: usize, t: usize| 3 * l + t;
        let mut rows = Vec::new();
        let mut lo = Vec::new();
        let mut up = Vec::new();
        for l in 0..3 {
            rows.push((0..3).map(|t| (idx(l, t), 1.0)).collect::<Vec<_>>());
            lo.push(1.0);
            up.push(1.0);
        }
        for t in 0..3 {
            rows.push((0..3).map(|l| (idx(l, t), 1.0)).collect::<Vec<_>>());
            lo.push(f64::NEG_INFINITY);
            up.push(1.0);
        }
        let cost: Vec<f64> = (0..n).map(|j| (j % 3) as f64).collect();
        MipProblem::from_rows(vec![0.0; n], vec![1.0; n], cost, 0.0, 1.0, vec![true; n], rows, lo, up)
    }

    #[test]
    fn detects_events_and_axes() {
        let q = tiny();
        let b = Blocks::detect(&q, &q.col_lo, &q.col_up);
        assert_eq!(b.n_event, 3);
        assert_eq!(b.n_resource, 3);
        // 時限の行は 3 つの授業すべてを含むので、軸 A の塊は 1 つ (使えない)
        assert_eq!(b.a_ev.len(), 1);
        // 資源の行だけで列をつなぐと、時限ごとの 3 成分
        assert_eq!(b.b_cols.len(), 3);
        assert!(b.axis_ok(1) && !b.axis_ok(0) && b.axis_ok(2));
    }

    /// 試作 `LCGPRIMAL` の `a` の口: 軸 B は成分 (時限) を丸ごと、`want` 個まで、自由な列だけを返す
    #[test]
    fn grow_collects_whole_blocks() {
        let q = tiny();
        let b = Blocks::detect(&q, &q.col_lo, &q.col_up);
        let mut st = 12345u64;
        let mut below = |k: usize| {
            st = st.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((st >> 33) as usize) % k
        };
        let cols = b.grow(1, 3, &|_| true, &mut below);
        assert_eq!(cols.len(), 3);
        // 時限 t の列は 3l + t: 1 つの成分 (同じ時限) の 3 列
        assert!(cols.iter().all(|&j| j % 3 == cols[0] % 3));
        let few = b.grow(1, 9, &|j| j != 0, &mut below);
        assert_eq!(few.len(), 8);
        assert!(!few.contains(&0));
    }

    #[test]
    fn repairs_to_a_feasible_point() {
        let q = tiny();
        let (lo, up) = (q.col_lo.clone(), q.col_up.clone());
        let mut s = BlockLns::new(Cow::Borrowed(&q), &lo, &up, 7).unwrap();
        // 全部の授業を時限 0 に置いた点 (時限 0 の行が違反)
        let mut x = vec![0.0; 9];
        for l in 0..3 {
            x[3 * l] = 1.0;
        }
        s.set_point(&x);
        assert!(s.nviol() > 0);
        let mut found = None;
        for k in 0..30 {
            let (f, _) = s.step(5.0, k);
            if f.is_some() {
                found = f;
                break;
            }
        }
        let x = found.expect("a feasible point");
        assert!(q.is_feasible(&x, 1e-6));
    }
}
