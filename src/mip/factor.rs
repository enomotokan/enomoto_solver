//! 試作 `ENOMOTO_MIP_FACTOR` (既定オフ、analysis/factor_20261202): 共通部分のくくり出し。
//!
//! 多くの行に共通する部分の和 (同じ列の組で、係数が行ごとの定数倍) を新しい列 `y = Σ_j b_j x_j` に置き換え、非零を減らす
//! (CP-SAT の前処理の FindBigVerticalLinearOverlap・FindBigHorizontalLinearOverlap にあたる)。行の組 R と列の組 C で、
//! 係数が `a_ij = c_i b_j` (階数 1 の塊) のとき、R の各行の C の部分を `c_i y` にし、定義の行 `y - Σ_j b_j x_j = 0` を足す。
//! 非零は `|R| |C|` から `|R| + |C| + 1` になるので、減るとき (`|R| |C| > |R| + |C| + 1`) だけ行う (新しい閾値は置かない)。
//!
//! 塊の探し方 (貪欲): 列を長い順に軸 `p` に取り、`p` を含む行で、ほかの列 `k` の係数と `p` の係数の比が同じ行が一番多い `(k, 比)` を足していく
//! (行は比の合う行だけに減る)。行が 2 本を割るまで続け、その途中で減る非零が一番多い形を採る。くくり出した要素は次の塊に使わない。
//! 新しい列は費用 0、境界は定義の行から決まる範囲 (無限もあり)。C の列が全部整数で、`b` を (共通の倍率で) 互いに素な整数にできれば整数列にする。
//! 後処理は要らない (新しい列は元の列の和で決まり、尺度を戻す段 ([`crate::presolve::scaling::unscale_x`]) で元の列数に詰まる)。
//!
//! 値: `1` (くくり出す)、`c` (数えるだけで問題を変えない)、`cx` (数えて 1 行出したらプロセスを終える、数え上げの計測用)、`v` (ログなしでも 1 行出す)、
//! `u` (収穫の逓減で止めない、比べ用)。手間は前処理と同じ単位で数えて前処理の手間に足し、この問題の前処理のほかの段の効率を下回ったら止める ([`apply`])。
//! 置き場所は既定で ROWCLEAN の後・構造の検出 (`build_prestruct`) の前。値に `q` があれば ROWDOM の後・成分分解と対称性の検出の前
//! (どちらも対称性の検出より前: 新しい列を含めた問題で対称性を探すので、生成元は新しい列も正しく写す)。

use super::problem::MipProblem;
use std::cmp::Reverse;
use std::collections::BTreeSet;
use crate::fixhash::HashMap;

/// `ENOMOTO_MIP_FACTOR` の値 (`0`・`off` は使わない)
pub(crate) fn mode() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_FACTOR").filter(|v| *v != "0" && *v != "off")
}

/// 1 つの塊: 行 `(i, c_i)` と列 `(j, b_j)` (`a_ij = c_i b_j`)
pub(crate) struct Block {
    pub(crate) rows: Vec<(usize, f64)>,
    pub(crate) cols: Vec<(usize, f64)>,
}

impl Block {
    fn saved(&self) -> i64 {
        saved(self.rows.len(), self.cols.len())
    }
}

/// 行 r 本・列 c 本の塊をくくり出して減る非零の数
fn saved(r: usize, c: usize) -> i64 {
    (r * c) as i64 - (r + c + 1) as i64
}

/// 比を相対 2^-36 ほどの刻みに丸めた鍵 (同じ比の行を数える用。採った塊は係数で確かめ直す)
fn key(r: f64) -> i64 {
    if r == 0.0 || !r.is_finite() {
        return 0;
    }
    let e = r.abs().log2().floor();
    let m = r.abs() / e.exp2();
    let q = (m * (1u64 << 36) as f64).round() as i64;
    let s = if r < 0.0 { -1 } else { 1 };
    s * (((e as i64 + 2048) << 40) + q)
}

/// 係数が `c b` に合うか (相対 1e-9)
fn close(a: f64, b: f64) -> bool {
    (a - b).abs() <= 1e-9 * a.abs().max(b.abs()).max(1e-300)
}

/// (k, 比の鍵) ごとの行の数のうち 2 本以上のもの。作るときに並べて数え、あとは行が抜けるたびに減らすだけ (増えない) なので、
/// 1 本以下になった組は捨てる (もう選ばれない)。`top` は (行の数の多い順, k, 鍵) の並び
struct Counter {
    cnt: HashMap<(usize, i64), u32>,
    top: BTreeSet<(Reverse<u32>, usize, i64)>,
    /// 1 段目だけ: 組ごとの行 (番号の昇順。抜けた行も残るので、使うときに軸の行の印で外す)
    rows: HashMap<(usize, i64), Vec<usize>>,
}

impl Counter {
    /// `keys` は (k, 鍵, 行)。`keep_rows` なら組ごとの行も持つ
    fn build(keys: &mut [(usize, i64, usize)], keep_rows: bool) -> Counter {
        keys.sort_unstable();
        let mut c = Counter { cnt: HashMap::default(), top: BTreeSet::new(), rows: HashMap::default() };
        let mut s0 = 0;
        for t in 1..=keys.len() {
            if t == keys.len() || (keys[t].0, keys[t].1) != (keys[s0].0, keys[s0].1) {
                if t - s0 >= 2 {
                    let kq = (keys[s0].0, keys[s0].1);
                    c.cnt.insert(kq, (t - s0) as u32);
                    c.top.insert((Reverse((t - s0) as u32), kq.0, kq.1));
                    if keep_rows {
                        c.rows.insert(kq, keys[s0..t].iter().map(|e| e.2).collect());
                    }
                }
                s0 = t;
            }
        }
        c
    }
    fn dec(&mut self, kq: (usize, i64)) {
        if let Some(c) = self.cnt.get_mut(&kq) {
            self.top.remove(&(Reverse(*c), kq.0, kq.1));
            *c -= 1;
            if *c >= 2 {
                self.top.insert((Reverse(*c), kq.0, kq.1));
            } else {
                self.cnt.remove(&kq);
            }
        }
    }
    /// 上界に使う候補の数 (2 本以上の組の数。C に入れた列の組も含むので緩い)
    fn n2(&self) -> usize {
        self.cnt.len()
    }
}

/// 塊を探す。`free[j]` が偽の列 (固定された列) は使わない。`stop` が真になれば、それまでに見つけた塊を返す。
/// `enough(手間, 減った非零)` が真になっても止める (収穫の逓減、軸ごと・塊ごとに見る)。
/// 手間 `work` は (1 段目の数えを作った要素の数, 段 2 の数えを作った要素の数, 行が抜けて数えから引いた要素の数, そのほかの行・列の走査)
pub(crate) fn find_blocks(n: usize, rows: &[Vec<(usize, f64)>], free: &[bool], stop: &dyn Fn() -> bool, enough: &dyn Fn(u64, i64) -> bool, work: &mut [u64; 4], budget_hit: &mut bool) -> Vec<Block> {
    // 今の行 (まだくくり出していない自由な列の要素) と、列ごとの行
    let mut rw: Vec<Vec<(usize, f64)>> = rows.iter().map(|r| r.iter().copied().filter(|&(j, a)| j < n && free[j] && a != 0.0).collect()).collect();
    let mut cl: Vec<Vec<usize>> = vec![Vec::new(); n];
    for (i, r) in rw.iter().enumerate() {
        for &(j, _) in r {
            cl[j].push(i);
        }
    }
    let mut order: Vec<usize> = (0..n).filter(|&j| cl[j].len() >= 2).collect();
    order.sort_by_key(|&j| (std::cmp::Reverse(cl[j].len()), j));
    let coef = |rw: &Vec<Vec<(usize, f64)>>, i: usize, j: usize| -> Option<f64> { rw[i].binary_search_by_key(&j, |e| e.0).ok().map(|k| rw[i][k].1) };
    let mut blocks = Vec::new();
    let mut keys: Vec<(usize, i64, usize)> = Vec::new();
    let mut in_c = vec![false; n];
    // 軸 p の今の行の印 (行を絞るときに、選んだ列 k の行だけをたどって軸の行かを見る)
    let mut in_p = vec![false; rw.len()];
    let mut saved_tot = 0i64;
    for &p in &order {
        if cl[p].len() < 2 {
            continue;
        }
        if enough(work.iter().sum(), saved_tot) {
            *budget_hit = true;
            return blocks;
        }
        // 1 段目 (行は軸 p の行の全部) の数え。塊を取るたびに数え直さず、抜けた行の分を引いて使い回す
        // (app1-2 は 13295 行の列を軸に 3 行の塊を何千回も取り、数え直しで行の数の 2 乗の手間になっていた)
        keys.clear();
        for &i in &cl[p] {
            let ap = coef(&rw, i, p).unwrap();
            for &(k, a) in &rw[i] {
                if k != p {
                    keys.push((k, key(a / ap), i));
                }
            }
        }
        work[0] += keys.len() as u64;
        let mut c1 = Counter::build(&mut keys, true);
        for &i in &cl[p] {
            in_p[i] = true;
        }
        work[3] += cl[p].len() as u64;
        loop {
            if stop() {
                return blocks;
            }
            if enough(work.iter().sum(), saved_tot) {
                *budget_hit = true;
                for &i in &cl[p] {
                    in_p[i] = false;
                }
                return blocks;
            }
            if cl[p].len() < 2 {
                break;
            }
            // 今の行と軸 p の係数。`None` は軸の行の全部 (作らずにおく。app1-2 は 13295 行の軸で 3 行の塊を何千回も取り、
            // 塊ごとに全部の行を作って絞ると行の数 × 塊の数の手間になっていた)
            let mut rr: Option<Vec<(usize, f64)>> = None;
            let all_rows = |rw: &Vec<Vec<(usize, f64)>>, cl: &Vec<Vec<usize>>| -> Vec<(usize, f64)> { cl[p].iter().map(|&i| (i, coef(rw, i, p).unwrap())).collect() };
            let mut cc: Vec<(usize, f64)> = vec![(p, 1.0)];
            in_c[p] = true;
            let mut best: Option<(i64, Vec<(usize, f64)>, Vec<(usize, f64)>)> = None;
            // 段 2 の数え (行が軸の全部から減った後の今の行のもの)。最初に減ったときに作り、あとは抜けた行の分を引く
            let mut c2: Option<Counter> = None;
            loop {
                let ctr = c2.as_ref().unwrap_or(&c1);
                let r = rr.as_ref().map_or(cl[p].len(), |v| v.len());
                // 一番多い (k, 比)。同数なら列の番号・鍵の小さい方 (決定的)。C に入れた列は飛ばす
                let Some(&(Reverse(c0), k0, q0)) = ctr.top.iter().find(|e| !in_c[e.1]) else { break };
                // 上界: 行はこれ以上増えず、列は候補を全部足しても `|C| + 候補` 本。それで今の一番を越えなければ打ち切る
                if saved(r, cc.len() + ctr.n2()) <= best.as_ref().map_or(0, |b| b.0) {
                    break;
                }
                if c0 as usize == r {
                    // 今の行の全部で比の合う列は、行を減らさないので全部足す (1 本ずつ足す貪欲と同じ結果)。同じ列が 2 つの鍵で出ることはない
                    let full: Vec<usize> = ctr.top.iter().take_while(|e| e.0 .0 as usize == r).filter(|e| !in_c[e.1]).map(|e| e.1).collect();
                    let (i0, a0) = match &rr {
                        Some(v) => v[0],
                        None => (cl[p][0], coef(&rw, cl[p][0], p).unwrap()),
                    };
                    for k in full {
                        cc.push((k, coef(&rw, i0, k).unwrap() / a0));
                        in_c[k] = true;
                    }
                } else {
                    let mut ratio = None;
                    match rr.as_mut() {
                        None => {
                            // 軸の行の全部から絞る: 1 段目の数えが持つ組 (k0, q0) の行のうち、まだ軸の行のもの (番号の昇順なので、
                            // 軸の行を順に見て絞るのと同じ順)
                            work[3] += c1.rows[&(k0, q0)].len() as u64;
                            let v: Vec<(usize, f64)> = c1.rows[&(k0, q0)]
                                .iter()
                                .filter(|&&i| in_p[i])
                                .map(|&i| {
                                    let ap = coef(&rw, i, p).unwrap();
                                    ratio.get_or_insert(coef(&rw, i, k0).unwrap() / ap);
                                    (i, ap)
                                })
                                .collect();
                            rr = Some(v);
                        }
                        Some(v) => {
                            let mut gone: Vec<(usize, f64)> = Vec::new();
                            work[3] += v.len() as u64;
                            v.retain(|&(i, ap)| match coef(&rw, i, k0) {
                                Some(a) if key(a / ap) == q0 => {
                                    ratio.get_or_insert(a / ap);
                                    true
                                }
                                _ => {
                                    gone.push((i, ap));
                                    false
                                }
                            });
                            // 段 2 の数えから抜けた行の分を引く
                            if let Some(c) = c2.as_mut() {
                                for &(i, ap) in &gone {
                                    for &(k, a) in &rw[i] {
                                        c.dec((k, key(a / ap)));
                                    }
                                    work[2] += rw[i].len() as u64;
                                }
                            }
                        }
                    }
                    cc.push((k0, ratio.unwrap()));
                    in_c[k0] = true;
                    if c2.is_none() {
                            keys.clear();
                            for &(i, ap) in rr.as_ref().unwrap() {
                                for &(k, a) in &rw[i] {
                                    if !in_c[k] {
                                        keys.push((k, key(a / ap), i));
                                    }
                                }
                            }
                            work[1] += keys.len() as u64;
                            c2 = Some(Counter::build(&mut keys, false));
                    }
                }
                let nr = rr.as_ref().map_or(cl[p].len(), |v| v.len());
                let s = saved(nr, cc.len());
                if s > best.as_ref().map_or(0, |b| b.0) {
                    work[3] += nr as u64;
                    best = Some((s, rr.clone().unwrap_or_else(|| all_rows(&rw, &cl)), cc.clone()));
                }
            }
            for &(k, _) in &cc {
                in_c[k] = false;
            }
            let Some((_, rr, cc)) = best else { break };
            // 係数で確かめ直す (鍵の丸めで外れた行は外す)
            let rr: Vec<(usize, f64)> = rr.into_iter().filter(|&(i, ap)| cc.iter().all(|&(j, b)| coef(&rw, i, j).is_some_and(|a| close(a, ap * b)))).collect();
            let blk = Block { rows: rr, cols: cc };
            if blk.saved() <= 0 {
                break;
            }
            // 塊の列の印 (行から外すときに列ごとに塊の列を探すと、長い行と大きな塊 (bab2 の 8x25898) で 2 乗の手間になる)
            for &(j, _) in &blk.cols {
                in_c[j] = true;
            }
            for &(i, ap) in &blk.rows {
                in_p[i] = false;
                // 行 i は軸 p の行から抜けるので、1 段目の数えから引く
                for &(k, a) in &rw[i] {
                    if k != p {
                        c1.dec((k, key(a / ap)));
                    }
                }
                work[2] += rw[i].len() as u64;
                rw[i].retain(|&(j, _)| !in_c[j]);
            }
            for &(j, _) in &blk.cols {
                in_c[j] = false;
            }
            for &(j, _) in &blk.cols {
                work[3] += cl[j].len() as u64;
                cl[j].retain(|i| blk.rows.binary_search_by_key(i, |e| e.0).is_err());
            }
            saved_tot += blk.saved();
            blocks.push(blk);
        }
        for &i in &cl[p] {
            in_p[i] = false;
        }
        // 診断 `ENOMOTO_MIP_FACTOR_TRACE`: 軸ごとの (順, 列の行の数, 手間の累計, 減った非零の累計)
        if env_str!("ENOMOTO_MIP_FACTOR_TRACE").is_some() {
            eprintln!("FACTOR_TRACE {} {} {} {}", p, cl[p].len(), work.iter().sum::<u64>(), saved_tot);
        }
    }
    blocks
}

fn gcd(a: i64, b: i64) -> i64 {
    if b == 0 { a.abs() } else { gcd(b, a % b) }
}

/// 塊の列の係数 `b` を、C の列が全部整数で互いに素な整数にできるならそうする (行の係数 `c` に倍率を移す)。整数にできたら真
fn normalize(blk: &mut Block, is_int: &[bool]) -> bool {
    let bmin = blk.cols.iter().map(|&(_, b)| b.abs()).fold(f64::INFINITY, f64::min);
    let s0 = if blk.cols[0].1 < 0.0 { -bmin } else { bmin };
    let scaled: Vec<f64> = blk.cols.iter().map(|&(_, b)| b / s0).collect();
    let all_int = blk.cols.iter().all(|&(j, _)| is_int[j]);
    let integral = all_int && scaled.iter().all(|&v| (v - v.round()).abs() <= (1e-9 * v.abs().max(1.0)).min(1e-6) && v.abs() < 1e9);
    let s = if integral {
        let g = scaled.iter().fold(0i64, |g, &v| gcd(g, v.round() as i64));
        for (e, &v) in blk.cols.iter_mut().zip(&scaled) {
            e.1 = (v.round() as i64 / g) as f64;
        }
        s0 * g as f64
    } else {
        for (e, &v) in blk.cols.iter_mut().zip(&scaled) {
            e.1 = v;
        }
        s0
    };
    for e in blk.rows.iter_mut() {
        e.1 *= s;
    }
    integral
}

/// 塊をくくり出した問題を作る (見つからなければ `None`)。新しい列は `prob.n` 以降に、定義の行は `prob.m` 以降に足す。
/// 返す塊は列の番号の順 (`prob.n + t` が塊 `t`)。`count_only` なら数えて出すだけ
/// `eff` は前処理のほかの段の平均の効率 (外した非零 ÷ 使った手間 ([`crate::ticks::total`]))。`None` なら逓減では止めない。
/// くくり出しの手間は前処理と同じ単位 ([`crate::ticks::PRE`]) で数えて足す (前処理の手間の予算・期限を共有する)。
/// 逓減の打ち切り: 使った手間 (重み付き) が「行列を 1 回読む手間 (非零 × 重み)」+「これまでに減らした非零 ÷ `eff`」を越えたら止める
/// (どの段も行列を少なくとも 1 回読むので、その分は効率を問わずに使う。軸 1 本の 1 段目の数えはそれを越えない)
pub(crate) fn apply(prob: &MipProblem, verbose: bool, count_only: bool, stop: &dyn Fn() -> bool, eff: Option<f64>) -> Option<(MipProblem, Vec<Block>)> {
    let t0 = std::time::Instant::now();
    let free: Vec<bool> = (0..prob.n).map(|j| prob.col_lo[j] < prob.col_up[j]).collect();
    let mut work = [0u64; 4];
    let w = crate::ticks::weight(crate::ticks::PRE);
    let pass = prob.nnz as f64 * w;
    let enough = |wk: u64, saved: i64| -> bool {
        match eff {
            Some(e) if e > 0.0 => wk as f64 * w > pass + saved as f64 / e,
            // ほかの段が非零を外していなければ、減らせる限り続ける (止めは前処理の期限・手間の予算だけ)。何も減らないなら 1 回読む分で止める
            Some(_) => saved == 0 && wk as f64 * w > pass,
            None => false,
        }
    };
    let mut hit = false;
    let mut blocks = find_blocks(prob.n, &prob.rows, &free, stop, &enough, &mut work, &mut hit);
    let wsum: u64 = work.iter().sum();
    crate::ticks::add(crate::ticks::PRE, wsum);
    let tot: i64 = blocks.iter().map(|b| b.saved()).sum();
    let nr: usize = blocks.iter().map(|b| b.rows.len()).sum();
    let nc: usize = blocks.iter().map(|b| b.cols.len()).sum();
    let ints: Vec<bool> = blocks.iter_mut().map(|b| normalize(b, &prob.is_int)).collect();
    let nint = ints.iter().filter(|&&v| v).count();
    let big = blocks.iter().map(|b| (b.rows.len(), b.cols.len())).max_by_key(|&(r, c)| saved(r, c)).unwrap_or((0, 0));
    if verbose || count_only {
        eprintln!(
            "MIP: FACTOR: {} blocks ({} integer), {} row parts, {} columns, saved nnz {} of {} (largest {}x{}){}{} work {:?} ticks {:.3e} presolve eff {:.3e} ({:.3}s{})",
            blocks.len(),
            nint,
            nr,
            nc,
            tot,
            prob.nnz,
            big.0,
            big.1,
            if stop() { ", stopped" } else { "" },
            if hit { ", diminishing returns" } else { "" },
            work,
            wsum as f64 * w,
            eff.unwrap_or(f64::NAN),
            t0.elapsed().as_secs_f64(),
            if count_only { ", count only" } else { "" }
        );
    }
    if count_only || blocks.is_empty() {
        return None;
    }
    let n0 = prob.n;
    let (mut col_lo, mut col_up, mut cost, mut is_int) = (prob.col_lo.clone(), prob.col_up.clone(), prob.cost.clone(), prob.is_int.clone());
    let (mut rows, mut row_lo, mut row_up) = (prob.rows.clone(), prob.row_lo.clone(), prob.row_up.clone());
    // 行ごとに、外す列と足す (新しい列, 係数)
    let mut add: HashMap<usize, Vec<(usize, f64)>> = HashMap::default();
    for (t, blk) in blocks.iter().enumerate() {
        let y = n0 + t;
        let (mut lo, mut up) = (0.0f64, 0.0f64);
        for &(j, b) in &blk.cols {
            let (l, u) = if b > 0.0 { (b * prob.col_lo[j], b * prob.col_up[j]) } else { (b * prob.col_up[j], b * prob.col_lo[j]) };
            lo += if l.is_nan() { f64::NEG_INFINITY } else { l };
            up += if u.is_nan() { f64::INFINITY } else { u };
        }
        col_lo.push(lo);
        col_up.push(up);
        cost.push(0.0);
        is_int.push(ints[t]);
        for &(i, c) in &blk.rows {
            add.entry(i).or_default().push((y, c));
        }
        let mut def: Vec<(usize, f64)> = blk.cols.iter().map(|&(j, b)| (j, -b)).collect();
        def.sort_by_key(|e| e.0);
        def.push((y, 1.0));
        rows.push(def);
        row_lo.push(0.0);
        row_up.push(0.0);
    }
    let mut mark = vec![false; n0];
    for blk in &blocks {
        for &(j, _) in &blk.cols {
            mark[j] = true;
        }
        for &(i, _) in &blk.rows {
            rows[i].retain(|&(j, _)| j >= n0 || !mark[j]);
        }
        for &(j, _) in &blk.cols {
            mark[j] = false;
        }
    }
    for (i, mut ys) in add {
        ys.sort_by_key(|e| e.0);
        rows[i].extend(ys);
    }
    let mut q = MipProblem::from_rows(col_lo, col_up, cost, prob.offset, prob.sense_sign, is_int, rows, row_lo, row_up);
    q.conflict_edges = prob.conflict_edges.clone();
    q.implied_bounds = prob.implied_bounds.clone();
    if verbose {
        eprintln!("MIP: FACTOR: {} x {} (nnz {}) -> {} x {} (nnz {})", prob.m, prob.n, prob.nnz, q.m, q.n, q.nnz);
    }
    Some((q, blocks))
}

/// 元の列の点 `x` (長さ `n0`) に新しい列の値を足す
pub(crate) fn extend_point(x: &mut Vec<f64>, n0: usize, blocks: &[Block]) {
    if x.len() == n0 {
        for blk in blocks {
            let v = blk.cols.iter().map(|&(j, b)| b * x[j]).sum();
            x.push(v);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 4 行 × 3 列の階数 1 の塊 (`a_ij = c_i b_j`) をくくり出し、どの点でも元の行の活動と新しい行の活動が同じになることを確かめる
    #[test]
    fn factor_rank_one_block_keeps_row_activities() {
        let b = [2.0, 4.0, 6.0];
        let c = [1.0, -3.0, 0.5, 2.0];
        let mut rows: Vec<Vec<(usize, f64)>> = c.iter().enumerate().map(|(i, &ci)| {
            let mut r: Vec<(usize, f64)> = b.iter().enumerate().map(|(j, &bj)| (j, ci * bj)).collect();
            r.push((3 + i, 1.0)); // 行ごとに別の列
            r
        }).collect();
        rows.push(vec![(0, 1.0), (1, 1.0)]);
        let n = 7;
        let p = MipProblem::from_rows(vec![0.0; n], vec![5.0; n], vec![1.0; n], 0.0, 1.0, vec![true; n], rows.clone(), vec![-100.0; rows.len()], vec![100.0; rows.len()]);
        let (q, blocks) = apply(&p, false, false, &|| false, None).expect("a block");
        assert_eq!(blocks.len(), 1);
        assert_eq!(q.n, n + 1);
        assert!(q.is_int[n], "integer coefficients over integer columns give an integer column");
        assert!(q.nnz < p.nnz);
        for x in [[1.0, 2.0, 3.0, 0.0, 1.0, 2.0, 3.0], [5.0, 0.0, 4.0, 1.0, 1.0, 1.0, 1.0]] {
            let mut xe = x.to_vec();
            extend_point(&mut xe, n, &blocks);
            for i in 0..p.m {
                let a0: f64 = p.rows[i].iter().map(|&(j, v)| v * x[j]).sum();
                let a1: f64 = q.rows[i].iter().map(|&(j, v)| v * xe[j]).sum();
                assert!((a0 - a1).abs() < 1e-9, "row {i}: {a0} vs {a1}");
            }
            let d: f64 = q.rows[p.m].iter().map(|&(j, v)| v * xe[j]).sum();
            assert!(d.abs() < 1e-12);
            assert!(xe[n] >= q.col_lo[n] && xe[n] <= q.col_up[n]);
        }
    }
}
