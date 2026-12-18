//! 時間の添字 (段の並び) の検出 (試作 `ENOMOTO_MIP_TWIN` の部品、analysis/structheur_20261218 の優先順 6、HEAD5 の依頼 2026-12-18)。
//! 列・行の構造だけから、整数列に「段」(時間の期) の番号を付ける。閾値は置かない。
//!
//! 1. 段の族の候補: その期の列を 1 本ずつ受け持ち、互いに列を共有しない行の組 (期ごとの能力・需要の行)。
//!    (a) 整数列を含む行を長い順に見て、列が重ならない行を拾った組、(b) 向き (等式・以下・以上・両側) と長さが同じ行の組
//!    (同じく列の重ならない部分を拾う)、(c) (b) の長さを 2 の冪の幅でまとめた組 (前処理で列が抜けて長さのばらけた期ごとの行のため)。
//!    3 本以上のものだけ。(b)・(c) は族の行が直接含む整数列の多い順に 4 組ずつ (手間の上限)
//! 2. 族の行 k の列に段 k を付ける。族に入らない行で、段の付いた列の段がただ 1 つなら、その行の段のない列にその段を伝える
//!    (変わらなくなるまで。(発電機, 期) ごとの行の列に期を伝える)
//! 3. 族に入らない行が含む段の組 (2 段以上) を「つなぎ」とし、段を 3 通りに並べる: Fiedler ベクトル (ふつうと正規化したラプラシアン)、
//!    次数の順。つなぎが並びの上で区間になる割合 (連続の 1 の性質) を、でたらめな並びで区間になる確率 (n−k+1)/C(n,k) の平均で
//!    補正した値 κ = (q − q_r)/(1 − q_r) が最も高いものを取る (全段にまたがるつなぎは何も語らないので数えない)。
//!    cmflsp の需要の行は「1 期から k 期まで」の区間の形で Fiedler が崩れ、次数の順が合う。irish の立ち上げ・増減の行は隣の期どうしで、Fiedler が合う
//! 4. 点数 = 段の付いた整数列の割合 × κ。最も高い族を取る。0 なら `None` (この近傍は回さない)
//!
//! 名前の期の番号での答え合わせ (Python の同じ手順、analysis/structheur_20261218/timeidx.md): cmflsp50-24-8-8 は能力の行 24 本、
//! irish-electricity は需要の行 96 本を、期の順どおりに並べた。族の行が 3 本しかない問題 (air05・rail507) は時間の構造がなくても点数が高く出る
//! (3 段なら並べ方が実質 3 通りしかない)。そのときは近傍の UCB が回す回数を絞る

use super::problem::MipProblem;

/// 検出の結果
#[derive(Clone, Debug)]
pub(crate) struct TimeIdx {
    /// 段の数
    pub nstage: usize,
    /// 列ごとの段 (並びの位置、0 から)。段のない列は `u32::MAX`
    pub stage: Vec<u32>,
    /// 点数 (段の付いた整数列の割合 × κ)
    pub score: f64,
    /// 段の付いた整数列の割合
    pub cover: f64,
    /// 偶然で補正した区間の割合
    pub kappa: f64,
    /// 並べ方 ("degree"・"fiedler"・"nfiedler")
    pub how: &'static str,
    /// 族の作り方 ("greedy"・"group"・"group2")
    pub fam: &'static str,
}

const NONE: u32 = u32::MAX;

/// 行の向き (0 等式、1 以下、2 以上、3 両側)
fn row_kind(p: &MipProblem, i: usize) -> u8 {
    let (lo, up) = (p.row_lo[i], p.row_up[i]);
    if lo == up {
        0
    } else if lo == f64::NEG_INFINITY {
        1
    } else if up == f64::INFINITY {
        2
    } else {
        3
    }
}

/// 列の重ならない行を長い順 (同じ長さは行の番号の順) に拾う
fn pack(p: &MipProblem, cands: &[usize]) -> Vec<usize> {
    let mut v = cands.to_vec();
    v.sort_by_key(|&i| (std::cmp::Reverse(p.rows[i].len()), i));
    let mut used = vec![false; p.n];
    let mut fam = Vec::new();
    for i in v {
        if p.rows[i].iter().any(|&(j, _)| used[j]) {
            continue;
        }
        for &(j, _) in &p.rows[i] {
            used[j] = true;
        }
        fam.push(i);
    }
    fam
}

/// 2 番の段の伝え方。返り値は列ごとの段 (族の行の番号)
fn propagate(p: &MipProblem, fam: &[usize]) -> Vec<u32> {
    let mut stage = vec![NONE; p.n];
    let mut infam = vec![false; p.m];
    for (k, &i) in fam.iter().enumerate() {
        infam[i] = true;
        for &(j, _) in &p.rows[i] {
            stage[j] = k as u32;
        }
    }
    let mut queue: std::collections::VecDeque<usize> = (0..p.m).filter(|&i| !infam[i]).collect();
    let mut inq = vec![true; p.m];
    while let Some(i) = queue.pop_front() {
        inq[i] = false;
        let mut one = NONE;
        let mut many = false;
        for &(j, _) in &p.rows[i] {
            let s = stage[j];
            if s != NONE {
                if one == NONE {
                    one = s;
                } else if s != one {
                    many = true;
                    break;
                }
            }
        }
        if one == NONE || many {
            continue;
        }
        for &(j, _) in &p.rows[i] {
            if stage[j] == NONE {
                stage[j] = one;
                for &(r, _) in &p.cols[j] {
                    if !infam[r] && !inq[r] {
                        inq[r] = true;
                        queue.push_back(r);
                    }
                }
            }
        }
    }
    stage
}

/// 段の組 (つなぎ) の集まりで、W v (W[a][b] = a・b を共に含むつなぎの数) を計算する
fn wmul(n: usize, sets: &[Vec<u32>], v: &[f64]) -> Vec<f64> {
    let mut out = vec![0.0; n];
    for s in sets {
        let sum: f64 = s.iter().map(|&a| v[a as usize]).sum();
        for &a in s {
            out[a as usize] += sum - v[a as usize];
        }
    }
    out
}

/// べき乗法で、`apply` (半正定値の行列 M) の、`defl` に直交する中で最大の固有ベクトル。初めは段の番号の傾き
fn power(n: usize, defl: &[f64], apply: &dyn Fn(&[f64]) -> Vec<f64>) -> Vec<f64> {
    let dn: f64 = defl.iter().map(|x| x * x).sum::<f64>().sqrt().max(1e-300);
    let proj = |v: &mut Vec<f64>| {
        let c: f64 = v.iter().zip(defl).map(|(a, b)| a * b).sum::<f64>() / (dn * dn);
        for (x, d) in v.iter_mut().zip(defl) {
            *x -= c * d;
        }
        let nv: f64 = v.iter().map(|x| x * x).sum::<f64>().sqrt();
        if nv > 0.0 {
            for x in v.iter_mut() {
                *x /= nv;
            }
        }
    };
    // 段の番号の傾きに、番号の掛け算の小さな揺らぎを足す (同じ値の段が並ばないように)
    let mut v: Vec<f64> = (0..n).map(|a| a as f64 + 1e-3 * (((a as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15) >> 40) as f64 / (1u64 << 24) as f64)).collect();
    proj(&mut v);
    // 反復は収束 (変化が数値の誤差の桁) まで、多くても 1000 回
    for _ in 0..1000 {
        let mut w = apply(&v);
        proj(&mut w);
        let diff: f64 = w.iter().zip(&v).map(|(a, b)| (a - b) * (a - b)).sum::<f64>().sqrt();
        v = w;
        if diff < 1e-10 {
            break;
        }
    }
    v
}

/// 3 番の並べ方。返り値は (κ, 段ごとの位置, 並べ方の名前)
fn seriate(n: usize, sets: &[Vec<u32>]) -> (f64, Vec<u32>, &'static str) {
    let mut deg = vec![0.0; n];
    for s in sets {
        for &a in s {
            deg[a as usize] += (s.len() - 1) as f64;
        }
    }
    // 全段にまたがるつなぎは何も語らないので数えない。でたらめな並びで k 段の組が区間になる確率の平均
    let inf: Vec<&Vec<u32>> = sets.iter().filter(|s| s.len() < n).collect();
    if inf.is_empty() {
        return (0.0, (0..n as u32).collect(), "none");
    }
    let lnc = |k: usize| -> f64 { (0..k).map(|i| ((n - i) as f64).ln() - ((i + 1) as f64).ln()).sum() };
    let qr = inf.iter().map(|s| ((n - s.len() + 1) as f64).ln() - lnc(s.len())).map(f64::exp).sum::<f64>() / inf.len() as f64;
    let kappa_of = |val: &[f64]| -> (f64, Vec<u32>) {
        let mut ord: Vec<usize> = (0..n).collect();
        ord.sort_by(|&a, &b| val[a].total_cmp(&val[b]).then(a.cmp(&b)));
        let mut pos = vec![0u32; n];
        for (q, &a) in ord.iter().enumerate() {
            pos[a] = q as u32;
        }
        let ok = inf
            .iter()
            .filter(|s| {
                let (mn, mx) = s.iter().fold((u32::MAX, 0), |(mn, mx), &a| (mn.min(pos[a as usize]), mx.max(pos[a as usize])));
                (mx - mn) as usize == s.len() - 1
            })
            .count();
        let q = ok as f64 / inf.len() as f64;
        (if qr < 1.0 { ((q - qr) / (1.0 - qr)).max(0.0) } else { 0.0 }, pos)
    };
    let mut cands: Vec<(&'static str, Vec<f64>)> = vec![("degree", deg.clone())];
    let dmax = deg.iter().cloned().fold(0.0, f64::max);
    if n > 2 && dmax > 0.0 {
        // ふつうのラプラシアン L = D − W: M = 2 dmax I − L の、定数ベクトルに直交する最大の固有ベクトル
        let ones = vec![1.0; n];
        let m1 = |v: &[f64]| -> Vec<f64> {
            let w = wmul(n, sets, v);
            (0..n).map(|a| 2.0 * dmax * v[a] - (deg[a] * v[a] - w[a])).collect()
        };
        cands.push(("fiedler", power(n, &ones, &m1)));
        // 正規化したラプラシアン I − D^{-1/2} W D^{-1/2}: M = 2I − Ln の、D^{1/2} 1 に直交する最大の固有ベクトル y を D^{-1/2} y にする
        let dm: Vec<f64> = deg.iter().map(|&d| if d > 0.0 { 1.0 / d.sqrt() } else { 0.0 }).collect();
        let sq: Vec<f64> = deg.iter().map(|d| d.sqrt()).collect();
        let m2 = |v: &[f64]| -> Vec<f64> {
            let u: Vec<f64> = (0..n).map(|a| dm[a] * v[a]).collect();
            let w = wmul(n, sets, &u);
            (0..n).map(|a| v[a] + dm[a] * w[a]).collect()
        };
        let y = power(n, &sq, &m2);
        cands.push(("nfiedler", (0..n).map(|a| dm[a] * y[a]).collect()));
    }
    let mut best: Option<(f64, Vec<u32>, &'static str)> = None;
    for (nm, v) in cands {
        let (k, pos) = kappa_of(&v);
        if best.as_ref().is_none_or(|b| k > b.0) {
            best = Some((k, pos, nm));
        }
    }
    best.unwrap()
}

/// 1 つの族を評価する。返り値は (点数, 被覆, κ, 並べ方, 列ごとの段 (並びの位置))
fn evaluate(p: &MipProblem, fam: &[usize]) -> (f64, f64, f64, &'static str, Vec<u32>) {
    let n = fam.len();
    let st = propagate(p, fam);
    let mut infam = vec![false; p.m];
    for &i in fam {
        infam[i] = true;
    }
    let mut sets = Vec::new();
    let mut mark = vec![false; n];
    for i in 0..p.m {
        if infam[i] {
            continue;
        }
        let mut s: Vec<u32> = Vec::new();
        for &(j, _) in &p.rows[i] {
            let k = st[j];
            if k != NONE && !mark[k as usize] {
                mark[k as usize] = true;
                s.push(k);
            }
        }
        for &k in &s {
            mark[k as usize] = false;
        }
        if s.len() >= 2 {
            sets.push(s);
        }
    }
    let (kappa, pos, how) = seriate(n, &sets);
    let nint = p.is_int.iter().filter(|&&b| b).count().max(1);
    let cov = (0..p.n).filter(|&j| p.is_int[j] && st[j] != NONE).count() as f64 / nint as f64;
    let stage: Vec<u32> = st.iter().map(|&k| if k == NONE { NONE } else { pos[k as usize] }).collect();
    (cov * kappa, cov, kappa, how, stage)
}

/// 検出する。段が付かない (点数 0) なら `None`
pub(crate) fn detect(p: &MipProblem) -> Option<TimeIdx> {
    let withint: Vec<usize> = (0..p.m).filter(|&i| p.rows[i].len() >= 2 && p.rows[i].iter().any(|&(j, _)| p.is_int[j])).collect();
    let mut fams: Vec<(&'static str, Vec<usize>)> = vec![("greedy", pack(p, &withint))];
    // (b) 行の組: 長さがまったく同じ組と、長さを 2 の冪の幅でまとめた組 (前処理で列が抜けて長さが少しずつ違う期ごとの行も 1 つにする:
    // irish の前処理の後の需要の行は長さ 106〜202)。それぞれ族の行が直接含む整数列の多い順に 4 組を評価する (手間の上限)
    for (nm, log2) in [("group", false), ("group2", true)] {
        let mut groups: std::collections::BTreeMap<(u8, usize), Vec<usize>> = std::collections::BTreeMap::new();
        for &i in &withint {
            let l = p.rows[i].len();
            groups.entry((row_kind(p, i), if log2 { l.ilog2() as usize } else { l })).or_default().push(i);
        }
        let mut gs: Vec<(usize, Vec<usize>)> = groups
            .into_values()
            .filter(|g| g.len() >= 3)
            .map(|g| pack(p, &g))
            .filter(|f| f.len() >= 3)
            .map(|f| (f.iter().map(|&i| p.rows[i].iter().filter(|&&(j, _)| p.is_int[j]).count()).sum::<usize>(), f))
            .collect();
        gs.sort_by_key(|g| std::cmp::Reverse(g.0));
        for g in gs.into_iter().take(4) {
            if !fams.iter().any(|f| f.1 == g.1) {
                fams.push((nm, g.1));
            }
        }
    }
    let mut best: Option<TimeIdx> = None;
    for (nm, fam) in fams {
        if fam.len() < 3 {
            continue;
        }
        let (score, cover, kappa, how, stage) = evaluate(p, &fam);
        if score > 0.0 && best.as_ref().is_none_or(|b| score > b.score) {
            best = Some(TimeIdx { nstage: fam.len(), stage, score, cover, kappa, how, fam: nm });
        }
    }
    best
}

/// 試作 `ENOMOTO_MIP_TWIN` (既定は切、HEAD5 の割り当て 2026-12-18): 時間の窓の解探し。値の文字で選ぶ (例 `f`)。
/// - `f`: ALNS-CP の近傍 13 番 "twin" (時間の窓の fix-and-optimize、[`super::alns_cp`])
/// - `r`: 根のヒューリスティクスの段の relax-and-fix ([`super::solver::Solver::relax_and_fix`]、暫定解がなく時間の添字が見つかる問題だけ)
/// - `x`: 同じ relax-and-fix を FJLCG の腕 7 (`A_RNF`、[`super::fjlcg::XArm`]) にする ([`xarm`]。1 回に 1 窓)。`r` と別に入り切りできる
///   (比べで「根の段だけ」「XArm だけ」「両方」を見るため、HEAD5 の指示)
/// - `h`: 窓のサブ MIP を軽くする: 根のカットを回さず ([`win_light`])、重い根のヒューリスティクス ([`HEAVY`]) も回さない (試し。cmflsp の
///   窓のサブ MIP は 16.5 秒のうちカットに 7.7 秒を使い、解を出したのは randomized rounding だった)
/// - `d`: 検出の結果と relax-and-fix の経過を出す (診断、道筋は変えない)。`v`: 窓のサブ MIP の経過も出す
pub(crate) fn twin_has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_TWIN").is_some_and(|v| v.contains(c))
}

impl<L: super::lp_api::MipLp> super::solver::Solver<'_, L> {
    /// 時間の添字の検出の結果 (初めて呼んだときに [`detect`] で作る)。`d` なら 1 行出す
    pub(super) fn twin_idx(&mut self) -> Option<std::sync::Arc<TimeIdx>> {
        if self.twin.is_none() {
            let t0 = std::time::Instant::now();
            let r = detect(self.p);
            if twin_has('d') {
                match &r {
                    Some(t) => eprintln!(
                        "TWIN detect: stages {} score {:.3} cover {:.3} kappa {:.3} order {} family {} ({:.3}s)",
                        t.nstage, t.score, t.cover, t.kappa, t.how, t.fam, t0.elapsed().as_secs_f64()
                    ),
                    None => eprintln!("TWIN detect: none ({:.3}s)", t0.elapsed().as_secs_f64()),
                }
            }
            self.twin = Some(r.map(std::sync::Arc::new));
        }
        self.twin.clone().flatten()
    }
}


thread_local! {
    /// `h`: このスレッドで窓のサブ MIP を解いている間だけ立てる (サブ MIP の根のカットのラウンドを 0 にする、separation.rs)
    static WIN_LIGHT: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `h`: 今のスレッドが窓のサブ MIP の中か (中の入れ子のサブ MIP も含む)
pub(crate) fn win_light() -> bool {
    WIN_LIGHT.with(|c| c.get())
}

/// `h` で窓のサブ MIP の根で回さないヒューリスティクス (名前は [`super::solver::heur_bit`] の表)
const HEAVY: [&str; 6] = ["int shifting", "trivial", "randomized rounding", "interior rounding", "local search", "min relaxation"];

/// relax-and-fix の 1 歩の結果
pub(crate) enum Step {
    /// 窓を 1 つ固めた (次の窓へ)
    Next,
    /// 最後の窓を解いた: 全部の整数列が整数の解
    Solved(Vec<f64>),
    /// 窓のサブ MIP が時間内に解を出さなかった (同じ窓をやり直せる)
    NoSol,
    /// 窓が実行不能だった: 1 つ前の窓の固定を外し、窓の幅を倍にした (次の歩で解き直す)
    Back,
    /// 全部の段を 1 つの窓にしても解けなかった (もう回さない)
    Fail,
}

/// 時間の窓の relax-and-fix の中身 (根の段 [`super::solver::Solver::relax_and_fix`] と FJLCG の腕 [`RnfArm`] で共有)。
/// 窓の幅の初めは ⌈段の数 / ⌈√段の数⌉⌉ 段。1 歩で 1 窓のサブ MIP を解く: 前の窓の整数列は求めた値に固定、今の窓の整数列は整数、
/// 後ろの窓の整数列は整数性を外す (段の付かない整数列はいつも整数)。窓のサブ MIP は最初の解で止める (相対ギャップの許容を無限大)。
/// 窓が解けなければ (前の窓の固定で実行不能になる、relax-and-fix のよくある行き詰まり)、1 つ前の窓の固定を外して幅を倍にする
pub(crate) struct Rnf {
    ti: std::sync::Arc<TimeIdx>,
    /// ここより前の段の整数列は固定してある
    pub fix_end: u32,
    /// 窓の幅 (段)
    wlen: u32,
    fixed: Vec<Option<f64>>,
}

impl Rnf {
    pub(crate) fn new(ti: std::sync::Arc<TimeIdx>, n: usize) -> Self {
        let ns = ti.nstage.max(1);
        let nw = ((ns as f64).sqrt().ceil() as usize).clamp(1, ns);
        let wlen = ns.div_ceil(nw) as u32;
        Rnf { ti, fix_end: 0, wlen, fixed: vec![None; n] }
    }

    /// 今の窓 (段の区間)
    pub(crate) fn window(&self) -> (u32, u32) {
        (self.fix_end, (self.fix_end + self.wlen).min(self.ti.nstage as u32))
    }

    pub(crate) fn nstage(&self) -> usize {
        self.ti.nstage
    }

    /// 今の窓のサブ MIP を `tl` 秒までで解く。`lo`・`up` は列の範囲
    pub(crate) fn step(&mut self, p: &MipProblem, lo: &[f64], up: &[f64], tl: f64, seed: u64) -> (Step, super::solver::MipResult) {
        let ns = self.ti.nstage as u32;
        let (a, b) = self.window();
        let mut sub = p.clone();
        sub.col_lo = lo.to_vec();
        sub.col_up = up.to_vec();
        for j in 0..p.n {
            if !p.is_int[j] {
                continue;
            }
            if let Some(v) = self.fixed[j] {
                sub.col_lo[j] = v;
                sub.col_up[j] = v;
            } else if self.ti.stage[j] != NONE && self.ti.stage[j] >= b {
                sub.is_int[j] = false;
            }
        }
        // ノードの上限は置かない (最初の解で止まる。止めるのは時間)
        let mut params = super::solver::MipParams::submip_base(tl.max(0.0), u64::MAX, seed);
        params.rel_gap = f64::INFINITY;
        params.verbose = twin_has('v');
        if twin_has('h') {
            params.skip_heurs = HEAVY.iter().fold(0, |m, n| m | super::solver::heur_bit(n));
        }
        let light = twin_has('h');
        let prev = WIN_LIGHT.with(|c| c.replace(light));
        // 解なしの打ち切り (250 ノード) で止めない: 最初の解までが仕事
        let res = super::solver::with_exact_submip(|| super::solve_problem(&sub, params, true));
        WIN_LIGHT.with(|c| c.set(prev));
        let Some(x) = res.x.clone() else {
            // 実行不能と分かったときだけ戻る (時間切れなどは同じ窓をやり直せる)
            if res.status != super::solver::MipStatus::Infeasible {
                return (Step::NoSol, res);
            }
            if a == 0 && b >= ns {
                return (Step::Fail, res);
            }
            // 1 つ前の窓の固定を外し、幅を倍にする
            let back = a.saturating_sub(self.wlen);
            for j in 0..p.n {
                let s = self.ti.stage[j];
                if s != NONE && s >= back {
                    self.fixed[j] = None;
                }
            }
            self.fix_end = back;
            self.wlen = self.wlen.saturating_mul(2).min(ns);
            return (Step::Back, res);
        };
        for j in 0..p.n {
            let s = self.ti.stage[j];
            if p.is_int[j] && self.fixed[j].is_none() && s != NONE && s >= a && s < b {
                self.fixed[j] = Some(x[j].round().clamp(lo[j], up[j]));
            }
        }
        self.fix_end = b;
        if b >= ns {
            (Step::Solved(x), res)
        } else {
            (Step::Next, res)
        }
    }
}

impl<L: super::lp_api::MipLp> super::solver::Solver<'_, L> {
    /// 試作 `ENOMOTO_MIP_TWIN` の `r`: 時間の窓の relax-and-fix (根のヒューリスティクスの段、HEAD5 の置き場の指示 2026-12-18)。
    /// 暫定解がなく、時間の添字が見つかる (点数 > 0) 問題だけで回す ([`Rnf`])。時間は全体でサブ MIP 1 回分の上限
    /// ([`Self::submip_time_limit`]、RENS などと同じ) の中で、窓ごとに残り全部を渡す (最初の解で止めるので、使わなかった分は後ろの窓へ)。
    /// 窓が時間切れか、全部の段でも解けなければやめる。最後の窓の解を暫定解の候補にする
    pub(super) fn relax_and_fix(&mut self) -> bool {
        if self.params.submip || self.incumbent.is_some() {
            return false;
        }
        let Some(ti) = self.twin_idx() else { return false };
        let p = self.p;
        let t0 = std::time::Instant::now();
        let (cap, _) = self.submip_time_limit();
        let mut r = Rnf::new(ti, p.n);
        let verbose = self.params.verbose || twin_has('d');
        loop {
            let tl = (cap - t0.elapsed().as_secs_f64()).min(self.secs_left());
            if tl <= 0.0 || self.time_up() {
                return false;
            }
            let (a, b) = r.window();
            let (glo, gup) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
            let (st, res) = r.step(p, &glo, &gup, tl, self.params.seed ^ a as u64);
            self.heur_iters += res.lp_iterations;
            if verbose {
                eprintln!(
                    "TWIN relax-and-fix: window stages {a}..{b} of {} status {:?} nodes {} objective {:?} ({:.2}s of {:.2}s){}",
                    r.nstage(), res.status, res.nodes, res.objective, t0.elapsed().as_secs_f64(), cap,
                    if matches!(st, Step::Back) { " -> back" } else { "" }
                );
            }
            match st {
                Step::Next | Step::Back => {}
                Step::Solved(x) => return self.try_incumbent(x),
                Step::NoSol | Step::Fail => return false,
            }
        }
    }
}

/// 試作 `ENOMOTO_MIP_TWIN` の `x`: relax-and-fix を FJLCG の腕 7 にした包み ([`Rnf`] を共有)。1 回に 1 窓を解く。窓のサブ MIP の時間は
/// 1 回の目安 `cx.secs` の 2^(同じ窓で解が出なかった回数) 倍 (期限 `cx.t_end` まで)。最後の窓まで解いたら、その解を返して閉じる
/// (同じ順でやり直しても同じ解になるので)
pub(crate) struct RnfArm {
    r: Rnf,
    tries: i32,
    done: bool,
}

impl super::fjlcg::XArm for RnfArm {
    fn run(&mut self, cx: &super::fjlcg::XCtx) -> Option<Vec<f64>> {
        if self.done || cx.stop.load(std::sync::atomic::Ordering::Relaxed) {
            return None;
        }
        let left = cx.t_end.saturating_duration_since(std::time::Instant::now()).as_secs_f64();
        let tl = (cx.secs * 2f64.powi(self.tries)).min(left);
        if tl <= 0.0 {
            return None;
        }
        let (st, _) = self.r.step(cx.sp, cx.lo, cx.up, tl, cx.seed);
        match st {
            Step::Next | Step::Back => {
                self.tries = 0;
                None
            }
            Step::Fail => {
                self.done = true;
                None
            }
            Step::NoSol => {
                self.tries += 1;
                None
            }
            Step::Solved(x) => {
                self.done = true;
                let z = cx.sp.objective(&x);
                cx.best.is_none_or(|(zb, _)| z < zb).then_some(x)
            }
        }
    }
    fn needs_best(&self) -> bool {
        false
    }
    fn dead(&self) -> bool {
        self.done
    }
}

/// FJLCG の腕を作る ([`super::fjlcg::xarms`])。`x` が入っていて、時間の添字が見つかる (点数 > 0) ときだけ。重みは点数
pub(crate) fn xarm(sp: &MipProblem, _seed: u64) -> Option<(Box<dyn super::fjlcg::XArm>, f64)> {
    if !twin_has('x') {
        return None;
    }
    let ti = detect(sp)?;
    let w = ti.score;
    Some((Box::new(RnfArm { r: Rnf::new(std::sync::Arc::new(ti), sp.n), tries: 0, done: false }), w))
}
