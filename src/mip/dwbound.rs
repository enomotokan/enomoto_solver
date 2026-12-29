//! 列生成 (Dantzig–Wolfe) の下界。既定で使う (形は `1hcen`)。`ENOMOTO_MIP_DWBOUND=0` で切る (analysis/dwagg_20261225)。
//! 同じ形のブロックが並ぶ問題の、列生成 (Dantzig–Wolfe) の下界。根が閉じず木に入るときに 1 度だけブロックを探し、あれば木と時分けで進める。
//!
//! - 検出 ([`detect`]): 行を型 (係数・右辺・列の種類) に分け、いくつかの型をつなぐ行とみなして除いたときの連結成分をブロックとする。型の組を全部試し、
//!   同じ実行可能集合のブロックが 2 つ以上あり、DW の下界が LP 緩和を越えうる (整数列があり、1 行だけの易しい型でない) ものから、
//!   行列の空きが一番広いものを選ぶ。探す手間は、それまでの求解の手間を越えない。
//! - 列生成 ([`Dw`]): 主問題は双対の側 (切除平面の形) で持ち、列を行として足して双対単体法で解き直す。同じ形で費用・つなぐ行の係数まで同じ
//!   ブロックは 1 つの価格付けにまとめる (1 つずつ照合する)。価格付けはこのソルバーのサブ MIP。
//! - 下界の作り方: 双対 π を 2 の冪の刻みに丸め、被約費用 c − Aᵀπ と右辺の和の丸めの誤差を数えて引き、ブロックごとに価格付けの MIP の
//!   双対の下界 (途中の解の値は使わない) から許容誤差の分を引いて足す。π が何でも成り立つ式なので、列生成の途中でも正しい。
//!   木に渡す下界 (後から打ち切り値が下がっても求解を閉じうる) と実行不能の結論は、同じ π で前処理なしで解き直し ([`Dw::prove`])、小さい方を使う。
//! - 実行不能: 暫定解がなければ、先に費用 0 で同じことをし、下界が正なら実行不能。
//! - やめどき: 制限付き主問題の値は、この列生成で届く下界の上限。それが今の全体の下界以下になったらやめる (決め打ちの回数はない)。
//! - 1 スレッド: 番の貯えは「木の手間 × w」。w は 1 から始め、番ごとに、手間あたりの下界の伸びが木より大きければ 2 倍、小さければ半分にする。
//!   手間の時計で決めるので、走るたびに同じになる。DW の手間は木の側の数え ([`crate::ticks::total`]) には足さない。
//! - 複数スレッド: 木の従 1 本が役に就き、終わったら木に戻る。
//! - 文字 (`1` はどれも付けない形): `r` = 根の LP の前にも行う (実行不能の形だけ)。`v` = 経過を出す。`x` = 確かめ用に、検出の条件を緩める。
//!   `h` = 1 スレッドの重みを 1 で抑える (木に半分以上を残す)。`g` = 重みを決める伸びに、暫定解の改善も数える。
//!   `c` = 価格付け 1 回が手間の上限で打ち切られたら、列生成を終える (求解の時間切れや木の終わりによる打ち切りは別)。
//!   `e` = 列生成と木の、それぞれの終わりまでの割合の進みで手間を分ける ([`DwRate`])。複数スレッドの役も、木の方が速く進む間は木に戻る。
//!   `n` = 役に立つ下界までの手間の見積もり ([`forecast`]) が番の残りを越えたら番を終え、木がその分進むまで待つ (nursesched の害)。

use super::{self as solver, MipParams, MipResult, MipStatus, Solver};
use crate::mip::lp_api::MipLp;
use crate::mip::lp::{LpStatus, SolveLimits};
use crate::mip::problem::MipProblem;
use crate::simplex::mip_lp::TwoStageLp;
use std::sync::atomic::Ordering::{Acquire, Relaxed, Release};
use std::sync::Arc;
use std::time::Instant;

const INF: f64 = f64::INFINITY;

fn letters() -> &'static str {
    static V: std::sync::OnceLock<&'static str> = std::sync::OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_DWBOUND") {
        None => "1hcen",
        Some("" | "0" | "off") => "",
        Some(v) => v,
    })
}

pub(super) fn on() -> bool {
    !letters().is_empty()
}

pub(super) fn has(c: char) -> bool {
    letters().contains(c)
}

/// `ENOMOTO_MIP_DWRMP` (既定 `1`、`=0` で切。2026-12-29 に既定化、analysis/slowsolved_20261229/proto): 列生成が終わった時に打ち切り値との隙間が残っていれば、
/// 集めた列だけの整数問題を 1 回解く ([`Dw::column_mip`])
fn rmp_on() -> bool {
    env_def!("ENOMOTO_MIP_DWRMP", "1").is_some_and(|v| !v.is_empty())
}

// ---------------------------------------------------------------- 検出

fn find(p: &mut [u32], mut a: u32) -> u32 {
    while p[a as usize] != a {
        p[a as usize] = p[p[a as usize] as usize];
        a = p[a as usize];
    }
    a
}

fn union(p: &mut [u32], a: u32, b: u32) {
    let (a, b) = (find(p, a), find(p, b));
    if a != b {
        p[a.max(b) as usize] = a.min(b);
    }
}

/// 固定の列を右辺へ移した行 (係数・範囲) と、行の型の番号 (型は易しいか)。空の行は型なし
struct Rows {
    rows: Vec<Vec<(usize, f64)>>,
    lo: Vec<f64>,
    up: Vec<f64>,
    /// 行の型 (0〜15 の番号 = 種類 × 2 + 等式か)。空の行は 255
    kind: Vec<u8>,
}

/// 種類: 0 singleton 1 setppc 2 cardinality 3 knapsack 4 varbound 5 intlinear 6 mixed 7 continuous
fn easy(k: u8) -> bool {
    matches!(k / 2, 0 | 1 | 2 | 4 | 7)
}

fn rows_of(p: &MipProblem) -> Rows {
    let mut out = Rows { rows: Vec::with_capacity(p.m), lo: Vec::new(), up: Vec::new(), kind: Vec::new() };
    for i in 0..p.m {
        let mut sh = 0.0;
        let mut r = Vec::with_capacity(p.rows[i].len());
        for &(j, a) in &p.rows[i] {
            if a == 0.0 {
                continue;
            }
            if p.col_lo[j] == p.col_up[j] {
                sh += a * p.col_lo[j];
            } else {
                r.push((j, a));
            }
        }
        let (lo, up) = (p.row_lo[i] - sh, p.row_up[i] - sh);
        let k = if r.is_empty() || (lo == -INF && up == INF) {
            r.clear();
            255
        } else {
            let bin = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0;
            let nb = r.iter().filter(|e| bin(e.0)).count();
            let ni = r.iter().filter(|e| p.is_int[e.0]).count();
            let one = r.iter().all(|e| e.1 == 1.0) || r.iter().all(|e| e.1 == -1.0);
            let t = if r.len() == 1 {
                0
            } else if nb == r.len() && one {
                let b = if up.is_finite() { up } else { lo };
                if (b.abs() - 1.0).abs() < 1e-9 { 1 } else { 2 }
            } else if nb == r.len() && r.iter().all(|e| e.1 == e.1.round()) {
                3
            } else if r.len() == 2 && nb >= 1 {
                4
            } else if ni == r.len() {
                5
            } else if ni > 0 {
                6
            } else {
                7
            };
            2 * t + (lo == up) as u8
        };
        out.rows.push(r);
        out.lo.push(lo);
        out.up.push(up);
        out.kind.push(k);
    }
    out
}

/// ブロックに分けた形 (行・列の番号の一覧、つなぐ行、つなぐ行だけに現れる列)
struct Split {
    blocks: Vec<(Vec<usize>, Vec<usize>)>,
    link: Vec<usize>,
    mcols: Vec<usize>,
}

fn mix(mut x: u64) -> u64 {
    x ^= x >> 30;
    x = x.wrapping_mul(0xbf58476d1ce4e5b9);
    x ^= x >> 27;
    x = x.wrapping_mul(0x94d049bb133111eb);
    x ^ (x >> 31)
}

fn fh(v: f64) -> u64 {
    mix((if v == 0.0 { 0.0 } else { v }).to_bits())
}

fn split_of(p: &MipProblem, r: &Rows, keep: u16, comp: &mut [u32]) -> Split {
    let kept = |i: usize| r.kind[i] != 255 && keep >> r.kind[i] & 1 == 1;
    let mut id = vec![u32::MAX; p.n];
    let mut blocks: Vec<(Vec<usize>, Vec<usize>)> = Vec::new();
    let mut link = Vec::new();
    for i in 0..p.m {
        if kept(i) {
            let c = find(comp, r.rows[i][0].0 as u32) as usize;
            if id[c] == u32::MAX {
                id[c] = blocks.len() as u32;
                blocks.push((Vec::new(), Vec::new()));
            }
            blocks[id[c] as usize].0.push(i);
        } else if r.kind[i] != 255 {
            link.push(i);
        }
    }
    let mut mcols = Vec::new();
    for j in 0..p.n {
        if p.col_lo[j] == p.col_up[j] {
            continue;
        }
        match id[find(comp, j as u32) as usize] {
            u32::MAX => mcols.push(j),
            b => blocks[b as usize].1.push(j),
        }
    }
    Split { blocks, link, mcols }
}

/// 色の細分化 (列の色, 行の色)。`full` なら費用とつなぐ行の係数も入れる (まとめてよいブロック)、違えば実行可能集合だけ
fn colors(p: &MipProblem, r: &Rows, keep: u16, full: bool) -> (Vec<u64>, Vec<u64>) {
    let mut cc: Vec<u64> = (0..p.n).map(|j| mix(fh(p.col_lo[j]).wrapping_add(1)) ^ mix(fh(p.col_up[j]).wrapping_add(2)) ^ p.is_int[j] as u64).collect();
    let kept = |i: usize| r.kind[i] != 255 && keep >> r.kind[i] & 1 == 1;
    if full {
        for j in 0..p.n {
            cc[j] = mix(cc[j] ^ fh(p.cost[j]));
        }
        for i in (0..p.m).filter(|&i| !kept(i)) {
            for &(j, a) in &r.rows[i] {
                cc[j] = cc[j].wrapping_add(mix((i as u64).wrapping_mul(1000003) ^ fh(a)));
            }
        }
    }
    let mut rc: Vec<u64> = (0..p.m).map(|i| mix(fh(r.lo[i]) ^ mix(fh(r.up[i]).wrapping_add(3)))).collect();
    for _ in 0..4 {
        let mut a = vec![0u64; p.n];
        for i in (0..p.m).filter(|&i| kept(i)) {
            let mut b = 0u64;
            for &(j, v) in &r.rows[i] {
                a[j] = a[j].wrapping_add(mix(rc[i] ^ fh(v)));
                b = b.wrapping_add(mix(cc[j] ^ fh(v) ^ 77));
            }
            rc[i] = mix(rc[i] ^ b);
        }
        for j in 0..p.n {
            cc[j] = mix(cc[j] ^ a[j]);
        }
    }
    (cc, rc)
}

fn signature(b: &(Vec<usize>, Vec<usize>), cc: &[u64], rc: &[u64]) -> u64 {
    let s = b.0.iter().fold(0u64, |s, &i| s.wrapping_add(mix(rc[i] ^ 5)));
    b.1.iter().fold(s, |s, &j| s.wrapping_add(mix(cc[j] ^ 9)))
}

/// 使うブロックの分け方を探す。`cap` は探す手間の上限 ([`crate::ticks`] の単位)。戻り: (残す型, 分け方)
fn detect(p: &MipProblem, r: &Rows, cap: f64) -> Option<(u16, Split)> {
    let tk0 = crate::ticks::total();
    let nnz: usize = r.rows.iter().map(|x| x.len()).sum();
    let kinds: Vec<u8> = (0..16).filter(|k| r.kind.contains(k)).collect();
    if kinds.len() < 2 {
        return None;
    }
    let mut cnt = [0usize; 16];
    let mut knz = [0usize; 16];
    // 型ごとの連結成分を 1 度ずつ (合わせて非零 1 回分)
    let mut uf: Vec<Vec<u32>> = Vec::new();
    for &k in &kinds {
        let mut u: Vec<u32> = (0..p.n as u32).collect();
        for i in (0..p.m).filter(|&i| r.kind[i] == k) {
            cnt[k as usize] += 1;
            knz[k as usize] += r.rows[i].len();
            for e in &r.rows[i][1..] {
                union(&mut u, r.rows[i][0].0 as u32, e.0 as u32);
            }
        }
        for j in 0..p.n as u32 {
            let f = find(&mut u, j);
            u[j as usize] = f;
        }
        uf.push(u);
    }
    crate::ticks::add(crate::ticks::HEUR, (nnz + p.n * kinds.len()) as u64);
    let m: usize = cnt.iter().sum();
    let mut cand: Vec<(f64, u16)> = Vec::new();
    let mut comp: Vec<u32> = vec![0; p.n];
    let mut tried = 0u64;
    for s in 1u32..(1 << kinds.len()) - 1 {
        // s はつなぐ行にする型
        let nl: usize = kinds.iter().enumerate().filter(|(t, _)| s >> t & 1 == 1).map(|(_, &k)| cnt[k as usize]).sum();
        let lnz: usize = kinds.iter().enumerate().filter(|(t, _)| s >> t & 1 == 1).map(|(_, &k)| knz[k as usize]).sum();
        if (2 * nl > m || 2 * lnz > nnz) && !has('x') {
            continue;
        }
        if crate::ticks::total() - tk0 > cap {
            break;
        }
        tried += 1;
        for (j, c) in comp.iter_mut().enumerate() {
            *c = j as u32;
        }
        let mut keep = 0u16;
        let mut ops = 2 * p.n;
        for (t, &k) in kinds.iter().enumerate().filter(|(t, _)| s >> t & 1 == 0) {
            keep |= 1 << k;
            ops += p.n;
            for j in 0..p.n {
                if uf[t][j] != j as u32 {
                    union(&mut comp, uf[t][j], j as u32);
                }
            }
        }
        // 成分ごとの行・列の数 (行は非零を見ずに先頭の列だけで数える)
        let mut nr = vec![0u32; p.n];
        let mut nz = vec![0usize; p.n];
        for i in 0..p.m {
            if r.kind[i] != 255 && keep >> r.kind[i] & 1 == 1 {
                let c = find(&mut comp, r.rows[i][0].0 as u32) as usize;
                nr[c] += 1;
                nz[c] += r.rows[i].len();
            }
        }
        ops += p.m;
        crate::ticks::add(crate::ticks::HEUR, ops as u64);
        let nb = nr.iter().filter(|&&v| v > 0).count();
        if nb < 2 || (2 * nz.iter().max().unwrap() > nnz && !has('x')) {
            continue;
        }
        let mut nc = vec![0u32; p.n];
        for j in 0..p.n {
            nc[find(&mut comp, j as u32) as usize] += 1;
        }
        let area: f64 = (0..p.n).filter(|&c| nr[c] > 0).map(|c| nr[c] as f64 * nc[c] as f64).sum::<f64>() + nl as f64 * p.n as f64;
        let white = 1.0 - area / (m as f64 * p.n as f64);
        if white > 0.0 || has('x') {
            cand.push((white, keep));
        }
    }
    cand.sort_by(|a, b| b.0.total_cmp(&a.0).then(b.1.cmp(&a.1)));
    for (_, keep) in &cand {
        if crate::ticks::total() - tk0 > cap {
            return None;
        }
        for (j, c) in comp.iter_mut().enumerate() {
            *c = j as u32;
        }
        for (t, &k) in kinds.iter().enumerate().filter(|(_, &k)| keep >> k & 1 == 1) {
            let _ = k;
            for j in 0..p.n {
                if uf[t][j] != j as u32 {
                    union(&mut comp, uf[t][j], j as u32);
                }
            }
        }
        let sp = split_of(p, r, *keep, &mut comp);
        let (cc, rc) = colors(p, r, *keep, false);
        crate::ticks::add(crate::ticks::HEUR, (6 * nnz + 4 * p.n) as u64);
        let sig: Vec<u64> = sp.blocks.iter().map(|b| signature(b, &cc, &rc)).collect();
        let mut c: std::collections::BTreeMap<u64, usize> = Default::default();
        for &s in &sig {
            *c.entry(s).or_default() += 1;
        }
        // 仲間がいて、下界が LP 緩和を越えうるブロックの非零の数が、つなぐ行の非零の数以上
        let good = |b: &(Vec<usize>, Vec<usize>)| b.1.iter().any(|&j| p.is_int[j]) && (b.0.len() >= 2 || !easy(r.kind[b.0[0]]));
        let tw: usize = sp.blocks.iter().zip(&sig).filter(|(b, s)| (c[s] >= 2 || has('x')) && good(b)).map(|(b, _)| b.0.iter().map(|&i| r.rows[i].len()).sum::<usize>()).sum();
        let ln: usize = sp.link.iter().map(|&i| r.rows[i].len()).sum();
        if env_str!("ENOMOTO_MIP_DWBOUND_TRACE").is_some() {
            // 診断: 分け方の候補ごとに、ブロックの (行・列・非零・印の頭) を大きい順に出す
            let mut z: Vec<(usize, usize, usize, u64)> = sp.blocks.iter().zip(&sig).map(|(b, s)| (b.0.iter().map(|&i| r.rows[i].len()).sum::<usize>(), b.0.len(), b.1.len(), s >> 48)).collect();
            z.sort_unstable_by(|a, b| b.cmp(a));
            z.truncate(24);
            eprintln!("DWSPLIT\tkeep {keep:#x}\tblocks {}\tshapes {}\tlink {} nnz {ln}\ttwin nnz {tw}\t{z:x?}", sp.blocks.len(), c.len(), sp.link.len());
        }
        if tw > 0 && (tw >= ln || has('x')) {
            if has('v') {
                eprintln!("MIP: DWBOUND: {tried} splits tried, {} kept, {} blocks, {} linking rows, {} master columns", cand.len(), sp.blocks.len(), sp.link.len(), sp.mcols.len());
            }
            return Some((*keep, sp));
        }
    }
    None
}

// ---------------------------------------------------------------- 正しい側に丸める計算

/// 丸めの誤差を数えながら足す和。`err` は絶対誤差の上限 (どの加算・乗算も正確なら 0)
#[derive(Clone, Copy, Default)]
struct Acc {
    s: f64,
    err: f64,
}

impl Acc {
    fn add(&mut self, b: f64) {
        let s = self.s + b;
        let bb = s - self.s;
        self.err += ((self.s - (s - bb)) + (b - bb)).abs();
        self.s = s;
    }
    fn mul_add(&mut self, a: f64, b: f64) {
        let q = a * b;
        self.err += a.mul_add(b, -q).abs();
        self.add(q);
    }
    /// 真の値以下の数
    fn below(&self) -> f64 {
        if self.err == 0.0 { self.s } else { (self.s - self.err * (1.0 + 1e-9)).next_down() }
    }
}

// ---------------------------------------------------------------- 列生成

struct Block {
    /// 価格付けの問題 (費用は毎回入れる)
    prob: MipProblem,
    /// まとめたブロックごとの列 (並びは `prob` の列に合う)
    members: Vec<Vec<usize>>,
    /// 列ごとの元の費用と、つなぐ行の係数 (つなぐ行の中の番号, 係数)
    cost: Vec<f64>,
    link: Vec<Vec<(usize, f64)>>,
    open: bool,
}

struct Col {
    b: usize,
    x: Vec<f64>,
    ray: bool,
}

/// 価格付けの途中 (ブロック `k` から続ける)
struct Pass {
    pi: Vec<f64>,
    k: usize,
    sum: Acc,
    ok: bool,
    added: usize,
    /// 解き直しの後の主問題の双対 (列を足すかの判定)。始めの番では `None` (全部足す)
    cur: Option<Vec<f64>>,
    xs: Vec<Option<Vec<f64>>>,
}

pub(super) enum Step {
    /// まだ続く (手間の上限に着いた)
    More,
    /// 全体の下界を越える下界が出た ([`Dw::bound`])。続きは同じ番の残りで
    Bound,
    /// 終わり (これ以上は続けない)
    Done,
    /// 問題は実行不能
    Infeasible,
}

pub(super) struct Dw {
    p: Arc<MipProblem>,
    blocks: Vec<Block>,
    /// つなぐ行の範囲
    rl: Vec<f64>,
    ru: Vec<f64>,
    mcols: Vec<(usize, Vec<(usize, f64)>)>,
    /// 固定の列・行に現れない列の寄与と定数項
    off: Acc,
    fixed: Vec<f64>,
    /// 双対の側の主問題: 変数はつなぐ行ごとに π⁺・π⁻、ブロックごとに μ、つなぐ行だけの列ごとに t
    lp: TwoStageLp,
    nl: usize,
    cols: Vec<Col>,
    seen: crate::fixhash::HashSet<(usize, bool, Vec<u64>)>,
    /// 費用 0 の形 (実行不能の証明)
    zero: bool,
    big: f64,
    root_pi: Vec<f64>,
    center: Vec<f64>,
    best: f64,
    best_pi: Vec<f64>,
    /// 呼び手に知らせた下界
    told: f64,
    z: f64,
    gap: f64,
    miss: u32,
    /// 文字 `n`: 一巡ごとの (それまでの手間, 主問題の値 − その π の下界)
    trend: Vec<(f64, f64)>,
    /// 文字 `n`: 直前の [`Self::run`] を見込みで中断したか
    wait: bool,
    pass: Option<Pass>,
    started: u8,
    pub(super) work: f64,
    max_price: f64,
    /// 複数スレッドの役が回しているか (価格付け 1 回の上限を、番の残りによらず決める)
    role: bool,
    /// 根までの手間 (文字 `c`: 上限のない番で、価格付け 1 回の上限に使う)
    root: f64,
    seed: u64,
    pub(super) stats: [u64; 6],
    /// 見つけた解の候補 (元の問題の列の並び)
    pub(super) out: Vec<Vec<f64>>,
    cand_best: f64,
    /// [`rmp_on`]: 列だけの整数問題をもう解いたか
    rmp_done: bool,
    /// 前処理なしの解き直し ([`Self::verify`]) を通った下界の最大。木に渡してよいのはこれだけ ([`Self::prove`])
    proven: f64,
    /// 手間の上限なしで解き直しを済ませた下界の値 (同じ値を解き直さない)
    tried: f64,
    /// 解き直しの手間の合計と、次の解き直しの見込み ([`Self::prove`])
    prove_at: (f64, f64),
}

/// ブロックの正準の並び: 色 ([`colors`] の `full`) を細分化し、同じ色の列が残れば色の値が一番小さい組の 1 つに印を付けて細分化し直す、を全部の列の色が分かれるまで続ける。
/// 同じ色の列が互いに入れ替えられるなら、どれに印を付けても同じ形になるので、元の番号に頼らない。並べ直した行と列は [`same_block`] で 1 つずつ確かめる。
/// 番号の順の突き合わせだけでは、列を並べ替えると同じブロックの組が割れた (cvs16r128-89 で 1 → 14 組)。
/// 手間が `end` ([`crate::ticks::total`] の値) を越えたら途中の色のまま返す (組が割れるだけで、正しさは変わらない)
fn canon(r: &Rows, b: &(Vec<usize>, Vec<usize>), cc: &[u64], rc: &[u64], end: f64) -> (Vec<usize>, Vec<usize>) {
    let pos: crate::fixhash::HashMap<usize, usize> = b.1.iter().enumerate().map(|(t, &j)| (j, t)).collect();
    let rows: Vec<Vec<(usize, u64)>> = b.0.iter().map(|&i| r.rows[i].iter().map(|&(j, a)| (pos[&j], fh(a))).collect()).collect();
    let nnz: usize = rows.iter().map(|x| x.len()).sum();
    let mut c: Vec<u64> = b.1.iter().map(|&j| cc[j]).collect();
    let mut d: Vec<u64> = b.0.iter().map(|&i| rc[i]).collect();
    let mut kinds = 0;
    loop {
        // 色の数が増えなくなるまで細分化する
        let ord = loop {
            let mut a = vec![0u64; c.len()];
            for (x, d) in rows.iter().zip(d.iter_mut()) {
                let mut s = 0u64;
                for &(t, h) in x {
                    a[t] = a[t].wrapping_add(mix(*d ^ h));
                    s = s.wrapping_add(mix(c[t] ^ h ^ 77));
                }
                *d = mix(*d ^ s);
            }
            for (c, a) in c.iter_mut().zip(&a) {
                *c = mix(*c ^ a);
            }
            let mut ord: Vec<usize> = (0..c.len()).collect();
            ord.sort_unstable_by_key(|&t| (c[t], t));
            crate::ticks::add(crate::ticks::HEUR, (2 * nnz + 2 * c.len()) as u64);
            let k = ord.windows(2).filter(|w| c[w[0]] != c[w[1]]).count() + 1;
            if k <= kinds || k >= c.len() {
                kinds = kinds.max(k);
                break ord;
            }
            kinds = k;
        };
        let tie = ord.windows(2).find(|w| c[w[0]] == c[w[1]]);
        match tie {
            Some(w) if crate::ticks::total() < end => c[w[0]] = mix(c[w[0]] ^ 0x5bd1e995),
            _ => {
                let mut i: Vec<usize> = (0..d.len()).collect();
                i.sort_unstable_by_key(|&t| (d[t], t));
                return (i.iter().map(|&t| b.0[t]).collect(), ord.iter().map(|&t| b.1[t]).collect());
            }
        }
    }
}

/// `b2` を `b1` に写せるか (費用・境界・整数・係数・つなぐ行の係数が全部同じ)。写せれば `b2` の列の並び
fn same_block(p: &MipProblem, r: &Rows, link: &[Vec<(usize, f64)>], b1: &(Vec<usize>, Vec<usize>), b2: &(Vec<usize>, Vec<usize>)) -> bool {
    if b1.0.len() != b2.0.len() || b1.1.len() != b2.1.len() {
        return false;
    }
    for (&a, &b) in b1.1.iter().zip(&b2.1) {
        if p.cost[a] != p.cost[b] || p.col_lo[a] != p.col_lo[b] || p.col_up[a] != p.col_up[b] || p.is_int[a] != p.is_int[b] || link[a] != link[b] {
            return false;
        }
    }
    let q1: crate::fixhash::HashMap<usize, usize> = b1.1.iter().enumerate().map(|(t, &j)| (j, t)).collect();
    let q2: crate::fixhash::HashMap<usize, usize> = b2.1.iter().enumerate().map(|(t, &j)| (j, t)).collect();
    b1.0.iter().zip(&b2.0).all(|(&i, &k)| {
        if r.lo[i] != r.lo[k] || r.up[i] != r.up[k] || r.rows[i].len() != r.rows[k].len() {
            return false;
        }
        let mut x: Vec<(usize, u64)> = r.rows[i].iter().map(|e| (q1[&e.0], e.1.to_bits())).collect();
        let mut y: Vec<(usize, u64)> = r.rows[k].iter().map(|e| (q2[&e.0], e.1.to_bits())).collect();
        x.sort_unstable();
        y.sort_unstable();
        x == y
    })
}

impl Dw {
    /// ブロックを探し、あれば列生成の用意をする。`cap` は探す手間の上限、`pi` は元の行の双対 (始めの点)
    pub(super) fn new(p: &MipProblem, cap: f64, pi: Option<&[f64]>, zero: bool, seed: u64) -> Option<Box<Dw>> {
        let tk0 = crate::ticks::total();
        let r = rows_of(p);
        crate::ticks::add(crate::ticks::HEUR, p.nnz as u64);
        let (keep, sp) = detect(p, &r, cap)?;
        let nl = sp.link.len();
        let mut link: Vec<Vec<(usize, f64)>> = vec![Vec::new(); p.n];
        for (t, &i) in sp.link.iter().enumerate() {
            for &(j, a) in &r.rows[i] {
                link[j].push((t, a));
            }
        }
        let (cc, rc) = colors(p, &r, keep, true);
        let mut blocks: Vec<Block> = Vec::new();
        let mut reps: Vec<[(Vec<usize>, Vec<usize>); 2]> = Vec::new();
        let mut by: std::collections::BTreeMap<u64, Vec<usize>> = Default::default();
        let sig: Vec<u64> = sp.blocks.iter().map(|b| signature(b, &cc, &rc)).collect();
        let mut num: std::collections::BTreeMap<u64, usize> = Default::default();
        for &s in &sig {
            *num.entry(s).or_default() += 1;
        }
        for (b, s) in sp.blocks.into_iter().zip(sig) {
            // 並びは番号の順と正準の順の 2 通りを試す (仲間のないブロックは突き合わせないので、並べない)
            let b2 = if num[&s] > 1 { canon(&r, &b, &cc, &rc, tk0 + cap) } else { b.clone() };
            let hit = by.get(&s).into_iter().flatten().find_map(|&k| {
                let r1: &[(Vec<usize>, Vec<usize>); 2] = &reps[k];
                if same_block(p, &r, &link, &r1[0], &b) {
                    return Some((k, b.1.clone()));
                }
                if same_block(p, &r, &link, &r1[1], &b2) {
                    // 正準の順の並びを、番号の順の代表の並びへ直す
                    let pos: crate::fixhash::HashMap<usize, usize> = r1[1].1.iter().zip(&b2.1).map(|(&a, &c)| (a, c)).collect();
                    return Some((k, r1[0].1.iter().map(|j| pos[j]).collect()));
                }
                None
            });
            if let Some((k, m)) = hit {
                blocks[k].members.push(m);
                continue;
            }
            let q: crate::fixhash::HashMap<usize, usize> = b.1.iter().enumerate().map(|(t, &j)| (j, t)).collect();
            let c = &b.1;
            let prob = MipProblem::from_rows(
                c.iter().map(|&j| p.col_lo[j]).collect(),
                c.iter().map(|&j| p.col_up[j]).collect(),
                vec![0.0; c.len()],
                0.0,
                1.0,
                c.iter().map(|&j| p.is_int[j]).collect(),
                b.0.iter().map(|&i| r.rows[i].iter().map(|&(j, a)| (q[&j], a)).collect()).collect::<Vec<Vec<(usize, f64)>>>(),
                b.0.iter().map(|&i| r.lo[i]).collect(),
                b.0.iter().map(|&i| r.up[i]).collect(),
            );
            let open = c.iter().any(|&j| !p.col_lo[j].is_finite() || !p.col_up[j].is_finite());
            by.entry(s).or_default().push(blocks.len());
            blocks.push(Block { prob, members: vec![c.clone()], cost: c.iter().map(|&j| p.cost[j]).collect(), link: c.iter().map(|&j| link[j].clone()).collect(), open });
            reps.push([b, b2]);
        }
        let mut off = Acc::default();
        off.add(p.offset);
        let mut fixed = vec![0.0; p.n];
        for j in (0..p.n).filter(|&j| p.col_lo[j] == p.col_up[j]) {
            fixed[j] = p.col_lo[j];
            off.mul_add(p.cost[j], p.col_lo[j]);
        }
        let (rl, ru): (Vec<f64>, Vec<f64>) = sp.link.iter().map(|&i| (r.lo[i], r.up[i])).unzip();
        let root_pi: Vec<f64> = sp.link.iter().map(|&i| pi.and_then(|v| v.get(i)).copied().filter(|v| v.is_finite()).unwrap_or(0.0)).collect();
        let mcols: Vec<(usize, Vec<(usize, f64)>)> = sp.mcols.iter().map(|&j| (j, link[j].clone())).collect();
        let mut d = Box::new(Dw {
            p: Arc::new(p.clone()),
            blocks,
            rl,
            ru,
            mcols,
            off,
            fixed,
            lp: TwoStageLp::new(&[], &[], &[], &[], &[], &[]),
            nl,
            cols: Vec::new(),
            seen: Default::default(),
            zero,
            big: 1.0,
            center: root_pi.clone(),
            best_pi: root_pi.clone(),
            root_pi,
            best: -INF,
            told: -INF,
            z: INF,
            gap: 5e-3,
            miss: 0,
            trend: Vec::new(),
            wait: false,
            pass: None,
            started: 0,
            work: 0.0,
            max_price: 0.0,
            role: false,
            root: cap,
            seed,
            stats: [0; 6],
            out: Vec::new(),
            cand_best: INF,
            rmp_done: false,
            proven: -INF,
            tried: -INF,
            prove_at: (0.0, 0.0),
        });
        d.reset(zero);
        d.work = crate::ticks::total() - tk0;
        Some(d)
    }

    pub(super) fn shape(&self) -> (usize, usize, usize, usize) {
        (self.blocks.iter().map(|b| b.members.len()).sum(), self.blocks.len(), self.nl, self.mcols.len())
    }

    pub(super) fn zero(&self) -> bool {
        self.zero
    }

    /// 全体の下界になる値 (定数項こみ)。費用 0 の形の間は -∞
    pub(super) fn bound(&self) -> f64 {
        if self.zero { -INF } else { self.best }
    }

    /// 解の候補は、値がこれより良いものだけ出す
    fn want_below(&mut self, z: Option<f64>) {
        self.cand_best = z.map_or(self.cand_best, |z| self.cand_best.min(z));
    }

    pub(super) fn limit_value(&self) -> f64 {
        self.z
    }

    fn c(&self, v: f64) -> f64 {
        if self.zero { 0.0 } else { v }
    }

    /// 主問題 (双対の側) を作り直す。それまでの列は残す
    fn reset(&mut self, zero: bool) {
        self.zero = zero;
        let cm = self.p.cost.iter().fold(1.0f64, |a, &c| a.max(c.abs()));
        self.center = if zero { vec![0.0; self.nl] } else { self.root_pi.clone() };
        self.big = if zero { 1.0 } else { 10.0 * self.center.iter().fold(cm, |a, &v| a.max(v.abs())) };
        (self.best, self.z, self.gap, self.miss, self.started) = (-INF, INF, 5e-3, 0, 0);
        self.best_pi = self.center.clone();
        (self.proven, self.tried) = (-INF, -INF);
        self.trend.clear();
        self.pass = None;
        let (nl, nb, nm) = (self.nl, self.blocks.len(), self.mcols.len());
        let n = 2 * nl + nb + nm;
        let (mut lo, mut up, mut cost) = (vec![0.0; n], vec![0.0; n], vec![0.0; n]);
        for i in 0..nl {
            if self.rl[i].is_finite() {
                up[i] = self.big;
                cost[i] = -self.rl[i];
            }
            if self.ru[i].is_finite() {
                up[nl + i] = self.big;
                cost[nl + i] = self.ru[i];
            }
        }
        for k in 0..nb {
            (lo[2 * nl + k], up[2 * nl + k], cost[2 * nl + k]) = (-INF, INF, -(self.blocks[k].members.len() as f64));
        }
        let mut rows: Vec<(Vec<(usize, f64)>, f64, f64)> = Vec::new();
        for (t, (j, l)) in self.mcols.iter().enumerate() {
            let v = 2 * nl + nb + t;
            (lo[v], up[v], cost[v]) = (-INF, INF, -1.0);
            let c = self.c(self.p.cost[*j]);
            for (b, sg) in [(self.p.col_lo[*j], 1.0), (self.p.col_up[*j], -1.0)] {
                // 有限の端 b: t ≤ (c − aᵀπ) b。無限の端: 被約費用の符号
                let (tc, w) = if b.is_finite() { (1.0, b) } else { (0.0, -sg) };
                let mut row: Vec<(usize, f64)> = Vec::new();
                for &(i, a) in l {
                    row.push((i, a * w));
                    row.push((nl + i, -a * w));
                }
                if tc != 0.0 {
                    row.push((v, tc));
                }
                row.retain(|e| e.1 != 0.0);
                row.sort_unstable_by_key(|e| e.0);
                if !row.is_empty() {
                    rows.push((row, -INF, c * w));
                }
            }
        }
        for c in &self.cols {
            rows.push(self.row_of(c));
        }
        let (rr, rlo, rup) = rows.into_iter().fold((Vec::new(), Vec::new(), Vec::new()), |mut a, r| {
            a.0.push(r.0);
            a.1.push(r.1);
            a.2.push(r.2);
            a
        });
        self.lp = TwoStageLp::new(&lo, &up, &cost, &rr, &rlo, &rup);
    }

    /// 列 (ブロックの点・極方向) の、双対の側の行: (Ax)ᵀπ + μ ≤ cᵀx
    fn row_of(&self, c: &Col) -> (Vec<(usize, f64)>, f64, f64) {
        let b = &self.blocks[c.b];
        let mut a: std::collections::BTreeMap<usize, f64> = Default::default();
        let mut z = 0.0;
        for (t, &v) in c.x.iter().enumerate().filter(|e| *e.1 != 0.0) {
            z += self.c(b.cost[t]) * v;
            for &(i, w) in &b.link[t] {
                *a.entry(i).or_default() += w * v;
            }
        }
        let mut row: Vec<(usize, f64)> = a.iter().filter(|e| e.1.abs() > 1e-12).map(|(&i, &v)| (i, v)).collect();
        row.extend(a.iter().filter(|e| e.1.abs() > 1e-12).map(|(&i, &v)| (self.nl + i, -v)));
        if !c.ray {
            row.push((2 * self.nl + c.b, 1.0));
        }
        (row, -INF, z)
    }

    fn add_col(&mut self, b: usize, x: Vec<f64>, ray: bool) -> bool {
        let key: Vec<u64> = x.iter().map(|v| ((v * 1e9).round() + 0.0).to_bits()).collect();
        if !self.seen.insert((b, ray, key)) {
            return false;
        }
        let c = Col { b, x, ray };
        let r = self.row_of(&c);
        self.cols.push(c);
        self.stats[2] += 1;
        if r.0.is_empty() {
            return false;
        }
        self.lp.add_rows(&[r]);
        true
    }

    /// 双対を 2 の冪の刻みに丸め、行の向きに合わない符号を 0 にする
    fn snap_pi(&self, pi: &[f64]) -> Vec<f64> {
        let mx = pi.iter().fold(self.p.cost.iter().fold(0.0f64, |a, &c| a.max(self.c(c).abs())), |a, &v| a.max(v.abs()));
        let g = if mx > 0.0 { 2f64.powi(mx.log2().floor() as i32 - 20) } else { 1.0 };
        pi.iter()
            .enumerate()
            .map(|(i, &v)| {
                let v = (v / g).round() * g;
                if (v > 0.0 && !self.rl[i].is_finite()) || (v < 0.0 && !self.ru[i].is_finite()) || !v.is_finite() { 0.0 } else { v }
            })
            .collect()
    }

    /// つなぐ行と、つなぐ行だけの列の分の和。無限になれば `None`
    fn pi_part(&self, pi: &[f64]) -> Option<Acc> {
        let mut s = if self.zero { Acc::default() } else { self.off };
        for (i, &v) in pi.iter().enumerate().filter(|e| *e.1 != 0.0) {
            s.mul_add(v, if v > 0.0 { self.rl[i] } else { self.ru[i] });
        }
        for (j, l) in &self.mcols {
            let mut a = Acc::default();
            a.add(self.c(self.p.cost[*j]));
            for &(i, v) in l {
                a.mul_add(-v, pi[i]);
            }
            let (lo, up) = (self.p.col_lo[*j], self.p.col_up[*j]);
            // 区間 [a.s − err, a.s + err] のどの費用でも成り立つ値: 端での最小
            let f = |c: f64| if c > 0.0 { c * lo } else if c < 0.0 { c * up } else { 0.0 };
            if a.err == 0.0 {
                if a.s != 0.0 {
                    let b = if a.s > 0.0 { lo } else { up };
                    if !b.is_finite() {
                        return None;
                    }
                    s.mul_add(a.s, b);
                }
            } else {
                let v = f(a.s - a.err).min(f(a.s + a.err)) ;
                if !v.is_finite() {
                    return None;
                }
                s.add(v);
                s.err += v.abs() * f64::EPSILON;
            }
        }
        Some(s)
    }

    /// 被約費用 (丸めた値) と、丸めの誤差で下界から引く量。引けなければ `None`
    fn red_cost(&self, k: usize, pi: &[f64]) -> (Vec<f64>, Option<f64>) {
        let b = &self.blocks[k];
        let mut slack = Some(0.0f64);
        let mut o = Vec::with_capacity(b.cost.len());
        for t in 0..b.cost.len() {
            let mut a = Acc::default();
            a.add(self.c(b.cost[t]));
            for &(i, v) in &b.link[t] {
                a.mul_add(-v, pi[i]);
            }
            if a.err > 0.0 {
                let m = b.prob.col_lo[t].abs().max(b.prob.col_up[t].abs());
                slack = slack.filter(|_| m.is_finite()).map(|s| s + a.err * m * (1.0 + 1e-9));
            }
            o.push(a.s);
        }
        (o, slack)
    }

    /// 価格付けの MIP を 1 つ解く。戻り: (状態, 双対の下界, 点)
    fn mip(&mut self, k: usize, cost: Vec<f64>, gap: f64, pre: bool, budget: f64, deadline: Option<Instant>) -> (MipStatus, f64, Option<Vec<f64>>) {
        let tl = deadline.map_or(INF, |d| d.saturating_duration_since(Instant::now()).as_secs_f64());
        let mut q = self.blocks[k].prob.clone();
        q.cost = cost;
        let params = MipParams { rel_gap: gap, ..MipParams::submip_base(tl, u64::MAX, self.seed) };
        let tk = crate::ticks::total();
        let _b = crate::ticks::budget_guard(budget);
        let r = solver::solve_exact_isolated(&q, params, pre);
        // 診断 `ENOMOTO_MIP_DWBOUND_DUMP=置き場`: 価格付けの問題と答えを書き出す (外の解き手との突き合わせ用)
        // 番号はプロセスで 1 つの数え (再始動で DWBOUND が作り直されても、並んで走っても、前のファイルを上書きしない)
        if let Some(d) = env_str!("ENOMOTO_MIP_DWBOUND_DUMP") {
            static DUMP_ID: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
            let id = DUMP_ID.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            super::super::dump_mps(&q, &format!("{d}/p{id}.mps"));
            eprintln!("DWPRICE\t{id}\t{k}\t{pre}\t{:?}\t{:?}\t{:?}\t{gap}", r.status, r.objective, r.best_bound);
        }
        self.stats[0] += 1;
        if pre {
            self.max_price = self.max_price.max(crate::ticks::total() - tk);
        }
        #[cfg(test)]
        let r = tests::broken(pre, r);
        let lb = match r.status {
            MipStatus::Optimal | MipStatus::TimeLimit | MipStatus::NodeLimit => {
                if r.status != MipStatus::Optimal {
                    self.stats[1] += 1;
                }
                // ギャップを許した求解が「最適」で返るとき、サブ MIP の `best_bound` は解の値のまま (証明した下界ではない) ことがあるので、
                // 解の値からギャップの分を引いた値までしか認めない (fuzz の 1003399 で 96 回中 10 回、最適値を越えていた)
                let g = if r.status == MipStatus::Optimal && gap > 0.0 { gap } else { 0.0 };
                r.objective.map_or(r.best_bound, |z| r.best_bound.min(z - g * z.abs().max(1.0)))
            }
            MipStatus::Infeasible => INF,
            _ => -INF,
        };
        (r.status, if lb.is_nan() { -INF } else { lb }, r.x)
    }

    /// 解き手の許容誤差の分を引いた下界。全部整数の列で、費用が刻み `g` の整数倍なら、刻みに切り上げる
    fn safe_lb(&self, k: usize, o: &[f64], lb: f64) -> f64 {
        if !lb.is_finite() {
            return lb;
        }
        let v = lb - 1e-6 * lb.abs().max(1.0);
        let q = &self.blocks[k].prob;
        if (0..q.n).any(|t| o[t] != 0.0 && !q.is_int[t]) {
            return v;
        }
        let mx = o.iter().fold(0.0f64, |a, c| a.max(c.abs()));
        if mx == 0.0 {
            return 0.0f64.min(lb);
        }
        // 費用を割り切る一番大きい 2 の冪
        let mut g = 2f64.powi(mx.log2().floor() as i32);
        while o.iter().any(|c| c % g != 0.0) {
            g *= 0.5;
            if mx / g > 1e9 {
                return v;
            }
        }
        ((v / g).ceil() * g).min(lb.max(v))
            .max(v)
    }

    /// 極方向 (後退錐を [-1, 1] で切った問題の解)。費用が下がらなければ `None`
    fn ray(&mut self, k: usize, o: &[f64], deadline: Option<Instant>) -> Option<Vec<f64>> {
        let q = &self.blocks[k].prob;
        let z = |v: f64| if v.is_finite() { 0.0 } else { v.signum() };
        let lo: Vec<f64> = q.col_lo.iter().map(|&v| z(v)).collect();
        let up: Vec<f64> = q.col_up.iter().map(|&v| z(v)).collect();
        let f = |v: f64| if v.is_finite() { 0.0 } else { v };
        let mut lp = TwoStageLp::new_arc(&lo, &up, o, q.rows.arc(), &q.row_lo.iter().map(|&v| f(v)).collect::<Vec<_>>(), &q.row_up.iter().map(|&v| f(v)).collect::<Vec<_>>());
        self.stats[3] += 1;
        (lp.solve(&SolveLimits { deadline, ..Default::default() }) == LpStatus::Optimal && lp.objective() < -1e-9).then(|| lp.col_values())
    }

    fn start_pass(&mut self, pi: &[f64], cur: Option<Vec<f64>>) {
        let pi = self.snap_pi(pi);
        let s = self.pi_part(&pi);
        self.pass = Some(Pass { pi, k: 0, sum: s.unwrap_or_default(), ok: s.is_some(), added: 0, cur, xs: vec![None; self.blocks.len()] });
    }

    /// 次の番に要る手間の見込み: 価格付け 1 回の分と、文字 `n` では [`forecast`] の大きい方
    fn ask(&self, glb: f64, lim: f64) -> f64 {
        self.max_price.max(if has('n') && !self.zero && self.best < glb { forecast(&self.trend, lim - glb) } else { 0.0 })
    }

    /// 番を回す: 手間 `budget` に着くか、全体の下界を越えるか、終わるまで。`glb` は全体の下界、`lim` は打ち切り値 (どちらも定数項こみ)
    pub(super) fn run(&mut self, budget: f64, glb: &dyn Fn() -> (f64, f64), deadline: Option<Instant>, stop: &dyn Fn() -> bool) -> Step {
        let tk0 = crate::ticks::total();
        let t0c = Instant::now();
        let w0 = self.work;
        self.wait = false;
        let r = loop {
            self.work = w0 + crate::ticks::total() - tk0;
            if stop() || deadline.is_some_and(|d| Instant::now() >= d) {
                break Step::More;
            }
            if self.pass.is_none() && self.bound() > self.told && self.bound() > glb().0 {
                self.told = self.bound();
                break Step::Bound;
            }
            // 打ち切り値が後から下がり、解き直していない下界に届いた: 呼び手が解き直す ([`Self::prove`])
            if self.unproven_closes(glb().1) {
                break Step::Bound;
            }
            if self.work - w0 >= budget {
                break Step::More;
            }
            if self.pass.is_some() {
                // 1 回の価格付けの上限: 番の残りか、それまでの DW の手間の大きい方 (打ち切って解き直す無駄は全体の倍まで)
                let left = if (budget == INF || self.role) && has('c') { self.work.max(self.root) } else { (budget - (self.work - w0)).max(self.work) };
                match self.price_next(left, deadline) {
                    Some(s) => break s,
                    None => continue,
                }
            }
            if self.started == 0 {
                self.started = 1;
                let c = self.center.clone();
                self.start_pass(&c, None);
                continue;
            }
            if self.started == 1 {
                self.started = 2;
                if self.center.iter().any(|&v| v != 0.0) {
                    self.start_pass(&vec![0.0; self.nl], None);
                    continue;
                }
            }
            let (g, lim) = glb();
            if self.zero && lim.is_finite() {
                // 暫定解 (打ち切り値) ができた: 実行不能の証明はやめ、費用のある形に移る
                self.reset(false);
                continue;
            }
            // 文字 `n`: 役に立つ下界までの見込みの手間が番の残り (役では、それまでに使った手間の方が大きければそれ) を越えたら、番を終える。
            // 次の番は、木がその見込みの分だけ進んでから ([`Self::ask`])
            if has('n') && self.ask(g, lim) > (budget - (self.work - w0)).max(if self.role { self.work } else { 0.0 }) {
                self.wait = true;
                break Step::More;
            }
            match self.master(g, lim, deadline) {
                None => continue,
                Some(s) => break s,
            }
        };
        self.work = w0 + crate::ticks::total() - tk0;
        if rmp_on() && matches!(r, Step::Done) && !self.zero && !self.rmp_done {
            self.rmp_done = true;
            self.column_mip(glb().1, deadline);
            self.work = w0 + crate::ticks::total() - tk0;
        }
        if crate::mip::carrydiag::on() {
            crate::mip::carrydiag::dw_note(self.work, t0c.elapsed().as_secs_f64(), if self.zero { -INF } else { self.bound() }, self.limit_value(), self.stats[2], self.stats[0], glb().0);
        }
        r
    }

    /// 次のブロックを 1 つ価格付けする。一巡したら下界を更新する
    fn price_next(&mut self, budget: f64, deadline: Option<Instant>) -> Option<Step> {
        let mut ps = self.pass.take().unwrap();
        let k = ps.k;
        let (o, slack) = self.red_cost(k, &ps.pi);
        let mult = self.blocks[k].members.len() as f64;
        let tk = crate::ticks::total();
        let (st, lb, x) = self.mip(k, o.clone(), self.gap, true, budget, deadline);
        if has('c') && st == MipStatus::TimeLimit && crate::ticks::total() - tk >= budget {
            // 1 ブロックの価格付けだけで、それまでの DW 全部より重い: 一巡も終わらない見込みなので、やめる (neos-1456979)
            return Some(Step::Done);
        }
        if st == MipStatus::Infeasible {
            // ブロックだけで実行不能: 前処理なしで解き直して同じなら、元の問題も実行不能
            let (st2, _, _) = self.mip(k, o, 0.0, false, INF, deadline);
            return Some(if st2 == MipStatus::Infeasible { Step::Infeasible } else { Step::Done });
        }
        let unb = matches!(st, MipStatus::Unbounded | MipStatus::InfeasibleOrUnbounded | MipStatus::NotSolved);
        let v = if unb { -INF } else { slack.map_or(-INF, |s| self.safe_lb(k, &o, lb) - s) };
        if v.is_finite() {
            ps.sum.mul_add(mult, v);
        } else {
            ps.ok = false;
        }
        let mut pts: Vec<(Vec<f64>, bool)> = Vec::new();
        if let Some(x) = x {
            pts.push((x, false));
        }
        if unb {
            if !self.blocks[k].open {
                return Some(Step::Done);
            }
            match self.ray(k, &o, deadline) {
                Some(r) => pts.push((r, true)),
                None => return Some(Step::Done),
            }
            if !self.cols.iter().any(|c| c.b == k && !c.ray) && pts.len() == 1 {
                // 点が 1 つもないと主問題が非有界になるので、費用 0 で実行可能な点を 1 つ取る
                let (_, _, x) = self.mip(k, vec![0.0; o.len()], 0.0, true, INF, deadline);
                match x {
                    Some(x) => pts.push((x, false)),
                    None => return Some(Step::Done),
                }
            }
        }
        for (mut x, ray) in pts {
            if !ray {
                for (t, v) in x.iter_mut().enumerate() {
                    if self.blocks[k].prob.is_int[t] {
                        *v = v.round();
                    }
                }
                ps.xs[k] = Some(x.clone());
            }
            let take = match &ps.cur {
                None => true,
                Some(y) => {
                    // 主問題の双対 (π, μ) で行が破れているか
                    let c = Col { b: k, x: x.clone(), ray };
                    let (row, _, up) = self.row_of(&c);
                    let act: f64 = row.iter().map(|&(j, a)| a * y[j]).sum();
                    act > up + 1e-7 * up.abs().max(1.0)
                }
            };
            if take && self.add_col(k, x, ray) {
                ps.added += 1;
            }
        }
        ps.k += 1;
        if ps.k < self.blocks.len() {
            self.pass = Some(ps);
            return None;
        }
        // 一巡した
        self.stats[4] += 1;
        if ps.xs.iter().all(|x| x.is_some()) && !self.zero {
            let xs: Vec<Vec<&[f64]>> = self.blocks.iter().enumerate().map(|(k, b)| vec![ps.xs[k].as_deref().unwrap(); b.members.len()]).collect();
            self.offer(&xs);
        }
        let l = if ps.ok { ps.sum.below() } else { -INF };
        if l > self.best + 1e-9 * self.best.abs().max(1.0) || (self.best == -INF && l.is_finite()) {
            self.best = l;
            self.center = ps.pi.clone();
            self.best_pi = ps.pi.clone();
        }
        // 診断 `ENOMOTO_MIP_DWBOUND_TRACE`: 一巡ごとの、通しの手間 (前の価格付けまで)・この π の下界・一番良い下界・主問題の値 (解き方は変えない)
        if env_str!("ENOMOTO_MIP_DWBOUND_TRACE").is_some() {
            eprintln!("DWPASS\t{}\t{}\t{l:e}\t{:e}\t{:e}\t{}\t{}", self.stats[4], self.work, self.bound(), self.limit_value(), ps.added, self.zero);
        }
        if ps.cur.is_some() && ps.ok && !self.zero && self.z.is_finite() {
            self.trend.push((self.work, self.z - l));
        }
        if ps.cur.is_some() {
            if ps.added > 0 {
                self.miss = 0;
            } else {
                self.miss += 1;
            }
        }
        if self.zero && self.best > 0.0 {
            // 実行不能の候補。確かめに通れば終わり
            if self.verify(deadline) > 0.0 {
                return Some(Step::Infeasible);
            }
        }
        None
    }

    /// 主問題を解いて、次の価格付けの双対を決める
    fn master(&mut self, glb: f64, lim: f64, deadline: Option<Instant>) -> Option<Step> {
        let st = self.lp.solve(&SolveLimits { deadline, ..Default::default() });
        self.stats[5] += 1;
        if st != LpStatus::Optimal {
            let dl = deadline.is_some_and(|d| Instant::now() >= d);
            return Some(if dl || crate::ticks::over() { Step::More } else { Step::Done });
        }
        let off = if self.zero { 0.0 } else { self.off.s };
        self.z = -self.lp.objective() + off;
        let y = self.lp.col_values();
        let nl = self.nl;
        let sc = self.z.abs().max(1.0);
        let at_box = (0..2 * nl).any(|i| y[i] >= self.big * (1.0 - 1e-9));
        // 届きうる下界の上限が今の全体の下界以下 (費用 0 の形では 0 以下) なら、続けても得がない
        let closed = self.z - self.best <= 1e-6 * sc;
        let useless = if self.zero { self.z <= 1e-6 } else { self.z.min(lim) <= glb + 1e-6 * sc };
        if useless || closed {
            if self.zero {
                if useless {
                    // つなぐ行の緩和は満たせる: 費用のある形に移る
                    self.reset(false);
                    return None;
                }
                return Some(Step::Done);
            }
            if at_box && self.z < lim {
                self.big *= 10.0;
                for i in 0..nl {
                    if self.rl[i].is_finite() {
                        self.lp.set_col_bounds(i, 0.0, self.big);
                    }
                    if self.ru[i].is_finite() {
                        self.lp.set_col_bounds(nl + i, 0.0, self.big);
                    }
                }
                self.miss = 0;
                return None;
            }
            return Some(Step::Done);
        }
        self.offer_master();
        let py: Vec<f64> = (0..nl).map(|i| y[i] - y[nl + i]).collect();
        // Wentges の平滑化 (重み 0.8 から、列が出ないたびに主問題の双対へ寄せる)
        let a = (1.0 - (self.miss as f64 + 1.0) * 0.2).max(0.0);
        if a == 0.0 && self.miss > 4 {
            if self.gap > 1e-6 {
                self.gap = 1e-6;
                self.miss = 0;
            } else if self.miss > 8 {
                return Some(Step::Done);
            }
        }
        let pi: Vec<f64> = (0..nl).map(|i| a * self.center[i] + (1.0 - a) * py[i]).collect();
        self.start_pass(&pi, Some(y));
        None
    }

    /// 一番良い π で、前処理なしで解き直した下界 (小さい方)。外に出す値はこれを通す
    pub(super) fn verify(&mut self, deadline: Option<Instant>) -> f64 {
        self.verify_within(INF, deadline).0
    }

    /// [`Self::verify`]。手間が `budget` を越えたらやめる。戻り値は、下界と、打ち切らずに終えたか (打ち切っても下界は正しいが弱い)
    fn verify_within(&mut self, budget: f64, deadline: Option<Instant>) -> (f64, bool) {
        if self.best == -INF {
            return (-INF, true);
        }
        let tk = crate::ticks::total();
        let mut full = true;
        let pi = self.best_pi.clone();
        let Some(mut s) = self.pi_part(&pi) else { return (-INF, true) };
        for k in 0..self.blocks.len() {
            let left = budget - (crate::ticks::total() - tk);
            if left <= 0.0 {
                return (-INF, false);
            }
            let (o, slack) = self.red_cost(k, &pi);
            let (st, lb, _) = self.mip(k, o.clone(), 1e-6, false, left, deadline);
            full &= st == MipStatus::Optimal;
            let ok = matches!(st, MipStatus::Optimal | MipStatus::TimeLimit | MipStatus::NodeLimit);
            let v = if ok { slack.map_or(-INF, |e| self.safe_lb(k, &o, lb) - e) } else { -INF };
            if !v.is_finite() {
                return (-INF, full);
            }
            s.mul_add(self.blocks[k].members.len() as f64, v);
        }
        (s.below().min(self.best), full)
    }

    /// 解き直していない下界が、打ち切り値 `lim` に届いているか
    fn unproven_closes(&self, lim: f64) -> bool {
        let b = self.bound();
        lim.is_finite() && b >= lim && b > self.proven && b != self.tried
    }

    /// 木に渡す下界: 今の一番良い下界を解き直し ([`Self::verify`])、通った値の最大を返す。
    /// 渡した下界は、後から打ち切り値が下がったときに求解を閉じるので、解き直していない値を渡してはいけない
    /// (前は、渡した時に打ち切り値に届いていた下界だけを解き直していた。analysis/slowsolved_20261229/dwverify)。
    /// - 打ち切り値 `lim` に届いていれば、手間の上限なしで解き直す (これで求解が閉じる)。
    /// - 届いていなければ、解き直しの合計が全体の手間 (`all` と列生成の手間の和) の 1/16 を越えない範囲で解き直す。
    ///   手間の上限で終わったら、次は 2 倍の上限が取れるまで待つ。`now` (列生成を終えるので後では解き直せない) なら、
    ///   列生成と根の手間の大きい方まで使う
    fn prove(&mut self, lim: f64, all: f64, now: bool, deadline: Option<Instant>) -> f64 {
        let b = self.bound();
        if b <= self.proven || b == self.tried {
            return self.proven;
        }
        let closes = self.unproven_closes(lim);
        let cap = if closes {
            INF
        } else if now {
            self.work.max(self.root)
        } else {
            (all + self.work) / 16.0 - self.prove_at.0
        };
        if cap <= if now { 0.0 } else { self.prove_at.1 } {
            return self.proven;
        }
        let tk = crate::ticks::total();
        let (v, full) = self.verify_within(cap, deadline);
        let used = crate::ticks::total() - tk;
        self.work += used;
        // 終わった解き直しの次は同じ手間、途中で切れた解き直しの次は 2 倍の手間を見込む
        self.prove_at = (self.prove_at.0 + used, if full { used } else { 2.0 * used });
        if closes || full {
            self.tried = b;
        }
        if full && v < b - 1e-6 * b.abs().max(1.0) && solver::log_env() {
            eprintln!("MIP: DWBOUND: the bound {b:.10e} was not confirmed by the solves without presolve: {v:.10e}");
        }
        self.proven = self.proven.max(v);
        self.proven
    }

    /// ブロックごとの点の組から元の問題の解を作り、実行可能で前より良ければ候補に入れる
    fn offer(&mut self, xs: &[Vec<&[f64]>]) {
        self.offer_with(xs, None);
    }

    /// [`Self::offer`]。`mv` = つなぐ行だけの列の値 (なければ、つなぐ行の足りない分を順に埋める)
    fn offer_with(&mut self, xs: &[Vec<&[f64]>], mv: Option<&[f64]>) {
        let p = self.p.clone();
        let mut x = self.fixed.clone();
        for (b, v) in self.blocks.iter().zip(xs) {
            for (m, y) in b.members.iter().zip(v) {
                for (&j, &a) in m.iter().zip(y.iter()) {
                    x[j] = a;
                }
            }
        }
        if let Some(v) = mv {
            for ((j, _), &a) in self.mcols.iter().zip(v) {
                x[*j] = a;
            }
        } else if !self.mcols.is_empty() {
            // つなぐ行だけの列は、つなぐ行の足りない分を順に埋める
            let mut act = vec![0.0; self.nl];
            for b in &self.blocks {
                for m in &b.members {
                    for (t, &j) in m.iter().enumerate().filter(|e| x[*e.1] != 0.0) {
                        for &(i, a) in &b.link[t] {
                            act[i] += a * x[j];
                        }
                    }
                }
            }
            for (j, l) in &self.mcols {
                let (lo, up) = (p.col_lo[*j], p.col_up[*j]);
                let (mut a, mut b) = (lo, up);
                for &(i, v) in l {
                    let (e, f) = ((self.rl[i] - act[i]) / v, (self.ru[i] - act[i]) / v);
                    a = a.max(e.min(f));
                    b = b.min(e.max(f));
                }
                let mut v = if p.cost[*j] >= 0.0 { a.min(up) } else { b.max(lo) };
                if !v.is_finite() {
                    v = if a.is_finite() { a } else if b.is_finite() { b } else { 0.0 };
                }
                if p.is_int[*j] {
                    v = if p.cost[*j] >= 0.0 { (v - 1e-9).ceil() } else { (v + 1e-9).floor() };
                }
                let v = v.max(lo).min(up);
                x[*j] = v;
                for &(i, c) in l {
                    act[i] += c * v;
                }
            }
        }
        let z = p.objective(&x);
        if z < self.cand_best - 1e-9 * z.abs().max(1.0) && p.is_feasible(&x, 1e-6) {
            self.cand_best = z;
            self.out.push(x);
        }
    }

    /// 主問題の解 (列の重み = 行の双対) を丸めて解の候補にする: 重みの整数部だけ置き、残りは端数の大きい順
    fn offer_master(&mut self) {
        if self.zero {
            return;
        }
        let y = self.lp.row_duals();
        let base = y.len() - self.cols.iter().filter(|c| self.in_lp(c)).count();
        let mut w: Vec<Vec<(f64, usize)>> = vec![Vec::new(); self.blocks.len()];
        let mut r = base;
        for (t, c) in self.cols.iter().enumerate() {
            if !self.in_lp(c) {
                continue;
            }
            if !c.ray && y[r].abs() > 1e-9 {
                w[c.b].push((y[r].abs(), t));
            }
            r += 1;
        }
        let mut xs: Vec<Vec<usize>> = Vec::new();
        for (b, v) in self.blocks.iter().zip(&mut w) {
            if v.is_empty() {
                return;
            }
            let k = b.members.len();
            let mut pick = Vec::with_capacity(k);
            for e in v.iter_mut() {
                let f = (e.0 + 1e-9).floor();
                pick.extend(std::iter::repeat_n(e.1, (f as usize).min(k - pick.len())));
                e.0 -= f;
            }
            v.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
            for e in v.iter().cycle().take(k - pick.len()) {
                pick.push(e.1);
            }
            xs.push(pick);
        }
        let cols = std::mem::take(&mut self.cols);
        let v: Vec<Vec<&[f64]>> = xs.iter().map(|p| p.iter().map(|&t| cols[t].x.as_slice()).collect()).collect();
        self.offer(&v);
        drop(v);
        self.cols = cols;
    }

    /// 集めた列だけの整数問題 (制限付き主問題): 列 (ブロックの点) ごとに使う数 (0〜まとめたブロックの数の整数)、つなぐ行だけの列は元のまま。
    /// 手間は、列生成にそれまで使った手間まで。`lim` (打ち切り値) より良い解だけを探す。解は [`Self::offer_with`] で元の問題に戻して確かめる。
    /// 極方向は使わない (点だけの整数の組なので、見つかる解はどれも元の問題の解)
    fn column_mip(&mut self, lim: f64, deadline: Option<Instant>) {
        // 主問題の LP の値は、この列での値の下限
        if self.z >= lim || self.cols.is_empty() {
            return;
        }
        let tk = crate::ticks::total();
        let use_c: Vec<usize> = (0..self.cols.len()).filter(|&t| !self.cols[t].ray).collect();
        let nb = self.blocks.len();
        let mut rows: Vec<Vec<(usize, f64)>> = vec![Vec::new(); self.nl + nb];
        let (mut lo, mut up, mut cost, mut int) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
        for (v, &t) in use_c.iter().enumerate() {
            let c = &self.cols[t];
            let b = &self.blocks[c.b];
            let mut a: std::collections::BTreeMap<usize, f64> = Default::default();
            let mut z = 0.0;
            for (k, &x) in c.x.iter().enumerate().filter(|e| *e.1 != 0.0) {
                z += b.cost[k] * x;
                for &(i, w) in &b.link[k] {
                    *a.entry(i).or_default() += w * x;
                }
            }
            for (i, w) in a.into_iter().filter(|e| e.1.abs() > 1e-12) {
                rows[i].push((v, w));
            }
            rows[self.nl + c.b].push((v, 1.0));
            lo.push(0.0);
            up.push(b.members.len() as f64);
            cost.push(z);
            int.push(true);
        }
        for (j, l) in &self.mcols {
            let v = cost.len();
            for &(i, w) in l {
                rows[i].push((v, w));
            }
            lo.push(self.p.col_lo[*j]);
            up.push(self.p.col_up[*j]);
            cost.push(self.p.cost[*j]);
            int.push(self.p.is_int[*j]);
        }
        let own = |b: &Block| b.members.len() as f64;
        let rl: Vec<f64> = self.rl.iter().copied().chain(self.blocks.iter().map(own)).collect();
        let ru: Vec<f64> = self.ru.iter().copied().chain(self.blocks.iter().map(own)).collect();
        let q = MipProblem::from_rows(lo, up, cost, self.off.s, 1.0, int, rows, rl, ru);
        let tl = deadline.map_or(INF, |d| d.saturating_duration_since(Instant::now()).as_secs_f64());
        let t0 = Instant::now();
        let r = {
            let _b = crate::ticks::budget_guard(self.work);
            solver::solve_exact_isolated(&q, MipParams { cutoff: lim, ..MipParams::submip_base(tl, u64::MAX, self.seed) }, true)
        };
        let n0 = self.out.len();
        if let Some(x) = r.x.as_ref() {
            let mut pick: Vec<Vec<usize>> = vec![Vec::new(); nb];
            for (&t, &w) in use_c.iter().zip(x) {
                pick[self.cols[t].b].extend(std::iter::repeat_n(t, w.round().max(0.0) as usize));
            }
            if pick.iter().zip(&self.blocks).all(|(v, b)| v.len() == b.members.len()) {
                let cols = std::mem::take(&mut self.cols);
                let v: Vec<Vec<&[f64]>> = pick.iter().map(|p| p.iter().map(|&t| cols[t].x.as_slice()).collect()).collect();
                self.offer_with(&v, Some(&x[use_c.len()..]));
                drop(v);
                self.cols = cols;
            }
        }
        if solver::log_env() {
            eprintln!(
                "MIP: DWRMP: {} columns, {} blocks, master LP {:.10e}, own bound {:.10e}, limit {lim:.10e}: {:?} objective {:?} bound {:.10e}, offered {} (work {:.3} of {:.3}, {:.3}s)",
                use_c.len(), nb, self.z, self.bound(), r.status, r.objective, r.best_bound, self.out.len() > n0, (crate::ticks::total() - tk) * 1e-9, self.work * 1e-9, t0.elapsed().as_secs_f64()
            );
        }
    }

    /// この列の行が主問題に入っているか (空の行になる極方向だけ入らない)
    fn in_lp(&self, c: &Col) -> bool {
        !c.ray || !self.row_of(c).0.is_empty()
    }
}

// ---------------------------------------------------------------- 受け渡し

/// 文字 `n`: 列生成が役に立つ下界を出すまでの、残りの手間の見積もり。`t` は一巡ごとの (それまでの手間, 主問題の値 − その π の下界 D)。
/// D は列生成が終われば 0 になる。`gap` (打ち切り値 − 全体の下界) より大きい間は、主問題の値が打ち切り値を大きく越えているか、π の下界が木の下界に遠い。
/// 直近の半分の手間で log D が減った速さのまま `gap` に届くまでの手間を返す。減っていなければ、もう同じだけ使ってみる分 (それまでの手間)。
/// 一番良い下界そのものは、列生成の終わり近くまで動かないので、見込みの物差しに使えない (brazil3 は最後の 1 巡で 20 → 24)
fn forecast(t: &[(f64, f64)], gap: f64) -> f64 {
    let Some(&(w, d)) = t.last() else { return 0.0 };
    let (w0, d0) = t[t.partition_point(|x| x.0 <= 0.5 * w).max(1) - 1];
    if !(gap > 0.0 && gap.is_finite()) || d <= gap || w0 >= w {
        return 0.0;
    }
    let rate = (d0.ln() - d.ln()) / (w - w0);
    if rate > 0.0 { (d / gap).ln() / rate } else { w }
}

/// 木との受け渡し。1 スレッドでは主が持ち、複数スレッドでは役に就いた従が `dw` を取り出して回す
pub(super) struct DwShared {
    pub(super) dw: std::sync::Mutex<Option<Box<Dw>>>,
    pub(super) lb: std::sync::atomic::AtomicU64,
    pub(super) infeasible: std::sync::atomic::AtomicBool,
    pub(super) out: std::sync::Mutex<Vec<Vec<f64>>>,
    /// 主が数えた木全体の下界と打ち切り値 (f64 のビット)
    pub(super) tree_lb: std::sync::atomic::AtomicU64,
    pub(super) lim: std::sync::atomic::AtomicU64,
    pub(super) done: std::sync::atomic::AtomicBool,
    /// 文字 `e`: 主が数えた木の残りの重み、木に入った時の下界、役が木に戻った時・次に役に就く時の手間 (役の従の時計)
    tree_w: std::sync::atomic::AtomicU64,
    lb0: f64,
    left_at: std::sync::atomic::AtomicU64,
    resume_at: std::sync::atomic::AtomicU64,
    /// 木に戻っている間の、解き直していない下界 (なければ −∞)
    own: std::sync::atomic::AtomicU64,
    /// 物差しと今の重み (木に戻っている間も持ち越す)
    rate: std::sync::Mutex<(DwRate, f64, DwCarry)>,
}

impl DwShared {
    pub(super) fn new(d: Box<Dw>, lb0: f64) -> Self {
        DwShared {
            tree_w: std::sync::atomic::AtomicU64::new(1f64.to_bits()),
            lb0,
            left_at: std::sync::atomic::AtomicU64::new(0),
            resume_at: std::sync::atomic::AtomicU64::new(0),
            own: std::sync::atomic::AtomicU64::new((-INF).to_bits()),
            rate: std::sync::Mutex::new((DwRate::default(), 1.0, [0.0; 4])),
            dw: std::sync::Mutex::new(Some(d)),
            lb: std::sync::atomic::AtomicU64::new((-INF).to_bits()),
            infeasible: Default::default(),
            out: Default::default(),
            tree_lb: std::sync::atomic::AtomicU64::new((-INF).to_bits()),
            lim: std::sync::atomic::AtomicU64::new(INF.to_bits()),
            done: Default::default(),
        }
    }

    /// 役の従が木に戻っている間か (文字 `e`)。役の従だけが呼ぶ
    pub(super) fn resting(&self) -> bool {
        has('e')
            && crate::ticks::total() < f64::from_bits(self.resume_at.load(Relaxed))
            && f64::from_bits(self.own.load(Relaxed)) < f64::from_bits(self.lim.load(Relaxed))
    }
}

/// 文字 `e` の物差し。求解の終わり方は 2 つある: 木の残りの重み (Σ 0.5^深さ) が 0 になるか、下界が打ち切り値に届くか。
/// 木の側は「閉じた重み + 木の上げた下界 ÷ 始めの隙間」、列生成の側は「列生成の上げた下界 ÷ 始めの隙間」を、自分の終わりまでの割合とみなし、
/// それぞれの直近の半分の手間での速さを比べる。下界の伸びだけで比べると、下界を上げずに節点を片付けて終わる木 (mcsched) の進みが見えず、
/// 隙間の割合の対数で比べると、打ち切り値の間近での列生成のわずかな伸びが大きく見える。
#[derive(Default)]
pub(in crate::mip) struct DwRate {
    /// 番ごとの累計: 木の手間、列生成の手間、閉じた重み、木の上げた下界、列生成の上げた下界
    h: Vec<[f64; 5]>,
}

impl DwRate {
    /// 1 番の結果 (木の手間 `tw`・列生成の手間 `used`・木の残りの重み `open`・木と列生成の上げた下界・始めの隙間) を足し、次の重みを返す
    /// (列生成だけ止まっていれば半分にし、どちらも止まっていれば 1 に戻す。
    /// 「伸びのないまま手間が 2 倍になるごとに半分」も試したが、mcsched の 1T の害が戻る (0.99 → 1.50 倍) ので採らない。
    /// 番ごとの半分では、番の短い 4 スレッドで重みが早く落ち、brazil3 の 20 → 24 が出ない)
    pub(in crate::mip) fn step(&mut self, w: f64, tw: f64, used: f64, open: f64, up: (f64, f64), gap: f64) -> f64 {
        if self.h.is_empty() {
            self.h.push([0.0; 5]);
        }
        let l = *self.h.last().unwrap();
        // 木の重みは増えることもある (複数スレッドでは、潜っている途中のノードが数えから漏れて一時少なく見える)。
        // 今の数えをそのまま使い、一度の数え漏れを木の進みとして残さない
        let c = [l[0] + tw, l[1] + used, 1.0 - open, l[3] + up.0, l[4] + up.1];
        self.h.push(c);
        // 手間が半分だった時 (それ以前で最後の番) からの差
        let half = |k: usize| self.h[self.h.partition_point(|x| x[k] <= 0.5 * c[k]).max(1) - 1];
        let (a, b) = (half(0), half(1));
        let part = |d: f64| if gap > 0.0 && gap.is_finite() { d / gap } else { 0.0 };
        let rt = if c[0] > a[0] { ((c[2] - a[2]).max(0.0) + part(c[3] - a[3])) / (c[0] - a[0]) } else { 0.0 };
        let rd = if c[1] > b[1] { part(c[4] - b[4]) / (c[1] - b[1]) } else { 0.0 };
        if rd > 0.0 {
            if rt > 0.0 { (rd / rt).min(1.0) } else { 1.0 }
        } else if rt > 0.0 {
            0.5 * w
        } else {
            1.0
        }
    }
}

/// 1 スレッドの時分け
pub(super) struct DwTurn {
    /// 木の手間の読み始めと、その時の全体の下界・暫定解の値
    tree0: (f64, f64, f64),
    /// 文字 `h`: 重みを 1 で抑える (木に必ず半分以上を残す)。
    /// 重みが大きいと木の番が短くなって伸びが 0 に見え、重みがさらに倍になる (cvs16r128-89 で 2048 まで) のを断つ
    half: bool,
    /// 文字 `g`: 暫定解の改善も伸びに数える (隙間の縮みで比べる)
    gap: bool,
    /// 番の貯え・重み
    credit: f64,
    /// 1 番目を始めるまでに木が使う手間 (= 根までの手間)。木がそれより早く終わる問題では始めない (dcmulti: 節点 1 で終わるのに 1.3 → 4.7 秒だった)
    first: f64,
    w: f64,
    /// 手間の合計 (DW の側だけで数えた分)
    pub(super) work: f64,
    pub(super) turns: u64,
    /// 文字 `e` ([`DwRate`]) と、木に入った時の下界
    rate: DwRate,
    lb0: f64,
    /// 文字 `n` で中断した番の分 ([`DwCarry`])
    carry: DwCarry,
}

/// 見込みで中断した番 (文字 `n`) の、木の手間・列生成の手間・木と列生成の上げた下界。重みは変えず、次に最後まで回った番と合わせて数える
/// (中断を「伸びなし」と数えると、重みが番の数だけ半分になり、noswot の並べ替えで 6.9 → 20 秒になった)
type DwCarry = [f64; 4];

impl DwTurn {
    pub(super) fn new(root_work: f64, tk: f64, lb: f64, ub: f64) -> Self {
        DwTurn { tree0: (tk, lb, ub), half: has('h'), gap: has('g'), credit: 0.0, first: root_work, w: 1.0, work: 0.0, turns: 0, rate: DwRate::default(), lb0: lb, carry: [0.0; 4] }
    }

    /// 木の手間を貯えに足し、番の手間を返す (足りなければ `None`)。`need` は 1 番に要る手間の見込み
    pub(super) fn due(&self, tk: f64, need: f64) -> Option<f64> {
        let c = self.credit + self.w * (tk - self.tree0.0);
        (c > 0.0 && c >= need && (self.turns > 0 || c >= self.first)).then_some(c)
    }

    /// 番の後 (文字 `e`): [`DwRate`] で重みを変える。`open` は木の残りの重み、`lim` は打ち切り値
    fn settle_e(&mut self, tk: f64, b0: f64, b1: f64, ub: f64, used: f64, open: f64, lim: f64, wait: bool) {
        let tw = tk - self.tree0.0;
        self.credit += self.w * tw - used;
        let gain = |a: f64, b: f64| if b > a && a.is_finite() { b - a } else { 0.0 };
        for (c, v) in self.carry.iter_mut().zip([tw, used, gain(self.tree0.1, b0), gain(b0, b1)]) {
            *c += v;
        }
        if !wait {
            let c = std::mem::take(&mut self.carry);
            self.w = self.rate.step(self.w, c[0], c[1], open, (c[2], c[3]), lim - self.lb0);
        }
        self.tree0 = (tk, b1, ub);
        self.work += used;
        self.turns += 1;
    }

    /// 番の後: 手間あたりの伸びを木と比べて重みを変える。`b0`・`b1` は番の前と後の (下界, 暫定解の値)
    pub(super) fn settle(&mut self, tk: f64, b0: (f64, f64), b1: (f64, f64), used: f64) {
        let tw = tk - self.tree0.0;
        self.credit += self.w * tw - used;
        let gain = |a: f64, b: f64| if b > a && a.is_finite() { b - a } else { 0.0 };
        // 初めての暫定解は、どんな下界の伸びより値打ちがあるとみなす
        let drop = |a: f64, b: f64| if self.gap && b < a { a - b } else { 0.0 };
        let gt = gain(self.tree0.1, b0.0) + drop(self.tree0.2, b0.1);
        let gd = gain(b0.0, b1.0) + drop(b0.1, b1.1);
        if tw > 0.0 && used > 0.0 {
            let (rt, rd) = (gt / tw, gd / used);
            if rd > rt {
                self.w = if self.half { (self.w * 2.0).min(1.0) } else { self.w * 2.0 };
            } else if rd < rt {
                self.w *= 0.5;
            }
        }
        self.tree0 = (tk, b1.0, b1.1);
        self.work += used;
        self.turns += 1;
    }
}

impl<L: MipLp> Solver<'_, L> {
    /// 根の LP の後、木に入る直前 (LP は根のまま) に呼ぶ: ブロックを探す
    pub(super) fn dw_start(&mut self) {
        self.dw = None;
        self.dw_turn = None;
        if !on() || self.params.submip || self.snap.is_some() || self.watch.is_some() || self.pool.is_some() || self.time_up() {
            return;
        }
        let t0 = Instant::now();
        let sn = crate::ticks::snap();
        let root = self.dw_root_work();
        let y = self.lp.row_duals();
        let zero = !self.prune_limit().is_finite();
        let d = Dw::new(self.p, root, Some(&y[..self.p.m.min(y.len())]), zero, self.params.seed);
        let used = crate::ticks::total() - self.tr_tk0;
        crate::ticks::restore(&sn);
        if self.params.verbose {
            match &d {
                Some(d) => {
                    let (nb, ng, nl, nm) = d.shape();
                    eprintln!("MIP: DWBOUND start: {nb} blocks in {ng} groups, {nl} linking rows, {nm} master columns, zero cost {zero}, work {:.4} of root {:.3} ({:.4}s)", used * 1e-9, root * 1e-9, t0.elapsed().as_secs_f64());
                }
                None => eprintln!("MIP: DWBOUND start: no blocks, work {:.4} of root {:.3} ({:.4}s)", used * 1e-9, root * 1e-9, t0.elapsed().as_secs_f64()),
            }
        }
        if let Some(d) = d {
            self.dw = Some(Arc::new(DwShared::new(d, self.global_lower_bound())));
            self.dw_turn = (self.params.threads <= 1).then(|| DwTurn::new(root, crate::ticks::total(), self.global_lower_bound(), self.dw_ub()));
        }
    }

    fn dw_ub(&self) -> f64 {
        self.incumbent.as_ref().map_or(INF, |(z, _)| *z)
    }

    /// この求解の、木に入るまでの手間
    pub(super) fn dw_root_work(&self) -> f64 {
        crate::ticks::total() - self.ticks0
    }

    /// 下界を受け取る。打ち切り値に届いていれば真
    fn dw_take_bound(&mut self, v: f64, who: &str) -> bool {
        let lim = self.prune_limit();
        // 打ち切り値で狭めた問題の下界なので、打ち切り値で抑える
        let b = v.min(lim);
        if b > self.bisect_lb {
            if self.params.verbose {
                eprintln!("MIP: DWBOUND: lower bound {b:.10e} {who} ({:.2}s, nodes {})", self.start.elapsed().as_secs_f64(), self.nodes);
            }
            self.bisect_lb = b;
            solver::OBJSHAVE_CARRY.with(|c| c.set(c.get().max(b)));
        }
        lim.is_finite() && v >= lim
    }

    fn dw_take_points(&mut self, pts: Vec<Vec<f64>>) {
        for x in pts {
            let label = std::mem::replace(&mut self.heur_label, "dwbound");
            let acc = self.try_incumbent(x);
            self.heur_label = label;
            if self.params.verbose {
                eprintln!("MIP: DWBOUND: solution offered: accepted {acc} (incumbent {:?}) ({:.2}s)", self.incumbent.as_ref().map(|(z, _)| *z), self.start.elapsed().as_secs_f64());
            }
        }
    }

    /// 潜りの切れ目に呼ぶ。求解が終わるなら結果を返す
    pub(super) fn dw_tick(&mut self) -> Option<MipResult> {
        let sh = self.dw.clone()?;
        if self.pool.is_some() {
            return self.dw_poll(&sh);
        }
        let tk = crate::ticks::total();
        let mut slot = sh.dw.lock().unwrap();
        let lim0 = self.prune_limit();
        // 列生成の下界 (解き直していない値も) を、番の進め方を決めるのにだけ使う
        let own = |d: &Dw, lim: f64| d.bound().min(lim);
        if slot.as_ref()?.unproven_closes(lim0) {
            // 番の外で打ち切り値が下がり、解き直していない下界に届いた
            let sn = crate::ticks::snap();
            let v = slot.as_mut()?.prove(lim0, tk, true, self.deadline);
            crate::ticks::restore(&sn);
            if self.dw_take_bound(v, "verified") {
                drop(slot);
                return Some(self.finish_root_gap("column generation bound (DWBOUND)", self.bisect_lb));
            }
        }
        let g0 = self.global_lower_bound().max(self.bisect_lb).max(own(slot.as_ref()?, lim0));
        let need = slot.as_ref()?.ask(g0, lim0);
        let mut left = self.dw_turn.as_ref()?.due(tk, need)?;
        let mut d = slot.take()?;
        let sn = crate::ticks::snap();
        let lb0 = g0;
        let ub0 = self.dw_ub();
        let (w0, t0) = (d.work, Instant::now());
        let deadline = self.deadline;
        let mut closed = false;
        let end = loop {
            let lim = self.prune_limit();
            let g = self.global_lower_bound().max(self.bisect_lb).max(own(&d, lim));
            let w1 = d.work;
            d.want_below(self.incumbent.as_ref().map(|(z, _)| *z));
            let st = d.run(left, &|| (g, lim), deadline, &|| false);
            left -= d.work - w1;
            self.dw_take_points(std::mem::take(&mut d.out));
            let w1 = d.work;
            let v = d.prove(self.prune_limit(), tk, matches!(st, Step::Done), deadline);
            left -= d.work - w1;
            if self.dw_take_bound(v, "found") {
                closed = true;
                break st;
            }
            if matches!(st, Step::Bound) {
                continue;
            }
            break st;
        };
        let used = d.work - w0;
        let done = matches!(end, Step::Done);
        let wait = d.wait && matches!(end, Step::More);
        crate::ticks::restore(&sn);
        let lb1 = self.global_lower_bound().max(self.bisect_lb).max(own(&d, self.prune_limit()));
        let ub1 = self.dw_ub();
        let (open, lim) = (self.queue.weight_exact([]), self.prune_limit());
        let turn = self.dw_turn.as_mut().unwrap();
        let tree_tk = tk - turn.tree0.0;
        if has('e') {
            turn.settle_e(tk, lb0, lb1, ub1, used, open, lim, wait);
        } else {
            turn.settle(tk, (lb0, ub0), (lb1, ub1), used);
        }
        if self.params.verbose {
            eprintln!(
                "MIP: DWBOUND turn {}: work {:.3} (sum {:.3}, {:.2}s), tree work {:.3} weight {:.6e}, bound {lb0:.10e} -> {lb1:.10e}, own {:.10e}, limit {:.10e}, zero {}, next weight {}, credit {:.3}, prices {} (cut {}) columns {} rays {} passes {} LPs {}{} ({:.2}s)",
                turn.turns, used * 1e-9, turn.work * 1e-9, t0.elapsed().as_secs_f64(), tree_tk * 1e-9, open, d.bound(), d.limit_value(), d.zero(), turn.w, turn.credit * 1e-9,
                d.stats[0], d.stats[1], d.stats[2], d.stats[3], d.stats[4], d.stats[5], if done { ", finished" } else if wait { ", waiting" } else { "" }, self.start.elapsed().as_secs_f64()
            );
        }
        if !done {
            *slot = Some(d);
        }
        drop(slot);
        if closed {
            return Some(self.finish_root_gap("column generation bound (DWBOUND)", self.bisect_lb));
        }
        matches!(end, Step::Infeasible).then(|| self.dw_infeasible())
    }

    fn dw_infeasible(&mut self) -> MipResult {
        if self.params.verbose {
            eprintln!("MIP: DWBOUND: the column generation proves that there is no (better) solution ({:.2}s)", self.start.elapsed().as_secs_f64());
        }
        let lb = self.prune_limit();
        self.finish_root_gap("column generation (DWBOUND)", lb)
    }

    /// 複数スレッドの主: 役の従が示した下界・解・実行不能を受け取り、木の下界と打ち切り値を渡す
    fn dw_poll(&mut self, sh: &Arc<DwShared>) -> Option<MipResult> {
        if self.snap.is_some() {
            return None;
        }
        let pts = std::mem::take(&mut *sh.out.lock().unwrap());
        self.dw_take_points(pts);
        let closed = self.dw_take_bound(f64::from_bits(sh.lb.load(Acquire)), "received");
        if self.nodes % 64 == 0 {
            sh.tree_lb.store(self.global_lower_bound().max(self.bisect_lb).to_bits(), Relaxed);
            sh.lim.store(self.prune_limit().to_bits(), Relaxed);
            // 木の残りの重み (役が続いている間)
            let open = if (has('e') || self.params.verbose) && !sh.done.load(Acquire) { Some(self.lcg_open_weight(2000)) } else { None };
            if let Some(w) = open {
                sh.tree_w.store(w.to_bits(), Relaxed);
            }
            if let (true, Some(w)) = (self.params.verbose, open) {
                eprintln!(
                    "MIP: DWBOUND tree: weight {:.6e}, bound {:.10e}, limit {:.10e}, nodes {} ({:.2}s)",
                    w, self.global_lower_bound().max(self.bisect_lb), self.prune_limit(), self.nodes, self.start.elapsed().as_secs_f64()
                );
            }
        }
        if closed {
            return Some(self.finish_root_gap("column generation bound (DWBOUND)", self.bisect_lb));
        }
        sh.infeasible.load(Acquire).then(|| self.dw_infeasible())
    }

    /// 役に就いた従が回す (`stop` は木の終わり、`threads` は木と列生成を回すスレッドの数)。
    /// 文字 `e` では、番ごとに [`DwRate`] で比べ、木の 1 本あたりの方が速く進んでいれば、その比の分だけ木に戻る
    pub(super) fn dw_role(sh: &DwShared, threads: usize, best: &dyn Fn() -> f64, deadline: Option<Instant>, stop: &dyn Fn() -> bool) {
        let Some(mut d) = sh.dw.lock().unwrap().take() else { return };
        d.role = true;
        let ex = has('e');
        // 初めて役に就いたか (`d.work` は探す手間などで 0 とは限らない)
        let first = sh.left_at.load(Relaxed) == 0;
        // 木に戻っていた間は、この従も木の手間を使った
        let mut tw = if first { 0.0 } else { (crate::ticks::total() - f64::from_bits(sh.left_at.load(Relaxed))).max(0.0) * threads as f64 };
        let t0 = Instant::now();
        // 列生成の下界 (解き直していない値も)。番の進め方を決めるのにだけ使い、木には渡さない
        let prov = std::cell::Cell::new(d.bound());
        let look = || {
            let lim = f64::from_bits(sh.lim.load(Relaxed)).min(best());
            (f64::from_bits(sh.tree_lb.load(Relaxed)).max(f64::from_bits(sh.lb.load(Relaxed))).max(prov.get().min(lim)), lim)
        };
        let publish = |d: &mut Dw, now: bool| {
            let v = d.prove(look().1, crate::ticks::total(), now, deadline);
            if v > f64::from_bits(sh.lb.load(Relaxed)) {
                sh.lb.store(v.to_bits(), Release);
            }
        };
        // 番の始めの全体の下界と列生成の手間、番の残り
        let glb = || look().0.max(sh.lb0);
        let mut last = f64::from_bits(sh.lb.load(Relaxed)).max(prov.get()).max(sh.lb0);
        let (mut b0, mut u0) = (glb(), d.work);
        let mut left = if !ex { INF } else if first { d.root } else { d.ask(look().0, look().1).max(f64::MIN_POSITIVE) }; // 正の値なら 1 歩は進む
        let end = loop {
            d.want_below(Some(best()));
            let w1 = d.work;
            let st = d.run(left, &look, deadline, stop);
            left -= d.work - w1;
            sh.out.lock().unwrap().append(&mut d.out);
            prov.set(d.bound());
            match st {
                Step::Bound => {
                    let w1 = d.work;
                    publish(&mut d, false);
                    left -= d.work - w1;
                }
                Step::Infeasible => {
                    sh.infeasible.store(true, Release);
                    break "infeasible";
                }
                Step::Done => {
                    publish(&mut d, true);
                    break "finished";
                }
                Step::More if ex && !stop() && deadline.is_none_or(|t| Instant::now() < t) => {
                    let used = d.work - u0;
                    tw += used * threads.saturating_sub(1) as f64;
                    let own = f64::from_bits(sh.lb.load(Relaxed)).max(prov.get());
                    let gain = |a: f64, b: f64| if b > a && a.is_finite() { b - a } else { 0.0 };
                    let up = (gain(last, b0), gain(b0, own));
                    last = glb();
                    let mut rt = sh.rate.lock().unwrap();
                    let w0 = rt.1;
                    for (c, v) in rt.2.iter_mut().zip([tw, used, up.0, up.1]) {
                        *c += v;
                    }
                    let w = if d.wait {
                        w0
                    } else {
                        let c = std::mem::take(&mut rt.2);
                        rt.0.step(w0, c[0], c[1], f64::from_bits(sh.tree_w.load(Relaxed)), (c[2], c[3]), look().1 - sh.lb0)
                    };
                    rt.1 = w;
                    drop(rt);
                    if w < 1.0 || d.wait {
                        publish(&mut d, false);
                        // 解き直していない下界に打ち切り値が届いたら、休みを切り上げて解き直す ([`DwShared::resting`])
                        let own = if d.unproven_closes(d.bound()) { d.bound() } else { -INF };
                        sh.own.store(own.to_bits(), Relaxed);
                        let tk = crate::ticks::total();
                        // この番に使った手間 (次の価格付けの見込みの方が大きければそれ) を、重みで割った分だけ木に回す
                        let rest = used.max(d.ask(look().0, look().1)) / w.max(f64::MIN_POSITIVE);
                        sh.left_at.store(tk.to_bits(), Relaxed);
                        sh.resume_at.store((tk + rest).to_bits(), Relaxed);
                        if solver::log_env() {
                            eprintln!(
                                "MIP: DWBOUND role rests{}: work {:.3} (sum {:.3}, {:.2}s), weight {w:.4}, tree weight {:.6e}, bound {:.10e}, limit {:.10e}, back after work {:.3}",
                                if d.wait { " (waiting)" } else { "" }, used * 1e-9, d.work * 1e-9, t0.elapsed().as_secs_f64(), f64::from_bits(sh.tree_w.load(Relaxed)), last, look().1, rest * 1e-9
                            );
                        }
                        *sh.dw.lock().unwrap() = Some(d);
                        return;
                    }
                    (tw, b0, u0, left) = (0.0, last, d.work, d.ask(look().0, look().1).max(f64::MIN_POSITIVE));
                }
                Step::More => break "stopped",
            }
        };
        sh.done.store(true, Release);
        if solver::log_env() {
            eprintln!(
                "MIP: DWBOUND role {end}: work {:.3} ({:.2}s), own bound {:.10e}, limit {:.10e}, prices {} (cut {}) columns {} rays {} passes {} LPs {}",
                d.work * 1e-9, t0.elapsed().as_secs_f64(), d.bound(), d.limit_value(), d.stats[0], d.stats[1], d.stats[2], d.stats[3], d.stats[4], d.stats[5]
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    thread_local! {
        /// 前処理つきの価格付けの下界に足す誤り (前処理の誤りの代わり)
        static BROKEN: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
    }

    pub(super) fn broken(pre: bool, mut r: MipResult) -> MipResult {
        let e = BROKEN.with(|b| b.get());
        if pre && e != 0.0 {
            r.best_bound += e;
            r.objective = r.objective.map(|z| z + e);
        }
        r
    }

    /// 2 台の同じ機械に 5 つの仕事を割り当てる問題と、総当たりの最適値
    fn two_machines() -> (MipProblem, f64) {
        let (w, c) = ([3.0, 4.0, 5.0, 2.0, 4.0], [7.0, 3.0, 5.0, 2.0, 6.0]);
        let (n, cap) = (12, 10.0); // 機械ごとに仕事 5 つと、使ったかの列
        let id = |m: usize, j: usize| 6 * m + j;
        let mut rows: Vec<Vec<(usize, f64)>> = (0..5).map(|j| vec![(id(0, j), 1.0), (id(1, j), 1.0)]).collect();
        let (mut lo, mut up) = (vec![1.0; 5], vec![1.0; 5]);
        for m in 0..2 {
            rows.push((0..5).map(|j| (id(m, j), w[j])).chain([(id(m, 5), -cap)]).collect());
            // 2 つ目の資源 (容量 7)
            rows.push((0..5).map(|j| (id(m, j), [2.0, 1.0, 3.0, 4.0, 2.0][j])).collect());
            // 仕事 1 と 4 は同じ機械に置けない
            rows.push(vec![(id(m, 1), 1.0), (id(m, 4), 1.0)]);
            lo.extend([-INF; 3]);
            up.extend([0.0, 7.0, 1.0]);
        }
        let cost: Vec<f64> = (0..n).map(|k| if k % 6 == 5 { 10.0 } else { c[k % 6] }).collect();
        let best = (0u32..1 << n)
            .filter(|b| rows.iter().zip(lo.iter().zip(&up)).all(|(r, (&l, &u))| {
                let a: f64 = r.iter().filter(|e| b >> e.0 & 1 == 1).map(|e| e.1).sum();
                l <= a && a <= u
            }))
            .map(|b| (0..n).filter(|k| b >> k & 1 == 1).map(|k| cost[k]).sum::<f64>())
            .fold(INF, f64::min);
        (MipProblem::from_rows(vec![0.0; n], vec![1.0; n], cost, 0.0, 1.0, vec![true; n], rows, lo, up), best)
    }

    /// 価格付けの下界が誤っていても、木に渡す下界は最適値を越えない。打ち切り値が途中で下がっても同じ
    /// (前は、渡した時に打ち切り値に届いていない下界を解き直さずに渡し、後から下がった打ち切り値でそのまま閉じえた)
    #[test]
    fn bounds_given_to_the_tree_are_verified() {
        let (p, opt) = two_machines();
        for (e, drop_at) in [(0.0, 0), (0.0, 3), (4.0, 0), (4.0, 3), (4.0, 10), (4.0, usize::MAX)] {
            BROKEN.with(|b| b.set(e));
            let d = Dw::new(&p, 1e9, None, false, 0).unwrap();
            let sh = DwShared::new(d, -INF);
            let calls = std::cell::Cell::new(0usize);
            let best = || {
                calls.set(calls.get() + 1);
                if calls.get() > drop_at { opt + 0.5 } else { opt + 1000.0 }
            };
            for _ in 0..50 {
                if sh.done.load(Acquire) {
                    break;
                }
                Solver::<TwoStageLp>::dw_role(&sh, 2, &best, None, &|| false);
                let lb = f64::from_bits(sh.lb.load(Acquire));
                assert!(lb <= opt + 1e-6, "誤り {e}, 下がる所 {drop_at}: 下界 {lb} が最適値 {opt} を越えた");
            }
            assert!(sh.done.load(Acquire) && !sh.infeasible.load(Acquire));
            let lb = f64::from_bits(sh.lb.load(Acquire));
            assert!(e != 0.0 || lb > -INF, "下がる所 {drop_at}: 下界が渡らない");
        }
        BROKEN.with(|b| b.set(0.0));
    }

    #[test]
    fn acc_counts_rounding() {
        let mut a = Acc::default();
        a.mul_add(0.25, 3.0);
        a.add(-0.75);
        assert_eq!((a.s, a.err, a.below()), (0.0, 0.0, 0.0));
        let mut b = Acc::default();
        for _ in 0..10 {
            b.mul_add(0.1, 1.0);
        }
        assert!(b.err > 0.0 && b.below() < 1.0);
    }

    #[test]
    fn weight_follows_the_better_rate() {
        let mut t = DwTurn::new(5.0, 0.0, 0.0, INF);
        (t.half, t.gap) = (false, false); // 環境変数・既定の形によらず、文字なしの動きを見る
        assert_eq!(t.due(4.0, 1.0), None); // 1 番目は、木が根の手間 (5) に届いてから
        assert_eq!(t.due(5.0, 1.0), Some(5.0));
        t.settle(10.0, (1.0, INF), (5.0, INF), 10.0); // 木 0.1、DW 0.4
        assert_eq!((t.w, t.credit), (2.0, 0.0));
        assert_eq!(t.due(11.0, 1.0), Some(2.0)); // 2 番目からは 1 回の価格付けの見込みだけ
        t.settle(20.0, (7.0, INF), (7.0, INF), 10.0); // 木 0.2、DW 0
        assert_eq!(t.w, 1.0);
        t.settle(30.0, (7.0, INF), (7.0, INF), 10.0); // どちらも 0 なら変えない
        assert_eq!(t.w, 1.0);
    }

    /// 文字 `e`: 自分の終わりまでの割合の進みを、直近の半分の手間で比べる
    #[test]
    fn rate_compares_the_two_finishes() {
        let mut r = DwRate::default();
        // 木は動かず、列生成が隙間 100 のうち 20 を詰めた
        assert_eq!(r.step(1.0, 10.0, 10.0, 1.0, (0.0, 20.0), 100.0), 1.0);
        // 両方とも動かない (直近の半分は 10 → 20): 下がっていた重みは 1 に戻る
        assert_eq!(r.step(0.25, 10.0, 10.0, 1.0, (0.0, 0.0), 100.0), 1.0);
        // 木が重みの半分を閉じ、列生成は 5 だけ: 列生成 5/100 ÷ 20 (手間 15 以前の最後は 10)、木 0.5 ÷ 20
        assert!((r.step(1.0, 10.0, 10.0, 0.5, (0.0, 5.0), 100.0) - 0.1).abs() < 1e-12);
        // 列生成が動かず木が進めば半分ずつ (隙間が決まらないときも同じ)
        let mut r = DwRate::default();
        assert_eq!(r.step(1.0, 10.0, 10.0, 0.9, (0.0, 5.0), INF), 0.5);
    }

    /// 列の色が全部同じブロック (5 角形の詰め込み) を、列と行の番号をばらばらにして 4 つ並べても、1 組にまとまる
    #[test]
    fn groups_do_not_depend_on_the_order() {
        let place = |b: usize, t: usize| b + 4 * ([0, 1, 2, 3, 4, 2, 0, 4, 1, 3, 4, 3, 1, 0, 2, 1, 4, 0, 2, 3][5 * b + t]); // ブロック b の角 t の列番号
        let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
        for t in 0..5 {
            for b in 0..4 {
                let u = (t * (b + 1) + b) % 5;
                let mut r = vec![(place(b, u), 1.0), (place(b, (u + 1) % 5), 1.0)];
                r.sort_by_key(|e| e.0);
                rows.push(r);
            }
        }
        rows.push((0..20).map(|j| (j, 1.0)).collect());
        let up = [vec![1.0; 20], vec![7.0]].concat();
        let p = MipProblem::from_rows(vec![0.0; 20], vec![1.0; 20], vec![-1.0; 20], 0.0, 1.0, vec![true; 20], rows, vec![-INF; 21], up);
        let d = Dw::new(&p, INF, None, false, 0).unwrap();
        assert_eq!(d.shape(), (4, 1, 1, 0));
        // 写しの列の並びは、代表の行をその写しの行へ移す
        let edge = |b: usize, i: usize, j: usize| (0..5).any(|t| { let e = (place(b, t), place(b, (t + 1) % 5)); e == (i, j) || e == (j, i) });
        for m in &d.blocks[0].members {
            assert!(d.blocks[0].prob.rows.iter().all(|r| edge(m[0] % 4, m[r[0].0], m[r[1].0])));
        }
    }

    /// 文字 `n` の見積もり
    #[test]
    fn forecast_follows_the_recent_half() {
        assert_eq!(forecast(&[], 1.0), 0.0);
        assert_eq!(forecast(&[(4.0, 100.0)], 1.0), 0.0); // 1 点では分からない
        let t = [(2.0, 4096.0), (4.0, 1024.0), (8.0, 64.0)];
        assert!((forecast(&t, 4.0) - 4.0).abs() < 1e-12); // 手間 4 で 1/16、あと 1/16
        assert_eq!(forecast(&t, 64.0), 0.0); // もう届いている
        assert_eq!(forecast(&t, INF), 0.0); // 打ち切り値がない
        assert_eq!(forecast(&[(4.0, 8.0), (10.0, 9.0)], 1.0), 10.0); // 縮んでいない: もう同じだけ
    }

    /// 文字 `n`: 中断した番は重みを変えず、次の番と合わせて数える
    #[test]
    fn waiting_turns_are_counted_with_the_next() {
        let mut t = DwTurn::new(5.0, 0.0, 0.0, INF);
        t.settle_e(10.0, 0.0, 0.0, INF, 4.0, 0.9, 100.0, true);
        assert_eq!((t.w, t.credit, t.turns), (1.0, 6.0, 1));
        t.settle_e(20.0, 0.0, 5.0, INF, 16.0, 0.9, 100.0, false); // 列生成 5/100 ÷ 20、木 0.1 ÷ 20
        assert!((t.w - 0.5).abs() < 1e-12 && t.carry == [0.0; 4]);
    }

    /// 列・境界が同じで行だけ違う問題を同じスレッドで続けて解いても、前の問題のプロービングの結果が混ざらない
    #[test]
    fn prices_do_not_reuse_probing_of_another_block() {
        let n = 10;
        let mut s = 1u64;
        let mut rnd = |m: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % m
        };
        for it in 0..300 {
            let mut w = |m| (0..n).map(|j| (j, 1.0 + rnd(m) as f64)).collect::<Vec<(usize, f64)>>();
            let rows = vec![w(50), w(9)];
            let cap: Vec<f64> = rows.iter().map(|r| (r.iter().map(|e| e.1).sum::<f64>() * 0.25).round()).collect();
            let cost: Vec<f64> = w(20).iter().map(|e| -e.1).collect();
            let best = (0u32..1 << n)
                .filter(|m| rows.iter().zip(&cap).all(|(r, &c)| r.iter().filter(|e| m >> e.0 & 1 == 1).map(|e| e.1).sum::<f64>() <= c))
                .map(|m| (0..n).filter(|j| m >> j & 1 == 1).map(|j| cost[j]).sum::<f64>())
                .fold(0.0f64, f64::min);
            let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], cost, 0.0, 1.0, vec![true; n], rows, vec![-INF; 2], cap);
            let r = solver::solve_exact_isolated(&p, MipParams { rel_gap: 0.0, ..MipParams::submip_base(INF, u64::MAX, 1) }, true);
            assert!((r.objective.unwrap() - best).abs() < 1e-6, "{it}: {:?} {best}", r.objective);
        }
    }

    /// 文字 `h` と `g`
    #[test]
    fn half_and_gap_letters() {
        let mut t = DwTurn::new(5.0, 0.0, 0.0, 9.0);
        (t.half, t.gap) = (true, true);
        t.settle(10.0, (0.0, 9.0), (5.0, 9.0), 10.0); // 木 0、DW 0.5 でも 1 を越えない
        assert_eq!(t.w, 1.0);
        t.settle(20.0, (5.0, 7.0), (6.0, 7.0), 10.0); // 木は解で 0.2、DW 0.1
        assert_eq!(t.w, 0.5);
        t.settle(30.0, (6.0, 7.0), (6.0, 6.5), 10.0); // 番の間の解は DW の側に数える
        assert_eq!(t.w, 1.0);
    }
}
