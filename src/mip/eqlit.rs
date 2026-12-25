//! 試作 `ENOMOTO_MIP_EQLIT` (既定は切。親の依頼・利用者の承認、記録は analysis/eqlit_20261209): LCG の探索役の中で、同値の文字をまとめる
//! (SAT の等価文字の置き換え)。
//!
//! - 材料 (含意のグラフ。知識の倉庫の K2 と同じく SCCEQ のグラフを土台にする、analysis/knowstore_20261208 の 3.5):
//!   - 探索役の学んだ節の溜めの、0-1 列の文字だけの長さ 2 の節 (nogood {a, b} は衝突の組 (a, b) と同じ)。
//!   - 探索役の定義域の含意の表に入れた組 (`impl_edges`、プロービングの融合の段 2 の組)。
//!   - 問題の行 (SCCEQ と同じ鎖。境界は問題の境界 (大域) で判定する)。
//! - 強連結成分 ([`super::scceq::analyze`]): 同値 (a = b、a = ¬b)、固定 (l から ¬l に着く)、矛盾 (l と ¬l が同じ成分)。
//!   代表は成分の中で列の番号が最小の文字 (SCCEQ と同じ)。
//! - 書き直し:
//!   - 溜めの節の 0-1 列の文字を代表の文字にする。l と ¬l の両方を含む節 (いつも成り立つ) は消す。重なった文字は 1 つにし、
//!     同じ節は 1 本にする。書き直した節を含む節 (包含、文字の集合として) も消す。
//!   - 伝播子: 同値ごとに 2 本の行 (x − y ≤ 0 と y − x ≤ 0、否定なら x + y ≤ 1 と −x − y ≤ −1) を探索役の行
//!     (`rows`、理由つきで伝播し衝突の解析で遡れる) に置く。問題の行のうち、同じ成分の列を 2 本以上含む行は、代表で書き直した行
//!     (係数がまとまる) も置く。問題そのものの行・含意の表は変えない。
//!   - 固定と矛盾も行として置く (x <= 0・−x <= −1。矛盾なら両方で、置いた直後の伝播で閉じる)。溜めの長さ 1 の節は列が動くまで
//!     伝播しない (見張りの形) ため。
//! - いつ: 前処理の LCG の回の終わり (`p`、[`super::prelcg`]) と、探索役の再スタート (`r`)。
//!   材料 (0-1 の長さ 2 の節の数・組の数) が前の回から変わっていなければ回さない。手数の配りは SCCEQ と同じ
//!   (1 回目はいつも回す。2 回目からは、成果のなかった回の手数の合計が、成果のあった回の手数と 1 回目の手数の和を越えない間だけ)。
//! - 正しさ:
//!   - 材料は探索役の溜めと同じ範囲で正しい (溜めの節・含意の表は探索役の中で正しい。行は大域)。同値・書き直した節・置いた行もその範囲で正しい。
//!   - 溜めの外には出さない。外に出す学んだ節は新しく学んだ節だけ (書き直した節は出さない)。
//!     溜めの作り直し (`reset_pool`・`retain_clauses`)・定義域や問題の置き換え (`reset_domain`・`rebuild`) で同値の行を捨てる。
//!   - 前処理へ返すのは、溜めが打ち切り値に頼らず (`dep` が偽)、確かめられない葉を外した節もないときだけ (SCCEQ `l` と同じ道)。
//!     打ち切り値に頼る同値は返さない (前処理に `Below(U)` の印で渡す道がまだないため。探索役の中だけで使う。安全側)。
//!   - 答え待ちの葉がある間 (`q`) と、対称性の約束 (LCGSYM) を使う間は回さない。
//! - 診断: 求解の終わりに `MIP: EQLIT {...}` (通算) を 1 行出す。`ENOMOTO_MIP_EQLIT_DIAG=1` なら回ごとにも出す。
use super::conflict_pool::{Lit, LitConflictPool};
use super::problem::MipProblem;
use crate::fixhash::{HashMap, HashSet};
use std::sync::atomic::{AtomicU64, Ordering};

fn val() -> &'static str {
    env_str!("ENOMOTO_MIP_EQLIT").unwrap_or("")
}

/// 使うか (`ENOMOTO_MIP_EQLIT` が空・`0`・`off` 以外)
pub(crate) fn on() -> bool {
    !matches!(val(), "" | "0" | "off")
}

/// 文字 `c` があるか (`1` は `pr`)。`p`: 前処理の LCG の回の終わり、`r`: 探索役の再スタート
pub(crate) fn has(c: char) -> bool {
    on() && (val().contains(c) || (val().contains('1') && "pr".contains(c)))
}

fn diag() -> bool {
    env_str!("ENOMOTO_MIP_EQLIT_DIAG").is_some_and(|v| v == "1")
}

/// 通算の数 (全部の探索役・スレッドの和)
/// [回した, 飛ばした (材料が同じ), 飛ばした (手数の配り), 同値, 固定, 矛盾, 書き直した節, 消した節 (いつも成り立つ),
///  消した節 (重複), 消した節 (包含), 同値の行, 書き直した行, 手数, 前処理に返した同値, 前処理に返した固定, 返さなかった同値・固定 (打ち切り値),
///  材料がなかった (0-1 の長さ 2 の節も組もない)]
pub(crate) static TOT: [AtomicU64; 17] = [const { AtomicU64::new(0) }; 17];

fn add(k: usize, v: u64) {
    if v > 0 {
        TOT[k].fetch_add(v, Ordering::Relaxed);
    }
}

pub(crate) fn note_returned(equiv: usize, fix: usize, kept: usize) {
    add(13, equiv as u64);
    add(14, fix as u64);
    add(15, kept as u64);
}

/// 求解の始め (最上段) で通算を消す
pub(crate) fn reset() {
    for t in &TOT {
        t.store(0, Ordering::Relaxed);
    }
}

fn line() -> String {
    let t: Vec<u64> = TOT.iter().map(|a| a.load(Ordering::Relaxed)).collect();
    format!(
        "{{\"runs\": {}, \"skipped_same\": {}, \"skipped_budget\": {}, \"equiv\": {}, \"fixed\": {}, \"contradictions\": {}, \"clauses_rewritten\": {}, \"removed_taut\": {}, \"removed_dup\": {}, \"removed_subsumed\": {}, \"eq_rows\": {}, \"rows_rewritten\": {}, \"work\": {}, \"returned_equiv\": {}, \"returned_fixed\": {}, \"kept_inside\": {}, \"no_input\": {}}}",
        t[0], t[1], t[2], t[3], t[4], t[5], t[6], t[7], t[8], t[9], t[10], t[11], t[12], t[13], t[14], t[15], t[16]
    )
}

/// 求解の終わりに通算を出す (最上段の求解の間持つ)
pub(crate) struct Summary(pub bool);

impl Drop for Summary {
    fn drop(&mut self) {
        if self.0 && on() {
            eprintln!("MIP: EQLIT {}", line());
        }
    }
}

/// 探索役の行 (係数, 定数, 目的の証明か)。[`super::lcg::Engine`] の `rows` と同じ形
pub(crate) type Row = (Vec<(usize, f64)>, f64, bool);

/// 探索役ごとの状態
#[derive(Default)]
pub(crate) struct State {
    /// 前の回の材料の印 (0-1 の長さ 2 の節の数, 組の数, 問題の列の数)
    sig: Option<(usize, usize, usize)>,
    /// 手数: 全部・成果のあった回・成果のなかった回・1 回目
    work: [u64; 4],
    runs: u64,
    /// 置いている行 (固定・同値の行・書き直した行)
    pub rows: Vec<Row>,
    /// 置いている同値 (代表の列, 列, 否定か)
    pub equiv: Vec<(usize, usize, bool)>,
    /// 置いている固定 (列, 値)
    pub fix: Vec<(usize, f64)>,
}

impl State {
    /// 作り直しで捨てる
    pub(crate) fn clear(&mut self) {
        *self = State::default();
    }
}

/// 1 回の結果
pub(crate) struct Res {
    /// 溜めを作り直した (伝播を記録の始めから流し直す)
    pub pool_changed: bool,
    /// 行を置き直した
    pub rows_changed: bool,
    /// 新しく見つけた同値 (代表の列, 列, 否定か): x_列 = x_代表 か 1 − x_代表
    pub equiv: Vec<(usize, usize, bool)>,
    /// 固定 (列, 値)
    pub fix: Vec<(usize, f64)>,
    /// 矛盾 (l と ¬l が同じ成分)
    pub contradiction: bool,
}

fn bin(p: &MipProblem, j: usize) -> bool {
    j < p.n && p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0
}

/// 0-1 列の文字 (成り立つ境界) を衝突の組の文字 (`2j` = x_j が 1、`2j + 1` = x_j が 0) にする
fn lit01(p: &MipProblem, &(j, up, v): &Lit) -> Option<u32> {
    if !bin(p, j) {
        return None;
    }
    match (up, v) {
        (true, v) if v < 0.5 && v > -0.5 => Some(2 * j as u32 + 1),
        (false, v) if v > 0.5 && v < 1.5 => Some(2 * j as u32),
        _ => None,
    }
}

fn lit_of(l: u32) -> Lit {
    let j = (l / 2) as usize;
    if l & 1 == 0 {
        (j, false, 1.0)
    } else {
        (j, true, 0.0)
    }
}

type Key = Vec<(usize, bool, u64)>;

fn key(c: &[Lit]) -> Key {
    let mut k: Key = c.iter().map(|&(j, u, v)| (j, u, v.to_bits())).collect();
    k.sort_unstable();
    k
}

/// 溜めの 0-1 の長さ 2 の節を衝突の組にする
fn pairs_of(p: &MipProblem, pool: &LitConflictPool) -> Vec<(u32, u32)> {
    let mut v = Vec::new();
    for c in pool.live() {
        if c.len() == 2 {
            if let (Some(a), Some(b)) = (lit01(p, &c.at(0)), lit01(p, &c.at(1))) {
                if a / 2 != b / 2 {
                    v.push((a.min(b), a.max(b)));
                }
            }
        }
    }
    v.sort_unstable();
    v.dedup();
    v
}

/// 回すか (SCCEQ と同じ手数の配り)。回さない理由の数を足す
fn allowed(st: &State, sig: (usize, usize, usize)) -> bool {
    if st.sig == Some(sig) {
        add(1, 1);
        return false;
    }
    if st.runs > 0 && st.work[2] > st.work[1] + st.work[3] {
        add(2, 1);
        return false;
    }
    true
}

/// 同値をまとめる。`pool` は探索役の溜め (写しを始めまで戻した後に呼ぶこと)、`impl_edges` は含意の表に入れた組。
/// 回さなければ `None`
pub(crate) fn reduce(p: &MipProblem, pool: &mut LitConflictPool, impl_edges: &[(u32, u32)], st: &mut State) -> Option<Res> {
    let t0 = std::time::Instant::now();
    let mut pairs = pairs_of(p, pool);
    let np = pairs.len();
    pairs.extend_from_slice(impl_edges);
    let sig = (np, impl_edges.len(), p.n);
    if pairs.is_empty() {
        add(16, 1);
        return None;
    }
    if !allowed(st, sig) {
        return None;
    }
    let (r, work) = super::scceq::analyze(p, &p.col_lo, &p.col_up, &pairs, true);
    crate::ticks::add(crate::ticks::PROP, work);
    add(0, 1);
    add(12, work);
    st.sig = Some(sig);
    if st.runs == 0 {
        st.work[3] = work;
    }
    st.work[0] += work;
    st.runs += 1;
    let mut res = Res { pool_changed: false, rows_changed: false, equiv: Vec::new(), fix: Vec::new(), contradiction: false };
    let out = match r {
        Ok(o) => o,
        Err((j, why)) => {
            // 矛盾: 列 x_j のどちらの値も溜め・組・行と両立しない。x_j <= 0 と x_j >= 1 の両方を行として置く (置いた直後の伝播で閉じる)
            res.contradiction = true;
            add(5, 1);
            st.work[1] += work;
            if bin(p, j) {
                st.rows = vec![(vec![(j, 1.0)], 0.0, false), (vec![(j, -1.0)], -1.0, false)];
                st.equiv.clear();
                st.fix.clear();
                res.rows_changed = true;
            }
            if diag() {
                eprintln!("MIP: EQLIT run {}: contradiction ({why}), work {work}", st.runs);
            }
            return Some(res);
        }
    };
    // 固定: 行 (x <= 0 か −x <= −1) として置く (溜めの長さ 1 の節は、列が動くまで伝播しないため)
    let mut fix = out.fix.clone();
    fix.sort_by_key(|f| f.0);
    let oldfix: HashSet<usize> = st.fix.iter().map(|f| f.0).collect();
    res.fix = fix.iter().copied().filter(|f| !oldfix.contains(&f.0)).collect();
    add(4, res.fix.len() as u64);
    // 代表の表 (衝突の組の文字 → 代表の文字)
    let mut rep: HashMap<u32, u32> = HashMap::default();
    let fixed: HashSet<usize> = out.fix.iter().map(|f| f.0).collect();
    let mut eqv: Vec<(usize, usize, bool)> = Vec::new();
    for &(r, j, neg) in &out.equiv {
        if fixed.contains(&r) || fixed.contains(&j) || r == j {
            continue;
        }
        let rl = 2 * r as u32;
        let jl = 2 * j as u32;
        // x_j = x_r (neg 偽) なら 文字 2j → 2r、2j+1 → 2r+1。neg なら 2j → 2r+1、2j+1 → 2r
        rep.insert(jl, if neg { rl + 1 } else { rl });
        rep.insert(jl + 1, if neg { rl } else { rl + 1 });
        eqv.push((r, j, neg));
    }
    let old: HashSet<(usize, usize, bool)> = st.equiv.iter().copied().collect();
    res.equiv = eqv.iter().copied().filter(|e| !old.contains(e)).collect();
    add(3, res.equiv.len() as u64);
    // 溜めの節の書き直し
    let meta = pool.live_meta();
    let mut changed: Vec<bool> = Vec::with_capacity(meta.len());
    let mut newc: Vec<(Vec<Lit>, u32)> = Vec::with_capacity(meta.len());
    let (mut n_rw, mut n_taut) = (0u64, 0u64);
    if !rep.is_empty() {
        for (c, _, lbd) in &meta {
            let mut any = false;
            let mut seen: HashSet<u32> = HashSet::default();
            let mut taut = false;
            let mut d: Vec<Lit> = Vec::with_capacity(c.len());
            let mut other: HashSet<(usize, bool, u64)> = HashSet::default();
            for l in c {
                match lit01(p, l) {
                    Some(a) => {
                        let b = rep.get(&a).copied().unwrap_or(a);
                        if b != a {
                            any = true;
                        }
                        if seen.contains(&(b ^ 1)) {
                            taut = true;
                            break;
                        }
                        if seen.insert(b) {
                            d.push(lit_of(b));
                        } else {
                            any = true;
                        }
                    }
                    None => {
                        if other.insert((l.0, l.1, l.2.to_bits())) {
                            d.push(*l);
                        }
                    }
                }
            }
            if taut {
                n_taut += 1;
                continue;
            }
            if any {
                n_rw += 1;
                newc.push((d, (*lbd).min(c.len() as u32)));
                changed.push(true);
            } else {
                newc.push((c.clone(), *lbd));
                changed.push(false);
            }
        }
    } else {
        for (c, _, lbd) in &meta {
            newc.push((c.clone(), *lbd));
            changed.push(false);
        }
    }
    // 重複と包含 (書き直した節が関わるものだけ調べる)
    let (mut n_dup, mut n_sub) = (0u64, 0u64);
    if n_rw > 0 {
        let keys: Vec<Key> = newc.iter().map(|(c, _)| key(c)).collect();
        let mut alive = vec![true; newc.len()];
        let mut first: HashMap<&Key, usize> = HashMap::default();
        for i in 0..keys.len() {
            if let Some(&k) = first.get(&keys[i]) {
                // 同じ節: 書き直していない方を残す
                if changed[i] || !changed[k] {
                    alive[i] = false;
                } else {
                    alive[k] = false;
                    first.insert(&keys[i], i);
                }
                n_dup += 1;
            } else {
                first.insert(&keys[i], i);
            }
        }
        // 文字 → 節の番号 (生きている節)
        let mut occ: HashMap<(usize, bool, u64), Vec<usize>> = HashMap::default();
        for i in 0..keys.len() {
            if alive[i] {
                for &l in &keys[i] {
                    occ.entry(l).or_default().push(i);
                }
            }
        }
        // A ⊆ B (A ≠ B) なら B を消す。A か B の一方が書き直した節
        let subset = |a: &Key, b: &Key| -> bool {
            let (mut i, mut k) = (0, 0);
            while i < a.len() && k < b.len() {
                match a[i].cmp(&b[k]) {
                    std::cmp::Ordering::Equal => {
                        i += 1;
                        k += 1;
                    }
                    std::cmp::Ordering::Greater => k += 1,
                    std::cmp::Ordering::Less => return false,
                }
            }
            i == a.len()
        };
        let mut order: Vec<usize> = (0..keys.len()).filter(|&i| alive[i]).collect();
        order.sort_by_key(|&i| keys[i].len());
        for &a in &order {
            if !alive[a] {
                continue;
            }
            // A の文字のうち出現の少ないものの節だけ見る
            let Some(l) = keys[a].iter().min_by_key(|l| occ.get(*l).map_or(0, |v| v.len())) else { continue };
            let Some(cands) = occ.get(l) else { continue };
            for &b in cands {
                if b == a || !alive[b] || keys[b].len() <= keys[a].len() || !(changed[a] || changed[b]) {
                    continue;
                }
                if subset(&keys[a], &keys[b]) {
                    alive[b] = false;
                    n_sub += 1;
                }
            }
        }
        let mut it = alive.iter();
        newc.retain(|_| *it.next().unwrap());
    }
    if n_rw > 0 || n_taut > 0 {
        *pool = pool.rebuilt(p.n, &newc);
        res.pool_changed = true;
    }
    add(6, n_rw);
    add(7, n_taut);
    add(8, n_dup);
    add(9, n_sub);
    // 伝播子: 同値の行と、同じ成分の列を 2 本以上含む問題の行を代表で書き直した行
    if eqv != st.equiv || fix != st.fix {
        let mut rows: Vec<Row> = Vec::new();
        for &(j, v) in &fix {
            rows.push(if v == 0.0 { (vec![(j, 1.0)], 0.0, false) } else { (vec![(j, -1.0)], -1.0, false) });
        }
        for &(r, j, neg) in &eqv {
            if neg {
                rows.push((vec![(r, 1.0), (j, 1.0)], 1.0, false));
                rows.push((vec![(r, -1.0), (j, -1.0)], -1.0, false));
            } else {
                rows.push((vec![(j, 1.0), (r, -1.0)], 0.0, false));
                rows.push((vec![(j, -1.0), (r, 1.0)], 0.0, false));
            }
        }
        let n_link = rows.len() as u64;
        // 列 → (代表の列, 否定か)
        let mut cmap: HashMap<usize, (usize, bool)> = HashMap::default();
        for &(r, j, neg) in &eqv {
            cmap.insert(j, (r, neg));
        }
        let mut n_rr = 0u64;
        for (i, row) in p.rows.iter().enumerate() {
            // 同じ代表に写る列が 2 本以上あるか
            let mut reps: HashSet<usize> = HashSet::default();
            let mut hit = false;
            for &(j, _) in row {
                let r = cmap.get(&j).map_or(j, |x| x.0);
                if !reps.insert(r) {
                    hit = true;
                    break;
                }
            }
            if !hit {
                continue;
            }
            let mut coef: HashMap<usize, f64> = HashMap::default();
            let mut k = 0.0;
            for &(j, a) in row {
                match cmap.get(&j) {
                    Some(&(r, false)) => *coef.entry(r).or_insert(0.0) += a,
                    Some(&(r, true)) => {
                        *coef.entry(r).or_insert(0.0) -= a;
                        k += a;
                    }
                    None => *coef.entry(j).or_insert(0.0) += a,
                }
            }
            let mut c: Vec<(usize, f64)> = coef.into_iter().filter(|&(_, a)| a.abs() > 1e-12).collect();
            if c.is_empty() {
                continue;
            }
            c.sort_unstable_by_key(|x| x.0);
            if p.row_up[i].is_finite() {
                rows.push((c.clone(), p.row_up[i] - k, false));
                n_rr += 1;
            }
            if p.row_lo[i].is_finite() {
                rows.push((c.iter().map(|&(j, a)| (j, -a)).collect(), -(p.row_lo[i] - k), false));
                n_rr += 1;
            }
        }
        add(10, n_link);
        add(11, n_rr);
        st.rows = rows;
        st.equiv = eqv;
        st.fix = fix;
        res.rows_changed = true;
    }
    let gain = res.equiv.len() + res.fix.len();
    if gain > 0 {
        st.work[1] += work;
    } else {
        st.work[2] += work;
    }
    if diag() && !res.equiv.is_empty() {
        eprintln!("MIP: EQLIT run {}: new equivalences (representative, column, negated) {:?} fixed {:?}", st.runs, res.equiv, res.fix);
    }
    if diag() {
        eprintln!(
            "MIP: EQLIT run {}: pairs {} (pool {np}, table {}), equivalences {} (new {}), fixed {}, clauses rewritten {n_rw}, removed {n_taut}/{n_dup}/{n_sub}, rows {}, work {work} ({:.3}s)",
            st.runs,
            pairs.len(),
            impl_edges.len(),
            st.equiv.len(),
            res.equiv.len(),
            res.fix.len(),
            st.rows.len(),
            t0.elapsed().as_secs_f64()
        );
    }
    Some(res)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn prob(rows: Vec<Vec<(usize, f64)>>, lo: Vec<f64>, up: Vec<f64>, n: usize) -> MipProblem {
        MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![0.0; n], 0.0, 1.0, vec![true; n], rows, lo, up)
    }

    fn one(j: usize) -> Lit {
        (j, false, 1.0)
    }

    fn zero(j: usize) -> Lit {
        (j, true, 0.0)
    }

    /// 0-1 の点 `x` が節 (nogood) を満たすか (全部の文字が同時には成り立たない)
    fn sat(c: &[Lit], x: &[f64]) -> bool {
        !c.iter().all(|&(j, up, v)| if up { x[j] <= v } else { x[j] >= v })
    }

    fn row_ok(r: &Row, x: &[f64]) -> bool {
        r.0.iter().map(|&(j, a)| a * x[j]).sum::<f64>() <= r.1 + 1e-9
    }

    #[test]
    fn rewrites_clauses_and_rows_by_representatives() {
        // 溜め: {x0 = 1, x1 = 0} と {x0 = 0, x1 = 1} で x1 = x0。{x1 = 1, x2 = 1, x3 = 0} は {x0 = 1, x2 = 1, x3 = 0} に、
        // {x0 = 1, x1 = 0, x2 = 1} は x0 = 1 と x0 = 0 を含む (いつも成り立つ) ので消える。{x0 = 1, x2 = 1, x3 = 0} を足しておくと書き直した節は重複。
        // 行 x0 + x1 + x2 <= 2 は 2 x0 + x2 <= 2 に書き直す
        let p = prob(vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)]], vec![f64::NEG_INFINITY], vec![2.0], 4);
        let mut pool = LitConflictPool::new_with(4, 100, true, true);
        for c in [vec![one(0), zero(1)], vec![zero(0), one(1)], vec![one(1), one(2), zero(3)], vec![one(0), zero(1), one(2)], vec![one(0), one(2), zero(3)]] {
            assert!(pool.add(&c, false));
        }
        let mut st = State::default();
        let r = reduce(&p, &mut pool, &[], &mut st).expect("runs");
        assert!(!r.contradiction);
        assert_eq!(r.equiv, vec![(0, 1, false)]);
        assert!(r.pool_changed && r.rows_changed);
        let mut live: Vec<Vec<(usize, bool, u64)>> = pool.live().map(|c| key(&c.to_vec())).collect();
        live.sort();
        let mut want: Vec<Vec<(usize, bool, u64)>> = [vec![one(0), zero(0)], vec![one(0), one(2), zero(3)]].iter().map(|c| key(c)).collect();
        // {x0 = 1, x1 = 0} と {x0 = 0, x1 = 1} はどちらも x0 と ¬x0 を含むので消える
        want.retain(|c| c.len() == 3);
        want.sort();
        assert_eq!(live, want);
        // 行: 同値の行 2 本と書き直した行 1 本
        assert_eq!(st.rows.len(), 3);
        assert!(st.rows.iter().any(|r| r.1 == 2.0 && r.0.contains(&(0, 2.0)) && r.0.contains(&(2, 1.0))));
        // 同じ材料では回さない
        assert!(reduce(&p, &mut pool, &[], &mut st).is_none());
    }

    #[test]
    fn results_hold_on_all_points_satisfying_the_inputs() {
        // 小さな問題を全部の 0-1 の点で確かめる: 元の溜めの節と行を満たす点は、書き直した節と置いた行も満たす
        let n = 5;
        let p = prob(vec![vec![(0, 1.0), (3, 1.0), (4, 1.0)], vec![(1, 1.0), (2, -1.0), (4, 1.0)]], vec![f64::NEG_INFINITY, -1.0], vec![2.0, 1.0], n);
        let orig = vec![vec![one(0), zero(1)], vec![zero(0), one(1)], vec![one(2), one(3)], vec![zero(2), zero(3)], vec![one(1), one(3), one(4)], vec![zero(0), zero(2), one(4)]];
        let mut pool = LitConflictPool::new_with(n, 100, true, true);
        for c in &orig {
            pool.add(c, false);
        }
        let mut st = State::default();
        let r = reduce(&p, &mut pool, &[(8, 1)], &mut st).expect("runs");
        assert!(!r.equiv.is_empty());
        let after: Vec<Vec<Lit>> = pool.live().map(|c| c.to_vec()).collect();
        for m in 0..(1u32 << n) {
            let x: Vec<f64> = (0..n).map(|j| f64::from((m >> j) & 1)).collect();
            let rows_ok = (0..p.m).all(|i| {
                let a: f64 = p.rows[i].iter().map(|&(j, c)| c * x[j]).sum();
                a >= p.row_lo[i] - 1e-9 && a <= p.row_up[i] + 1e-9
            });
            // 組 (8, 1): x4 = 1 と x0 = 0 は同時に成り立たない
            let pair_ok = !(x[4] == 1.0 && x[0] == 0.0);
            if !(rows_ok && pair_ok && orig.iter().all(|c| sat(c, &x))) {
                continue;
            }
            assert!(after.iter().all(|c| sat(c, &x)), "a rewritten clause cuts {x:?}");
            assert!(st.rows.iter().all(|r| row_ok(r, &x)), "a placed row cuts {x:?}");
        }
    }

    #[test]
    fn contradiction_becomes_two_rows() {
        // x0 → x1 → ¬x0 と ¬x0 → x1 → x0: x0 と ¬x0 が同じ成分
        let p = prob(Vec::new(), Vec::new(), Vec::new(), 2);
        let mut pool = LitConflictPool::new_with(2, 100, true, true);
        for c in [vec![one(0), zero(1)], vec![one(1), one(0)], vec![zero(0), zero(1)], vec![one(1), zero(0)]] {
            pool.add(&c, false);
        }
        let mut st = State::default();
        let r = reduce(&p, &mut pool, &[], &mut st).expect("runs");
        assert!(r.contradiction);
        assert_eq!(st.rows.len(), 2);
        assert!((0..2).all(|v| !st.rows.iter().all(|r| row_ok(r, &[f64::from(v), 0.0]))));
    }
}
