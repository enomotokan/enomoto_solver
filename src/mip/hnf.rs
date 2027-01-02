//! `ENOMOTO_MIP_HNFPRE` (既定 `full`。`bounds` は analysis/cand1108zd_default_20261109.md で既定にし、`full` は analysis/hnffull_20261208 で
//! 既定にした。`=bounds` で前の既定、`=0` で使わない): 整数列だけの等式の
//! Hermite 標準形による前処理 (Aardal–Hurkens–Lenstra 2000 の格子の書き直しの考えの一部)。
//!
//! 前処理の後の問題から、固定されていない列がすべて整数列で、係数と右辺が (小さい分母の) 有理数の等式を集め、
//! 分母を払って整数の連立 `A x = b` にする (固定された列は定数として右辺へ移す)。等式が列を共有する連結成分ごとに、
//! 単模な列の操作で `A U = [H 0]` (H は下三角) にし (整数のまま、i128 で溢れを検査する。溢れたらその成分は諦める)、
//! - `H y = b` が整数の解を持たなければ実行不能 (右辺が格子に入らない)、
//! - 持てば整数解の全体は `x = x0 + N λ` (N は U の残りの列 = 整数の核の基底) で、列 j について N の j 行の gcd を g とすると
//!   g = 0 なら `x_j = x0_j` に固定、g > 1 なら `x_j ≡ x0_j (mod g)` の合同式が出る。
//!
//! 使い方 (`ENOMOTO_MIP_HNFPRE`): `count` = 数えてログに出すだけ (問題は変えない)、`bounds` (2026-12-08 までの既定) = 根で上下限を
//! 合同式に合う値まで詰める (固定を含む) だけ、`full` (既定。`1` などほかの値も同じ) = それに加えて分枝と伝播の上下限の丸めにも
//! 合同式を使う ([`CongTable`] を [`super::domain::Domain`] が引く)。
//!
//! `ENOMOTO_MIP_OBJINT` の `l` (2026-12-04 に既定 `hfcldr` に入った、candp2_20261203。analysis/deep_triptim1_20261203): 同じ消去に目的の行 `Σ D c_j x_j − t = 0` を足し、
//! 合同式と一緒に目的値の格子 (基点つき) を出す ([`analyze`]・[`cached_objective_lattice`]・[`objective_lattice`])。

use super::problem::{int_lo, int_slack, int_up, MipProblem};
use std::sync::Arc;

/// 動き方。`None` = 使わない (`ENOMOTO_MIP_HNFPRE=0`)。既定は `Full`。
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(crate) enum Mode {
    Count,
    Bounds,
    Full,
}

pub(crate) fn mode() -> Option<Mode> {
    let m = mode_env();
    // 根の緩和が非有界のときの実行可能性の問題 ([`super::UNB_CHECK`]) では、`ENOMOTO_MIP_HNFPRE=0` でも `bounds` で使う: 整数の等式の
    // 合同式と境界だけで実行不能が分かる問題 (slack240) を、整数列に上限のない木の探索に任せると終わらないことがある
    if m.is_none() && super::UNB_CHECK.with(|f| f.get()) {
        return Some(Mode::Bounds);
    }
    m
}

fn mode_env() -> Option<Mode> {
    match env_def!("ENOMOTO_MIP_HNFPRE", "full") {
        // 試作 `ENOMOTO_MIP_HNFCUT` ([`super::hnfcut`])・`ENOMOTO_MIP_HNFBR` ([`super::solver::hnfbr_on`]) だけなら `1` と同じ
        None | Some("") | Some("0") => (super::hnfcut::on() || super::solver::hnfbr_on()).then_some(Mode::Full),
        Some("count") => Some(Mode::Count),
        Some("bounds") => Some(Mode::Bounds),
        // `full` (既定)・`1` など
        Some(_) => Some(Mode::Full),
    }
}

/// 表 ([`CongTable`]・目的の格子 [`ObjLatEntry`]) を出すのに使った前提の全部。表は求解をまたいで残る ([`TABLES`]・[`OBJ_LATS`]) ので、
/// 引くときは行の指紋 (速いふるい分け) に加えて、これが引く側の問題でも成り立つことを実物で照らす ([`Premises::hold`])。
/// 指紋は係数しか見ないので、右辺・整数性・固定の値だけが違う問題を同じプロセスで続けて解くと、前の問題の合同式を使って
/// 誤答していた (analysis/infeas_20261224 の「不具合 (a)」)。
#[derive(Debug, Clone, Default)]
struct Premises {
    /// 使った (かもしれない) 等式: (行の番号, 係数, 右辺)
    eqs: Vec<(usize, Vec<(usize, f64)>, f64)>,
    /// 整数であることを使った、固定されていない列
    ints: Vec<usize>,
    /// 定数として右辺 (目的なら基点) へ移した、固定された列とその値
    fixed: Vec<(usize, f64)>,
    /// 目的の格子だけ: 目的の係数と定数項
    cost: Option<(Vec<f64>, f64)>,
}

impl Premises {
    /// `p` を [`int_eq_rows`] と同じ見方 (`as_int` は整数として扱う列) で読んだときの前提。分母・係数の大きさで使わなかった等式も
    /// 含む (前提が多い側 = 引けない側にずれるだけ)。
    fn of(p: &MipProblem, as_int: &[bool], with_cost: bool) -> Premises {
        let free = |j: usize| p.col_lo[j] < p.col_up[j];
        let mut used = vec![false; p.n];
        let mut eqs = Vec::new();
        for i in 0..p.m {
            if p.row_lo[i] != p.row_up[i] || !p.row_lo[i].is_finite() || p.rows[i].iter().any(|&(j, _)| free(j) && !as_int[j]) {
                continue;
            }
            for &(j, _) in &p.rows[i] {
                used[j] = true;
            }
            eqs.push((i, p.rows[i].clone(), p.row_lo[i]));
        }
        if with_cost {
            for j in 0..p.n {
                used[j] |= p.cost[j] != 0.0;
            }
        }
        Premises {
            eqs,
            ints: (0..p.n).filter(|&j| used[j] && free(j)).collect(),
            fixed: (0..p.n).filter(|&j| used[j] && !free(j)).map(|j| (j, p.col_lo[j])).collect(),
            cost: with_cost.then(|| (p.cost.clone(), p.offset)),
        }
    }

    /// 前提が問題 `p` でも全部成り立つか。固定されていなかった列は `p` で固定されていてもよい (解の集合が狭まるだけ) が、整数列であること。
    fn hold(&self, p: &MipProblem) -> bool {
        self.eqs.iter().all(|(i, r, b)| *i < p.m && p.row_lo[*i] == *b && p.row_up[*i] == *b && p.rows[*i] == *r)
            && self.ints.iter().all(|&j| j < p.n && p.is_int[j])
            && self.fixed.iter().all(|&(j, v)| j < p.n && p.col_lo[j] == v && p.col_up[j] == v)
            && self.cost.as_ref().is_none_or(|(c, o)| *c == p.cost && *o == p.offset)
    }
}

/// 列ごとの合同式 `x_j ≡ r_j (mod m_j)` (m_j <= 1 は無し)。行の指紋が同じで、前提 ([`Premises`]) が成り立つ問題でだけ使う。
#[derive(Debug)]
pub(crate) struct CongTable {
    premises: Premises,
    pub fp: u64,
    pub n: usize,
    pub r: Vec<i64>,
    pub m: Vec<i64>,
}

impl CongTable {
    /// 登録しない (その場で使い終わる) 表。前提は持たない ([`register`] に渡さないこと)。
    pub(super) fn local(n: usize, r: Vec<i64>, m: Vec<i64>) -> CongTable {
        CongTable { premises: Premises::default(), fp: 0, n, r, m }
    }
    /// `v` 以上で合同式に合う最小の値 (合同式がなければ `v` のまま)。`v` は整数に丸め済みであること。
    #[inline]
    pub fn round_up(&self, j: usize, v: f64) -> f64 {
        let m = self.m[j];
        if m <= 1 || !v.is_finite() || v.abs() > 1e15 {
            return v;
        }
        let vi = v as i64;
        let k = (self.r[j] - vi).rem_euclid(m);
        (vi + k) as f64
    }
    /// `v` 以下で合同式に合う最大の値。
    #[inline]
    pub fn round_down(&self, j: usize, v: f64) -> f64 {
        let m = self.m[j];
        if m <= 1 || !v.is_finite() || v.abs() > 1e15 {
            return v;
        }
        let vi = v as i64;
        let k = (vi - self.r[j]).rem_euclid(m);
        (vi - k) as f64
    }
}

static TABLES: crate::solve_id::Slots<Vec<Arc<CongTable>>> = crate::solve_id::Slots::new(Vec::new);

/// 合同式の表を登録する (同じ指紋の古いものは置き換える。多くても 8 個まで持つ)。プロセスで 1 つ (別のスレッドのサブ MIP・再スタートも引く)
/// なので、前の求解や並んで走るほかの求解の表も入っている。引く側 ([`table_for`]) が前提を照らす。
pub(crate) fn register(t: CongTable) {
    let mut v = TABLES.lock().unwrap();
    v.retain(|x| !(x.fp == t.fp && x.n == t.n));
    if v.len() >= 8 {
        v.remove(0);
    }
    v.push(Arc::new(t));
}

/// 登録を全部捨てる (外側の求解の始め)。並んで走るほかの求解の表も消えるが、表がなければ丸めを使わないだけで答えは変わらない。
pub(crate) fn clear() {
    TABLES.lock().unwrap().clear();
    OBJ_LATS.lock().unwrap().clear();
}

/// 問題 `p` に合う合同式の表 (`Full` のときだけ。行の指紋と列の数でふるい、前提 [`Premises::hold`] を照らす)。
pub(crate) fn table_for(p: &MipProblem) -> Option<Arc<CongTable>> {
    if mode() != Some(Mode::Full) {
        return None;
    }
    let v = TABLES.lock().unwrap();
    if v.is_empty() {
        return None;
    }
    let fp = super::rows_fingerprint(&p.rows);
    v.iter().rev().find(|t| t.fp == fp && t.n == p.n && t.premises.hold(p)).cloned()
}

/// 解析の結果。
#[derive(Debug, Default, Clone)]
pub(crate) struct HnfStats {
    /// 等式の数・そのうち整数列だけ (固定された連続列を含んでもよい) で係数が有理数のもの。
    pub eq_rows: usize,
    pub int_eq_rows: usize,
    /// 使えなかった整数列だけの等式 (分母が大きい・係数が大きい)。
    pub rat_skipped: usize,
    /// 連結成分の数・解けた成分・諦めた成分 (大きさ・溢れ・手間)。
    pub comps: usize,
    pub comps_done: usize,
    pub comps_gave_up: usize,
    /// 諦めた理由: 溢れ (値が 2^96 を越えた)・手間・大きさ。
    pub gave_overflow: usize,
    pub gave_work: usize,
    pub gave_size: usize,
    /// 等式の列の数・階数の合計。
    pub cols: usize,
    pub rank: usize,
    /// 格子から出た固定 (g = 0) の数・そのうち今の上下限で既に固定されていないもの。
    pub fixes: usize,
    /// 合同式 (g > 1) の数・そのうち 0-1 でない列のもの・上下限が詰まるもの。
    pub congs: usize,
    pub congs_gen: usize,
    pub congs_tighten: usize,
    /// 合同式の法の最大。
    pub max_mod: i64,
    /// 実行不能が分かったか。
    pub infeasible: bool,
    pub secs: f64,
}

pub(crate) struct HnfResult {
    pub stats: HnfStats,
    /// (列, x0, 法 g): g = 0 なら固定、g > 1 なら合同式。
    pub info: Vec<(usize, i64, i64)>,
    /// 試作 `ENOMOTO_MIP_OBJINT` の `l`: 目的の格子 (基点, 刻み)
    pub obj_lat: Option<(f64, f64)>,
    /// 目的の行を含む成分を諦めた (呼び手は目的の行なしで解き直す)
    pub obj_gave_up: bool,
}

/// 浮動小数の値を小さい分母の有理数 (分子, 分母) にする。`err` は `v` に積もりうる丸めの大きさ。`v` から `err` より離れた分数は採らず、`err` の内に
/// 分母 `maxden` 以下の分数が 2 つ以上ありうるとき (分母 k の分数とほかの分数は 1 / (k maxden) 以上離れる) も、決められないので `None`。
/// 前は `v` の大きさの 1e-9 倍まで許し、前処理後の右辺 3957906.2962963 (端数 8/27) を 3/10 と取り違えて、解のある問題を「実行不能」と答えていた
/// (fuzz_cutinf.py の種 901、analysis/infeas_20261224 の 11 節)
fn to_rat(v: f64, maxden: i128, err: f64) -> Option<(i128, i128)> {
    if !v.is_finite() || v.abs() > 1e15 {
        return None;
    }
    if v == v.round() {
        return Some((v as i128, 1));
    }
    let near = |h: i128, k: i128| (v - h as f64 / k as f64).abs() <= err && 2.0 * err * k as f64 * (maxden as f64) < 1.0;
    let r = v.round();
    if near(r as i128, 1) {
        return Some((r as i128, 1));
    }
    // 連分数
    let (mut h0, mut h1, mut k0, mut k1) = (0i128, 1i128, 1i128, 0i128);
    let mut x = v;
    for _ in 0..40 {
        let a = x.floor();
        if a.abs() > 1e15 {
            return None;
        }
        let ai = a as i128;
        let h2 = ai.checked_mul(h1)?.checked_add(h0)?;
        let k2 = ai.checked_mul(k1)?.checked_add(k0)?;
        if k2 > maxden {
            return None;
        }
        h0 = h1;
        h1 = h2;
        k0 = k1;
        k1 = k2;
        if near(h1, k1) {
            return Some((h1, k1));
        }
        let f = x - a;
        if f.abs() < 1e-15 {
            return None;
        }
        x = 1.0 / f;
    }
    None
}

fn gcd(a: i128, b: i128) -> i128 {
    let (mut a, mut b) = (a.unsigned_abs(), b.unsigned_abs());
    while b != 0 {
        let t = a % b;
        a = b;
        b = t;
    }
    a as i128
}

/// 疎な列 (キーの昇順)。
type SCol = Vec<(u32, i128)>;

fn get(c: &SCol, k: u32) -> i128 {
    match c.binary_search_by_key(&k, |e| e.0) {
        Ok(i) => c[i].1,
        Err(_) => 0,
    }
}

/// `a - q b` (溢れたら `None`)。新しく非零になった A 側のキー (< `na`) を `fill` に入れる。
fn axpy(a: &SCol, q: i128, b: &SCol, na: u32, fill: &mut Vec<u32>) -> Option<SCol> {
    let mut out = Vec::with_capacity(a.len() + b.len());
    let (mut i, mut k) = (0, 0);
    while i < a.len() || k < b.len() {
        if k >= b.len() || (i < a.len() && a[i].0 < b[k].0) {
            out.push(a[i]);
            i += 1;
        } else if i >= a.len() || b[k].0 < a[i].0 {
            let v = q.checked_mul(b[k].1)?.checked_neg()?;
            if b[k].0 < na {
                fill.push(b[k].0);
            }
            out.push((b[k].0, v));
            k += 1;
        } else {
            let v = a[i].1.checked_sub(q.checked_mul(b[k].1)?)?;
            if v != 0 {
                out.push((a[i].0, v));
            }
            i += 1;
            k += 1;
        }
    }
    // 大きすぎる値は諦める (後の積で溢れやすい)
    if out.iter().any(|e| e.1.unsigned_abs() > (1u128 << 96)) {
        return None;
    }
    Some(out)
}

enum CompOut {
    Infeasible,
    /// 0 = 溢れ、1 = 手間
    GaveUp(u8),
    /// (局所の列, x0, g)、階数
    Done(Vec<(usize, i128, i128)>, usize),
}

/// 1 つの連結成分の `A x = b` (行は局所の列番号の疎な行) を解く。`work` は手間の残り (足りなくなったら諦める)。
fn solve_comp(rows: &[Vec<(usize, i128)>], b: &[i128], nc: usize, work: &mut i64) -> CompOut {
    solve_comp_dl(rows, b, nc, work, None)
}

/// 診断 (`super::localmip::kern`): 整数列だけの等式の連結成分ごとの整数の核の基底。返すのは (等式の行, 基底, 諦めた成分の数)
#[allow(clippy::type_complexity)]
pub(crate) fn kernel(p: &MipProblem, mut work: i64) -> (Vec<Vec<(usize, i128)>>, Vec<Vec<(usize, i128)>>, usize) {
    let rows: Vec<Vec<(usize, i128)>> = int_eq_rows(p, &p.is_int, &mut HnfStats::default()).into_iter().map(|t| t.0).collect();
    let mut comp: Vec<usize> = (0..p.n).collect();
    fn find(c: &mut [usize], mut x: usize) -> usize {
        while c[x] != x {
            c[x] = c[c[x]];
            x = c[x];
        }
        x
    }
    for r in &rows {
        for t in &r[1..] {
            let (a, b) = (find(&mut comp, r[0].0), find(&mut comp, t.0));
            comp[a] = b;
        }
    }
    let mut by: std::collections::BTreeMap<usize, Vec<usize>> = Default::default();
    for (i, r) in rows.iter().enumerate() {
        by.entry(find(&mut comp, r[0].0)).or_default().push(i);
    }
    let (mut out, mut gave) = (Vec::new(), 0);
    for rs in by.values() {
        let mut cs: Vec<usize> = rs.iter().flat_map(|&i| rows[i].iter().map(|t| t.0)).collect();
        cs.sort_unstable();
        cs.dedup();
        let loc: Vec<Vec<(usize, i128)>> = rs.iter().map(|&i| rows[i].iter().map(|&(j, a)| (cs.binary_search(&j).unwrap(), a)).collect()).collect();
        let mut ker = Vec::new();
        match solve_comp_ker(&loc, &vec![0; rs.len()], cs.len(), &mut work, None, Some(&mut ker)) {
            CompOut::Done(..) => out.extend(ker.into_iter().map(|c| c.into_iter().map(|(k, v)| (cs[k as usize], v)).collect::<Vec<_>>())),
            _ => gave += 1,
        }
    }
    (rows, out, gave)
}

/// [`solve_comp`] に期限をつけたもの (期限を過ぎたら手間で諦めたのと同じに扱う)。
fn solve_comp_dl(rows: &[Vec<(usize, i128)>], b: &[i128], nc: usize, work: &mut i64, deadline: Option<std::time::Instant>) -> CompOut {
    solve_comp_ker(rows, b, nc, work, deadline, None)
}

/// [`solve_comp_dl`] で、`ker` があれば核の基底 (局所の列の番号) も入れる
fn solve_comp_ker(rows: &[Vec<(usize, i128)>], b: &[i128], nc: usize, work: &mut i64, deadline: Option<std::time::Instant>, ker: Option<&mut Vec<SCol>>) -> CompOut {
    let mut ops: u32 = 0;
    let na = rows.len() as u32;
    // 列 c: A の列 (キー 0..na) と U の列 (キー na + c)
    let mut cols: Vec<SCol> = vec![Vec::new(); nc];
    for (i, r) in rows.iter().enumerate() {
        for &(c, a) in r {
            cols[c].push((i as u32, a));
        }
    }
    for (c, col) in cols.iter_mut().enumerate() {
        col.push((na + c as u32, 1));
    }
    // rowcols[i]: 行 i に非零を持つかもしれない列 (上位集合)
    let mut rowcols: Vec<Vec<u32>> = rows.iter().map(|r| r.iter().map(|&(c, _)| c as u32).collect()).collect();
    let mut active = vec![true; nc];
    // 行 i の軸の列 (なければ None = 従属な行)
    let mut pivot: Vec<Option<usize>> = vec![None; rows.len()];
    let mut fill = Vec::new();
    // 行は「活きた候補の列の少ない順」に動的に選ぶ (埋まりを減らす)。軸の列は先に選んだ行で 0 なので、選んだ順に下三角
    let mut order: Vec<usize> = Vec::with_capacity(rows.len());
    let mut done_row = vec![false; rows.len()];
    let mut heap: std::collections::BinaryHeap<std::cmp::Reverse<(usize, usize)>> = (0..rows.len()).map(|i| std::cmp::Reverse((rowcols[i].len(), i))).collect();
    while let Some(std::cmp::Reverse((key, i))) = heap.pop() {
        if done_row[i] {
            continue;
        }
        {
            let ik = i as u32;
            rowcols[i].sort_unstable();
            rowcols[i].dedup();
            rowcols[i].retain(|&c| active[c as usize] && get(&cols[c as usize], ik) != 0);
            let c = rowcols[i].len();
            if c > key && heap.peek().is_some_and(|t| t.0 .0 < c) {
                heap.push(std::cmp::Reverse((c, i)));
                continue;
            }
        }
        done_row[i] = true;
        order.push(i);
        let ik = i as u32;
        loop {
            // 行 i に非零を持つ活きた列
            let mut cand: Vec<usize> = Vec::new();
            rowcols[i].sort_unstable();
            rowcols[i].dedup();
            for &c in &rowcols[i] {
                let c = c as usize;
                if active[c] && get(&cols[c], ik) != 0 {
                    cand.push(c);
                }
            }
            rowcols[i] = cand.iter().map(|&c| c as u32).collect();
            if cand.is_empty() {
                break;
            }
            if cand.len() == 1 {
                pivot[i] = Some(cand[0]);
                active[cand[0]] = false;
                break;
            }
            // 絶対値の最小 (同じなら非零の少ない) 列で他を割った余りにする
            let p = *cand.iter().min_by_key(|&&c| (get(&cols[c], ik).unsigned_abs(), cols[c].len())).unwrap();
            let ep = get(&cols[p], ik);
            let colp = cols[p].clone();
            for &c in &cand {
                if c == p {
                    continue;
                }
                let ec = get(&cols[c], ik);
                // 最も近い整数の商 (余りの絶対値を |ep|/2 以下に)
                let q = {
                    let q0 = ec.div_euclid(ep);
                    let r0 = ec - q0 * ep;
                    if 2 * r0.abs() > ep.abs() {
                        q0 + if (r0 > 0) == (ep > 0) { 1 } else { -1 }
                    } else {
                        q0
                    }
                };
                *work -= (cols[c].len() + colp.len()) as i64;
                ops = ops.wrapping_add(1);
                if *work < 0 || (ops % 256 == 0 && deadline.is_some_and(|d| std::time::Instant::now() > d)) {
                    return CompOut::GaveUp(1);
                }
                fill.clear();
                match axpy(&cols[c], q, &colp, na, &mut fill) {
                    Some(nv) => cols[c] = nv,
                    None => return CompOut::GaveUp(0),
                }
                for &t in &fill {
                    rowcols[t as usize].push(c as u32);
                }
            }
        }
    }
    // H y = b を前から解く
    let mut res: Vec<i128> = b.to_vec();
    let mut y: Vec<(usize, i128)> = Vec::new();
    for &i in &order {
        match pivot[i] {
            None => {
                if res[i] != 0 {
                    return CompOut::Infeasible;
                }
            }
            Some(p) => {
                let h = get(&cols[p], i as u32);
                if res[i] % h != 0 {
                    return CompOut::Infeasible;
                }
                let yp = res[i] / h;
                if yp != 0 {
                    for &(t, v) in &cols[p] {
                        if t >= na {
                            break;
                        }
                        let Some(d) = v.checked_mul(yp) else { return CompOut::GaveUp(0) };
                        let Some(nr) = res[t as usize].checked_sub(d) else { return CompOut::GaveUp(0) };
                        res[t as usize] = nr;
                    }
                    y.push((p, yp));
                }
            }
        }
    }
    // x0 = Σ y_p U_p
    let mut x0 = vec![0i128; nc];
    for &(p, yp) in &y {
        for &(t, v) in &cols[p] {
            if t < na {
                continue;
            }
            let Some(d) = v.checked_mul(yp) else { return CompOut::GaveUp(0) };
            let c = (t - na) as usize;
            let Some(s) = x0[c].checked_add(d) else { return CompOut::GaveUp(0) };
            x0[c] = s;
        }
    }
    // 核の基底 (活きたままの列の U の部分) の行ごとの gcd
    if let Some(k) = ker {
        k.extend((0..nc).filter(|&c| active[c]).map(|c| cols[c].iter().filter(|t| t.0 >= na).map(|&(t, v)| (t - na, v)).collect::<SCol>()));
    }
    let mut g = vec![0i128; nc];
    for c in 0..nc {
        if !active[c] {
            continue;
        }
        for &(t, v) in &cols[c] {
            if t >= na {
                let k = (t - na) as usize;
                g[k] = gcd(g[k], v);
            }
        }
    }
    let rank = pivot.iter().filter(|p| p.is_some()).count();
    let out = (0..nc).filter(|&c| g[c] != 1).map(|c| (c, x0[c], g[c])).collect();
    CompOut::Done(out, rank)
}

/// 前処理の後の問題 `p` から、整数列だけ (固定された列は定数として右辺へ移す) で係数と右辺が小さい分母の有理数の等式を集め、
/// 分母を払った整数の行 (列は元の番号) と右辺にする。数えた量は `st` に足す ([`analyze`]・[`objective_lattice`] が使う)。
/// `as_int[j]` は列 `j` を整数として扱ってよいか ([`analyze`] は整数列で尺度が掛かっていないもの、[`objective_lattice`] は暗黙の整数も含めうる)。
fn int_eq_rows(p: &MipProblem, as_int: &[bool], st: &mut HnfStats) -> Vec<(Vec<(usize, i128)>, i128)> {
    int_eq_rows_b(p, as_int, (&p.col_lo, &p.col_up), st)
}

/// [`int_eq_rows`] の境界を `(lo, up)` にしたもの (固定かどうかと固定の値をこの境界で見る)。
fn int_eq_rows_b(p: &MipProblem, as_int: &[bool], (col_lo, col_up): (&[f64], &[f64]), st: &mut HnfStats) -> Vec<(Vec<(usize, i128)>, i128)> {
    let free = |j: usize| col_lo[j] < col_up[j];
    let mut erows: Vec<(Vec<(usize, i128)>, i128)> = Vec::new();
    for i in 0..p.m {
        if p.row_lo[i] != p.row_up[i] || !p.row_lo[i].is_finite() {
            continue;
        }
        st.eq_rows += 1;
        let mut any = false;
        if p.rows[i].iter().any(|&(j, _)| {
            any |= free(j);
            free(j) && !as_int[j]
        }) || !any
        {
            continue;
        }
        st.int_eq_rows += 1;
        match int_row(p, i, (col_lo, col_up)) {
            Some((r, b, _)) => erows.push((r, b)),
            None => st.rat_skipped += 1,
        }
    }
    erows
}

/// 等式の行 `i` の分母を払って整数の行 (固定された列は定数として右辺へ移す)・右辺・払った分母にする。係数か右辺が小さい分母の有理数と
/// 決められない・大きすぎるなら `None`
fn int_row(p: &MipProblem, i: usize, (col_lo, col_up): (&[f64], &[f64])) -> Option<(Vec<(usize, i128)>, i128, i128)> {
    let free = |j: usize| col_lo[j] < col_up[j];
    let mut rhs = p.row_lo[i];
    // 右辺に積もりうる丸めの大きさの元 (足した項の絶対値の和)。係数・右辺とも、丸めは 行の項の数 × ε × 大きさ とみる
    let mut rhs_abs = rhs.abs();
    let eps = (p.rows[i].len() + 1) as f64 * f64::EPSILON;
    let mut rat: Vec<(usize, i128, i128)> = Vec::with_capacity(p.rows[i].len());
    let mut den: i128 = 1;
    for &(j, a) in &p.rows[i] {
        if !free(j) {
            rhs -= a * col_lo[j];
            rhs_abs += (a * col_lo[j]).abs();
        } else if a != 0.0 {
            let (nu, de) = to_rat(a, 1000, eps * a.abs())?;
            den = den / gcd(den, de) * de;
            if den > 1_000_000 {
                return None;
            }
            rat.push((j, nu, de));
        }
    }
    let (bn, bd) = to_rat(rhs, 1000, eps * rhs_abs)?;
    den = den / gcd(den, bd) * bd;
    if den > 1_000_000 {
        return None;
    }
    let big = |v: i128| v.unsigned_abs() > (1u128 << 60);
    let mut r: Vec<(usize, i128)> = Vec::with_capacity(rat.len());
    for (j, nu, de) in rat {
        let v = nu * (den / de);
        if big(v) {
            return None;
        }
        r.push((j, v));
    }
    let b = bn * (den / bd);
    (!big(b)).then_some((r, b, den))
}

/// 前処理の後の問題 `p` の整数列だけの等式を解析する。`int_ok[j]` は整数列として扱ってよいか (尺度が掛かっていない)。
/// 試作 `ENOMOTO_MIP_OBJINT` の `l` なら、同じ Hermite 標準形の消去で目的の格子も出して登録する ([`analyze_inner`]、[`cached_objective_lattice`])。
pub(crate) fn analyze(p: &MipProblem, int_ok: &[bool]) -> HnfResult {
    let with_obj = env_def!("ENOMOTO_MIP_OBJINT", "hfcldr").is_some_and(|v| v.contains('l'));
    let r = analyze_inner(p, int_ok, with_obj);
    // 目的の行で成分がつながって大きくなり、その成分を諦めたなら、目的の行なしで解き直す (今までの合同式を失わない)
    if r.obj_gave_up {
        return analyze_inner(p, int_ok, false);
    }
    r
}

/// 目的の格子の登録 1 つ: 行の指紋・列の数・目的の係数と定数項の指紋 (ふるい分け)、前提、(基点, 刻み)
struct ObjLatEntry {
    fp: u64,
    n: usize,
    cf: u64,
    premises: Premises,
    base: f64,
    step: f64,
}

/// 目的の格子の登録。多くても 8 個まで持つ ([`TABLES`] と同じく求解をまたいで残るので、引く側が前提を照らす)
static OBJ_LATS: crate::solve_id::Slots<Vec<ObjLatEntry>> = crate::solve_id::Slots::new(Vec::new);

fn cost_fingerprint(p: &MipProblem) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut h = std::collections::hash_map::DefaultHasher::new();
    p.offset.to_bits().hash(&mut h);
    for (j, &c) in p.cost.iter().enumerate() {
        if c != 0.0 {
            j.hash(&mut h);
            c.to_bits().hash(&mut h);
        }
    }
    h.finish()
}

/// 前処理の [`analyze`] が出した目的の格子 `(基点, 刻み)` のうち、`p` と行・列の数・目的が同じ問題のもの。前処理の後に行が変わった
/// (クリーク行・行の整理など) 問題では使わない (列の意味が変わっていないことを確かめられないため)。境界は前処理の後に締まるだけなので、
/// 同じ行の問題なら格子はそのまま正しい (固定が増えた分は [`objective_lattice_b`] で出し直せる)
pub(crate) fn cached_objective_lattice(p: &MipProblem) -> Option<(f64, f64)> {
    let fp = super::rows_fingerprint(&p.rows);
    let cf = cost_fingerprint(p);
    let v = OBJ_LATS.lock().unwrap();
    v.iter().rev().find(|e| e.fp == fp && e.n == p.n && e.cf == cf && e.premises.hold(p)).map(|e| (e.base, e.step))
}

/// 等式の整数の消去の秒の上限 (`ENOMOTO_T_MIP_HNFPRE_SECS`、既定 1 秒)。止めるのは手間の上限 (`ENOMOTO_T_MIP_HNFPRE_WORK`) で、秒は
/// `ENOMOTO_MIP_PRESOLVE_WORK` (既定) ならほかの前処理の段と同じ倍率 ([`super::presolve_work_safe`]) の番人にする (台の速さで前処理の結果が変わらない
/// ように。analysis/wallclock_20261225)
fn hnfpre_secs() -> f64 {
    let s = tunable!("ENOMOTO_T_MIP_HNFPRE_SECS", 1.0, f64);
    if super::presolve_work() { s * super::presolve_work_safe() } else { s }
}

fn analyze_inner(p: &MipProblem, int_ok: &[bool], with_obj: bool) -> HnfResult {
    let t0 = std::time::Instant::now();
    let mut st = HnfStats::default();
    // 整数の等式 (列は元の番号)
    let as_int: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && int_ok[j]).collect();
    let mut erows = int_eq_rows(p, &as_int, &mut st);
    // 試作 `ENOMOTO_MIP_OBJINT` の `l`: 目的の行 `Σ D c_j x_j − t = 0` (t は列 p.n) を足す ([`objective_row`])。t は x から決まる
    // 整数なので、x の整数解の全体は変わらず、核の基底の x の行 (列ごとの合同式) も変わらない
    let tcol = p.n;
    let obj = if with_obj { objective_row(p, &as_int, (&p.col_lo, &p.col_up)) } else { None };
    if let Some((row, _, _)) = &obj {
        erows.push((row.clone(), 0));
    }
    let ncol = if obj.is_some() { p.n + 1 } else { p.n };
    // 連結成分 (列で)
    let mut parent: Vec<usize> = (0..ncol).collect();
    fn find(pa: &mut [usize], mut x: usize) -> usize {
        while pa[x] != x {
            pa[x] = pa[pa[x]];
            x = pa[x];
        }
        x
    }
    for (r, _) in &erows {
        for w in r.windows(2) {
            let (a, b) = (find(&mut parent, w[0].0), find(&mut parent, w[1].0));
            if a != b {
                parent[a] = b;
            }
        }
    }
    let mut comp_rows: crate::fixhash::HashMap<usize, Vec<usize>> = crate::fixhash::HashMap::default();
    for (k, (r, _)) in erows.iter().enumerate() {
        let c = find(&mut parent, r[0].0);
        comp_rows.entry(c).or_default().push(k);
    }
    let mut comps: Vec<Vec<usize>> = comp_rows.into_values().collect();
    // `ENOMOTO_MIP_DETHASH` ([`super::dethash`]): 長さが同じ成分は最初の行の番号で並べる (`HashMap` の走査順によらない)
    if super::dethash() {
        comps.sort_by_key(|c| (c.len(), c[0]));
    } else {
        comps.sort_by_key(|c| c.len());
    }
    st.comps = comps.len();
    let mut work: i64 = tunable!("ENOMOTO_T_MIP_HNFPRE_WORK", 300_000_000.0, f64) as i64;
    // 時間の上限 ([`hnfpre_secs`]。手間の上限と早い方で諦める)
    let deadline = Some(t0 + std::time::Duration::from_secs_f64(hnfpre_secs()));
    let mut info = Vec::new();
    let mut lmap = vec![usize::MAX; ncol];
    let mut obj_lat: Option<(f64, f64)> = None;
    let mut obj_gave_up = false;
    for comp in &comps {
        // 局所の列番号
        let mut gcols: Vec<usize> = Vec::new();
        for &k in comp {
            for &(j, _) in &erows[k].0 {
                if lmap[j] == usize::MAX {
                    lmap[j] = gcols.len();
                    gcols.push(j);
                }
            }
        }
        let rows: Vec<Vec<(usize, i128)>> = comp.iter().map(|&k| erows[k].0.iter().map(|&(j, a)| (lmap[j], a)).collect()).collect();
        let b: Vec<i128> = comp.iter().map(|&k| erows[k].1).collect();
        let has_t = obj.is_some() && lmap[tcol] != usize::MAX;
        let lt = if has_t { lmap[tcol] } else { usize::MAX };
        let out = if gcols.len() > 200_000 { CompOut::GaveUp(2) } else { solve_comp_dl(&rows, &b, gcols.len(), &mut work, deadline) };
        if crate::mip::dyncount_pre::on() {
            let w = tunable!("ENOMOTO_T_MIP_HNFPRE_WORK", 300_000_000.0, f64);
            crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::HNFPRE_WORK, w - work as f64, w);
            crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::HNFPRE_SECS, t0.elapsed().as_secs_f64(), hnfpre_secs());
        }
        for &j in &gcols {
            lmap[j] = usize::MAX;
        }
        match out {
            CompOut::Infeasible => {
                st.infeasible = true;
                st.comps_done += 1;
                break;
            }
            CompOut::GaveUp(why) => {
                obj_gave_up |= has_t;
                st.comps_gave_up += 1;
                match why {
                    0 => st.gave_overflow += 1,
                    1 => st.gave_work += 1,
                    _ => st.gave_size += 1,
                }
            }
            CompOut::Done(v, rank) => {
                st.comps_done += 1;
                st.cols += gcols.len();
                st.rank += rank;
                if has_t {
                    // t の合同式 (結果に無ければ g = 1)。g = 0 (目的値が 1 点に決まる) なら格子は使わない
                    let (t0v, g) = v.iter().find(|&&(c, _, _)| c == lt).map_or((0i128, 1i128), |&(_, x0, g)| (x0, g));
                    if let (true, Some((_, base, d))) = (g != 0, obj.as_ref()) {
                        obj_lat = Some((base + t0v.rem_euclid(g) as f64 / *d as f64, g as f64 / *d as f64));
                    }
                }
                for (c, x0, g) in v {
                    if c == lt {
                        continue;
                    }
                    let j = gcols[c];
                    let (lo, up) = (p.col_lo[j], p.col_up[j]);
                    let bin = lo >= 0.0 && up <= 1.0;
                    if g == 0 {
                        if x0.unsigned_abs() > (1u128 << 53) {
                            continue;
                        }
                        st.fixes += 1;
                        info.push((j, x0 as i64, 0));
                    } else {
                        if g > (1i128 << 52) {
                            continue;
                        }
                        let r = x0.rem_euclid(g) as i64;
                        let g = g as i64;
                        st.congs += 1;
                        st.congs_gen += (!bin) as usize;
                        st.max_mod = st.max_mod.max(g);
                        let lo2 = if lo.is_finite() && lo.abs() < 1e15 { lo + ((r - lo as i64).rem_euclid(g)) as f64 } else { lo };
                        let up2 = if up.is_finite() && up.abs() < 1e15 { up - ((up as i64 - r).rem_euclid(g)) as f64 } else { up };
                        st.congs_tighten += (lo2 != lo || up2 != up) as usize;
                        info.push((j, r, g));
                    }
                }
            }
        }
    }
    st.secs = t0.elapsed().as_secs_f64();
    // 目的の格子を登録する (前処理の後に同じ行の問題を解くときに使う)
    if let Some((base, sv)) = obj_lat.filter(|_| !obj_gave_up && !st.infeasible) {
        let premises = Premises::of(p, &as_int, true);
        let mut v = OBJ_LATS.lock().unwrap();
        let (fp, cf) = (super::rows_fingerprint(&p.rows), cost_fingerprint(p));
        v.retain(|e| !(e.fp == fp && e.n == p.n && e.cf == cf));
        if v.len() >= 8 {
            v.remove(0);
        }
        v.push(ObjLatEntry { fp, n: p.n, cf, premises, base, step: sv });
    }
    HnfResult { stats: st, info, obj_lat: obj_lat.filter(|_| !obj_gave_up), obj_gave_up }
}

/// 試作 `ENOMOTO_MIP_OBJINT` の `l` (既定では使わない、analysis/deep_triptim1_20261203): 目的値の取りうる値の格子 `base + k s` を、
/// 整数列だけの等式の Hermite 標準形で求める。費用のある固定されていない列がすべて整数として扱える (`as_int`) ときだけ。
/// `as_int` に暗黙の整数を含めてよい: 主の側 (行の規則、どの実行可能解でも整数) なら格子は取りうる値をすべて含む。双対の側
/// (整数列を固定した連続の部分に、その列が整数の最適解がある) なら、暫定解より良い解があれば同じ整数部で格子に乗る解もあるので、
/// 刈り込みの上限 (暫定解より厳密に小さい格子の点) と下界の切り上げには使える (`ObjLat::of` が `implied_integers_ho2` を使うのと同じ)。
/// 目的の係数を 10 進の最短表記 ([`super::problem::decimal_parts`]) から分母 `D` (10 の冪) を払った整数にし、新しい整数の列 `t` と
/// 等式 `Σ D c_j x_j − t = 0` を整数の等式 ([`int_eq_rows`]) に足して、`t` を含む連結成分を [`solve_comp_dl`] で解く。
/// 整数解の全体では `t ≡ t0 (mod g)` (g は核の基底の `t` の行の gcd) なので、目的値は `offset + 固定の列の寄与 + (t0 + k g) / D`。
/// 等式が組み合わせを縛るので、係数そのものの gcd (`1 / D` の倍) より粗い刻みが出ることがある。使わなかった等式・不等式は解の集合を
/// 広げる向きにしか働かないので、刻みは細かい側にずれるだけで、正しい (取りうる値をすべて含む)。手間と時間の上限は [`analyze`] と同じ
/// (`ENOMOTO_T_MIP_HNFPRE_WORK`・`ENOMOTO_T_MIP_HNFPRE_SECS`)。実行不能・諦めた・目的値が 1 点に決まる (g = 0) なら `None`。
/// 戻り値は `(base, s, D, 成分の列の数, 秒)`。
pub(crate) fn objective_lattice(p: &MipProblem, as_int: &[bool]) -> Option<(f64, f64, i128, usize, f64)> {
    objective_lattice_b(p, as_int, (&p.col_lo, &p.col_up))
}

/// [`objective_lattice`] の境界を `(lo, up)` (大域的な境界など、`p` の境界より締まったもの) にしたもの。固定された列は定数として
/// 基点と右辺へ移すので、固定が増えると刻みが粗くなることがある (締まった境界は打ち切り値より良い解を全部残すものであること)
pub(crate) fn objective_lattice_b(p: &MipProblem, as_int: &[bool], (col_lo, col_up): (&[f64], &[f64])) -> Option<(f64, f64, i128, usize, f64)> {
    let t0 = std::time::Instant::now();
    let (orow, base, d) = objective_row(p, as_int, (col_lo, col_up))?;
    let mut st = HnfStats::default();
    let mut erows = int_eq_rows_b(p, as_int, (col_lo, col_up), &mut st);
    erows.push((orow, 0));
    objective_lattice_solve(p, erows, base, d, t0)
}

/// 目的の行 `Σ D c_j x_j − t` (t は列 `p.n`、係数 −1) と、固定された列の寄与を含む基点、分母 `D` (10 の冪)。費用のある固定されていない列が
/// すべて整数として扱えないとき・係数が大きすぎるときは `None`
fn objective_row(p: &MipProblem, as_int: &[bool], (col_lo, col_up): (&[f64], &[f64])) -> Option<(Vec<(usize, i128)>, f64, i128)> {
    let free = |j: usize| col_lo[j] < col_up[j];
    // 目的の行 (分母を払う前の (列, 符号つきの分子, 桁))
    let mut base = p.offset;
    let mut terms: Vec<(usize, i128, u32)> = Vec::new();
    for j in 0..p.n {
        let c = p.cost[j];
        if c == 0.0 {
            continue;
        }
        if !free(j) {
            base += c * col_lo[j];
            continue;
        }
        if !as_int[j] {
            return None;
        }
        let (m, k) = super::problem::decimal_parts(c.abs())?;
        terms.push((j, if c < 0.0 { -m } else { m }, k));
    }
    if terms.is_empty() {
        return None;
    }
    let kmax = terms.iter().map(|&(_, _, k)| k).max()?;
    let d = 10i128.checked_pow(kmax)?;
    let mut orow: Vec<(usize, i128)> = Vec::with_capacity(terms.len() + 1);
    for &(j, m, k) in &terms {
        let v = m.checked_mul(10i128.checked_pow(kmax - k)?)?;
        if v.unsigned_abs() > (1u128 << 60) {
            return None;
        }
        orow.push((j, v));
    }
    orow.push((p.n, -1));
    Some((orow, base, d))
}

/// [`objective_lattice_b`] の後半: 目的の行を足した整数の等式で、t を含む連結成分を解く。
fn objective_lattice_solve(p: &MipProblem, erows: Vec<(Vec<(usize, i128)>, i128)>, base: f64, d: i128, t0: std::time::Instant) -> Option<(f64, f64, i128, usize, f64)> {
    let tcol = p.n;
    // t を含む連結成分 (列で)
    let mut parent: Vec<usize> = (0..=p.n).collect();
    fn find(pa: &mut [usize], mut x: usize) -> usize {
        while pa[x] != x {
            pa[x] = pa[pa[x]];
            x = pa[x];
        }
        x
    }
    for (r, _) in &erows {
        for w in r.windows(2) {
            let (a, b) = (find(&mut parent, w[0].0), find(&mut parent, w[1].0));
            if a != b {
                parent[a] = b;
            }
        }
    }
    let ct = find(&mut parent, tcol);
    let comp: Vec<usize> = (0..erows.len()).filter(|&k| find(&mut parent, erows[k].0[0].0) == ct).collect();
    let mut lmap = vec![usize::MAX; p.n + 1];
    let mut gcols: Vec<usize> = Vec::new();
    for &k in &comp {
        for &(j, _) in &erows[k].0 {
            if lmap[j] == usize::MAX {
                lmap[j] = gcols.len();
                gcols.push(j);
            }
        }
    }
    if gcols.len() > 200_000 {
        return None;
    }
    // 元の行を写さず、その場で局所の列番号に付け替える (`comp` は昇順。ほかの成分の行はここで解放する。square47 で約 270 MB)
    let mut erows = erows;
    let (rows, b): (Vec<Vec<(usize, i128)>>, Vec<i128>) = comp
        .iter()
        .map(|&k| {
            let (mut r, b) = std::mem::take(&mut erows[k]);
            r.iter_mut().for_each(|e| e.0 = lmap[e.0]);
            (r, b)
        })
        .unzip();
    drop(erows);
    let mut work: i64 = tunable!("ENOMOTO_T_MIP_HNFPRE_WORK", 300_000_000.0, f64) as i64;
    let deadline = Some(t0 + std::time::Duration::from_secs_f64(hnfpre_secs()));
    let lt = lmap[tcol];
    let out = solve_comp_dl(&rows, &b, gcols.len(), &mut work, deadline);
    let secs = t0.elapsed().as_secs_f64();
    let CompOut::Done(v, _) = out else { return None };
    // t の合同式 (結果に無ければ g = 1)
    let (t0v, g) = v.iter().find(|&&(c, _, _)| c == lt).map_or((0i128, 1i128), |&(_, x0, g)| (x0, g));
    if g == 0 {
        return None;
    }
    let r = t0v.rem_euclid(g);
    let s = g as f64 / d as f64;
    Some((base + r as f64 / d as f64, s, d, gcols.len(), secs))
}

/// 解析の結果で上下限を詰める (固定・合同式)。実行不能なら `Err`、詰めた列の数を返す。
pub(crate) fn apply_bounds(col_lo: &mut [f64], col_up: &mut [f64], info: &[(usize, i64, i64)]) -> Result<usize, ()> {
    let mut k = 0;
    for &(j, r, g) in info {
        let (lo, up) = (col_lo[j], col_up[j]);
        let (mut l2, mut u2) = (lo, up);
        if g == 0 {
            let v = r as f64;
            if v < lo - int_slack(lo) || v > up + int_slack(up) {
                return Err(());
            }
            l2 = v;
            u2 = v;
        } else {
            // 整数から丸めの分だけ内側にずれた境界 (整数と証明した連続列の −13.999999999999998 など) を切り上げると、その整数の値を失うので、
            // 整数の許容の内なら一番近い整数にする (analysis/preswap_20270102 の 4 節: 解 −30 の問題を −9 と答えていた)
            if lo.is_finite() && lo.abs() < 1e15 {
                let lc = int_lo(lo);
                l2 = lc + ((r - lc as i64).rem_euclid(g)) as f64;
            }
            if up.is_finite() && up.abs() < 1e15 {
                let uf = int_up(up);
                u2 = uf - ((uf as i64 - r).rem_euclid(g)) as f64;
            }
            if l2 > u2 {
                return Err(());
            }
        }
        if l2 != lo || u2 != up {
            col_lo[j] = l2;
            col_up[j] = u2;
            k += 1;
        }
    }
    Ok(k)
}

/// `ENOMOTO_MIP_CONGFIX` (既定 `1`): 等式の合同を「1 つだけ選ぶ」組の候補へ戻す ([`candidates`])。`0` で前の動きに戻る。
/// 2027-01-01 に利用者の承認で既定にした (analysis/congfix_20270101: 証明は 3 節、正しさの確かめは 5 節、根拠は 6〜9 節、既定化の記録は 10 節)。
/// `1` = 1 本でも締まれば使う、`count` = 数えてログに出すだけ。固定が少ないときに捨てる条件 (7 節) と、サブ MIP の中で使わない形 (9 節) は、
/// 試して差がなかったので外した
pub(crate) fn congfix() -> bool {
    env_def!("ENOMOTO_MIP_CONGFIX", "1").is_some_and(|v| v == "1" || v == "count")
}

/// ログ用: サブ MIP (ヒューリスティックの部分問題) の中か。同じスレッドの入れ子・手伝いのスレッド・サブ MIP の前処理のどれも見る
pub(crate) fn in_submip() -> bool {
    super::solver::in_submip_thread() || super::PRESOLVE_IN_SUBMIP.with(|f| f.get())
}

/// [`congfix`] の `count`: 数えてログに出すだけ (問題は変えない)
pub(crate) fn congfix_count() -> bool {
    env_def!("ENOMOTO_MIP_CONGFIX", "1").is_some_and(|v| v == "count")
}

/// [`candidates`] の結果。`lo`・`up` は締めた境界 (`p` と同じ長さ)
pub(crate) struct Cand {
    pub lo: Vec<f64>,
    pub up: Vec<f64>,
    /// `Σ z ≤ 1` の行で「どれも選ばない」が合同に合わず、1 つは選ばれると分かった行 (等式にしてよい)
    pub must: Vec<usize>,
    pub infeasible: bool,
    /// 固定した列・固定に至らず境界が締まった列・法が付いた自由な列 (`info` にもとからあるものを除く)・見た行・手間
    pub fixed: usize,
    pub tightened: usize,
    pub congs: usize,
    pub rows: usize,
    pub work: u64,
}

/// `a x ≡ c (mod g)` (g > 0) の解 `x ≡ r (mod m)`。解がなければ `Some(None)`、溢れたら `None`
fn solve_cong(a: i128, c: i128, g: i128) -> Option<Option<(i128, i128)>> {
    let d = gcd(a, g);
    if c % d != 0 {
        return Some(None);
    }
    let (a, c, m) = ((a / d).rem_euclid(g / d), (c / d).rem_euclid(g / d), g / d);
    // 拡張ユークリッドで a の逆元
    let (mut r0, mut r1, mut s0, mut s1) = (m, a, 0i128, 1i128);
    while r1 != 0 {
        let q = r0 / r1;
        (r0, r1) = (r1, r0 - q * r1);
        (s0, s1) = (s1, s0 - q * s1);
    }
    Some(Some((s0.rem_euclid(m).checked_mul(c)?.rem_euclid(m), m)))
}

/// [`congfix`]: 等式の合同から、列の合同式・境界と、「1 つだけ選ぶ」組の候補の固定を出す。
///
/// Hermite 標準形の核の基底 ([`analyze_inner`]) は 0-1 の境界を見ないので、`Σ z_k = 1`・`x = Σ v_k z_k`・`x ≡ r (mod g)` があっても
/// z の 1 本ずつの行の gcd は 1 になり、候補 `v_k ≢ r` を消せない。ここでは「組の中で 1 になるのは高々 1 本」を使う。
///
/// 正しさ: 整数の等式 `Σ_t T_t = b` の項 `T_t` を、列 1 本 (`a_j x_j`、x_j ≡ r_j (mod m_j)) か、組 S (`Σ_{k∈S} a_k z_k`。どの整数の解でも
/// 選んだ 1 本の `a_k` か、どれも選ばなければ 0) とする。どの解でも `T_t ∈ c_t + d_t Z` (組なら c = 候補の値の 1 つ、d = 候補の値の差の gcd)
/// なので、`G = gcd_{s≠t} d_s` とすると `T_t ≡ b − Σ_{s≠t} c_s (mod G)` (G = 0 なら等しい)。これに合わない候補の `z_k` を 1 にした整数の
/// 解はないので 0 に固定してよい。列なら `a_j x_j ≡ …` を解いた合同式と元の合同式の両方を満たす値しか取らない。固定・合同式は解を 1 つも
/// 失わないので、これを前提に繰り返してよい。行の重みの組み合わせ方・組の取り方によらず正しい (組が粗いほど弱くなるだけ)。
///
/// 許容 1e-6 で満たす解も失わないよう、払った分母が 1e5 までの行だけ使う: 整数の点では行の残差が 1/分母 ≥ 1e-5 の倍数なので、許容の内なら
/// ちょうど 0。係数が分母 1000 までの有理数と 2 進の丸めの内で一致しない行は使わない ([`to_rat`])。一致しても整数でない係数 (1/3 など) では、
/// 丸めの差が 列の大きさ倍に育つので、差の合計が 1/分母 の 1/10 に届く行 (列に境界がない行を含む) は使わない。
/// 連続列の入る行は、その連続列が自分の等式から整数と証明できるとき (ほかの列が整数で、係数の比と右辺がちょうど整数) だけ使う。
///
/// `info` は同じ `p` の [`analyze`] の結果 (なければ空)。手間は行を見るたびの非零の数。行を見直すのは列の固定・法の増えがあったときだけで、
/// 法は増えるたびに 2 倍以上なので必ず止まる。
pub(crate) fn candidates(p: &MipProblem, int_ok: &[bool], info: &[(usize, i64, i64)]) -> Cand {
    let mut out = Cand { lo: p.col_lo.clone(), up: p.col_up.clone(), must: Vec::new(), infeasible: false, fixed: 0, tightened: 0, congs: 0, rows: 0, work: 0 };
    let free0 = |j: usize| p.col_lo[j] < p.col_up[j];
    let bin0 = |j: usize| p.is_int[j] && int_ok[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
    let mut as_int: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && int_ok[j]).collect();
    // 等式の行: 自由な列がみな整数の行と、自由な連続列が 1 本だけの行 (整数と証明できれば使う)
    let mut rows: Vec<Option<(Vec<(usize, i128)>, i128)>> = vec![None; p.m];
    let mut wait: Vec<usize> = Vec::new();
    // 行 i が使えるか (整数の行に直す)。0-1 の列だけで係数の絶対値がみな同じ行 (分割・詰めなど) は法が出ないので飛ばす
    let take = |i: usize| -> Option<(Vec<(usize, i128)>, i128)> {
        let r = &p.rows[i];
        let a0 = r.iter().find(|e| free0(e.0) && e.1 != 0.0)?.1.abs();
        if r.iter().all(|&(j, a)| !free0(j) || a == 0.0 || (a.abs() == a0 && bin0(j))) {
            return None;
        }
        let (row, b, den) = int_row(p, i, (&p.col_lo, &p.col_up))?;
        if den > 100_000 {
            return None;
        }
        if den > 1 {
            let eps = (r.len() + 1) as f64 * f64::EPSILON;
            let e: f64 = r.iter().map(|&(j, a)| if a == 0.0 { 0.0 } else { a.abs() * p.col_lo[j].abs().max(p.col_up[j].abs()) }).sum::<f64>() + p.row_lo[i].abs();
            if !(eps * e * (den as f64) < 0.1) {
                return None;
            }
        }
        Some((row, b))
    };
    for i in 0..p.m {
        if p.row_lo[i] != p.row_up[i] || !p.row_lo[i].is_finite() {
            continue;
        }
        let nc = p.rows[i].iter().filter(|&&(j, _)| free0(j) && !as_int[j]).take(2).count();
        out.work += p.rows[i].len() as u64;
        if nc == 0 {
            rows[i] = take(i);
        } else {
            wait.push(i);
        }
    }
    // 連続列が 1 本だけの行: 係数の比と右辺がちょうど整数なら、その列は整数
    while let Some(i) = wait.pop() {
        out.work += p.rows[i].len() as u64;
        let mut it = p.rows[i].iter().filter(|&&(j, _)| free0(j) && !as_int[j]);
        let (c, two) = (it.next().map(|e| e.0), it.next().is_some());
        if two || rows[i].is_some() {
            continue;
        }
        let Some((row, b)) = take(i) else { continue };
        // 整数と証明した連続列は、証明に使った行の許容の分だけ整数からずれうる。ずれが残差の刻み (1/分母) の 1/10 を超えうる大きい係数の行は使わない
        if row.iter().any(|&(j, a)| !p.is_int[j] && a.abs() > 100_000) {
            continue;
        }
        if let Some(c) = c {
            let ac = row.iter().find(|e| e.0 == c).map_or(0, |e| e.1);
            if !int_ok[c] || ac == 0 || b % ac != 0 || row.iter().any(|e| e.1 % ac != 0) {
                continue;
            }
            // 列 c の入るほかの等式を見直す (印は 1 列に 1 度しか付かないので止まる)
            as_int[c] = true;
            wait.extend(p.cols[c].iter().map(|e| e.0).filter(|&k| k != i && p.row_lo[k] == p.row_up[k] && p.row_lo[k].is_finite()));
        }
        rows[i] = Some((row, b));
    }
    // 「1 つだけ選ぶ」組の行: 自由な列がみな 0-1 で係数が同じ。固定された列の分を右辺から引いて `= 1` (true) か `≤ 1` (false)
    let mut grp: Vec<Option<bool>> = vec![None; p.m];
    if rows.iter().all(|r| r.is_none()) {
        return out;
    }
    for i in 0..p.m {
        let Some(a) = p.rows[i].iter().find(|e| free0(e.0)).map(|e| e.1) else { continue };
        if a == 0.0 || !p.rows[i].iter().all(|&(j, v)| if free0(j) { v == a && bin0(j) } else { v * p.col_lo[j] == (v * p.col_lo[j]).round() }) {
            continue;
        }
        let fx: f64 = p.rows[i].iter().filter(|e| !free0(e.0)).map(|&(j, v)| v * p.col_lo[j]).sum();
        let (l, u) = ((p.row_lo[i] - fx) / a, (p.row_up[i] - fx) / a);
        let (l, u) = if a > 0.0 { (l, u) } else { (u, l) };
        if u == 1.0 {
            grp[i] = Some(l == 1.0);
        }
    }
    // 列の合同式 x_j ≡ r_j (mod m_j) (m = 0 は固定)
    let mut cg: Vec<(i128, i128)> = vec![(0, 1); p.n];
    for &(j, r, g) in info {
        cg[j] = (r as i128, g as i128);
    }
    let mut had = vec![false; p.n];
    for j in 0..p.n {
        had[j] = cg[j].1 != 1;
        if !free0(j) && as_int[j] {
            cg[j] = (p.col_lo[j].round() as i128, 0);
        }
    }
    let mut inq = vec![false; p.m];
    let mut queue: std::collections::VecDeque<usize> = (0..p.m).filter(|&i| rows[i].is_some()).collect();
    for &i in &queue {
        inq[i] = true;
    }
    // 今の行の、まだ組に入っていない 0-1 の列の係数 (0 = なし)
    let mut at = vec![0i128; p.n];
    let limit = tunable!("ENOMOTO_T_MIP_HNFPRE_WORK", 300_000_000.0, f64) as u64;
    /// 行の項: 列 1 本か、組 (行の番号、どれも選ばないことがありうるか、候補)
    enum Term {
        Col(usize, i128),
        Grp(usize, bool, Vec<(usize, i128)>),
    }
    while let Some(i) = queue.pop_front() {
        inq[i] = false;
        if out.work > limit {
            break;
        }
        let Some((row, b)) = rows[i].as_ref() else { continue };
        out.rows += 1;
        out.work += row.len() as u64;
        let live = |j: usize, lo: &[f64], up: &[f64]| lo[j] < up[j];
        let mut rhs = *b;
        let mut terms: Vec<Term> = Vec::new();
        let mut bins: Vec<(usize, i128)> = Vec::new();
        let mut ovf = false;
        for &(j, a) in row {
            if !live(j, &out.lo, &out.up) {
                match a.checked_mul(out.lo[j].round() as i128).and_then(|v| rhs.checked_sub(v)) {
                    Some(v) => rhs = v,
                    None => ovf = true,
                }
            } else if bin0(j) {
                bins.push((j, a));
            } else {
                terms.push(Term::Col(j, a));
            }
        }
        if ovf {
            continue;
        }
        // 項を作りながら (c, d) を求める。d の gcd が 1 になる項の集まりが別々に 2 つできたら、どの 1 項を除いても gcd は 1 で何も出ないので、
        // その行はそこでやめる (大きい行のほとんどは組 2 つで終わる)
        let mut cd: Vec<(i128, i128)> = Vec::with_capacity(terms.len());
        let (mut acc, mut full) = (0i128, false);
        let mut push = |t: &Term, cd: &mut Vec<(i128, i128)>, cg: &[(i128, i128)]| -> bool {
            let v = match t {
                Term::Col(j, a) => a.checked_mul(cg[*j].0).zip(a.checked_mul(cg[*j].1)).map(|(c, d)| (c, d.abs())),
                Term::Grp(_, none, m) => {
                    let c = if *none { 0 } else { m[0].1 };
                    Some((c, m.iter().fold(0, |g, e| gcd(g, e.1 - c))))
                }
            };
            let Some(v) = v else { return false };
            acc = gcd(acc, v.1);
            if acc == 1 {
                if full {
                    return false;
                }
                (acc, full) = (0, true);
            }
            cd.push(v);
            true
        };
        let mut ok = terms.iter().all(|t| push(t, &mut cd, &cg));
        // 0-1 の列を組に分ける: まだ組に入っていない列を 1 本取り、その列の入る組の行のうち、残りの列との重なりが一番大きいものを組にする
        if ok {
            for &(j, a) in &bins {
                at[j] = a;
            }
            for &(s, sa) in &bins {
                if at[s] == 0 {
                    continue;
                }
                let mut best: (usize, usize) = (1, usize::MAX);
                for &(k, _) in &p.cols[s] {
                    if k != i && grp[k].is_some() {
                        out.work += p.rows[k].len() as u64;
                        let n = p.rows[k].iter().filter(|e| at[e.0] != 0).count();
                        // 組のどれかが既に 1 に固定されていれば (見直しの途中) 残りは 0。伝播に任せて組として使わない
                        if n > best.0 && !p.rows[k].iter().any(|e| free0(e.0) && !live(e.0, &out.lo, &out.up) && out.lo[e.0] == 1.0) {
                            best = (n, k);
                        }
                    }
                }
                let k = best.1;
                let t = if k == usize::MAX {
                    at[s] = 0;
                    Term::Col(s, sa)
                } else {
                    let mem: Vec<(usize, i128)> = p.rows[k].iter().filter(|e| at[e.0] != 0).map(|e| (e.0, at[e.0])).collect();
                    for e in &mem {
                        at[e.0] = 0;
                    }
                    // 組の自由な列が全部この項に入っていて `= 1` なら、必ずどれか 1 本を選ぶ
                    let all = p.rows[k].iter().filter(|e| live(e.0, &out.lo, &out.up)).count() == mem.len();
                    Term::Grp(k, !(all && grp[k] == Some(true)), mem)
                };
                ok = push(&t, &mut cd, &cg);
                terms.push(t);
                if !ok {
                    break;
                }
            }
            for &(j, _) in &bins {
                at[j] = 0;
            }
        }
        if !ok {
            continue;
        }
        let sum = cd.iter().try_fold(rhs, |s, e| s.checked_sub(e.0));
        let Some(rest) = sum else { continue };
        let k = terms.len();
        let mut suf = vec![0i128; k + 1];
        for t in (0..k).rev() {
            suf[t] = gcd(suf[t + 1], cd[t].1);
        }
        let hit = |v: i128, g: i128| if g == 0 { v == 0 } else { v % g == 0 };
        if !hit(rest, suf[0]) {
            out.infeasible = true;
            return out;
        }
        let mut pre = 0i128;
        let mut touched: Vec<usize> = Vec::new();
        for t in 0..k {
            let g = gcd(pre, suf[t + 1]);
            pre = gcd(pre, cd[t].1);
            // この項の値が合うべき余り: T ≡ want (mod g)
            let Some(want) = cd[t].0.checked_add(rest) else { continue };
            if g == 1 {
                continue;
            }
            match &terms[t] {
                Term::Col(j, a) => {
                    let new = if g == 0 {
                        (want % a == 0).then_some((want / a, 0))
                    } else {
                        match solve_cong(*a, want, g) {
                            None => continue,
                            Some(x) => x,
                        }
                    };
                    // 今の合同式と合わせる
                    let (r0, m0) = cg[*j];
                    let new = match new {
                        None => None,
                        Some((r, 0)) => hit(r - r0, m0).then_some((r, 0)),
                        Some((r, m)) if m0 == 0 => hit(r - r0, m).then_some((r0, 0)),
                        // r0 + m0 y ≡ r (mod m)
                        Some((r, m)) => match solve_cong(m0, r - r0, m) {
                            None => continue,
                            Some(None) => None,
                            Some(Some((y, my))) => match m0.checked_mul(my).zip(m0.checked_mul(y).and_then(|v| v.checked_add(r0))) {
                                Some((mm, rr)) if mm < (1i128 << 52) => Some((rr.rem_euclid(mm), mm)),
                                _ => continue,
                            },
                        },
                    };
                    let Some(new) = new else {
                        out.infeasible = true;
                        return out;
                    };
                    if new == (r0, m0) || (new.1 == 0 && new.0.unsigned_abs() > (1u128 << 52)) {
                        continue;
                    }
                    cg[*j] = new;
                    if apply_bounds(&mut out.lo, &mut out.up, &[(*j, new.0 as i64, new.1 as i64)]).is_err() {
                        out.infeasible = true;
                        return out;
                    }
                    touched.push(*j);
                }
                Term::Grp(k, none, mem) => {
                    let bad: Vec<usize> = mem.iter().filter(|e| !hit(e.1 - want, g)).map(|e| e.0).collect();
                    let none_bad = *none && !hit(want, g);
                    if bad.len() == mem.len() && (none_bad || !*none) {
                        out.infeasible = true;
                        return out;
                    }
                    for j in bad {
                        out.up[j] = 0.0;
                        touched.push(j);
                    }
                    if none_bad {
                        // 行にない (か別の項に入れた) 組の列は選べない。`≤ 1` の組は、選ばないことがないので `= 1`
                        for &(j, _) in &p.rows[*k] {
                            if live(j, &out.lo, &out.up) && !mem.iter().any(|e| e.0 == j) {
                                out.up[j] = 0.0;
                                touched.push(j);
                            }
                        }
                        if grp[*k] == Some(false) {
                            grp[*k] = Some(true);
                            out.must.push(*k);
                        }
                    }
                }
            }
        }
        // 変わった列の入る等式を見直す。組の候補が減ったときは、組の列の入る等式も見直す (組の残りの値の差の gcd が変わる)
        let mut ks: Vec<usize> = Vec::new();
        for &j in &touched {
            if out.lo[j] == out.up[j] {
                cg[j] = (out.lo[j].round() as i128, 0);
            }
            for &(k, _) in &p.cols[j] {
                if rows[k].is_some() && !inq[k] {
                    inq[k] = true;
                    queue.push_back(k);
                }
                if grp[k].is_some() {
                    ks.push(k);
                }
            }
        }
        ks.sort_unstable();
        ks.dedup();
        for k in ks {
            for &(j, _) in &p.rows[k] {
                out.work += p.cols[j].len() as u64;
                for &(q, _) in &p.cols[j] {
                    if rows[q].is_some() && !inq[q] {
                        inq[q] = true;
                        queue.push_back(q);
                    }
                }
            }
        }
    }
    for j in 0..p.n {
        if free0(j) {
            if out.lo[j] == out.up[j] {
                out.fixed += 1;
            } else {
                out.tightened += (out.lo[j] != p.col_lo[j] || out.up[j] != p.col_up[j]) as usize;
                out.congs += (cg[j].1 > 1 && !had[j]) as usize;
            }
        }
    }
    out
}

/// 表を作る (合同式だけ。固定は上下限に入れてあるので要らない)。`info` は同じ `p`・`int_ok` の [`analyze`] の結果。
pub(crate) fn make_table(p: &MipProblem, int_ok: &[bool], info: &[(usize, i64, i64)]) -> Option<CongTable> {
    let mut r = vec![0i64; p.n];
    let mut m = vec![0i64; p.n];
    let mut any = false;
    for &(j, rr, g) in info {
        if g > 1 && p.col_lo[j] < p.col_up[j] {
            r[j] = rr;
            m[j] = g;
            any = true;
        }
    }
    let as_int = |j: usize| p.is_int[j] && int_ok[j];
    any.then(|| CongTable { premises: Premises::of(p, &(0..p.n).map(as_int).collect::<Vec<_>>(), false), fp: super::rows_fingerprint(&p.rows), n: p.n, r, m })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn run(rows: Vec<Vec<(usize, i128)>>, b: Vec<i128>, nc: usize) -> CompOut {
        let mut w = 1_000_000;
        solve_comp(&rows, &b, nc, &mut w)
    }

    /// 合同式の表と目的の格子は求解をまたいで残る。行の係数が同じでも、右辺・整数性・固定の値・目的が違う問題には使わない
    /// (使っていたので、同じプロセスで続けて解くと誤答した。analysis/infeas_20261224 の「不具合 (a)」)。
    #[test]
    fn premises_reject_changed_problem() {
        // 2x + 3y + w = 7 (w は 0 に固定)、目的 5x + 5y。指紋は全部同じ
        let mk = |b: f64, xint: bool, w: f64, wup: f64, c: f64| {
            MipProblem::from_rows(vec![0.0, 0.0, w], vec![9.0, 9.0, wup], vec![c, 5.0, 0.0], 0.0, 1.0, vec![xint, true, true], vec![vec![(0, 2.0), (1, 3.0), (2, 1.0)]], vec![b], vec![b])
        };
        let p = mk(7.0, true, 0.0, 0.0, 5.0);
        let ok = [true; 3];
        let t = make_table(&p, &ok, &analyze(&p, &ok).info).unwrap();
        let cost = Premises::of(&p, &ok, true);
        assert!(t.premises.hold(&p) && cost.hold(&p));
        for q in [mk(8.0, true, 0.0, 0.0, 5.0), mk(7.0, false, 0.0, 0.0, 5.0), mk(7.0, true, 1.0, 1.0, 5.0), mk(7.0, true, 0.0, 1.0, 5.0)] {
            assert_eq!(t.fp, crate::mip::rows_fingerprint(&q.rows));
            assert!(!t.premises.hold(&q) && !cost.hold(&q));
        }
        // 目的だけの違いは格子の側だけが弾く。境界が締まっただけの問題 (サブ MIP) では使える
        let q = mk(7.0, true, 0.0, 0.0, 4.0);
        assert!(t.premises.hold(&q) && !cost.hold(&q));
        let mut q = p.clone();
        q.col_up[0] = 4.0;
        assert!(t.premises.hold(&q) && cost.hold(&q));
    }

    #[test]
    fn hnf_infeasible_gcd() {
        // 2x + 4y = 3
        assert!(matches!(run(vec![vec![(0, 2), (1, 4)]], vec![3], 2), CompOut::Infeasible));
        // x + y = 1, x - y = 0 (有理数の解 1/2 だけ)
        assert!(matches!(run(vec![vec![(0, 1), (1, 1)], vec![(0, 1), (1, -1)]], vec![1, 0], 2), CompOut::Infeasible));
    }

    #[test]
    fn hnf_congruence() {
        // 3x + 6y + 9z = 12 → 合同式なし (x + 2y + 3z = 4 で x は自由)。
        // 2x + 3y = 7 → x = 2 + 3t, y = 1 - 2t: x ≡ 2 (mod 3), y ≡ 1 (mod 2)
        match run(vec![vec![(0, 2), (1, 3)]], vec![7], 2) {
            CompOut::Done(v, rank) => {
                assert_eq!(rank, 1);
                let mut v: Vec<(usize, i128, i128)> = v.into_iter().map(|(c, x, g)| (c, x.rem_euclid(g.max(1)), g)).collect();
                v.sort();
                assert_eq!(v, vec![(0, 2, 3), (1, 1, 2)]);
            }
            _ => panic!(),
        }
        // x + y + z = 3, x - y = 0 → x = y、z = 3 - 2x: z ≡ 1 (mod 2)
        match run(vec![vec![(0, 1), (1, 1), (2, 1)], vec![(0, 1), (1, -1)]], vec![3, 0], 3) {
            CompOut::Done(v, _) => {
                let z: Vec<_> = v.iter().filter(|e| e.0 == 2).map(|e| (e.1.rem_euclid(e.2), e.2)).collect();
                assert_eq!(z, vec![(1, 2)]);
            }
            _ => panic!(),
        }
        // x - y = 2, y = 5 → 固定 x = 7、y = 5
        match run(vec![vec![(0, 1), (1, -1)], vec![(1, 1)]], vec![2, 5], 2) {
            CompOut::Done(mut v, _) => {
                v.sort();
                assert_eq!(v, vec![(0, 7, 0), (1, 5, 0)]);
            }
            _ => panic!(),
        }
    }

    /// 試作 `ENOMOTO_MIP_OBJINT` の `l`: 等式で目的の格子が係数の gcd より粗くなる例
    #[test]
    fn objective_lattice_from_equalities() {
        use super::super::problem::MipProblem;
        // 目的 0.5 x0 + 0.25 x1、等式 x0 - 2 x1 = 1 (x0 = 1 + 2 x1) → 目的 = 0.5 + 1.25 x1: 基点 0.5、刻み 1.25 (係数の gcd は 0.25)
        let p = MipProblem::from_rows(vec![0.0, 0.0], vec![10.0, 10.0], vec![0.5, 0.25], 0.0, 1.0, vec![true, true], vec![vec![(0, 1.0), (1, -2.0)]], vec![1.0], vec![1.0]);
        let (base, s, d, cols, _) = objective_lattice(&p, &[true, true]).unwrap();
        assert!((s - 1.25).abs() < 1e-12, "{s}");
        assert!((base - 0.5).abs() < 1e-12, "{base}");
        assert_eq!((d, cols), (100, 3));
        // 等式がなければ係数の gcd (0.25)、基点は定数項
        let q = MipProblem::from_rows(vec![0.0, 0.0], vec![10.0, 10.0], vec![0.5, 0.25], 3.0, 1.0, vec![true, true], vec![vec![(0, 1.0), (1, 1.0)]], vec![-f64::INFINITY], vec![5.0]);
        let (base, s, _, _, _) = objective_lattice(&q, &[true, true]).unwrap();
        assert!((s - 0.25).abs() < 1e-12 && (base - 3.0).abs() < 1e-12, "{base} {s}");
        // 固定された列の寄与は基点へ: x2 = 2 に固定、費用 0.1
        let r = MipProblem::from_rows(vec![0.0, 0.0, 2.0], vec![10.0, 10.0, 2.0], vec![0.5, 0.25, 0.1], 0.0, 1.0, vec![true, true, true], vec![vec![(0, 1.0), (1, -2.0)]], vec![1.0], vec![1.0]);
        let (base, s, _, _, _) = objective_lattice(&r, &[true, true, true]).unwrap();
        assert!((s - 1.25).abs() < 1e-12 && (base - 0.7).abs() < 1e-12, "{base} {s}");
        // 費用のある連続列があれば使わない
        let c = MipProblem::from_rows(vec![0.0, 0.0], vec![10.0, 10.0], vec![0.5, 0.25], 0.0, 1.0, vec![true, false], vec![vec![(0, 1.0), (1, -2.0)]], vec![1.0], vec![1.0]);
        assert!(objective_lattice(&c, &[true, false]).is_none());
        // 主の側の暗黙の整数: 連続列 y (列 1) は等式 y − 2 x0 = 1 で整数に決まる。費用 0.25 y の格子は、y を整数として扱えば
        // 0.25 + 0.5 k (y = 1 + 2 x0)。y を整数として扱わなければ使わない
        let im = MipProblem::from_rows(vec![0.0, -100.0], vec![10.0, 100.0], vec![0.0, 0.25], 0.0, 1.0, vec![true, false], vec![vec![(0, -2.0), (1, 1.0)]], vec![1.0], vec![1.0]);
        let mask = im.implied_integers_opt(false);
        assert_eq!(mask, vec![true, true]);
        let (base, s, _, _, _) = objective_lattice(&im, &mask).unwrap();
        assert!((s - 0.5).abs() < 1e-12 && (base - 0.25).abs() < 1e-12, "{base} {s}");
        assert!(objective_lattice(&im, &im.is_int).is_none());
        // 等式が実行不能 (2 x0 = 1) なら使わない
        let e = MipProblem::from_rows(vec![0.0], vec![10.0], vec![1.0], 0.0, 1.0, vec![true], vec![vec![(0, 2.0)]], vec![1.0], vec![1.0]);
        assert!(objective_lattice(&e, &[true]).is_none());
    }

    /// 試作 `ENOMOTO_MIP_OBJINT` の `l`: 前処理の解析に目的の行 (列 t) を足しても、ほかの列の合同式・固定は変わらない。格子は同じ消去で出て登録される
    #[test]
    fn analyze_with_objective_keeps_congruences() {
        use super::super::problem::MipProblem;
        let cases: Vec<MipProblem> = vec![
            // 2x + 3y = 7 (x ≡ 2 mod 3, y ≡ 1 mod 2)、目的 0.5 x + 0.25 y
            MipProblem::from_rows(vec![0.0, 0.0], vec![20.0, 20.0], vec![0.5, 0.25], 1.0, 1.0, vec![true, true], vec![vec![(0, 2.0), (1, 3.0)]], vec![7.0], vec![7.0]),
            // x + y + z = 3、x − y = 0 (z ≡ 1 mod 2)、目的 z だけ。別の成分 2u + 4v = 6 (u ≡ 1 mod 2)
            MipProblem::from_rows(
                vec![0.0; 5],
                vec![10.0; 5],
                vec![0.0, 0.0, 1.0, 0.0, 0.0],
                0.0,
                1.0,
                vec![true; 5],
                vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(0, 1.0), (1, -1.0)], vec![(3, 2.0), (4, 4.0)]],
                vec![3.0, 0.0, 6.0],
                vec![3.0, 0.0, 6.0],
            ),
            // 目的の列が等式に出ない (t は目的の列とだけつながる)
            MipProblem::from_rows(vec![0.0; 3], vec![10.0; 3], vec![0.3, 0.0, 0.0], 0.0, 1.0, vec![true; 3], vec![vec![(1, 3.0), (2, 6.0)]], vec![9.0], vec![9.0]),
        ];
        for (k, p) in cases.iter().enumerate() {
            let ok = vec![true; p.n];
            let a = analyze_inner(p, &ok, false);
            let b = analyze_inner(p, &ok, true);
            let norm = |v: &[(usize, i64, i64)]| {
                let mut w: Vec<(usize, i64, i64)> = v.iter().map(|&(j, x, g)| (j, if g > 0 { x.rem_euclid(g) } else { x }, g)).collect();
                w.sort();
                w
            };
            assert_eq!(norm(&a.info), norm(&b.info), "case {k}");
            assert!(!b.obj_gave_up && b.obj_lat.is_some(), "case {k}");
            assert!(a.obj_lat.is_none());
            // 登録した格子は同じ問題で引ける
            assert_eq!(cached_objective_lattice(p), b.obj_lat, "case {k}");
        }
        // 1 例目: x = 2 + 3k、y = 1 − 2k → 目的 1 + 0.5 (2 + 3k) + 0.25 (1 − 2k) = 2.25 + k: 刻み 1、基点 2.25 (mod 1 で 0.25)
        let b = analyze_inner(&cases[0], &[true, true], true);
        let (base, sv) = b.obj_lat.unwrap();
        assert!((sv - 1.0).abs() < 1e-12 && ((base - 0.25).rem_euclid(1.0)).abs() < 1e-9, "{base} {sv}");
    }

    #[test]
    fn cong_round() {
        let t = CongTable::local(1, vec![2], vec![3]);
        assert_eq!(t.round_up(0, 3.0), 5.0);
        assert_eq!(t.round_up(0, 5.0), 5.0);
        assert_eq!(t.round_down(0, 4.0), 2.0);
        assert_eq!(t.round_down(0, -1.0), -1.0);
        assert_eq!(t.round_down(0, -2.0), -4.0);
    }

    #[test]
    fn rat() {
        let rat = |v: f64| to_rat(v, 1000, 20.0 * f64::EPSILON * v.abs());
        assert_eq!(rat(0.5), Some((1, 2)));
        assert_eq!(rat(-1.0 / 3.0), Some((-1, 3)));
        assert_eq!(rat(3.0), Some((3, 1)));
        assert_eq!(rat(std::f64::consts::PI), None);
        // 大きい値の端数を、近くの小さい分母の分数と取り違えない (前は 3957906 + 3/10 とみていた)
        assert_eq!(rat(3957906.0 + 8.0 / 27.0), Some((3957906 * 27 + 8, 27)));
        // 丸めの内に分数が 2 つ以上ありうる大きさなら決めない。整数はそのまま
        assert_eq!(rat(1e12 + 0.5), None);
        assert_eq!(rat(1e12), Some((1_000_000_000_000, 1)));
    }

    /// 連続列が等式から整数と決まり、等式が鎖になる型 (analysis/rel040_20270102 の型 n) で、前処理のかけ直しと同じ並び (格子の解析 → 境界 → 組の候補) を
    /// 列を 1 本ずつ固定しながら繰り返し、段ごとに、実行可能な点を 1 つも失わないことを総当たりで確かめる
    #[test]
    fn rounds_keep_all_points_with_implied_integers() {
        let inf = f64::INFINITY;
        let mut s = 987654321u64;
        let mut rnd = |k: i64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((s >> 33) as i64).rem_euclid(k)
        };
        // 締めた列・行の数 (回ごと)、整数と決まる連続列が締まった数、等式になった行、解なしと分かった数、残った点があった段の数
        let (mut hit, mut cont, mut must, mut none, mut live) = ([0usize; 4], 0, 0, 0, 0);
        for it in 0..6000 {
            let (nz, ni, nc) = (2 + rnd(3) as usize, 1 + rnd(2) as usize, 1 + rnd(3) as usize);
            let (k, n) = (nz + ni, nz + ni + nc);
            let (mut lo, mut up) = (vec![0.0f64; n], vec![1.0f64; n]);
            for j in nz..k {
                lo[j] = (rnd(9) - 6) as f64;
                up[j] = lo[j] + (1 + rnd(6)) as f64;
            }
            // 連続列 y_t の定義: s y_t + q Σ a x + q d y_{t-1} = b。行の全体に刻み (1/den など) を掛ける。y_t の値は x から (s, 係数, 定数) で出す
            let (mut rows, mut rl, mut ru) = (Vec::new(), Vec::new(), Vec::new());
            let mut defs: Vec<(Vec<(usize, f64)>, f64, f64)> = Vec::new();
            for t in 0..nc {
                let q = [1, 2, 3, 4, 5, 6, 8, 12][rnd(8) as usize];
                let mut r: Vec<(usize, f64)> = Vec::new();
                for j in 0..k {
                    let a = q * (rnd(7) - 3);
                    if rnd(5) < 3 && a != 0 {
                        r.push((j, a as f64));
                    }
                }
                if t > 0 && rnd(5) < 3 {
                    r.push((k + rnd(t as i64) as usize, (q * (1 + rnd(3))) as f64));
                }
                let (sg, b) = ([1.0, -1.0][rnd(2) as usize], (rnd(25) - 12) as f64);
                let f = [1.0, 1.0, 1.0, 1.0 / 3.0, 0.1, 1.0 / 7.0][rnd(6) as usize];
                let mut full: Vec<(usize, f64)> = r.iter().map(|&(j, a)| (j, a * f)).collect();
                full.push((k + t, sg * f));
                rows.push(full);
                rl.push(b * f);
                ru.push(b * f);
                defs.push((r, sg, b));
                // 境界は整数から丸めの分だけずれた値も混ぜる
                let noise = [0.0, 0.0, 1.0, -1.0, 2.0][rnd(5) as usize] * f64::EPSILON;
                (lo[k + t], up[k + t]) = (-inf, inf);
                if rnd(3) > 0 {
                    lo[k + t] = (-rnd(30)) as f64 * (1.0 + noise);
                }
                if rnd(3) > 0 {
                    up[k + t] = (rnd(30)) as f64 * (1.0 + noise);
                }
            }
            if rnd(4) > 0 {
                let a = [1.0, -1.0, 2.0][rnd(3) as usize];
                let eq = rnd(2) == 0;
                rows.push((0..nz).map(|j| (j, a)).collect());
                rl.push(if eq || a < 0.0 { a } else { -inf });
                ru.push(if eq || a > 0.0 { a } else { inf });
            }
            let mut is_int = vec![true; n];
            is_int[k..].fill(false);
            let mut p = MipProblem::from_rows(lo.clone(), up.clone(), vec![0.0; n], 0.0, 1.0, is_int, rows, rl, ru);
            // 実行可能な点を全部並べる
            let (mut pts, mut x) = (Vec::new(), lo.clone());
            'pts: loop {
                for (t, (r, sg, b)) in defs.iter().enumerate() {
                    x[k + t] = (b - r.iter().map(|&(j, a)| a * x[j]).sum::<f64>()) * sg;
                }
                if p.is_feasible(&x, 1e-9) {
                    pts.push(x.clone());
                }
                for j in 0..k {
                    if x[j] < up[j] {
                        x[j] += 1.0;
                        continue 'pts;
                    }
                    x[j] = lo[j];
                }
                break;
            }
            let ok = vec![true; n];
            for (round, h) in hit.iter_mut().enumerate() {
                live += !pts.is_empty() as usize;
                let same = |q: &MipProblem, what: &str| {
                    for x in &pts {
                        assert!(q.is_feasible(x, 1e-9), "{it} {round} {what} {x:?}");
                    }
                };
                // 入口 (`info` なし)
                match super::super::congfix_apply(&p, &ok, &[], "test") {
                    Err(()) => {
                        assert!(pts.is_empty(), "{it} {round} entry");
                        none += 1;
                        break;
                    }
                    Ok(Some(q)) => {
                        same(&q, "entry");
                        *h += 1;
                        cont += (k..n).any(|j| q.col_lo[j] != p.col_lo[j] || q.col_up[j] != p.col_up[j]) as usize;
                        must += (0..p.m).any(|i| q.row_lo[i] != p.row_lo[i] || q.row_up[i] != p.row_up[i]) as usize;
                        p = q;
                    }
                    Ok(None) => {}
                }
                // 前処理の最後 (格子の解析の合同式つき)
                let res = analyze_inner(&p, &ok, false);
                let mut q = p.clone();
                if res.stats.infeasible || apply_bounds(&mut q.col_lo, &mut q.col_up, &res.info).is_err() {
                    assert!(pts.is_empty(), "{it} {round} lattice");
                    none += 1;
                    break;
                }
                same(&q, "bounds");
                match super::super::congfix_apply(&q, &ok, &res.info, "test") {
                    Err(()) => {
                        assert!(pts.is_empty(), "{it} {round} hnf");
                        none += 1;
                        break;
                    }
                    Ok(Some(r)) => {
                        same(&r, "hnf");
                        *h += 1;
                        q = r;
                    }
                    Ok(None) => {}
                }
                p = q;
                // ほかの段の締めの代わり: 列を 1 本、残っている点のどれかの値に固定するか、境界をその値まで締める (残る点だけを次の回で照らす)
                let Some(x) = (!pts.is_empty()).then(|| pts[rnd(pts.len() as i64) as usize].clone()) else { break };
                let j = rnd(n as i64) as usize;
                if rnd(2) == 0 {
                    p.col_lo[j] = x[j];
                }
                if rnd(3) > 0 {
                    p.col_up[j] = x[j];
                }
                if p.col_lo[j] > p.col_up[j] {
                    (p.col_lo[j], p.col_up[j]) = (x[j], x[j]);
                }
                pts.retain(|x| p.is_feasible(x, 1e-9));
            }
        }
        assert!(hit.iter().all(|&h| h > 200) && cont > 200 && must > 20 && none > 20 && live > 5000, "{hit:?} {cont} {must} {none} {live}");
    }

    /// `ENOMOTO_MIP_CONGFIX` ([`candidates`]): 乱数の小さい問題で、整数の点を全部並べ、固定・境界・等式にした行が実行可能な点を 1 つも
    /// 失わないことと、連鎖した合同で値の表の候補が消えることを確かめる
    #[test]
    fn candidates_keep_all_points() {
        let inf = f64::INFINITY;
        let mut s = 12345u64;
        let mut rnd = |k: i64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((s >> 33) as i64).rem_euclid(k)
        };
        let (mut hit, mut inf_seen, mut must) = (0, 0, 0);
        for it in 0..4000 {
            let (nz, k2) = (3 + rnd(3) as usize, if it % 2 == 0 { 2 + rnd(3) as usize } else { 0 });
            let ny = 1 + rnd(2) as usize;
            let n = nz + k2 + ny + 1;
            // 列: 組 1 (nz)・組 2 (k2)・整数 y (ny)・連続列 c = y0 + 定数
            let c = n - 1;
            let mut lo = vec![0.0; n];
            let mut up = vec![1.0; n];
            for j in nz + k2..n {
                lo[j] = -(rnd(3) as f64);
                up[j] = 1.0 + rnd(4) as f64;
            }
            let (off, q) = (rnd(3) as f64 - 1.0, [1.0, 1.0, 0.5, 0.1, 1.0 / 3.0][rnd(5) as usize]);
            (lo[c], up[c]) = (-9.0, 9.0);
            let mut is_int = vec![true; n];
            is_int[c] = false;
            let g = 2 + rnd(5);
            let mut rows = vec![(0..nz).map(|j| (j, 1.0)).collect::<Vec<_>>(), vec![(nz + k2, -1.0), (c, 1.0)]];
            let (mut rl, mut ru) = (vec![if rnd(3) > 0 { 1.0 } else { -inf }, off], vec![1.0, off]);
            if k2 > 0 {
                rows.push((nz..nz + k2).map(|j| (j, -2.0)).collect());
                rl.push(-2.0);
                ru.push(if rnd(2) > 0 { -2.0 } else { inf });
            }
            for _ in 0..1 + rnd(2) {
                let mut r: Vec<(usize, f64)> = Vec::new();
                for j in 0..nz + k2 {
                    if rnd(5) > 0 {
                        r.push((j, rnd(11) as f64 * q));
                    }
                }
                for j in nz + k2..n {
                    if rnd(3) > 0 {
                        r.push((j, (g * (1 + rnd(2))) as f64 * q));
                    }
                }
                let b = (rnd(12) - 3) as f64 * q;
                rows.push(r);
                rl.push(b);
                ru.push(b);
            }
            let p = MipProblem::from_rows(lo.clone(), up.clone(), vec![0.0; n], 0.0, 1.0, is_int, rows, rl, ru);
            let res = analyze_inner(&p, &vec![true; n], false);
            let info = if it % 3 == 0 { Vec::new() } else { res.info };
            let r = candidates(&p, &vec![true; n], &info);
            hit += r.fixed + r.tightened;
            must += r.must.len();
            inf_seen += r.infeasible as usize;
            let mut x = lo.clone();
            'pts: loop {
                x[c] = x[nz + k2] + off;
                if p.is_feasible(&x, 1e-7) {
                    assert!(!r.infeasible, "{it}");
                    assert!((0..n).all(|j| r.lo[j] <= x[j] + 1e-9 && x[j] <= r.up[j] + 1e-9), "{it} {x:?} {:?} {:?}", r.lo, r.up);
                    assert!(r.must.iter().all(|&i| (p.rows[i].iter().map(|e| e.1 * x[e.0]).sum::<f64>().abs() - p.rows[i][0].1.abs()).abs() < 1e-9), "{it}");
                }
                for j in 0..c {
                    if x[j] < up[j] {
                        x[j] += 1.0;
                        continue 'pts;
                    }
                    x[j] = lo[j];
                }
                break;
            }
        }
        assert!(hit > 1000 && inf_seen > 50 && must > 10, "{hit} {inf_seen} {must}");
        // Σz = 1、x1 = Σ k z_k、x1 = x2 + x3、x2 = 10 y2、x3 = 10 y3 → k が 10 の倍数の z だけ残る (Hermite 標準形だけでは z は残る)
        let k = 21;
        let (x1, n) = (k, k + 5);
        let mut lo = vec![0.0; n];
        let mut up = vec![1.0; n];
        for j in x1..n {
            lo[j] = 0.0;
            up[j] = 100.0;
        }
        let rows = vec![
            (0..k).map(|j| (j, 1.0)).collect(),
            (1..k).map(|j| (j, j as f64)).chain([(x1, -1.0)]).collect(),
            vec![(x1, 1.0), (x1 + 1, -1.0), (x1 + 2, -1.0)],
            vec![(x1 + 1, 1.0), (x1 + 3, -10.0)],
            vec![(x1 + 2, 1.0), (x1 + 4, -10.0)],
        ];
        let b = vec![1.0, 0.0, 0.0, 0.0, 0.0];
        let p = MipProblem::from_rows(lo, up, vec![0.0; n], 0.0, 1.0, vec![true; n], rows, b.clone(), b);
        let r = candidates(&p, &vec![true; n], &[]);
        assert_eq!((0..k).filter(|&j| r.up[j] == 1.0).collect::<Vec<_>>(), vec![0, 10, 20]);
    }

    /// 丸めの分だけ整数の内側にずれた境界でも、その整数の値を失わない (fuzz_eqact.py の種 1513)
    #[test]
    fn apply_bounds_rounding() {
        let (mut lo, mut up) = (vec![-13.999999999999998, -13.5], vec![12.000000023, 11.999999999999998]);
        assert_eq!(apply_bounds(&mut lo, &mut up, &[(0, 8, 11), (1, 1, 11)]), Ok(2));
        assert_eq!((lo, up), (vec![-14.0, -10.0], vec![8.0, 12.0]));
    }
}
