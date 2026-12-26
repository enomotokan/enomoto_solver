//! 既定 (2026-12-18 に利用者の判断で既定にした。根の `ENOMOTO_MIP_BINPACK=0`、ALNS の `ENOMOTO_MIP_ALNS_ARMS=cd`、FJLCG の `ENOMOTO_MIP_FJLCG=c` で
//! それぞれ前の形。analysis/structheur_20261218 の優先順 8。HEAD5 経由の利用者の依頼): ビンパッキングの形 (品目の分割行と箱の容量行) を
//! 見つけ、大きい順に詰める手 (FFD・BFD) と、箱ごとの部分和の動的計画法 (DP) で解を作り、直す。
//!
//! 置き場 (HEAD5 経由の利用者の判断):
//! - 作る方: 根のヒューリスティクスの並びの `binpack` (`ENOMOTO_MIP_BINPACK`、既定は入、[`Solver::binpack_heur`])。暫定解があれば、続けて直す方も回す。
//! - 直す方: ALNS-CP の近傍 17 番 `packdp` (`ENOMOTO_MIP_ALNS_ARMS` の文字 `p`、[`Solver::binpack_direct`])。
//!   2026-12-20 に利用者の判断で `ENOMOTO_MIP_ALNS_ARMS` の既定が `0` (腕なし) になったので、既定では使わない
//!   (`ENOMOTO_MIP_ALNS_ARMS=cdp` で使う。analysis/alnsarm_recheck_20261219/README.md)。サブ MIP を使わず、DP で直した
//!   解をそのまま渡す。成果 ÷ 手間は ALNS-CP の UCB が他の近傍と同じに数える。
//!   試作 `ENOMOTO_MIP_PACKALNS=1` ([`alns_on`]) は、形が見つかった求解でだけこれを使う (形のない求解は既定と同じ道筋)。
//! - FJLCG の腕 6 `BINPACK` (`ENOMOTO_MIP_FJLCG` の文字 `f`、[`xarm`]): GZRx の口 ([`super::fjlcg::XArm`]) で、FJLCG のスレッドの
//!   成果 ÷ 秒の Thompson 抽出に入る。暫定解がなくても選ばれ、初めの 1 回は作る方、その後はスレッドの最良の解からの直し。
//! - 型の割合 ([`super::structype`] の `knap`・`assign`) のどちらかが 0 の問題では形を探さない (腕を作らない)。
//!
//! 形の見つけ方 (閾値なし。当たる列の割合 [`BinPack::share`] をそのまま腕の重みに使う):
//! - 品目の行: 0-1 列だけで係数が全部 1 の等式 `Σ x = 1`。
//! - 箱の行: 0-1 列だけの `Σ a_i x_i − C y ≤ r` (`a_i > 0`、負の係数の列 `y` は 0 本か 1 本。`≥` の行は符号を返して読む)。
//!   `y = 1` のときの容量は `r + C`、`y = 0` (または `y` がない) ときは `r`。
//! - 詰める列: 品目の行にちょうど 1 本、箱の行にちょうど 1 本入る 0-1 列。ほかの行に入っていてもよい (できた解は問題全体で確かめる)。
//!
//! - 試作 `ENOMOTO_MIP_PACKCNT=1` ([`count_on`]、既定は切): 前処理が同じ大きさの品目を整数列にまとめた行 `Σ_b z_kb = d_k` も品目の行と読み、
//!   同じ列を指す品目を `d_k` 個並べて、下の作り方・直し方をそのまま使う。箱の行の正の係数の列も 0 以上の整数でよい。
//!
//! 作り方 ([`BinPack::construct`]): 次の 3 つを試し、問題全体で実行可能なものの最良を返す。
//! - FFD (Johnson 1974): 品目を大きい順に、開いた箱のうち番号の若いものから入る最初の箱へ。入らなければ、費用の安い (同じなら番号の若い)
//!   閉じた箱を開ける。
//! - BFD: 同じ順で、入る箱のうち残りが一番小さくなる箱へ。
//! - 部分和の DP (Fleszar–Hindi の MBS の形): 箱を 1 つ開け、残りの品目のうち一番大きいものを入れ、残りの容量を部分和の DP で
//!   最も詰める。大きさが整数で、容量 × 品目の数が手間の上限 ([`DP_WORK`]) 以内のときだけ。
//!
//! 直し方 ([`BinPack::improve`]): 暫定解の詰め方を読み、一番軽い箱 L と、ほかの箱 B の組ごとに、L と B の品目を合わせて B を DP で
//! 最も詰め直す (残りは L に)。L が空になれば箱が 1 つ減る。L の品目を残りの箱の空きに大きい順に入れる手も試す。期限まで、良くなる間だけ。

use super::lp_api::MipLp;
use super::problem::MipProblem;
use super::solver::Solver;
use std::sync::Arc;
use std::time::Instant;

/// `ENOMOTO_MIP_BINPACK` (根のヒューリスティクス、既定は入。`0`・`off` で切。2026-12-18 に利用者の判断で既定にした、
/// analysis/structheur_20261218/binpack.md)
pub(crate) fn root_on() -> bool {
    env_str!("ENOMOTO_MIP_BINPACK").is_none_or(|v| v != "0" && v != "off")
}

/// 試作 `ENOMOTO_MIP_PACKALNS` (既定は切、`1` で入。analysis/packalns_20261225、2026-12-25 に利用者の了解で試作): 詰め込みの形が見つかった
/// 外側の求解でだけ、ALNS-CP の近傍 17 番 `packdp` と、試しの段の巡回の順 (回数 ÷ 重みの少ない腕から) を使う。形のない求解の道筋は変わらない
pub(crate) fn alns_on() -> bool {
    // `env_def!` は変数がないと既定の文字列をそのまま返す (`Some("0")`) ので、`is_some()` では既定が入になる (2026-12-25 に直した誤り)
    env_def!("ENOMOTO_MIP_PACKALNS", "0").is_some_and(|v| v == "1")
}

/// 試作 `ENOMOTO_MIP_PACKCNT` (既定は切、`1` で入。analysis/packalns_20261225、2026-12-25 に承認済みの箱詰めの試作の範囲として HEAD5 の依頼):
/// 同じ大きさの品目を前処理が 1 本の整数列 (個数) にまとめた形 `Σ_b z_kb = d_k` も品目の行と読む。[`BinPack::detect`] を使う所
/// (根の `binpack`・`packdp`・FJLCG の腕 `BINPACK`) すべてで同じ
pub(crate) fn count_on() -> bool {
    env_def!("ENOMOTO_MIP_PACKCNT", "0").is_some_and(|v| v == "1")
}

/// 形を探す前の型の割合の門: `knap`・`assign` のどちらも 0 でないこと。[`count_on`] なら `assign` は見ない
/// (品目が全部個数の列になると `assign` (0-1 列の割り当て) は 0 になるため)
fn gate(st: &super::structype::StructType) -> bool {
    st.shares.knap > 0.0 && (st.shares.assign > 0.0 || count_on())
}

/// 部分和の DP の手間の上限 (容量 + 1 と品目の数の積)。これを超える箱は DP を使わない
const DP_WORK: usize = 50_000_000;

/// 0-1 列か (今の範囲で 0 と 1 の両方を取れる、または片側に固定された 0-1)
fn is_bin(p: &MipProblem, lo: &[f64], up: &[f64], j: usize) -> bool {
    p.is_int[j] && lo[j] >= 0.0 && up[j] <= 1.0
}

#[derive(Clone, Debug)]
struct Cand {
    bin: usize,
    col: usize,
    size: f64,
}

#[derive(Clone, Debug)]
struct Item {
    /// 置ける箱と列 (固定で 0 の列は除く)。個数の列にまとまった品目 ([`count_on`]) は、同じ列を指す品目を個数だけ並べる
    cands: Arc<Vec<Cand>>,
    /// 品目の行の番号 (同じ行の品目は続けて並ぶ。まとまっていなければ 1 行に 1 つ)
    grp: usize,
    /// 並べるときの大きさ (候補の大きさの最大)
    size: f64,
}

#[derive(Clone, Debug)]
struct Bin {
    /// 容量の行と、≤ に読む符号
    row: usize,
    sg: f64,
    /// 開けたときの容量 (`r + C`)
    cap_open: f64,
    /// 開閉の列 (なければ常に開いている)
    y: Option<usize>,
    /// 開けたときの費用 (`y` の目的の係数)
    cost: f64,
    /// `y` が 1 に固定されている (または `y` がない)
    forced_open: bool,
    /// `y` が 0 に固定されている
    forced_closed: bool,
}

/// 見つけた詰め込みの形
pub(crate) struct BinPack {
    items: Vec<Item>,
    bins: Vec<Bin>,
    /// 詰める列の割合 (詰める列の数 ÷ 列の数)
    share: f64,
    /// 箱を開ける順 (費用、番号)
    bin_order: Vec<usize>,
    /// 大きさがみな整数か (DP を使えるか)
    int_sizes: bool,
    /// 詰める列か
    is_pack: Vec<bool>,
}

impl BinPack {
    /// 形を探す。品目 2 つ以上・箱 2 つ以上・詰める列 1 本以上がなければ `None`
    pub(crate) fn detect(p: &MipProblem, lo: &[f64], up: &[f64]) -> Option<BinPack> {
        Self::detect_any(p, lo, up, count_on())
    }

    /// `cnt` で広げた読み方で形がなければ、元の読み方で探し直す。広げると、品目の列だけを含む別の等式 (合計の数の行など) も品目の行と読み、
    /// 列が 2 本の品目の行に入って、元の読み方では見つかる形を失うことがある (nursesched-sprint02 など、analysis/packdef_20261226)
    fn detect_any(p: &MipProblem, lo: &[f64], up: &[f64], cnt: bool) -> Option<BinPack> {
        Self::detect_with(p, lo, up, cnt).or_else(|| if cnt { Self::detect_with(p, lo, up, false) } else { None })
    }

    /// [`Self::detect`] の本体。`cnt` なら個数の列にまとまった品目 (`Σ_b z_kb = d_k`、`z` は 0 以上の整数) も数える
    fn detect_with(p: &MipProblem, lo: &[f64], up: &[f64], cnt: bool) -> Option<BinPack> {
        let n = p.n;
        // 詰める列になりうる列
        let packable = |j: usize| is_bin(p, lo, up, j) || (cnt && p.is_int[j] && lo[j] >= 0.0 && up[j].is_finite());
        // 品目の行の個数 (まとまっていなければ 1)
        let mut demand: Vec<usize> = Vec::new();
        // 品目の行
        let mut item_of_row: Vec<Option<usize>> = vec![None; p.m];
        let mut nitem = 0usize;
        for (i, r) in p.rows.iter().enumerate() {
            if r.len() < 2 || p.row_lo[i] != p.row_up[i] || !r.iter().all(|&(j, a)| a == r[0].1 && packable(j)) {
                continue;
            }
            // 前処理は個数の行を右辺 1 に割って書く (`Σ_b (1/d) z_kb = 1`) ので、個数は右辺と係数の比で読む。展開した数は DP の手間の上限まで
            let (a, q) = (r[0].1, p.row_up[i] / r[0].1);
            let d = q.round();
            let one = a == 1.0 && q == 1.0;
            if one || (cnt && d >= 1.0 && (q - d).abs() <= 1e-9 * d && d <= DP_WORK as f64) {
                item_of_row[i] = Some(nitem);
                demand.push(d as usize);
                nitem += 1;
            }
        }
        let dbg = env_str!("ENOMOTO_MIP_BINPACK_DEBUG").is_some();
        if nitem < 2 {
            if dbg {
                eprintln!("BINPACK detect: {nitem} item rows");
            }
            return None;
        }
        // 箱の行: (行, 符号) で ≤ の形に読む
        let mut bins: Vec<Bin> = Vec::new();
        let mut bin_of_row: Vec<Option<(usize, f64)>> = vec![None; p.m];
        for (i, r) in p.rows.iter().enumerate() {
            if item_of_row[i].is_some() || r.len() < 2 || !r.iter().all(|&(j, _)| packable(j)) {
                continue;
            }
            let (sg, rhs) = if p.row_up[i].is_finite() && !p.row_lo[i].is_finite() {
                (1.0, p.row_up[i])
            } else if p.row_lo[i].is_finite() && !p.row_up[i].is_finite() {
                (-1.0, -p.row_lo[i])
            } else {
                continue;
            };
            let neg: Vec<(usize, f64)> = r.iter().filter(|&&(_, a)| sg * a < 0.0).map(|&(j, a)| (j, sg * a)).collect();
            let npos = r.len() - neg.len();
            if neg.len() > 1 || npos < 2 || rhs < -1e-9 || neg.iter().any(|&(j, _)| !is_bin(p, lo, up, j)) {
                continue;
            }
            // 集合詰めの行 (係数が全部 1、右辺 1 以下、開閉の列なし: 同じ箱に入れられない組・クリーク) は容量の行に数えない
            if neg.is_empty() && rhs <= 1.0 + 1e-9 && r.iter().all(|&(_, a)| sg * a == 1.0) {
                continue;
            }
            let (y, cy) = match neg.first() {
                Some(&(j, a)) => (Some(j), -a),
                None => (None, 0.0),
            };
            let cost = y.map_or(0.0, |j| p.cost[j]);
            let forced_open = y.is_none_or(|j| lo[j] >= 1.0);
            let forced_closed = y.is_some_and(|j| up[j] <= 0.0);
            bin_of_row[i] = Some((bins.len(), sg));
            bins.push(Bin { row: i, sg, cap_open: rhs + cy, y, cost, forced_open, forced_closed });
        }
        if bins.len() < 2 {
            if dbg {
                eprintln!("BINPACK detect: {nitem} item rows, {} bin rows", bins.len());
            }
            return None;
        }
        // 詰める列: 品目の行 1 本、箱の行 1 本 (正の係数)
        let mut cands: Vec<Vec<Cand>> = vec![Vec::new(); nitem];
        let mut packed = 0usize;
        let mut int_sizes = true;
        let mut is_pack = vec![false; n];
        for j in 0..n {
            if !packable(j) {
                continue;
            }
            let mut it: Option<usize> = None;
            let mut bn: Option<(usize, f64)> = None;
            let mut ok = true;
            for &(i, a) in &p.cols[j] {
                if let Some(k) = item_of_row[i] {
                    if it.is_some() {
                        ok = false;
                    }
                    it = Some(k);
                } else if let Some((b, sg)) = bin_of_row[i] {
                    if sg * a > 0.0 {
                        if bn.is_some() {
                            ok = false;
                        }
                        bn = Some((b, sg * a));
                    }
                }
            }
            if let (true, Some(k), Some((b, a))) = (ok, it, bn) {
                // 個数の列の上限が、行の個数と箱の容量から決まる数より小さい列は詰める列に数えない (動かさない重さとして扱う)
                let most = (demand[k] as f64).min(((bins[b].cap_open + 1e-9) / a).floor());
                if demand[k] > 1 && up[j] > 0.0 && up[j] < most {
                    continue;
                }
                packed += 1;
                is_pack[j] = true;
                if up[j] > 0.0 {
                    if (a - a.round()).abs() > 1e-9 {
                        int_sizes = false;
                    }
                    cands[k].push(Cand { bin: b, col: j, size: a });
                }
            }
        }
        // 候補のない品目 (詰める列のない品目) は動かさない品目として扱う ([`BinPack::improve`] では固定の重さ、作り方では作れない)。
        // 全部の品目に候補がなければ形なし
        let none = cands.iter().filter(|c| c.is_empty()).count();
        if packed == 0 || none == nitem {
            if dbg {
                eprintln!("BINPACK detect: {nitem} item rows, {} bin rows, {packed} packing columns, {none} items without a candidate", bins.len());
            }
            return None;
        }
        // 個数の行は、同じ列を指す品目を個数だけ並べる。並べた品目 × 候補の数が DP の手間の上限を超えるなら使わない
        if cands.iter().zip(&demand).filter(|&(_, &d)| d > 1).map(|(c, &d)| d.saturating_mul(c.len().max(1))).fold(0usize, usize::saturating_add) > DP_WORK {
            return None;
        }
        let mut items: Vec<Item> = Vec::with_capacity(nitem);
        for (grp, c) in cands.into_iter().enumerate() {
            let size = c.iter().map(|c| c.size).fold(0.0, f64::max);
            let it = Item { cands: Arc::new(c), grp, size };
            items.resize(items.len() + demand[grp], it);
        }
        if dbg {
            eprintln!("BINPACK detect: {nitem} item rows, {} bin rows, {packed} packing columns, {none} items without a candidate", bins.len());
        }
        if int_sizes {
            int_sizes = bins.iter().all(|b| (b.cap_open - b.cap_open.round()).abs() <= 1e-9);
        }
        let mut bin_order: Vec<usize> = (0..bins.len()).collect();
        bin_order.sort_by(|&a, &b| bins[a].cost.total_cmp(&bins[b].cost).then(a.cmp(&b)));
        Some(BinPack { items, bins, share: packed as f64 / n.max(1) as f64, bin_order, int_sizes, is_pack })
    }

    /// 詰める列の割合 (腕の事前の重み)
    pub(crate) fn share(&self) -> f64 {
        self.share
    }

    /// 大きさがみな整数か (直しの DP を使えるか)
    pub(crate) fn int_sizes(&self) -> bool {
        self.int_sizes
    }

    /// 品目の数と箱の数
    pub(crate) fn dims(&self) -> (usize, usize) {
        (self.items.len(), self.bins.len())
    }

    /// 品目 `k` を箱 `b` に入れる列と大きさ
    fn cand(&self, k: usize, b: usize) -> Option<&Cand> {
        self.items[k].cands.iter().find(|c| c.bin == b)
    }

    /// 割り当て (品目 → 箱) から問題全体の点を作る。詰める列・開閉の列のほかは今の範囲の 0 に近い値
    fn to_point(&self, p: &MipProblem, lo: &[f64], up: &[f64], asg: &[usize]) -> Vec<f64> {
        let mut x: Vec<f64> = (0..p.n).map(|j| 0.0f64.max(lo[j]).min(up[j])).collect();
        for it in &self.items {
            for c in it.cands.iter() {
                x[c.col] = 0.0;
            }
        }
        let mut open = vec![false; self.bins.len()];
        for (k, &b) in asg.iter().enumerate() {
            if let Some(c) = self.cand(k, b) {
                x[c.col] += 1.0;
                open[b] = true;
            }
        }
        for c in self.items.iter().flat_map(|it| it.cands.iter()) {
            x[c.col] = x[c.col].max(lo[c.col]);
        }
        for (b, bin) in self.bins.iter().enumerate() {
            if let Some(y) = bin.y {
                x[y] = if open[b] || bin.forced_open { 1.0 } else { 0.0f64.max(lo[y]) };
            }
        }
        x
    }

    /// 箱 `b` を開けられるか
    fn can_open(&self, b: usize) -> bool {
        !self.bins[b].forced_closed
    }

    /// FFD (`best_fit` が偽) か BFD (真) で割り当てを作る。どの箱にも入らない品目があれば `None`
    fn greedy(&self, best_fit: bool) -> Option<Vec<usize>> {
        let mut order: Vec<usize> = (0..self.items.len()).collect();
        order.sort_by(|&a, &b| self.items[b].size.total_cmp(&self.items[a].size).then(a.cmp(&b)));
        let mut load = vec![0.0f64; self.bins.len()];
        let mut open: Vec<bool> = self.bins.iter().map(|b| b.forced_open).collect();
        let mut asg = vec![usize::MAX; self.items.len()];
        for &k in &order {
            let mut pick: Option<(usize, f64)> = None;
            for &b in &self.bin_order {
                if !open[b] {
                    continue;
                }
                let Some(c) = self.cand(k, b) else { continue };
                let rest = self.bins[b].cap_open - load[b] - c.size;
                if rest < -1e-9 {
                    continue;
                }
                if !best_fit {
                    pick = Some((b, rest));
                    break;
                }
                if pick.is_none_or(|(_, r)| rest < r) {
                    pick = Some((b, rest));
                }
            }
            if pick.is_none() {
                for &b in &self.bin_order {
                    if open[b] || !self.can_open(b) {
                        continue;
                    }
                    let Some(c) = self.cand(k, b) else { continue };
                    if self.bins[b].cap_open - c.size >= -1e-9 {
                        open[b] = true;
                        pick = Some((b, 0.0));
                        break;
                    }
                }
            }
            let (b, _) = pick?;
            load[b] += self.cand(k, b).unwrap().size;
            asg[k] = b;
        }
        Some(asg)
    }

    /// 品目の集まり `ks` から、箱 `b` の容量 `cap` に最も詰まる部分集合を部分和の DP で選ぶ (大きさは整数)。`must` の品目は必ず入れる
    fn dp_fill(&self, b: usize, ks: &[usize], cap: f64, must: Option<usize>) -> Option<Vec<usize>> {
        let mut cap = cap.round() as i64;
        let mut chosen: Vec<usize> = Vec::new();
        if let Some(k) = must {
            let s = self.cand(k, b)?.size.round() as i64;
            if s > cap {
                return None;
            }
            cap -= s;
            chosen.push(k);
        }
        let cand: Vec<(usize, usize)> =
            ks.iter().filter(|&&k| Some(k) != must).filter_map(|&k| self.cand(k, b).map(|c| (k, c.size.round() as usize))).filter(|&(_, s)| s as i64 <= cap && s > 0).collect();
        if cap <= 0 || cand.is_empty() {
            return Some(chosen);
        }
        let cap = cap as usize;
        if (cap + 1).saturating_mul(cand.len()) > DP_WORK {
            return None;
        }
        // reach[c] = その和に最初に届いた品目の番号 (cand の添字) + 1。0 は未到達
        let mut reach = vec![0u32; cap + 1];
        let mut from = vec![0usize; cap + 1];
        reach[0] = u32::MAX;
        for (t, &(_, s)) in cand.iter().enumerate() {
            for c in (s..=cap).rev() {
                if reach[c] == 0 && reach[c - s] != 0 && (reach[c - s] == u32::MAX || (reach[c - s] as usize) <= t) {
                    reach[c] = t as u32 + 1;
                    from[c] = c - s;
                }
            }
        }
        let mut c = (0..=cap).rev().find(|&c| reach[c] != 0).unwrap_or(0);
        while c > 0 {
            let t = reach[c] as usize - 1;
            chosen.push(cand[t].0);
            c = from[c];
        }
        Some(chosen)
    }

    /// 部分和の DP で箱を 1 つずつ詰める割り当て (大きさが整数のときだけ)
    fn mbs(&self) -> Option<Vec<usize>> {
        if !self.int_sizes {
            return None;
        }
        let mut left: Vec<usize> = (0..self.items.len()).collect();
        left.sort_by(|&a, &b| self.items[b].size.total_cmp(&self.items[a].size).then(a.cmp(&b)));
        let mut asg = vec![usize::MAX; self.items.len()];
        let mut used = vec![false; self.bins.len()];
        // 既に開いている箱から先に詰める
        let mut order: Vec<usize> = self.bin_order.iter().copied().filter(|&b| self.bins[b].forced_open).collect();
        order.extend(self.bin_order.iter().copied().filter(|&b| !self.bins[b].forced_open && self.can_open(b)));
        for &b in &order {
            if left.is_empty() {
                break;
            }
            if used[b] {
                continue;
            }
            // 入れる品目: この箱に置ける、残りで一番大きいもの
            let Some(&big) = left.iter().find(|&&k| self.cand(k, b).is_some_and(|c| c.size <= self.bins[b].cap_open + 1e-9)) else { continue };
            let fill = self.dp_fill(b, &left, self.bins[b].cap_open, Some(big))?;
            used[b] = true;
            for &k in &fill {
                asg[k] = b;
            }
            left.retain(|k| !fill.contains(k));
        }
        if left.is_empty() { Some(asg) } else { None }
    }

    /// 作り方 3 つを試し、問題全体で実行可能なものの最良を返す
    pub(crate) fn construct(&self, p: &MipProblem, lo: &[f64], up: &[f64]) -> Option<Vec<f64>> {
        let mut best: Option<(f64, Vec<f64>)> = None;
        for asg in [self.greedy(false), self.greedy(true), self.mbs()].into_iter().flatten() {
            let x = self.to_point(p, lo, up, &asg);
            if p.is_feasible(&x, 1e-6) {
                let z = p.objective(&x);
                if best.as_ref().is_none_or(|(b, _)| z < *b) {
                    best = Some((z, x));
                }
            }
        }
        best.map(|(_, x)| x)
    }

    /// 点 `x` の割り当てを読む: 品目ごとに 1 の詰める列の箱 (詰める列でない列で置かれた品目は `None` で、動かさない)
    /// 個数の列は、列の値の数だけ同じ行の品目を順にその箱へ割り当てる
    fn read(&self, x: &[f64]) -> Vec<Option<usize>> {
        let mut asg = Vec::with_capacity(self.items.len());
        let mut k = 0;
        while k < self.items.len() {
            let it = &self.items[k];
            let len = self.items[k..].iter().take_while(|o| o.grp == it.grp).count();
            asg.extend(it.cands.iter().flat_map(|c| std::iter::repeat_n(Some(c.bin), x[c.col].round().max(0.0) as usize)).chain(std::iter::repeat(None)).take(len));
            k += len;
        }
        asg
    }

    /// 点 `x` で、箱ごとの詰める列でない列 (開閉の列を除く) の重さ
    fn fixed_load(&self, p: &MipProblem, x: &[f64]) -> Vec<f64> {
        self.bins
            .iter()
            .map(|b| p.rows[b.row].iter().filter(|&&(j, _)| !self.is_pack[j] && Some(j) != b.y).map(|&(j, a)| b.sg * a * x[j]).sum())
            .collect()
    }

    /// 下地の点 `x` の詰める列と開閉の列を、割り当て `asg` (動かす品目だけ) で書き換えた点
    fn rewrite(&self, p: &MipProblem, lo: &[f64], x: &[f64], asg: &[Option<usize>], fixed: &[f64]) -> Vec<f64> {
        let mut y = x.to_vec();
        for (k, it) in self.items.iter().enumerate() {
            if asg[k].is_none() {
                continue;
            }
            for c in it.cands.iter() {
                y[c.col] = 0.0;
            }
        }
        let mut open: Vec<bool> = fixed.iter().map(|&f| f > 1e-9).collect();
        for (k, a) in asg.iter().enumerate() {
            if let Some(b) = *a {
                let c = self.cand(k, b).unwrap();
                y[c.col] += 1.0;
                open[b] = true;
            }
        }
        for c in self.items.iter().zip(asg).filter(|(_, a)| a.is_some()).flat_map(|(it, _)| it.cands.iter()) {
            y[c.col] = y[c.col].max(lo[c.col]);
        }
        for (b, bin) in self.bins.iter().enumerate() {
            if let Some(j) = bin.y {
                y[j] = if open[b] || bin.forced_open { 1.0 } else { 0.0f64.max(lo[j]) };
            }
        }
        let _ = p;
        y
    }

    /// 暫定解 `x` から、箱を減らす直しを期限 `until` まで。良くなった実行可能な点を返す (なければ `None`)。
    ///
    /// 1 回の試し: 空ける箱の集まり L (開けて費用がかかり、詰める列でない列の重さがない箱。軽い順に `kfree` 個。失敗が続けば、軽い順の
    /// 候補の中を種 `seed` でずらす) の品目を「浮いた品目」F にする。ほかの開いた箱 B を 1 つずつ (巡ごとに順を混ぜて)、B の品目と F を
    /// 合わせた中から B を部分和の DP で最も詰め直す (B の詰まりは下がらない)。F の大きさの合計が減る間は巡を繰り返す。最後に F を L の箱に
    /// 部分和の DP で 1 箱ずつ詰め戻し、L のうち使った箱が L より少なければ箱が減る。
    /// `kfree` は 1 から始め、1 の試しが尽きたら 2、3 と増やす (`kfree_max` まで)。
    /// 詰める列でない列 (前処理がまとめた列など) で置かれた品目は動かさず、その重さは箱の容量から引く。
    pub(crate) fn improve(&self, p: &MipProblem, lo: &[f64], up: &[f64], x: &[f64], until: Instant, seed: u64) -> Option<Vec<f64>> {
        self.improve_k(p, lo, up, x, until, seed, 3, false)
    }

    /// [`Self::improve`] の本体 (空ける箱の数の上限 `kfree_max`)。`count` が真なら、手間 (部分和の DP の升目と、品目・候補をなめた数) を
    /// [`crate::ticks::LUM`] (配列の要素 1 つの操作の重み) に足し、手間の期限 ([`crate::ticks::left`]) が尽きたら止める (ALNS-CP の近傍 `packdp` だけ。ほかの呼び出しの時計は変えない)
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn improve_k(&self, p: &MipProblem, lo: &[f64], up: &[f64], x: &[f64], until: Instant, seed: u64, kfree_max: usize, count: bool) -> Option<Vec<f64>> {
        let _ = up;
        if !self.int_sizes {
            return None;
        }
        let mut asg = self.read(x);
        let fixed = self.fixed_load(p, x);
        if fixed.iter().any(|f| (f - f.round()).abs() > 1e-9) {
            return None;
        }
        if env_str!("ENOMOTO_MIP_BINPACK_DEBUG").is_some() {
            let used: std::collections::BTreeSet<usize> = asg.iter().flatten().copied().collect();
            eprintln!(
                "BINPACK improve: {} bins used by movable items, {} items pinned, {} bins with pinned load",
                used.len(),
                asg.iter().filter(|a| a.is_none()).count(),
                fixed.iter().filter(|&&f| f > 1e-9).count()
            );
        }
        let cap: Vec<f64> = self.bins.iter().zip(&fixed).map(|(b, f)| b.cap_open - f).collect();
        let mut best: Option<(f64, Vec<f64>)> = None;
        let mut rng = seed | 1;
        let mut next = move || {
            rng ^= rng << 13;
            rng ^= rng >> 7;
            rng ^= rng << 17;
            rng
        };
        let size = |k: usize, b: usize| self.cand(k, b).map_or(0.0, |c| c.size);
        let mut fails_in_row = 0usize;
        let mut kfree = 1usize;
        let spend = |n: usize| {
            if count {
                crate::ticks::add(crate::ticks::LUM, n as u64);
            }
        };
        let over = || count && crate::ticks::left() <= 0.0;
        while Instant::now() < until && !over() {
            spend(2 * asg.len() + 2 * self.bins.len());
            let mut members: Vec<Vec<usize>> = vec![Vec::new(); self.bins.len()];
            for (k, a) in asg.iter().enumerate() {
                if let Some(b) = *a {
                    members[b].push(k);
                }
            }
            let load: Vec<f64> = (0..self.bins.len()).map(|b| members[b].iter().map(|&k| size(k, b)).sum()).collect();
            let mut targets: Vec<usize> =
                (0..self.bins.len()).filter(|&b| !members[b].is_empty() && fixed[b] <= 1e-9 && !self.bins[b].forced_open && self.bins[b].cost > 0.0).collect();
            if targets.len() < kfree {
                break;
            }
            if fails_in_row >= targets.len() {
                // この数の試しは尽きた: 空ける箱を 1 つ増やす
                if kfree >= kfree_max || targets.len() <= kfree {
                    break;
                }
                kfree += 1;
                fails_in_row = 0;
            }
            targets.sort_by(|&a, &b| load[a].total_cmp(&load[b]).then(a.cmp(&b)));
            // 空ける箱: 軽い順の先頭 kfree 個。失敗が続いた分だけ、1 つを軽い順の後ろの箱と入れ替える
            let mut ls: Vec<usize> = targets[..kfree].to_vec();
            if fails_in_row > 0 {
                let i = (next() % kfree as u64) as usize;
                let j = kfree + (fails_in_row - 1) % (targets.len() - kfree).max(1);
                if j < targets.len() {
                    ls[i] = targets[j];
                }
            }
            let l0 = ls[0];
            let mut cur = asg.clone();
            let mut free: Vec<usize> = ls.iter().flat_map(|&l| members[l].iter().copied()).collect();
            let mut others: Vec<usize> = (0..self.bins.len()).filter(|&b| !ls.contains(&b) && (!members[b].is_empty() || fixed[b] > 1e-9)).collect();
            let mut free_sz: f64 = free.iter().map(|&k| self.items[k].size).sum();
            loop {
                for i in (1..others.len()).rev() {
                    let j = (next() % (i as u64 + 1)) as usize;
                    others.swap(i, j);
                }
                for &b in &others {
                    if free.is_empty() || Instant::now() >= until || over() {
                        break;
                    }
                    let inb: Vec<usize> = (0..cur.len()).filter(|&k| cur[k] == Some(b)).collect();
                    let ld: f64 = inb.iter().map(|&k| size(k, b)).sum();
                    let mut pool = inb.clone();
                    pool.extend(free.iter().copied().filter(|&k| self.cand(k, b).is_some()));
                    if pool.len() == inb.len() {
                        continue;
                    }
                    // 升目 (容量 + 1) × 品目と、箱の候補の線形探索 ([`Self::cand`])
                    spend(cur.len() + pool.len() * (cap[b].max(0.0) as usize + 1) + pool.iter().map(|&k| 3 * self.items[k].cands.len()).sum::<usize>());
                    let Some(fill) = self.dp_fill(b, &pool, cap[b], None) else { continue };
                    let fs: f64 = fill.iter().map(|&k| size(k, b)).sum();
                    if fs <= ld + 1e-9 {
                        continue;
                    }
                    for &k in &pool {
                        cur[k] = if fill.contains(&k) { Some(b) } else { Some(l0) };
                    }
                    // 浮いた品目 = この箱の詰め直しから外れた品目 + この箱に置けず候補に入らなかった浮いた品目
                    let mut nf: Vec<usize> = pool.iter().copied().filter(|k| !fill.contains(k)).collect();
                    nf.extend(free.iter().copied().filter(|k| !pool.contains(k)));
                    free = nf;
                }
                let fs2: f64 = free.iter().map(|&k| self.items[k].size).sum();
                if free.is_empty() || fs2 >= free_sz - 1e-9 || Instant::now() >= until || over() {
                    break;
                }
                free_sz = fs2;
            }
            // 浮いた品目を、空けた箱に大きい順で 1 箱ずつ部分和の DP で詰め戻す (空けた箱は費用の安い順)
            let mut lsort = ls.clone();
            lsort.sort_by(|&a, &b| self.bins[a].cost.total_cmp(&self.bins[b].cost).then(a.cmp(&b)));
            free.sort_by(|&a, &b| self.items[b].size.total_cmp(&self.items[a].size).then(a.cmp(&b)));
            let mut ok = true;
            for &l in &lsort {
                if free.is_empty() {
                    break;
                }
                let Some(&big) = free.iter().find(|&&k| self.cand(k, l).is_some_and(|c| c.size <= cap[l] + 1e-9)) else { continue };
                let Some(fill) = self.dp_fill(l, &free, cap[l], Some(big)) else {
                    ok = false;
                    break;
                };
                for &k in &fill {
                    cur[k] = Some(l);
                }
                free.retain(|k| !fill.contains(k));
            }
            if !ok || !free.is_empty() {
                fails_in_row += 1;
                continue;
            }
            spend(p.nnz + p.n);
            let y = self.rewrite(p, lo, x, &cur, &fixed);
            if !p.is_feasible(&y, 1e-6) {
                fails_in_row += 1;
                continue;
            }
            let z = p.objective(&y);
            let bz = best.as_ref().map_or(p.objective(x), |(b, _)| *b);
            if z < bz - 1e-9 {
                best = Some((z, y));
                asg = cur;
                fails_in_row = 0;
                kfree = 1;
            } else {
                // 箱は減らなかったが、詰め直しで偏りが増えた形は次の試しの出発点にする (目的値は同じ)
                if z <= bz + 1e-9 {
                    asg = cur;
                }
                fails_in_row += 1;
            }
        }
        best.map(|(_, x)| x)
    }

    /// 暫定解 `x` の開けた箱の費用が、容量から決まる下限に着いているか (着いていれば、箱を減らす直しに得はない)。
    /// 費用が正で、閉じられる箱だけを数える (`forced_open`・費用が 0 以下・動かさない重さのある箱は、開いている前提で空きを先に引く)。
    /// 残りの重さを入れるのに要る費用の下限は、箱の連続緩和 (費用 ÷ 容量の小さい順に、最後の 1 つは端数で) と、費用がみな同じときの
    /// 費用 × 箱の数 (容量の大きい順) の大きい方
    pub(crate) fn at_bin_bound(&self, p: &MipProblem, x: &[f64]) -> bool {
        let asg = self.read(x);
        let fixed = self.fixed_load(p, x);
        let mut used = vec![false; self.bins.len()];
        let mut need = 0.0f64;
        for (it, a) in self.items.iter().zip(&asg) {
            if let Some(b) = *a {
                used[b] = true;
                need += it.cands.iter().map(|c| c.size).fold(f64::INFINITY, f64::min);
            }
        }
        let mut cur = 0.0f64;
        let mut pay: Vec<(f64, f64)> = Vec::new();
        for (b, bin) in self.bins.iter().enumerate() {
            let cap = bin.cap_open - fixed[b];
            if bin.forced_closed || cap <= 0.0 {
                continue;
            }
            if bin.forced_open || bin.cost <= 0.0 || fixed[b] > 1e-9 {
                need -= cap;
            } else {
                pay.push((bin.cost, cap));
                if used[b] {
                    cur += bin.cost;
                }
            }
        }
        if need <= 1e-9 || cur <= 0.0 {
            return cur <= 0.0;
        }
        pay.sort_by(|a, b| (a.0 * b.1).total_cmp(&(b.0 * a.1)));
        let (mut lb, mut left) = (0.0f64, need);
        for &(c, cap) in &pay {
            let f = (left / cap).min(1.0);
            lb += c * f;
            left -= cap * f;
            if left <= 1e-9 {
                break;
            }
        }
        if pay.iter().all(|&(c, _)| c == pay[0].0) {
            // 費用が同じ: 上の順は容量の大きい順
            let (mut k, mut left) = (0usize, need);
            for &(_, cap) in &pay {
                if left <= 1e-9 {
                    break;
                }
                left -= cap;
                k += 1;
            }
            lb = lb.max(pay[0].0 * k as f64);
        }
        cur <= lb + 1e-9 * lb.abs().max(1.0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 品目 `sizes` を容量 `cap` の箱 `nb` 個に詰め、開けた箱の数を最小にする問題 (列: y_b、x_ib の順)
    fn bpp(sizes: &[f64], cap: f64, nb: usize) -> MipProblem {
        let ni = sizes.len();
        let n = nb + ni * nb;
        let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
        let (mut lo, mut up) = (Vec::new(), Vec::new());
        for i in 0..ni {
            rows.push((0..nb).map(|b| (nb + i * nb + b, 1.0)).collect());
            lo.push(1.0);
            up.push(1.0);
        }
        for b in 0..nb {
            let mut r: Vec<(usize, f64)> = vec![(b, -cap)];
            r.extend((0..ni).map(|i| (nb + i * nb + b, sizes[i])));
            rows.push(r);
            lo.push(f64::NEG_INFINITY);
            up.push(0.0);
        }
        let mut cost = vec![0.0; n];
        cost[..nb].iter_mut().for_each(|c| *c = 1.0);
        MipProblem::from_rows(vec![0.0; n], vec![1.0; n], cost, 0.0, 1.0, vec![true; n], rows, lo, up)
    }

    #[test]
    fn binpack_detects_and_packs() {
        // 最適は 2 箱 (6+4, 5+5)。FFD は 6+4, 5+5 で 2 箱
        let p = bpp(&[6.0, 5.0, 5.0, 4.0], 10.0, 4);
        let bp = BinPack::detect(&p, &p.col_lo, &p.col_up).expect("形");
        assert_eq!(bp.dims(), (4, 4));
        assert!(bp.share() > 0.7);
        let x = bp.construct(&p, &p.col_lo, &p.col_up).expect("解");
        assert!(p.is_feasible(&x, 1e-9));
        assert_eq!(p.objective(&x), 2.0);
    }

    #[test]
    fn binpack_dp_beats_ffd() {
        // FFD: 7 | 5+3 ... と 4 箱になりうる並び。DP (MBS) で 3 箱 (7+3, 5+5, 4+4+2)
        let p = bpp(&[7.0, 5.0, 5.0, 4.0, 4.0, 3.0, 2.0], 10.0, 7);
        let bp = BinPack::detect(&p, &p.col_lo, &p.col_up).unwrap();
        let x = bp.construct(&p, &p.col_lo, &p.col_up).unwrap();
        assert!(p.is_feasible(&x, 1e-9));
        assert_eq!(p.objective(&x), 3.0);
    }

    #[test]
    fn binpack_improve_empties_a_bin() {
        // 4 箱に分けた悪い解 (7 | 5+5 | 4+4 | 3+2) から 3 箱へ
        let sizes = [7.0, 5.0, 5.0, 4.0, 4.0, 3.0, 2.0];
        let p = bpp(&sizes, 10.0, 7);
        let bp = BinPack::detect(&p, &p.col_lo, &p.col_up).unwrap();
        let asg = [0usize, 1, 1, 2, 2, 3, 3];
        let x0 = bp.to_point(&p, &p.col_lo, &p.col_up, &asg);
        assert!(p.is_feasible(&x0, 1e-9));
        assert_eq!(p.objective(&x0), 4.0);
        let x = bp.improve(&p, &p.col_lo, &p.col_up, &x0, Instant::now() + std::time::Duration::from_secs(5), 1).expect("良くなる");
        assert!(p.is_feasible(&x, 1e-9));
        assert_eq!(p.objective(&x), 3.0);
    }

    #[test]
    fn binpack_bin_bound() {
        // 大きさの和 12、容量 5: 下限は 3 箱
        let p = bpp(&[4.0, 4.0, 2.0, 2.0], 5.0, 4);
        let bp = BinPack::detect(&p, &p.col_lo, &p.col_up).expect("形が見つかる");
        let four = bp.to_point(&p, &p.col_lo, &p.col_up, &[0, 1, 2, 3]);
        let three = bp.to_point(&p, &p.col_lo, &p.col_up, &[0, 1, 2, 2]);
        assert!(!bp.at_bin_bound(&p, &four));
        assert!(bp.at_bin_bound(&p, &three));
    }

    /// 個数の列にまとまった形: 大きさ `sizes[k]` の品目が `d[k]` 個、列は y_b、z_kb の順
    fn csp(sizes: &[f64], d: &[f64], cap: f64, nb: usize) -> MipProblem {
        let p = bpp(sizes, cap, nb);
        let (mut lo, mut up, mut cu) = (p.row_lo.clone(), p.row_up.clone(), p.col_up.clone());
        for (k, &dk) in d.iter().enumerate() {
            lo[k] = dk;
            up[k] = dk;
            for b in 0..nb {
                cu[nb + k * nb + b] = dk.min((cap / sizes[k]).floor());
            }
        }
        MipProblem::from_rows(p.col_lo.clone(), cu, p.cost.clone(), 0.0, 1.0, p.is_int.clone(), p.rows.iter().map(|r| r.to_vec()).collect::<Vec<_>>(), lo, up)
    }

    #[test]
    fn binpack_counts_merged_items() {
        // binpack_improve_empties_a_bin と同じ品目 (7, 5×2, 4×2, 3, 2) を個数の列にまとめた形
        let p = csp(&[7.0, 5.0, 4.0, 3.0, 2.0], &[1.0, 2.0, 2.0, 1.0, 1.0], 10.0, 7);
        assert!(BinPack::detect_with(&p, &p.col_lo, &p.col_up, false).is_none());
        let bp = BinPack::detect_with(&p, &p.col_lo, &p.col_up, true).expect("形");
        assert_eq!(bp.dims(), (7, 7));
        let x = bp.construct(&p, &p.col_lo, &p.col_up).expect("解");
        assert!(p.is_feasible(&x, 1e-9));
        assert_eq!(p.objective(&x), 3.0);
        let x0 = bp.to_point(&p, &p.col_lo, &p.col_up, &[0, 1, 1, 2, 2, 3, 3]);
        assert!(p.is_feasible(&x0, 1e-9));
        assert_eq!(p.objective(&x0), 4.0);
        assert_eq!(bp.read(&x0), [0, 1, 1, 2, 2, 3, 3].map(Some).to_vec());
        assert!(!bp.at_bin_bound(&p, &x0));
        let y = bp.improve(&p, &p.col_lo, &p.col_up, &x0, Instant::now() + std::time::Duration::from_secs(5), 1).expect("良くなる");
        assert!(p.is_feasible(&y, 1e-9));
        assert_eq!(p.objective(&y), 3.0);
        assert!(bp.at_bin_bound(&p, &y));
    }

    #[test]
    fn binpack_counts_scaled_rows() {
        // 前処理が書く形: 個数の行を個数で割って右辺を 1 にしたもの (d = 3 の 1/3 も)
        let q = csp(&[7.0, 5.0, 4.0, 3.0, 2.0], &[1.0, 2.0, 3.0, 1.0, 1.0], 10.0, 7);
        let mut rows: Vec<Vec<(usize, f64)>> = q.rows.iter().map(|r| r.to_vec()).collect();
        let (mut lo, mut up) = (q.row_lo.clone(), q.row_up.clone());
        for i in 0..rows.len() {
            if lo[i] == up[i] {
                let d = up[i];
                rows[i].iter_mut().for_each(|e| e.1 /= d);
                (lo[i], up[i]) = (1.0, 1.0);
            }
        }
        let p = MipProblem::from_rows(q.col_lo.clone(), q.col_up.clone(), q.cost.clone(), 0.0, 1.0, q.is_int.clone(), rows, lo, up);
        assert!(BinPack::detect_with(&p, &p.col_lo, &p.col_up, false).is_none());
        let bp = BinPack::detect_with(&p, &p.col_lo, &p.col_up, true).expect("形");
        assert_eq!(bp.dims(), (8, 7));
        let x = bp.construct(&p, &p.col_lo, &p.col_up).expect("解");
        assert!(p.is_feasible(&x, 1e-9) && q.is_feasible(&x, 1e-9));
        assert_eq!(p.objective(&x), 4.0);
    }

    #[test]
    fn binpack_counts_skip_tight_upper() {
        // 1 箱に 1 個までという上限のある個数の行は、詰める列に数えない (展開すると上限を破る詰め方を作るため)
        let mut p = csp(&[7.0, 5.0, 4.0, 3.0, 2.0], &[1.0, 2.0, 2.0, 1.0, 1.0], 10.0, 7);
        for b in 0..7 {
            p.col_up[7 + 7 + b] = 1.0;
        }
        let bp = BinPack::detect_with(&p, &p.col_lo, &p.col_up, true).expect("形");
        assert!((0..7).all(|b| !bp.is_pack[14 + b]));
        assert!(bp.is_pack[7] && bp.is_pack[21]);
    }

    #[test]
    fn binpack_counts_fall_back_to_plain_items() {
        // 詰める列みなの合計の行 `Σ x = 品目の数` を足すと、広げた読み方では列が 2 本の品目の行に入って形を失う。元の読み方に戻って見つける
        let q = bpp(&[7.0, 5.0, 5.0, 4.0], 10.0, 4);
        let mut rows: Vec<Vec<(usize, f64)>> = q.rows.iter().map(|r| r.to_vec()).collect();
        let sum: Vec<(usize, f64)> = (0..rows.len()).filter(|&i| q.row_lo[i] == q.row_up[i]).flat_map(|i| rows[i].clone()).collect();
        rows.push(sum);
        let (mut lo, mut up) = (q.row_lo.clone(), q.row_up.clone());
        lo.push(4.0);
        up.push(4.0);
        let p = MipProblem::from_rows(q.col_lo.clone(), q.col_up.clone(), q.cost.clone(), 0.0, 1.0, q.is_int.clone(), rows, lo, up);
        assert!(BinPack::detect_with(&p, &p.col_lo, &p.col_up, true).is_none());
        let plain = BinPack::detect_with(&p, &p.col_lo, &p.col_up, false).expect("形");
        assert_eq!(BinPack::detect_any(&p, &p.col_lo, &p.col_up, true).expect("形").dims(), plain.dims());
    }

    #[test]
    fn binpack_rejects_plain_rows() {
        // 品目の行がない問題は形なし
        let rows = vec![vec![(0usize, 1.0), (1, 2.0)], vec![(0, 3.0), (1, 1.0)]];
        let p = MipProblem::from_rows(vec![0.0; 2], vec![1.0; 2], vec![1.0; 2], 0.0, 1.0, vec![true; 2], rows, vec![f64::NEG_INFINITY; 2], vec![2.0; 2]);
        assert!(BinPack::detect(&p, &p.col_lo, &p.col_up).is_none());
    }

    #[test]
    fn binpack_improve_keeps_items_that_fit_only_some_bins() {
        // 品目 0 は箱 0・1 にしか置けない形 (箱 2・3 の列を範囲で 0 に固定)。直しの途中で取りこぼさず、実行可能な解だけを返す
        let sizes = [7.0, 5.0, 5.0, 4.0, 4.0, 3.0, 2.0];
        let p = bpp(&sizes, 10.0, 7);
        let mut up = p.col_up.clone();
        for b in 2..7 {
            up[7 + b] = 0.0;
        }
        let bp = BinPack::detect(&p, &p.col_lo, &up).unwrap();
        let asg = [0usize, 1, 1, 2, 2, 3, 3];
        let x0 = bp.to_point(&p, &p.col_lo, &up, &asg);
        for seed in 1..20 {
            if let Some(x) = bp.improve(&p, &p.col_lo, &up, &x0, Instant::now() + std::time::Duration::from_millis(200), seed) {
                assert!(p.is_feasible(&x, 1e-9));
                assert!((0..p.n).all(|j| x[j] <= up[j]));
                assert!(p.objective(&x) < p.objective(&x0));
            }
        }
    }
}

/// FJLCG の腕 6 `BINPACK` を作る ([`super::fjlcg::xarms`] から)。`ENOMOTO_MIP_FJLCG` に文字 `f` がなければ、型の割合 (`knap`・`assign`)
/// のどちらかが 0 なら、形がなければ `None`。重みは詰める列の割合
pub(crate) fn xarm(sp: &MipProblem, st: &super::structype::StructType, _seed: u64) -> Option<(Box<dyn super::fjlcg::XArm>, f64)> {
    if !super::fjlcg::has('f') || !gate(st) {
        return None;
    }
    let bp = BinPack::detect(sp, &sp.col_lo, &sp.col_up)?;
    let w = bp.share();
    Some((Box::new(PackArm { bp, built: false }), w))
}

/// FJLCG の腕 6 の状態
struct PackArm {
    bp: BinPack,
    /// 作る方を回したか (版ごとに 1 回)
    built: bool,
}

impl super::fjlcg::XArm for PackArm {
    fn run(&mut self, cx: &super::fjlcg::XCtx) -> Option<Vec<f64>> {
        let better = |y: &[f64]| cx.best.is_none_or(|(z, _)| cx.sp.objective(y) < z);
        if !self.built {
            self.built = true;
            if let Some(x) = self.bp.construct(cx.sp, cx.lo, cx.up) {
                if better(&x) {
                    return Some(x);
                }
            }
        }
        let (_, xb) = cx.best?;
        if cx.stop.load(std::sync::atomic::Ordering::Relaxed) {
            return None;
        }
        let until = cx.t_end.min(Instant::now() + std::time::Duration::from_secs_f64(cx.secs.max(0.0)));
        self.bp.improve(cx.sp, cx.lo, cx.up, xb, until, cx.seed).filter(|y| better(y))
    }
    fn needs_best(&self) -> bool {
        false
    }
    fn dead(&self) -> bool {
        // 作り終えて、直しの DP が使えない (大きさが整数でない) なら、もう選ばない
        self.built && !self.bp.int_sizes()
    }
}


/// 診断 `ENOMOTO_MIP_BINPACK_DETECT_ONLY` (既定は切、analysis/structheur_20261218): 前処理の後の問題で型の割合と詰め込みの検出だけを
/// 一行に出す (呼ぶ側でプロセスを終える。どの問題で発火するかを数える用)
pub(crate) fn detect_report(p: &MipProblem) {
    let t0 = std::time::Instant::now();
    let st = super::structype::analyze(p);
    let gate = gate(&st);
    let bp = if gate { BinPack::detect(p, &p.col_lo, &p.col_up) } else { None };
    match bp {
        Some(b) => {
            let (ni, nb) = b.dims();
            eprintln!("MIP: BINPACK_DETECT: fire {ni} items, {nb} bins, share {:.3}, int sizes {} (knap {:.3}, assign {:.3}, {:.3}s)", b.share(), b.int_sizes(), st.shares.knap, st.shares.assign, t0.elapsed().as_secs_f64());
        }
        None => eprintln!("MIP: BINPACK_DETECT: none gate {gate} (knap {:.3}, assign {:.3}, {:.3}s)", st.shares.knap, st.shares.assign, t0.elapsed().as_secs_f64()),
    }
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// 詰め込みの形 (求解ごとに 1 回探し、`self.bpk` に覚える)。型の割合の `knap`・`assign` のどちらかが 0 なら探さない
    pub(super) fn binpack_get(&mut self) -> Option<Arc<BinPack>> {
        if self.bpk.is_none() {
            let p = self.p;
            let st = super::structype::analyze(p);
            let bp = if gate(&st) { BinPack::detect(p, &self.dom.global_lo, &self.dom.global_up).map(Arc::new) } else { None };
            if self.params.verbose && !self.params.submip {
                match &bp {
                    Some(b) => {
                        let (ni, nb) = b.dims();
                        eprintln!("MIP: BINPACK: {ni} items, {nb} bins, share {:.3} (structype knap {:.3}, assign {:.3})", b.share(), st.shares.knap, st.shares.assign);
                    }
                    None => eprintln!("MIP: BINPACK: no packing structure (structype knap {:.3}, assign {:.3})", st.shares.knap, st.shares.assign),
                }
            }
            self.bpk = Some(bp);
        }
        self.bpk.clone().flatten()
    }

    /// 根のヒューリスティクス `binpack`: FFD・BFD・部分和 DP で作った解と、暫定解 (あれば良い方) からの直しを渡す。暫定解が良くなれば真
    pub(super) fn binpack_heur(&mut self) -> bool {
        let Some(bp) = self.binpack_get() else { return false };
        let p = self.p;
        let (glo, gup) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        let z0 = self.incumbent.as_ref().map_or(f64::INFINITY, |(z, _)| *z);
        let mut base = self.incumbent.as_ref().map(|(_, x)| x.clone());
        if let Some(x) = bp.construct(p, &glo, &gup) {
            let better = base.as_ref().is_none_or(|b| p.objective(&x) < p.objective(b));
            self.try_incumbent(x.clone());
            if better {
                base = Some(x);
            }
        }
        if let Some(b) = base {
            let until = self.deadline_in(f64::INFINITY);
            if let Some(y) = bp.improve(p, &glo, &gup, &b, until, self.params.seed ^ 0xB1_9ACC) {
                self.try_incumbent(y);
            }
        }
        self.incumbent.as_ref().is_some_and(|(z, _)| *z < z0)
    }

    /// ALNS-CP の近傍 17 番 `packdp`: 暫定解を DP で直した解 (箱が減らなければ `None`)。形がなければ外側の `None` (その求解では選ばない)
    pub(super) fn binpack_direct(&mut self, inc: &[f64], seed: u64) -> Option<Option<Vec<f64>>> {
        let bp = self.binpack_get()?;
        let p = self.p;
        let (glo, gup) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        let until = self.deadline_in(self.alns_secs_cap.unwrap_or(f64::INFINITY));
        Some(bp.improve_k(p, &glo, &gup, inc, until, seed, 3, true))
    }

    /// 試作 `ENOMOTO_MIP_PACKALNS` ([`alns_on`]): ALNS-CP の近傍 `packdp` をこの回の候補に入れるか。入れるなら腕の重み (詰める列の割合)。
    /// 詰め込みの形がない・大きさが整数でない・暫定解の箱がもう下限 ([`BinPack::at_bin_bound`]) なら `None` (その回の選び方は今までと同じ)
    pub(super) fn packalns_weight(&mut self) -> Option<f64> {
        if !alns_on() || self.params.submip {
            return None;
        }
        let bp = self.binpack_get()?;
        if !bp.int_sizes() || self.incumbent.as_ref().is_none_or(|(_, x)| bp.at_bin_bound(self.p, x)) {
            return None;
        }
        Some(bp.share())
    }
}
