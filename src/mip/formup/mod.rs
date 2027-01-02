//! 試作 `ENOMOTO_MIP_FORMUP` (既定は切、記録と証明は analysis/formsrc_20270102): 定式化を強める書き換えの枠。1 つの手を 1 つのファイルに置き、
//! 値の文字 1 つで 1 つの手を入れる (`all` で全部、`0`・`off` で切)。
//!
//! 手には 2 つの型がある。
//! - **足すだけの手**: 元の行からどの整数解も満たすと言える行 [`Row`] を出す。前処理では足さず、外側の根で、カットのループの前
//!   ([`super::separation`] の `formup_front`) に LP 解が破る行だけを LP に足す。根の LP の値が上がらなければ足した行も手間の数えも元に戻す。
//!   LP の上ではカットの行なので、効かなくなれば既存のカットの年齢の規則で外れ、再スタートでも既存のカットの持ち越しで写る
//!   (= 「いらなければ後で外せる」印を別に持たない)。破る行がなければ、問題も道筋も 1 ビットも変わらない
//! - **置き換える手** (行を外す・列を足すもの): 前処理の一番始め ([`entry_step`]) か終わり (縮約の後・構造と対称性の検出の前、[`presolve_step`])、または前処理より外側 ([`outer_step`]) で問題を作り直す。
//!   足す列は終わりに置くので、後処理は元の列だけを読めばよい (FACTOR と同じ)
//!
//! 数字 `2` は、足すだけの手を根のカットのループの後に回す比べ用の札 (`k2`): ループの後の LP でも破れる行だけを足す。
//! `r` は行をファイルから読む診断 ([`file`])。
//! 大文字は、足すだけの手の行を前処理の終わりに全部の行として足す比べ用の形 (`K`)。
use super::problem::MipProblem;

mod agg;
mod chain;
mod file;
mod hull;
mod knap;
mod lot;
mod merge;
mod node;
mod prod;
pub(crate) mod relax;
mod switch;

/// 足す行 `Σ c x ≥ b` (列の昇順)
#[derive(Clone, Debug, PartialEq)]
pub(crate) struct Row {
    pub c: Vec<(usize, f64)>,
    pub b: f64,
}

/// 置き換える手の結果: 外す行の印と、足す行 (列の昇順, 下限, 上限)、終わりに足す連続列 (`cols` か `paths` のどちらか)
#[derive(Default)]
pub(crate) struct Edit {
    pub dead: Vec<bool>,
    pub add: Vec<(Vec<(usize, f64)>, f64, f64)>,
    pub cols: Vec<Copy>,
    /// 手 `l` の道の列 (0 以上 1 以下、費用つき) と、費用を移し終えた元の列
    pub paths: lot::Paths,
    /// 手 `l` の一般形: 足す列 (費用つき) と、代入して消した元の列
    pub flow: chain::Flow,
}

/// 外側の段で作り直した問題の点を、元の問題の点に戻す写し
pub(crate) struct Forms {
    paths: lot::Paths,
    flow: chain::Flow,
}

impl Forms {
    pub(crate) fn back(&self, x: &mut Vec<f64>) {
        self.flow.back(x);
        self.paths.fill(x);
    }
}

/// 足す列: `when` の選びのときだけ元の列 `of` と同じ値で、ほかは 0 の写し
pub(crate) struct Copy {
    pub lo: f64,
    pub up: f64,
    pub of: usize,
    pub when: When,
}

/// 文字 (列, 1 − 列か) が 1、または文字がどれも 0
pub(crate) enum When {
    Lit((usize, bool)),
    None(Vec<(usize, bool)>),
}

impl Copy {
    fn value(&self, x: &[f64]) -> f64 {
        let on = |&(j, neg): &(usize, bool)| (x[j] > 0.5) != neg;
        let t = match &self.when {
            When::Lit(l) => on(l),
            When::None(l) => !l.iter().any(on),
        };
        if t { x[self.of] } else { 0.0 }
    }
}

/// 手間の見張り: 何も見つからないまま使った手間 (見た非零の数) が `cap` を越えたら止める。見つかるたびに数え直すので、見つかり続ける間は続く。
/// `cap` は、根では見つけた行で LP を解き直す手間 (根の LP の手間を非零の数に直したもの)、前処理では問題を 1 回なめる手間 (非零の数)
struct Budget {
    idle: usize,
    cap: usize,
}

impl Budget {
    fn new(cap: usize) -> Self {
        Budget { idle: 0, cap }
    }

    /// 手間 `k` の仕事を始めてよいか (枠を使い切るまでは始めてよい)
    fn spend(&mut self, k: usize) -> bool {
        let ok = self.idle <= self.cap;
        self.idle += k;
        ok
    }

    fn found(&mut self) {
        self.idle = 0;
    }
}

fn val() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_FORMUP").filter(|v| *v != "0" && *v != "off" && !v.is_empty())
}

/// 手の文字 `c` が入っているか (`all` は小文字の手の全部)
pub(crate) fn has(c: char) -> bool {
    val().is_some_and(|v| if v == "all" { c.is_ascii_lowercase() } else { v.contains(c) })
}

/// 足すだけの手がどれか入っているか
pub(crate) fn soft_on() -> bool {
    has('k') || has('p') || has('g') || has('r')
}

/// 足すだけの手の行の元 (問題ごとに 1 回作り、LP 解ごとに [`Soft::violated`] で破れた行を出す)
pub(crate) struct Soft<'a> {
    p: &'a MipProblem,
    cap: usize,
    knap: Option<knap::Data>,
    prod: Option<prod::Data>,
    agg: Option<agg::Data<'a>>,
    file: Option<file::Data>,
}

impl<'a> Soft<'a> {
    /// どの手の形もなければ `None`。`lp` は根の LP の手間 (ns)
    pub(crate) fn new(p: &'a MipProblem, lp: f64, end: Option<std::time::Instant>) -> Option<Self> {
        let cap = ((lp / crate::ticks::weight(crate::ticks::LU)) as usize).max(p.nnz);
        // 診断 `ENOMOTO_T_MIP_FORMUP_CAPX`: 探す手間の上限の倍率
        let cap = cap.saturating_mul(tunable!("ENOMOTO_T_MIP_FORMUP_CAPX", 1usize, usize));
        let knap = if has('k') { knap::Data::new(p) } else { None };
        let prod = if has('p') { prod::Data::new(p, cap) } else { None };
        let agg = if has('g') { agg::Data::new(p, end) } else { None };
        let file = if has('r') { file::Data::new(p) } else { None };
        (knap.is_some() || prod.is_some() || agg.is_some() || file.is_some()).then_some(Soft { p, cap, knap, prod, agg, file })
    }

    /// 足す行をカットの選び方に通すか (手 `g` は似た行をたくさん出す)
    pub(crate) fn select(&self) -> bool {
        self.agg.is_some()
    }

    /// 次の回から手間のかかる探し方に移る。移る先がなければ偽
    pub(crate) fn deepen(&self) -> bool {
        self.agg.as_ref().is_some_and(|d| d.deepen())
    }

    /// 全部の行 (診断。手 `g` は LP 解ごとに作るので入らない)
    fn all(&self) -> Vec<Row> {
        let mut r = self.knap.as_ref().map_or_else(Vec::new, |k| k.rows(self.p, None, usize::MAX));
        r.extend(self.prod.as_ref().into_iter().flat_map(|d| d.rows(None, usize::MAX)));
        r
    }

    /// LP 解 `x` が破る行
    pub(crate) fn violated(&self, x: &[f64]) -> Vec<Row> {
        let mut r = self.knap.as_ref().map_or_else(Vec::new, |k| k.rows(self.p, Some(x), self.cap));
        r.extend(self.prod.as_ref().into_iter().flat_map(|d| d.rows(Some(x), self.cap)));
        r.extend(self.agg.as_ref().into_iter().flat_map(|d| d.rows(x, (self.cap as f64 * crate::ticks::weight(crate::ticks::LU) / crate::ticks::weight(crate::ticks::SEP)) as usize)));
        r.extend(self.file.as_ref().into_iter().flat_map(|d| d.rows(x)));
        r
    }
}

type Hard = (char, fn(&MipProblem) -> Option<Edit>);

/// 前処理の一番始めの段 (最初の求解だけ) の手: 前処理が形を崩す手
const ENTRY: [Hard; 3] = [('d', switch::run), ('p', prod::replace), ('m', merge::run)];
/// 前処理の終わりの段の手: 前処理の後に初めて形が現れる手、先に置くと前処理が崩す手、列を足す手
const LATE: [Hard; 5] = [('d', switch::run), ('p', prod::replace), ('n', node::run), ('h', hull::run), ('K', all_knap)];

fn all_knap(p: &MipProblem) -> Option<Edit> {
    let add: Vec<_> = knap::Data::new(p)?.rows(p, None, p.nnz).into_iter().map(|r| (r.c, r.b, f64::INFINITY)).collect();
    (!add.is_empty()).then(|| Edit { dead: vec![false; p.m], add, ..Default::default() })
}

/// 前処理の終わりの段。何も当たらなければ `prob` をそのまま返す。`extend` は足した列の値を、前処理の後の空間で持っている点に足す手続き
pub(crate) fn presolve_step(mut prob: MipProblem, verbose: bool, mut extend: impl FnMut(&dyn Fn(&mut Vec<f64>))) -> MipProblem {
    for (c, f) in LATE {
        if !has(c) {
            continue;
        }
        if c == 'h' {
            // 列と行が大きく増えうる手: 置き換えの前に根の LP で得を確かめる
            prob = match f(&prob).map(|e| rebuild(&prob, e)) {
                Some(q) => match worth(&prob, |_| Some(q), verbose) {
                    Some(_) => edit(&prob, "h", f, verbose, &mut extend).unwrap_or(prob),
                    None => prob,
                },
                None => prob,
            };
            continue;
        }
        prob = edit(&prob, &format!("{c}"), f, verbose, &mut extend).unwrap_or(prob);
    }
    prob
}

/// 前処理より外側 (畳み込みの前) の段: 前処理が形を崩し、列を足す手 `l`。軽い道の形 ([`lot`]) を先に当て、残った線に一般形 ([`chain`]) を当てる。
/// 一般形は列と行が増えるので、根の LP で得を確かめてから使う ([`worth`])。解は [`Forms::back`] で直し、初めの `p.n` 列を読む。
/// `extend` は手持ちの開始解に足す手続き
pub(crate) fn outer_step(p: &MipProblem, verbose: bool, mut extend: impl FnMut(&dyn Fn(&mut Vec<f64>))) -> Option<(MipProblem, Forms)> {
    if !has('l') {
        return None;
    }
    let path = edit_with(p, "l path", lot::run, verbose, &mut extend);
    let q = path.as_ref().map_or(p, |t| &t.0);
    let flow = chain::find(q, p.n).and_then(|fd| {
        let r = worth(q, |cap| chain::build(q, fd, cap).map(|e| rebuild(q, e)), verbose)?;
        extend(&|x: &mut Vec<f64>| {
            if x.len() == q.n {
                r.1.flow.forward(x);
            }
        });
        if verbose {
            eprintln!("MIP: FORMUP l flow: rows {} -> {}, columns {} + {} (substituted {}), nonzeros {} -> {}", q.m, r.0.m, q.n, r.0.n - q.n, r.1.flow.gone().count(), q.nnz, r.0.nnz);
        }
        Some(r)
    });
    match (path, flow) {
        (Some((_, a)), Some((q, b))) => Some((q, Forms { paths: a.paths, flow: b.flow })),
        (a, b) => b.or(a),
    }
}

/// 置き換えた問題 `q` の根の LP が、元の問題 `p` の根の LP の下界を相対 1e-4 (停滞の判定と同じ) より伸ばすか。`q` の LP は、まず元の LP の手間から見積もった分
/// (とここまでの仕事の手間の大きい方)、その後はここまでの仕事と同じ手間ずつ解き、終わらなくても目的が 1 区切りごとに伸びて元の下界を越えている間だけ続ける。得がなければ手間の数えを戻す
/// (momentum1 の `h`: 行が 2 万増え、根の LP が 200 秒で終わらなかった。analysis/formup_d_20270102)
/// `make` は、元の根の LP の手間を非零の数に直した上限を受け取って `q` を作る (越えるなら `None`)
fn worth(p: &MipProblem, make: impl FnOnce(usize) -> Option<(MipProblem, Forms)>, verbose: bool) -> Option<(MipProblem, Forms)> {
    use super::lp::{LpStatus, SolveLimits};
    let (t0, snap, tk0) = (std::time::Instant::now(), crate::ticks::snap(), crate::ticks::total());
    let new = |p: &MipProblem| crate::simplex::mip_lp::TwoStageLp::new(&p.col_lo, &p.col_up, &p.cost, &p.rows, &p.row_lo, &p.row_up);
    let lim = SolveLimits { deadline: crate::cancel::deadline(), ..Default::default() };
    let up = |a: f64, b: f64| b - a > (1e-4 * a.abs().max(b.abs())).max(1e-9 * a.abs().max(b.abs()).max(1.0));
    let mut a = new(p);
    let sa = a.solve(&lim);
    let (z0, w0) = (a.objective() + p.offset, crate::ticks::total() - tk0);
    let (mut z, mut keep) = (f64::NEG_INFINITY, false);
    let r = if sa == LpStatus::Optimal { make((w0 / crate::ticks::weight(crate::ticks::SEP)) as usize) } else { None };
    if let Some((q, _)) = &r {
        let mut b = new(q);
        // 大きくなった LP の手間の見積もり: 1 反復は非零の数に、反復の数は行の数に比例するとみる
        let like = w0 * (q.nnz as f64 / p.nnz.max(1) as f64).max(1.0) * (q.m as f64 / p.m.max(1) as f64).max(1.0);
        loop {
            let guard = crate::ticks::budget_guard(crate::ticks::total().max(if z == f64::NEG_INFINITY { like } else { 0.0 }));
            let st = b.solve(&lim);
            drop(guard);
            let (last, now) = (z, b.objective() + q.offset);
            z = now;
            if st == LpStatus::Infeasible {
                keep = true;
            } else if st == LpStatus::Optimal {
                keep = up(z0, z);
                // 書き換えは元の問題より緩くならないはずなので、下がったら誤り
                if up(z, z0) {
                    eprintln!("MIP: WARNING: FORMUP: the root LP of the rewritten problem is lower ({z0:.10e} -> {z:.10e})");
                }
            } else if !crate::cancel::is_cancelled() && up(z0, z) && (last == f64::NEG_INFINITY || up(last, z)) {
                continue;
            }
            break;
        }
    }
    let w = crate::ticks::total() - tk0 - w0;
    if verbose {
        eprintln!("MIP: FORMUP worth: {} (root LP {z0:.10e}, work {w0:.3e} -> {z:.10e}, work {w:.3e}, {:.3}s)", if keep { "keep" } else { "revert" }, t0.elapsed().as_secs_f64());
    }
    if !keep {
        crate::ticks::restore(&snap);
    }
    r.filter(|_| keep)
}

pub(crate) fn entry_step(p: &MipProblem, verbose: bool) -> Option<MipProblem> {
    let mut q = None;
    for (c, f) in ENTRY {
        if has(c) {
            q = edit(q.as_ref().unwrap_or(p), &format!("{c} entry"), f, verbose, &mut |_| unreachable!("前処理の始めの手は列を足さない")).or(q);
        }
    }
    q
}

/// 診断 `ENOMOTO_MIP_FORMUP_CHECK_INPUT`: 読んだままの問題に入っている手をかけ、点 `s` (列の順の値) が足す行・置き換えた問題を破らないかを出す
pub(crate) fn check_input(p: &MipProblem, s: &str) {
    let x: Vec<f64> = s.split_whitespace().filter_map(|v| v.parse().ok()).collect();
    let same = x.len() == p.n;
    let viol = |x: &[f64], r: &[(usize, f64)], l: f64, u: f64| {
        let (t, m) = r.iter().fold((0.0, 1.0f64), |(t, m), &(j, a)| (t + a * x[j], m.max((a * x[j]).abs())));
        (l - t).max(t - u) / m.max(if l.is_finite() { l.abs() } else { u.abs() })
    };
    let worst = |q: &MipProblem, x: &[f64]| (0..q.m).map(|i| viol(x, &q.rows[i], q.row_lo[i], q.row_up[i])).fold(0.0f64, f64::max);
    let t0 = std::time::Instant::now();
    let mut xe = x.clone();
    let o = outer_step(p, true, |f| f(&mut xe)).map(|t| t.0);
    let q = entry_step(o.as_ref().unwrap_or(p), true).or(o);
    let q1 = presolve_step(q.clone().unwrap_or_else(|| p.clone()), true, |f| f(&mut xe));
    let t1 = t0.elapsed().as_secs_f64();
    let hard = q.is_some() || q1.m != p.m || q1.nnz != p.nnz;
    let soft = Soft::new(&q1, 0.0, None).map_or_else(Vec::new, |d| d.all());
    let w = if same { soft.iter().map(|r| viol(&xe, &r.c, r.b, f64::INFINITY)).fold(0.0f64, f64::max) } else { f64::NAN };
    let (a, b) = if same { (worst(p, &x), worst(&q1, &xe)) } else { (f64::NAN, f64::NAN) };
    eprintln!("FORMUP_INPUT: 同じ {same} 元の破れ {a:.1e} 置き換え {hard} 破れ {b:.1e} 目的 {} -> {} 足す行 {} 破れ {w:.1e} 秒 {t1:.3} {:.3}", if same { p.objective(&x) } else { f64::NAN }, if same { q1.objective(&xe) } else { f64::NAN }, soft.len(), t0.elapsed().as_secs_f64() - t1);
}

fn edit(p: &MipProblem, name: &str, f: impl Fn(&MipProblem) -> Option<Edit>, verbose: bool, extend: &mut impl FnMut(&dyn Fn(&mut Vec<f64>))) -> Option<MipProblem> {
    edit_with(p, name, f, verbose, extend).map(|t| t.0)
}

fn edit_with(p: &MipProblem, name: &str, f: impl Fn(&MipProblem) -> Option<Edit>, verbose: bool, extend: &mut impl FnMut(&dyn Fn(&mut Vec<f64>))) -> Option<(MipProblem, Forms)> {
    let t0 = std::time::Instant::now();
    let e = f(p);
    if verbose && e.is_none() && t0.elapsed().as_secs_f64() > 0.01 {
        eprintln!("MIP: FORMUP {name}: nothing found ({:.3}s)", t0.elapsed().as_secs_f64());
    }
    let e = e?;
    if !e.cols.is_empty() {
        extend(&|x: &mut Vec<f64>| {
            if x.len() == p.n {
                let v: Vec<f64> = e.cols.iter().map(|c| c.value(x)).collect();
                x.extend(v);
            }
        });
    }
    if e.paths.costs().next().is_some() {
        extend(&|x: &mut Vec<f64>| {
            if x.len() == p.n {
                e.paths.fill(x);
            }
        });
    }
    let (k, a) = (e.dead.iter().filter(|d| **d).count(), e.add.len());
    let (q, forms) = rebuild(p, e);
    if verbose {
        eprintln!("MIP: FORMUP {name}: rows {} - {k} + {a}, columns {} + {}, nonzeros {} -> {} ({:.3}s)", p.m, p.n, q.n - p.n, p.nnz, q.nnz, t0.elapsed().as_secs_f64());
    }
    Some((q, forms))
}

/// 印の行を外し、行 (列の昇順, 下限, 上限) と連続列を足した問題 (元の列と、列の番号で持つ知識は同じ)
fn rebuild(p: &MipProblem, Edit { dead, add, cols, paths, flow }: Edit) -> (MipProblem, Forms) {
    let keep: Vec<usize> = (0..p.m).filter(|&i| !dead[i]).collect();
    let mut rows: Vec<Vec<(usize, f64)>> = keep.iter().map(|&i| p.rows[i].clone()).collect();
    let (mut lo, mut up): (Vec<f64>, Vec<f64>) = (keep.iter().map(|&i| p.row_lo[i]).collect(), keep.iter().map(|&i| p.row_up[i]).collect());
    for (r, l, u) in add {
        rows.push(r);
        lo.push(l);
        up.push(u);
    }
    let (mut cl, mut cu, mut cost, mut int) = (p.col_lo.clone(), p.col_up.clone(), p.cost.clone(), p.is_int.clone());
    for c in &cols {
        cl.push(c.lo);
        cu.push(c.up);
        cost.push(0.0);
        int.push(false);
    }
    paths.moved().chain(flow.gone()).for_each(|j| cost[j] = 0.0);
    for c in paths.costs() {
        cl.push(0.0);
        cu.push(1.0);
        cost.push(c);
        int.push(false);
    }
    for &(l, u, c) in &flow.new {
        cl.push(l);
        cu.push(u);
        cost.push(c);
        int.push(false);
    }
    let mut q = MipProblem::from_rows(cl, cu, cost, p.offset, p.sense_sign, int, rows, lo, up);
    q.conflict_edges.clone_from(&p.conflict_edges);
    q.implied_bounds.clone_from(&p.implied_bounds);
    if q.n == p.n {
        q.col_tags.clone_from(&p.col_tags);
    }
    q.lost_int = p.lost_int;
    (q, Forms { paths, flow })
}
