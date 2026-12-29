//! 試作 `ENOMOTO_MIP_CORE2` (既定オフ、analysis/core2_20261228): 目的の項を「下限のまま」と仮定して LCG の探索役で探し、矛盾した仮定の
//! 部分集合 (core) から下界を上げる役の作り直し。前の試作 [`super::corerole`] (analysis/core_20261202) から変えた所:
//!
//! - **目的の展開** ([`expand`]): 目的が 1 本の変数 (か連続列) にまとまっていれば、その列 z を定義の行から展開した多項の目的を、この役の中だけで
//!   持つ (元の問題は書き換えない)。z を目的から消してよいのは、費用 c の向きに z を押し返す側の行があるとき: 行 `lo ≤ Σ aᵢxᵢ + a z ≤ up` で
//!   c/a > 0 なら `c z ≥ (c/a)(lo − Σ aᵢxᵢ)` (下限の側)、c/a < 0 なら `c z ≥ (c/a)(up − Σ aᵢxᵢ)` (上限の側) が全ての実行可能解で成り立つ。
//!   どちらも「目的値 ≥ 展開した式」なので、展開した式の下界は元の目的の下界である (等式なら同じ値)。効く側の行が 1 本だけの列と、
//!   等式の行のある列だけを展開する (効く側が 2 本以上の min-max は、1 本で置き換えると弱くなる)。
//! - **出発の下界**: 「ちょうど 1 つ」「高々 1 つ」の行で目的を付け直す ([`shift`])。整数とみなしてよい連続列は整数にして項にする ([`implied_ints`])。
//! - **長さ 1 の core**: 新しい列を作らず、項の下限そのものを上げる (大域の境界の締め)。一般整数の項は幅を倍々にして上げる ([`Core2::lift`])。
//!   新しい列 (core の違反の和) もすぐ同じ手で上げる (CP-SAT の cover の最適化に当たる)。
//! - **目的の行**: `Σ w_t v_t ≤ U − LB` (v_t = 項の違反) を探索の問題の最後の行に置く。LB が上がるほど強くなり、隙間より重い項の固定
//!   (hardening) を含む ([`Core2::push_obj_row`])。
//! - **core の縮め** ([`Core2::minimize`]): 仮定の順を逆にして解き直し、塊を外して解き直す。伝播だけの試しを先にする。
//! - **層分け**: 1 つの層で行き詰まったら (区切りの衝突の数で) 次の層へ下り、一番下まで行き詰まったら区切りを倍にして上から見直す。
//! - 根の LP を使わない。複数スレッドでは専用のスレッド ([`spawn`]) で根の LP を待たずに回す。
//!
//! **下界の正しさ**: 不変式は「打ち切り値 U 以下の目的値の解では 目的値 ≥ LB + Σ w_t v_t、v_t ≥ 0」。探索役が打ち切り値に頼るので、示す下界は
//! `min(LB, 頼った U の最小)` ([`Core2::bound`])。tainted な探索役の核・「閉じた」は使わない ([`super::lcgprimal::untaint`])。丸めの余裕は、使った
//! 数の絶対値の和 × [`EPS`] を LB から引き、目的の行の右辺に足す。
use super::conflict_pool::Lit;
use super::domain::Domain;
use super::lcg::{Engine, Host, Params, Under};
use super::problem::MipProblem;
use std::time::Instant;

/// 浮動小数の余裕 (使った数の絶対値の和に掛ける相対の誤差)。双対証明の許容 (`ENOMOTO_T_MIP_PROOF_NUM_TOL`) と同じ値
const EPS: f64 = 1e-9;

/// 足し引き・掛け算に使った数 `v` の丸めの余裕の元: 全部が 2^50 未満の整数なら計算は厳密なので 0、ほかは絶対値の和
fn mag_of(v: &[f64]) -> f64 {
    if v.iter().all(|x| x.fract() == 0.0 && x.abs() < (1u64 << 50) as f64) { 0.0 } else { v.iter().map(|x| x.abs()).sum() }
}

/// 値の文字: `1` = 使う (複数スレッドは専用のスレッド、1 スレッドは手間の時計で木と分け合う)、`s` = 前処理の後にこの役だけを回す (診断)
/// `v` = 詳しい表示、`e` = 番を終わりまでの割合の進みで配る ([`Turn`])、`c` = 1 スレッドで木の学んだ節を渡す、`t` = 最初の番を待たない (試験用)、
/// `n` = 残りで木の下界に届かない見込みの間は番を取らない、`h` = 行き詰まった重い層へ成果の見込みで戻る ([`Core2::heavier`])、
/// `r` = 目的の列だけの一般の行の倍数で出発の下界を上げる、`R` = どの行でも ([`row_shift`])、
/// `4` = 複数スレッドのときだけ使う (1 スレッドの道筋は既定と同じ)、
/// `b` = 複数スレッドで、木が根と同じ時間だけ進んでから始める、`f` = 複数スレッドで、番の重みを「使った時間 ÷ 根の時間」までに抑える ([`Turn::ramp`])、
/// `g` = 木の下界が出た後は、下界が伸びている間だけ番の外で続けて回す ([`Alloc::lead`])、
/// `i` = 根の間 (LCG の枠の入れ替わりが始まる前) は、空きのコアがあるときだけ回る (LCG のスレッドの文字 `i` と同じ決まり、[`lcgthread::idle_core`])、
/// `l` = 核を LP のカットにする見込みの診断 (1 スレッドの木の始めで数えて求解を終える、[`super::solver::corecut`])
fn val() -> &'static str {
    env_str!("ENOMOTO_MIP_CORE2").filter(|v| !matches!(*v, "" | "0" | "off")).unwrap_or("")
}

pub(crate) fn on() -> bool {
    !val().is_empty()
}

pub(crate) fn has(c: char) -> bool {
    val().contains(c)
}

/// 展開した目的: 目的値 ≥ `base` + Σ `c`ⱼ xⱼ (`exact` なら全ての実行可能解で等しい)
pub(crate) struct Obj {
    pub c: Vec<f64>,
    pub base: f64,
    pub exact: bool,
    /// 展開した列の数と、足した数の絶対値の和 (丸めの余裕)
    pub n_exp: usize,
    pub mag: f64,
}

/// 目的を展開する (上の注の条件)。展開するのは、整数列の項が 2 つ未満の間はどの項も、2 つ以上になったら連続列の項だけ。
/// 展開で向きの側の境界が無限の項ができるなら、その列は展開しない。同じ列は 1 回だけ展開する (輪を作らない)
pub(crate) fn expand(p: &MipProblem, lo: &[f64], up: &[f64]) -> Obj {
    let mut o = Obj { c: p.cost.clone(), base: p.offset, exact: true, n_exp: 0, mag: mag_of(&[p.offset]) };
    let mut tried = vec![false; p.n];
    // 同じ行を別の列でまた使うのは、その手間の合計が全体の非零の数までのとき (手間が非零の数に比例する)
    let mut used = vec![false; p.m];
    let mut again = 0usize;
    let mut queue: Vec<usize> = (0..p.n).filter(|&j| o.c[j] != 0.0).collect();
    // 整数列の (固定されていない) 項の数。差分で持つ (毎回数え直すと列の数の二乗になり、連続列 55 万本の neos-848589 で終わらなかった)
    let isint = |j: usize| p.is_int[j] && lo[j] < up[j];
    let mut nint = queue.iter().filter(|&&j| isint(j)).count();
    // 次に見る位置: どの列でもよい間のものと、連続列だけのもの。0 に戻った項が再び 0 でなくなれば後ろに足し直すので、飛ばした位置には戻らない
    let (mut ka, mut kc) = (0usize, 0usize);
    loop {
        let few = nint < 2;
        let k = if few { &mut ka } else { &mut kc };
        let ok = |j: usize| !tried[j] && o.c[j] != 0.0 && lo[j] < up[j] && (few || !p.is_int[j]);
        while *k < queue.len() && !ok(queue[*k]) {
            *k += 1;
        }
        if *k >= queue.len() {
            break;
        }
        let z = queue[*k];
        tried[z] = true;
        let cz = o.c[z];
        // 効く側の行: 等式を優先し、なければ効く側が 1 本だけのとき
        let mut side: Option<(usize, f64, bool)> = None;
        let mut n_side = 0usize;
        for &(i, a) in &p.cols[z] {
            if a == 0.0 {
                continue;
            }
            let b = if cz / a > 0.0 { p.row_lo[i] } else { p.row_up[i] };
            if !b.is_finite() {
                continue;
            }
            let eq = p.row_lo[i] == p.row_up[i];
            n_side += 1;
            let better = side.is_none_or(|(i0, _, e0)| (eq && !e0) || (eq == e0 && p.rows[i].len() > p.rows[i0].len()));
            if better {
                side = Some((i, b, eq));
            }
        }
        let Some((i, b, eq)) = side.filter(|s| (s.2 || n_side == 1) && (!used[s.0] || again + p.rows[s.0].len() <= p.nnz)) else { continue };
        if used[i] {
            again += p.rows[i].len();
        }
        used[i] = true;
        let az = p.rows[i].iter().find(|e| e.0 == z).map_or(0.0, |e| e.1);
        let r = cz / az;
        // 係数の打ち消しの残りは 0 にする (元の 2 つの大きさに比べて丸めの程度なら。落とした分は下で余裕に数える)
        let new: Vec<(usize, f64)> = p.rows[i].iter().filter(|e| e.0 != z).map(|&(j, a)| (j, o.c[j] - r * a)).collect();
        if new.iter().any(|&(j, c)| c != 0.0 && !(if c > 0.0 { lo[j] } else { up[j] }).is_finite()) {
            continue;
        }
        for (j, c) in new {
            let old = o.c[j].abs().max((c - o.c[j]).abs());
            o.mag += mag_of(&[o.c[j], c, r]) * (1.0 + lo[j].abs().max(up[j].abs()).min(1e15));
            let c = if c.abs() <= 1e-12 * old { 0.0 } else { c };
            if o.c[j] == 0.0 && c != 0.0 {
                queue.push(j);
            }
            nint = nint + (isint(j) && c != 0.0) as usize - (isint(j) && o.c[j] != 0.0) as usize;
            o.c[j] = c;
        }
        nint -= isint(z) as usize;
        o.c[z] = 0.0;
        o.base += r * b;
        o.mag += mag_of(&[r, b, r * b]);
        o.exact &= eq;
        o.n_exp += 1;
    }
    o
}

/// 整数とみなしても最適値が変わらない連続列を整数にする。同じ行に出る連続列をつないだ組ごとに見る。
///
/// 組の費用がどれも ≤ 0 (大きいほど得) で、組の列が出るどの行も、≤ の形に直したとき正の係数の連続列が高々 1 本なら、整数列を決めた後の組の
/// 実行可能な点は成分ごとの最大で閉じている (z, z' が行を満たせば max(z, z') も満たす) ので、一番大きい点が最良になる。その点は上限から始めて
/// `z ← min(z, (右辺 − ほかの項) / 係数)` を繰り返した極限で、境界と、正の係数で割った行の係数・右辺が全部整数なら、整数のまま下がるので整数である。
/// 費用がどれも ≥ 0 なら符号を裏返して同じ。この役が出すのは下界と、元の問題で確かめる解だけなので、最適値が同じなら正しい
fn implied_ints(p: &MipProblem) -> Vec<bool> {
    let int = |v: f64| v.is_infinite() || (v - v.round()).abs() <= 1e-9 && v.abs() < 1e15;
    let mut out = p.is_int.clone();
    let mut seen = vec![false; p.n];
    let mut row_seen = vec![false; p.m];
    for j0 in 0..p.n {
        if out[j0] || seen[j0] {
            continue;
        }
        seen[j0] = true;
        let (mut comp, mut rows, mut k) = (vec![j0], Vec::new(), 0);
        while k < comp.len() {
            for &(i, a) in &p.cols[comp[k]] {
                if a == 0.0 || std::mem::replace(&mut row_seen[i], true) {
                    continue;
                }
                rows.push(i);
                for &(j, c) in &p.rows[i] {
                    if c != 0.0 && !p.is_int[j] && !std::mem::replace(&mut seen[j], true) {
                        comp.push(j);
                    }
                }
            }
            k += 1;
        }
        if !comp.iter().all(|&j| int(p.col_lo[j]) && int(p.col_up[j])) {
            continue;
        }
        // σ = 1: 大きいほど得 (z = x)、σ = −1: 小さいほど得 (z = −x)
        let ok = [1.0f64, -1.0].iter().any(|&sg| {
            comp.iter().all(|&j| sg * p.cost[j] <= 0.0 && (if sg > 0.0 { p.col_up[j] } else { p.col_lo[j] }).is_finite())
                && rows.iter().all(|&i| {
                    // ≤ の側はそのまま、≥ の側は −1 倍して ≤ に直す
                    [(1.0, p.row_up[i]), (-1.0, p.row_lo[i])].iter().all(|&(t, b)| {
                        if b.is_infinite() {
                            return true;
                        }
                        let mut pos = p.rows[i].iter().filter(|e| !p.is_int[e.0] && sg * t * e.1 > 0.0);
                        match (pos.next(), pos.next()) {
                            (None, _) => true,
                            (Some(&(_, a)), None) => int(b / a) && p.rows[i].iter().all(|e| int(e.1 / a)),
                            _ => false,
                        }
                    })
                })
        });
        if ok {
            comp.iter().for_each(|&j| out[j] = true);
        }
    }
    out
}

/// 「高々 1 つ」の組の中の、費用が正の整数の項を 1 本の整数の列 `y = Σ (c_l / g) l` (g は費用の最大公約数) にまとめ、項を `g y` 1 つにする。
/// 仮定 `y ≤ 0` は組の全部の文字を一度に 0 にするので、核が項の数ではなく組の数の長さになる (CP-SAT の core が組ごとに数える amo に当たる)。
/// y の値の刻みは、大域の境界を上げる試し ([`Core2::lift`]) が拾う。返すのは足した列の数
fn group(q: &mut MipProblem, o: &mut Obj, sets: &[(Vec<(usize, bool)>, bool)]) -> usize {
    let gcd = |mut a: f64, mut b: f64| {
        while b > 0.0 {
            (a, b) = (b, a % b);
        }
        a
    };
    let mut done = 0;
    for (ls, _) in sets {
        // 費用が正の文字 (負の列の文字は 1 − x なので、費用 −c が正のもの)
        let t: Vec<(usize, bool, f64)> = ls.iter().filter(|l| q.col_lo[l.0] < q.col_up[l.0]).map(|&(j, p)| (j, p, if p { o.c[j] } else { -o.c[j] })).filter(|e| e.2 > 0.0).collect();
        if t.len() < 2 || !t.iter().all(|e| e.2.fract() == 0.0 && e.2 < 1e9) {
            continue;
        }
        let g = t.iter().fold(0.0, |a, e| gcd(e.2, a));
        let y = q.n;
        // y − Σ (c/g) l = 0。負の文字は l = 1 − x
        let mut row: Vec<(usize, f64)> = vec![(y, 1.0)];
        let (mut rhs, mut top) = (0.0, 0.0f64);
        for &(j, p, c) in &t {
            row.push((j, if p { -c / g } else { c / g }));
            if !p {
                rhs += c / g;
                o.base += o.c[j];
            }
            top = top.max(c / g);
            o.c[j] = 0.0;
        }
        push_row(q, row, rhs, 0.0, top);
        o.c.push(g);
        done += 1;
    }
    done
}

/// 問題の後ろに整数列 1 本 (境界 `lo`..`up`、番号は `q.n`) と等式の行 `row = rhs` を足す (`row` はその列の項を含む)
fn push_row(q: &mut MipProblem, row: Vec<(usize, f64)>, rhs: f64, lo: f64, up: f64) {
    add_col(q, lo, up);
    add_row(q, row, rhs, rhs);
}

/// 問題の後ろに整数列 1 本 (境界 `lo`..`up`、番号は足す前の `q.n`) を足す
fn add_col(q: &mut MipProblem, lo: f64, up: f64) {
    q.col_lo.push(lo);
    q.col_up.push(up);
    q.cost.push(0.0);
    q.is_int.push(true);
    q.cols.push(Vec::new());
    (q.n, q.nint) = (q.n + 1, q.nint + 1);
    // 列の数・行で決まる覚え書きは捨てる
    q.pre = None;
    q.col_tags = None;
}

/// 問題の後ろに行 `lo ≤ row ≤ up` を足す
fn add_row(q: &mut MipProblem, mut row: Vec<(usize, f64)>, lo: f64, up: f64) {
    row.sort_by_key(|e| e.0);
    for &(j, c) in &row {
        q.cols[j].push((q.m, c));
    }
    q.nnz += row.len();
    q.rows.push(row);
    q.row_lo.push(lo);
    q.row_up.push(up);
    q.m += 1;
    q.pre = None;
    q.col_tags = None;
}

/// 境界の中で目的の値が動ける幅 (丸めの余裕つき)。解があれば、付け直しで出発の下界が上がるのはこの幅まで
fn spread(q: &MipProblem, o: &Obj) -> f64 {
    (0..q.n).filter(|&j| o.c[j] != 0.0 && q.col_lo[j] < q.col_up[j]).map(|j| o.c[j].abs() * (q.col_up[j] - q.col_lo[j])).sum::<f64>() * (1.0 + 1e-6)
}

/// 「ちょうど 1 つ」「高々 1 つ」の行で目的を付け直し、出発の下界 (項の下限の和) を上げる (CP-SAT の PresolveObjectiveWithAtMostOne に当たる)。
/// 行の文字 l (係数が正の 0-1 列は x、負の列は 1 − x) の費用を c_l とすると、
/// - ちょうど 1 つ: Σ c_l l = δ + Σ (c_l − δ) l。δ = min c_l で、出発の下界は Σ min(c_l, 0) から min c_l に上がる。
/// - 高々 1 つ: c_l < 0 の文字だけを取り、余り s = 1 − Σ l (0-1 の新しい列) を足せば「ちょうど 1 つ」になる。
/// どちらも等式の書き換えなので、目的値は変わらない。行の長い順に回し、1 回りの上がりが平均以下になったら終わる
/// (解のない問題では上がりに限りがなく、毎回り同じだけ上がり続けることがある。目的の動ける幅 ([`spread`]) を越えても終わる)
fn shift(q: &mut MipProblem, o: &mut Obj, wide: Wide) -> (usize, usize) {
    let m0 = q.m;
    // (文字の列, 正か), ちょうどか
    let mut sets: Vec<(Vec<(usize, bool)>, bool)> = Vec::new();
    for i in 0..m0 {
        let r = &q.rows[i];
        let a = r.first().map_or(0.0, |e| e.1.abs());
        if r.len() < 2 || a == 0.0 || !r.iter().all(|&(j, c)| c.abs() == a && q.is_int[j] && q.col_lo[j] >= 0.0 && q.col_up[j] <= 1.0) {
            continue;
        }
        let neg = r.iter().filter(|e| e.1 < 0.0).count() as f64;
        let k = r.len() as f64;
        // Σ l = (行の値) / a + 負の数。向きを裏返した行 (Σ (1 − l) = k − Σ l) も見る
        let (lo, up) = (q.row_lo[i] / a + neg, q.row_up[i] / a + neg);
        let near = |v: f64, t: f64| (v - t).abs() <= 1e-9;
        if near(up, 1.0) {
            sets.push((r.iter().map(|e| (e.0, e.1 > 0.0)).collect(), near(lo, 1.0)));
        } else if near(k - lo, 1.0) {
            sets.push((r.iter().map(|e| (e.0, e.1 < 0.0)).collect(), near(k - up, 1.0)));
        }
    }
    sets.sort_by_key(|e| std::cmp::Reverse(e.0.len()));
    let (mut total, mut pass) = (0.0f64, 0.0f64);
    let range = spread(q, o);
    loop {
        let mut gain = 0.0;
        for (ls, exact) in &sets {
            let cl = |o: &Obj, l: &(usize, bool)| if l.1 { o.c[l.0] } else { -o.c[l.0] };
            // 固定された列: 1 の文字があれば行は用済み、0 の文字は外す
            let val = |l: &(usize, bool)| (q.col_lo[l.0] == q.col_up[l.0]).then(|| (q.col_lo[l.0] > 0.5) == l.1);
            if ls.iter().any(|l| val(l) == Some(true)) {
                continue;
            }
            let mut t: Vec<(usize, bool)> = ls.iter().filter(|l| val(l).is_none() && (*exact || cl(o, l) < 0.0)).copied().collect();
            if t.len() < 2 {
                continue;
            }
            let d = t.iter().map(|l| cl(o, l)).fold(f64::INFINITY, f64::min);
            let g = d - t.iter().map(|l| cl(o, l).min(0.0)).sum::<f64>();
            if g <= EPS * d.abs() {
                continue;
            }
            let mut neg = t.iter().filter(|l| !l.1).count() as f64;
            if !*exact {
                let s = q.n;
                let mut row: Vec<(usize, f64)> = t.iter().map(|&(j, p)| (j, if p { 1.0 } else { -1.0 })).collect();
                row.push((s, 1.0));
                push_row(q, row, 1.0 - neg, 0.0, 1.0);
                o.c.push(0.0);
                t.push((s, true));
            }
            for &(j, p) in &t {
                let old = o.c[j];
                let c = if p { old - d } else { old + d };
                o.mag += mag_of(&[old, d]);
                o.c[j] = if c.abs() <= 1e-12 * old.abs().max(d.abs()) { 0.0 } else { c };
            }
            neg = 1.0 - neg;
            o.base += d * neg;
            o.mag += mag_of(&[d * neg]);
            gain += g;
        }
        total += gain;
        pass += 1.0;
        if gain <= 0.0 || pass > 1.0 && gain <= total / pass || total > range {
            if wide != Wide::Off {
                row_shift(q, o, m0, wide);
            }
            let ns = q.m - m0;
            return (ns, group(q, o, &sets));
        }
    }
}

/// [`row_shift`] の範囲
#[derive(Clone, Copy, PartialEq)]
enum Wide {
    Off,
    /// 文字 `r`: 目的にある列 (と固定された列) だけの行
    Obj,
    /// 文字 `R`: どの行でも (目的にない列の項が増えうる)
    All,
}

/// 係数・境界が一般の行の倍数で目的を付け直す ([`shift`] の一般の形)。行 `Σ aⱼ xⱼ = b` の t 倍を引いて b t を定数に足しても、実行可能解の目的値は
/// 変わらない。出発の下界 `L(t) = b t + Σ min (cⱼ − t aⱼ) xⱼ` (各項を都合のよい端に置いた和) は t の凹な折れ線で、折れ点は cⱼ / aⱼ なので、
/// 傾きが正の間だけ折れ点を順にたどれば最大が求まる。平らなら、0 になる項の多い折れ点を選ぶ。L が上がらない行は使わない。
/// 不等式は t の符号の合う側だけで、余り `s = Σ aⱼ xⱼ − b ≥ 0` を費用 t の整数列に足して等式の書き換えにする。余りが整数にならない・上限が
/// 無限なら足さずに落とす (目的は元より弱くなる: `exact` を偽にする)。1 回りの上がりが平均以下になったら終わる。
/// 返すのは (使った回数, 足した余りの列, 出発の下界の上がり)
fn row_shift(q: &mut MipProblem, o: &mut Obj, m0: usize, wide: Wide) -> (usize, usize, f64) {
    let in_obj: Vec<bool> = (0..q.n).map(|j| o.c[j] != 0.0 || q.col_lo[j] == q.col_up[j]).collect();
    let frac = |c: &[f64]| c.iter().filter(|v| (**v - v.round()).abs() > 1e-9).count();
    let (terms0, frac0) = (o.c.iter().filter(|c| **c != 0.0).count(), frac(&o.c));
    let mut rows: Vec<usize> = (0..m0).filter(|&i| q.rows[i].len() >= 2 && (wide == Wide::All || q.rows[i].iter().all(|e| in_obj[e.0]))).collect();
    // 短い行から (長い行は 1 回の上がりで多くの項の費用を使う)
    rows.sort_by_key(|&i| q.rows[i].len());
    let near_int = |v: f64| (v - v.round()).abs() <= 1e-9 && v.abs() < 1e9;
    let (mut total, mut pass, mut used, mut slacks) = (0.0f64, 0.0f64, 0usize, 0usize);
    let range = spread(q, o);
    let mut brk: Vec<(f64, f64)> = Vec::new();
    // 同じ行をまた使うのは、その手間の合計が非零の数までのとき ([`expand`] と同じ)。解のない問題では上がりに限りがない
    let (mut seen, mut again, room) = (vec![false; rows.len()], 0usize, q.nnz);
    loop {
        let mut gain = 0.0;
        for k in 0..rows.len() {
            let i = rows[k];
            if seen[k] && again + q.rows[i].len() > room {
                continue;
            }
            let eq = q.row_lo[i] == q.row_up[i];
            // dir = 1: 行 ≥ 下限 (t > 0)、dir = −1: 行を裏返して ≥ −上限
            let mut best: Option<(f64, f64, f64)> = None;
            for dir in [1.0, -1.0] {
                let b = dir * if dir > 0.0 { q.row_lo[i] } else { q.row_up[i] };
                if !b.is_finite() {
                    continue;
                }
                let mut slope = b;
                let mut size = b.abs();
                brk.clear();
                for &(j, a) in &q.rows[i] {
                    let (a, c, l, u) = (dir * a, o.c[j], q.col_lo[j], q.col_up[j]);
                    if a == 0.0 {
                        continue;
                    }
                    // t = 0+ で c − t a が正なら下限、負なら上限
                    let at_lo = c > 0.0 || (c == 0.0 && a < 0.0);
                    let x = if at_lo { l } else { u };
                    slope -= a * x;
                    size += (a * x).abs();
                    if l < u && c / a > 0.0 {
                        brk.push((c / a, a.abs() * (u - l)));
                    }
                }
                // どちらの端も丸めの程度の傾きは 0 とみなす
                if !(slope.is_finite() && slope > 1e-9 * size.max(1.0)) {
                    continue;
                }
                brk.sort_by(|a, b| a.0.total_cmp(&b.0));
                let (mut g, mut t, mut k) = (0.0, 0.0, 0);
                // (折れ点, その点までの上がり, 0 になる項)
                let mut pick: Option<(f64, f64, usize)> = None;
                while k < brk.len() {
                    let t1 = brk[k].0;
                    g += slope * (t1 - t);
                    t = t1;
                    let k0 = k;
                    while k < brk.len() && brk[k].0 <= t1 * (1.0 + 1e-12) {
                        slope -= brk[k].1;
                        k += 1;
                    }
                    if pick.is_none_or(|p| g > p.1 * (1.0 + 1e-12) || k - k0 > p.2) {
                        pick = Some((t, g, k - k0));
                    }
                    if !(slope >= -1e-9 * size.max(1.0)) {
                        break;
                    }
                }
                // 傾きが最後まで正なら行は満たせない (探索役が見つける) ので触らない
                if !(slope <= 1e-9 * size.max(1.0)) {
                    continue;
                }
                if let Some((t, g, _)) = pick.filter(|p| best.is_none_or(|b| p.1 > b.1)) {
                    best = Some((dir * t, g, b));
                }
            }
            let Some((t, g, b)) = best else { continue };
            // 丸めの余裕 (下の mag の足し分) を越える上がりだけ
            let cost: f64 = q.rows[i].iter().map(|&(j, a)| mag_of(&[o.c[j], t * a]) * (1.0 + q.col_lo[j].abs().max(q.col_up[j].abs()).min(1e15))).sum::<f64>() + mag_of(&[t * b]);
            if !(g > EPS * cost && t.is_finite()) {
                continue;
            }
            if !eq {
                // 余りの列: 係数を 1 つの係数の大きさで割った形も見て、全部整数なら整数列
                let dir = t.signum();
                let unit = q.rows[i].iter().map(|e| e.1.abs()).filter(|a| *a > 0.0).fold(f64::INFINITY, f64::min);
                let ints = |u: f64| near_int(b / u) && q.rows[i].iter().all(|e| q.is_int[e.0] && near_int(e.1 / u));
                let top = q.rows[i].iter().map(|&(j, a)| (dir * a * q.col_lo[j]).max(dir * a * q.col_up[j])).sum::<f64>() - b;
                match [1.0, unit].into_iter().find(|&u| ints(u)).filter(|&u| top.is_finite() && top / u < 1e9) {
                    Some(u) => {
                        // Σ (dir aⱼ / u) xⱼ − s = b / u
                        let s = q.n;
                        let mut row: Vec<(usize, f64)> = q.rows[i].iter().map(|&(j, a)| (j, (dir * a / u).round())).collect();
                        row.push((s, -1.0));
                        push_row(q, row, (b / u).round(), 0.0, (top / u).round().max(0.0));
                        o.c.push(t.abs() * u);
                        // 次からは余りの列を含む等式の方を使う (同じ行に余りの列を何本も足さない)
                        rows[k] = q.m - 1;
                        slacks += 1;
                    }
                    None => o.exact = false,
                }
            }
            for &(j, a) in &q.rows[i] {
                let old = o.c[j];
                let c = old - t * a;
                o.c[j] = if c.abs() <= 1e-12 * old.abs().max((t * a).abs()) { 0.0 } else { c };
            }
            o.base += t.abs() * b;
            o.mag += cost;
            if std::mem::replace(&mut seen[k], true) {
                again += q.rows[i].len();
            }
            gain += g;
            used += 1;
        }
        total += gain;
        pass += 1.0;
        if gain <= 0.0 || pass > 1.0 && gain <= total / pass || total > range {
            if has('v') {
                eprintln!(
                    "MIP: CORE2: row shift: {} of {m0} rows considered, {used} used, {slacks} surplus columns, start bound +{total:.6e}, terms {terms0} -> {}, non-integer costs {frac0} -> {}, exact {}",
                    rows.len(),
                    o.c.iter().filter(|c| **c != 0.0).count(),
                    frac(&o.c),
                    o.exact
                );
            }
            return (used, slacks, total);
        }
    }
}

/// 項 (目的の整数列の項か、core の違反の和の新しい列)
#[derive(Clone, Debug)]
struct Term {
    col: usize,
    /// 向き: 真なら仮定は `x ≤ a` (重みは x が大きいほど損)、偽なら `x ≥ a`
    up: bool,
    a: f64,
    w: f64,
}

impl Term {
    fn lit(&self) -> Lit {
        (self.col, self.up, self.a)
    }
    /// 違反が `k` 以下という仮定
    fn lit_k(&self, k: f64) -> Lit {
        (self.col, self.up, if self.up { self.a + k } else { self.a - k })
    }
}

/// 核から作った、元の列の行 `row ≥ lo` ([`Core2::cuts`])
pub(crate) struct CutRow {
    pub row: Vec<(usize, f64)>,
    pub lo: f64,
    /// 弱めずに書けたか
    pub exact: bool,
    /// 打ち切り値に頼るか (今の打ち切り値の間だけ正しい)
    pub dep: bool,
}

#[derive(Debug, Default, Clone, Copy)]
pub(crate) struct Stats {
    pub calls: u64,
    pub units: u64,
    pub cores: u64,
    pub core_len: u64,
    pub lifts: u64,
    pub sats: u64,
    pub budgets: u64,
    pub conflicts: u64,
    pub rebuilds: u64,
    /// 文字 `h`: 重い層へ戻った回数
    pub backs: u64,
}

pub(crate) struct Core2 {
    q: MipProblem,
    n0: usize,
    /// 元の問題の目的の定数項
    off: f64,
    /// 違反を z + r に分けたときの z の列 (r は次の番号)
    zcols: Vec<usize>,
    /// 診断 `l`: 足した列ごとの、最後に見た大域の下限と、その時に頼っていた打ち切り値
    dep_of: Vec<(f64, f64)>,
    eng: Engine,
    terms: Vec<Term>,
    /// 不変式の LB (定数項込み、余裕を引く前)
    lb: f64,
    /// 頼った打ち切り値の最小 (定数項込み)
    dep: f64,
    /// 丸めの余裕に使う、足した数の絶対値の和
    mag: f64,
    exact: bool,
    tau: f64,
    /// 今の巡で見つけた core: (列, 向き) の並び、核を取ったときの Σ σa、重みの最小 w。重みは核を取った時点で引いてあるので、後で項の下限が
    /// 上がっても二重に数えない (新しい列 s = Σσx − Σσa は核を取ったときの下限から測る)
    round: Vec<(Vec<Lit>, f64)>,
    /// 探索役の根の境界の写し
    glo: Vec<f64>,
    gup: Vec<f64>,
    in_core: Vec<bool>,
    done: bool,
    /// 1 回の区切り (再スタートの数)。一番下の層まで行き詰まるたびに倍にする
    span: u64,
    /// 置いた目的の行の U と、置いてあるか (q の最後の行)
    row_u: f64,
    obj_row: bool,
    /// 前に解が出たときの打ち切り値 (同じ値のまま解が続けば、受け手が解を断っている)
    sat_at: f64,
    /// 文字 `h`: 重い層へ戻るか、使った手間と LB の記録、行き詰まった層 (閾値, 試した区切り, その手間)、戻っている間は (元の閾値, 層の番号)、最後に層を下りたか戻り終えた時の手間
    heavy: bool,
    work: f64,
    hist: Hist,
    stall: Vec<(f64, u64, f64)>,
    back: Option<(f64, usize)>,
    back_at: f64,
    /// 文字 `h`: この回で層を下りたか、戻った層を終えた (回の手間を足した後に `back_at` を置く)
    moved: bool,
    pub st: Stats,
}

/// 1 回の [`Core2::step`] の後の様子
#[derive(Debug, Clone, Copy, PartialEq)]
pub(crate) enum Step {
    /// 続けられる
    More,
    /// 手間の予算・期限・合図で止まった
    Stopped,
    /// 終わった (打ち切り値より良い解はないか、これ以上できない)
    Done,
}

/// 止める条件 (手間の予算は、この呼び出しの始めの [`crate::ticks::total`] から)
pub(crate) struct Limits<'a> {
    pub ticks: f64,
    pub deadline: Option<Instant>,
    pub stop: Option<&'a std::sync::atomic::AtomicBool>,
    pub max_len: usize,
}

impl Core2 {
    /// `dom` は根の定義域 (伝播済み)。展開しても仮定にする項が 2 つ未満なら作らない (CP-SAT と同じ条件)
    pub(crate) fn new(p: &MipProblem, dom: &Domain, phase: Vec<f64>) -> Option<Self> {
        Self::new_with(p, dom, phase, None)
    }

    /// `rc` があれば、目的を「どの実行可能解でも元の目的以下」の別の式 `Σ dⱼ xⱼ + 定数` (LP の被約費用) に替えて作る (診断 `l`、[`super::solver::corecut`])。
    /// 整数とみなす列は元の目的で決める: 元の問題の最適解の 1 つがその列で整数で、その解の新しい目的値は最適値以下なので、下界は正しい
    pub(crate) fn new_with(p: &MipProblem, dom: &Domain, phase: Vec<f64>, rc: Option<(&[f64], f64)>) -> Option<Self> {
        Self::build(p, dom, phase, rc, if has('R') { Wide::All } else if has('r') { Wide::Obj } else { Wide::Off })
    }

    fn build(p: &MipProblem, dom: &Domain, mut phase: Vec<f64>, rc: Option<(&[f64], f64)>, wide: Wide) -> Option<Self> {
        let mut q = p.clone();
        q.is_int = implied_ints(p);
        if let Some((d, off)) = rc {
            q.cost = d.to_vec();
            q.offset = off;
        }
        q.nint = q.is_int.iter().filter(|b| **b).count();
        (q.col_lo, q.col_up) = (dom.lo.clone(), dom.up.clone());
        if q.nint > p.nint {
            // 列の種類が変わったので、行から作った覚え書きは作り直させる
            q.pre = None;
            for j in 0..p.n {
                if q.is_int[j] && !p.is_int[j] {
                    (q.col_lo[j], q.col_up[j]) = ((q.col_lo[j] - 1e-6).ceil(), (q.col_up[j] + 1e-6).floor());
                }
            }
        }
        let mut o = expand(&q, &q.col_lo, &q.col_up);
        if rc.is_some() && o.n_exp > 0 {
            // 替えた目的の始めの下界は LP の値。展開で、列そのものの境界から来た分が落ちるなら展開しない (traininstance2 で 1104 → 0 に落ちた)
            let start = |c: &[f64], b: f64| b + (0..p.n).filter(|&j| c[j] != 0.0).map(|j| c[j] * if c[j] > 0.0 { q.col_lo[j] } else { q.col_up[j] }).sum::<f64>();
            let a = start(&q.cost, q.offset);
            if !(start(&o.c, o.base) >= a - 1e-9 * a.abs().max(1.0)) {
                o = Obj { c: q.cost.clone(), base: q.offset, exact: true, n_exp: 0, mag: mag_of(&[q.offset]) };
            }
        }
        let nexp = (0..p.n).filter(|&j| o.c[j] != 0.0).count();
        let (ns, ng) = shift(&mut q, &mut o, wide);
        if crate::mip::core2::has('v') {
            let cnt = |f: &dyn Fn(usize) -> bool| (0..p.n).filter(|&j| p.cost[j] != 0.0 && f(j)).count();
            eprintln!(
                "MIP: CORE2: build: objective {} ({} integer, {} made integer), expanded {} columns to {} terms, {} rows added by the shift, {} groups, exact {}",
                cnt(&|_| true),
                cnt(&|j| p.is_int[j]),
                cnt(&|j| q.is_int[j] && !p.is_int[j]),
                o.n_exp,
                nexp,
                ns,
                ng,
                o.exact
            );
            // 整数とみなせなかった目的の列の例: 境界と行
            for j in (0..p.n).filter(|&j| p.cost[j] != 0.0 && !q.is_int[j]).take(2) {
                eprintln!("MIP: CORE2:   continuous column {j}: cost {} bounds [{}, {}]", p.cost[j], p.col_lo[j], p.col_up[j]);
                for &(i, a) in p.cols[j].iter().take(4) {
                    eprintln!("MIP: CORE2:     row {i}: coef {a} in [{}, {}], {} entries, {} continuous: {:?}", p.row_lo[i], p.row_up[i], p.rows[i].len(), p.rows[i].iter().filter(|e| !p.is_int[e.0]).count(), &p.rows[i][..p.rows[i].len().min(6)]);
                }
            }
        }
        phase.resize(q.n, 0.0);
        let mut dom = Domain::new(&q);
        if !dom.propagate(&q) {
            return None;
        }
        dom.commit_root();
        // 替えた目的は元の目的より弱いので、元の目的の行も見る
        let (mut lb, mut mag, mut exact) = (o.base, o.mag, o.exact && rc.is_none());
        let mut terms = Vec::new();
        for j in 0..q.n {
            let c = o.c[j];
            if c == 0.0 {
                continue;
            }
            let b = if c > 0.0 { dom.lo[j] } else { dom.up[j] };
            if !b.is_finite() {
                return None;
            }
            lb += c * b;
            mag += mag_of(&[c, b, c * b]);
            if dom.lo[j] < dom.up[j] {
                if q.is_int[j] {
                    terms.push(Term { col: j, up: c > 0.0, a: b, w: c.abs() });
                    phase[j] = b;
                } else {
                    // 仮定にしない連続列の項: 境界で LB に数えるだけなので、目的の行は元の目的より弱い
                    exact = false;
                }
            }
        }
        if terms.len() < 2 || !lb.is_finite() {
            return None;
        }
        let mut eng = Engine::new(&q, &dom, phase, true);
        eng.set_dec_cut(true);
        let nt = terms.len();
        let mut r = Core2 {
            q,
            n0: p.n,
            off: p.offset,
            zcols: Vec::new(),
            dep_of: Vec::new(),
            eng,
            terms,
            lb,
            dep: f64::INFINITY,
            mag,
            exact,
            tau: 0.0,
            round: Vec::new(),
            glo: dom.lo.clone(),
            gup: dom.up.clone(),
            in_core: vec![false; nt],
            done: false,
            span: 1,
            row_u: f64::INFINITY,
            obj_row: false,
            sat_at: f64::NAN,
            heavy: has('h'),
            work: 0.0,
            hist: Hist::default(),
            stall: Vec::new(),
            back: None,
            back_at: 0.0,
            moved: false,
            st: Stats::default(),
        };
        r.top_tau();
        Some(r)
    }

    pub(crate) fn n0(&self) -> usize {
        self.n0
    }

    /// 示せる下界 (定数項込み): 丸めの余裕を引いた LB と、頼った打ち切り値の小さい方
    pub(crate) fn bound(&self) -> f64 {
        (self.lb - EPS * self.mag).min(self.dep)
    }

    pub(crate) fn upper(&self, host: &dyn Host) -> f64 {
        host.limit() + self.off
    }

    /// 暫定解の値を好む値にする (目的の項は仮定の値を好むまま)
    pub(crate) fn set_phase(&mut self, x: &[f64]) {
        let q = &self.q;
        let mut x = x.to_vec();
        x.extend_from_slice(&self.glo[x.len()..]);
        self.eng.set_phase(q, &x);
    }

    /// 目的の行 `Σ w σ x ≤ U − LB + Σ w σ a` を問題 q の最後の行に置く (活動度が差分で更新され、仮定を置くたびに全部の項を読み直さない)。
    /// 巡の途中で LB・重みが変わっても前の行は正しい (弱いだけ) ので、置き直すのは巡の終わりと、打ち切り値 U が変わったときだけ
    fn push_obj_row(&mut self, u: f64) {
        self.row_u = u;
        if !u.is_finite() || self.terms.is_empty() {
            return;
        }
        let mut rhs = u - self.lb;
        let mut mag = self.mag + mag_of(&[u, self.lb]);
        let mut row: Vec<(usize, f64)> = Vec::with_capacity(self.terms.len());
        for t in &self.terms {
            let c = if t.up { t.w } else { -t.w };
            row.push((t.col, c));
            rhs += c * t.a;
            mag += mag_of(&[c, t.a, c * t.a]);
        }
        let q = &mut self.q;
        let i = q.m;
        row.sort_by_key(|e| e.0);
        for &(j, c) in &row {
            q.cols[j].push((i, c));
        }
        q.nnz += row.len();
        q.rows.push(row);
        q.row_lo.push(f64::NEG_INFINITY);
        q.row_up.push(rhs + EPS * mag);
        q.m += 1;
        q.pre = None;
        self.obj_row = true;
    }

    /// 最後の行に置いた目的の行を外す
    fn pop_obj_row(&mut self) {
        if !std::mem::take(&mut self.obj_row) {
            return;
        }
        let q = &mut self.q;
        let row = q.rows.pop().unwrap();
        for &(j, _) in &row {
            // その行は列の表でも最後の項
            q.cols[j].pop();
        }
        q.nnz -= row.len();
        q.row_lo.pop();
        q.row_up.pop();
        q.m -= 1;
        q.pre = None;
    }

    /// 問題 q を変えた後: 探索役の写しを作り直し、項の下限を取り込む
    fn reload(&mut self) {
        self.st.rebuilds += 1;
        if !self.eng.extend(&self.q) {
            if !(super::lcgprimal::taint_guard() && self.eng.is_tainted()) {
                self.dep = self.dep.min(self.row_u);
                self.close();
            }
            // 確かめられない葉に頼って閉じたなら下界は言えない。写しも閉じているので、ここで役を終える
            self.done = true;
        } else {
            self.pull_bounds();
        }
    }

    /// 仮定 `assum` で 1 回解く。tainted な探索役の核は捨てる。打ち切り値に頼った分を `dep` に入れる
    fn solve(&mut self, host: &mut dyn Host, obj: &[(usize, f64)], assum: &[Lit], restarts: u64, ticks: f64, lim: &Limits) -> Under {
        let u = self.upper(host);
        // 置いた行が元の目的の制約と (許容の中で) 同じなら、元の目的の行を二重に見ない
        let obj: &[(usize, f64)] = if self.exact && EPS * self.mag <= 1e-6 && (self.obj_row || !u.is_finite()) { &[] } else { obj };
        let prm = Params { budget_ticks: ticks, deadline: lim.deadline, max_len: lim.max_len, obj, phase: Vec::new(), stop: lim.stop, max_restarts: restarts };
        let (r, eo) = self.eng.solve_under(&self.q, None, &prm, host, assum);
        self.st.calls += 1;
        self.st.conflicts += eo.conflicts;
        let r = super::lcgprimal::untaint(r, super::lcgprimal::taint_guard() && self.eng.is_tainted());
        if let Under::Unsat { cutoff, .. } = &r {
            // 行も学んだ節も、これまでに使った打ち切り値 (締まるだけ) に頼りうる
            if u.is_finite() || cutoff.is_some() {
                self.dep = self.dep.min(u).min(cutoff.map_or(f64::INFINITY, |c| c + self.off));
            }
        }
        r
    }

    /// 仮定なしで閉じた: 打ち切り値より良い解はない
    fn close(&mut self) {
        self.lb = f64::INFINITY;
        self.done = true;
    }

    /// 項の下限 (仮定の値) を大域の境界に合わせて上げ、増えた分を LB に足す
    fn pull_bounds(&mut self) {
        (self.glo, self.gup) = self.eng.root_bounds();
        for t in &mut self.terms {
            let v = if t.up { self.glo[t.col] - t.a } else { t.a - self.gup[t.col] };
            if v > 0.0 {
                self.lb += t.w * v;
                self.mag += mag_of(&[t.w, v]);
                t.a = if t.up { self.glo[t.col] } else { self.gup[t.col] };
            }
        }
    }

    /// 項 `i` の違反が `k` 以下になれないと示した: 大域の境界を締め、伝播で締まったほかの項も取り込む
    fn raise(&mut self, i: usize, k: f64) {
        let (j, up, v) = self.terms[i].lit_k(k);
        self.st.units += 1;
        let l = if up { (j, false, v + 1.0) } else { (j, true, v - 1.0) };
        if self.eng.tighten_root(&self.q, &[l]) {
            self.pull_bounds();
        } else {
            if !(super::lcgprimal::taint_guard() && self.eng.is_tainted()) {
                self.close();
            }
            self.done = true;
        }
    }

    /// 項 `i` の下限を、「違反 ≤ k」の仮定を倍々の k で試して上げる。1 回の試しの手間は `t` まで。上がらなくなったら幅を半分にし、0 で終わる
    fn lift(&mut self, host: &mut dyn Host, obj: &[(usize, f64)], i: usize, t: f64, lim: &Limits, used: &dyn Fn() -> f64) {
        let mut k = 1.0f64;
        let mut grow = true;
        while !self.done && k >= 1.0 && used() < lim.ticks {
            let tm = &self.terms[i];
            let (l, h) = (self.glo[tm.col], self.gup[tm.col]);
            let room = if tm.up { h - tm.a } else { tm.a - l };
            if room <= 0.0 {
                return;
            }
            // 違反 ≤ k − 1 (k = 1 なら今の下限のまま)。幅を越える試しは何も言わないので幅まで
            let kk = k.min(room);
            let a = self.terms[i].lit_k(kk - 1.0);
            self.st.lifts += 1;
            match self.solve(host, obj, &[a], u64::MAX, t.min(lim.ticks - used()).max(0.0), lim) {
                Under::Unsat { core, .. } if core.is_empty() => self.close(),
                Under::Unsat { .. } => {
                    self.raise(i, kk - 1.0);
                    k = if grow { k * 2.0 } else { (k / 2.0).floor() };
                }
                r => {
                    if matches!(r, Under::Sat(_)) {
                        self.st.sats += 1;
                    }
                    grow = false;
                    k = (k / 2.0).floor();
                }
            }
        }
    }

    /// 核の文字を今の巡の仮定の項に戻す
    fn core_terms(&self, core: &[Lit]) -> Vec<usize> {
        let mut m: crate::fixhash::HashMap<(usize, bool, u64), usize> = Default::default();
        for (i, t) in self.terms.iter().enumerate() {
            if !self.in_core[i] {
                let l = t.lit();
                m.insert((l.0, l.1, l.2.to_bits()), i);
            }
        }
        let mut v: Vec<usize> = core.iter().filter_map(|l| m.get(&(l.0, l.1, l.2.to_bits())).copied()).collect();
        v.sort_unstable();
        v.dedup();
        v
    }

    /// 巡の終わり: core ごとに新しい列 s (違反の和、s ≥ 1) と行を足し、重みを付け直す。新しい和の項の番号を返す
    fn end_round(&mut self, u: f64) -> std::ops::Range<usize> {
        self.in_core.iter_mut().for_each(|b| *b = false);
        if self.round.is_empty() {
            return 0..0;
        }
        self.pop_obj_row();
        let q = &mut self.q;
        // 根の境界 (打ち切り値に頼る。`dep` に入れてある) を問題の境界にして、列と行を後ろに足す (行・列の表は写さずに足す)
        (q.col_lo, q.col_up) = self.eng.root_bounds();
        let mut new_terms = Vec::new();
        let mut rest = Vec::new();
        for (ls, w) in std::mem::take(&mut self.round) {
            // s = 核の項のうち違反が 1 以上のものの数。違反 v が 2 以上になりうる項は v = z + r (z = 1 か 0、r ≥ 1 なら z = 1) に分けて、
            // 和には z だけを入れ、残り r は同じ重みの別の項にする (OLL の決まり)。v のまま足すと、核を取るたびに項が 1 つの和にまとまり、
            // 互いに素な核が取れなくなる (splice1k1 は核 450 個で項が 1 つになっていた)
            let (mut row, mut rhs, mut hi) = (Vec::with_capacity(ls.len() + 1), 0.0, 0.0);
            for (j, up, a) in ls {
                let sg = if up { 1.0 } else { -1.0 };
                let h = if up { q.col_up[j] - a } else { a - q.col_lo[j] };
                if h > 1.0 && h.is_finite() {
                    let z = q.n;
                    self.zcols.push(z);
                    add_col(q, 0.0, 1.0);
                    add_col(q, 0.0, h - 1.0);
                    add_row(q, vec![(j, sg), (z, -1.0), (z + 1, -1.0)], sg * a, sg * a);
                    add_row(q, vec![(z, -(h - 1.0)), (z + 1, 1.0)], f64::NEG_INFINITY, 0.0);
                    rest.push(Term { col: z + 1, up: true, a: 0.0, w });
                    row.push((z, 1.0));
                    hi += 1.0;
                } else {
                    row.push((j, sg));
                    rhs += sg * a;
                    hi += h;
                }
            }
            let s = q.n;
            row.push((s, -1.0));
            push_row(q, row, rhs, 1.0, hi.max(1.0));
            new_terms.push(Term { col: s, up: true, a: 1.0, w });
        }
        let ns = new_terms.len();
        new_terms.append(&mut rest);
        let wmax = self.terms.iter().chain(&new_terms).map(|t| t.w).fold(0.0, f64::max);
        // 重みの引き算の残り (元の重みの丸めの程度) は 0 とみなして項を外す (違反は 0 以上なので下界は正しいまま。目的の行も弱くなるだけ)
        self.terms.retain(|t| t.w > 1e-12 * wmax.max(1.0));
        let first = self.terms.len();
        self.terms.extend(new_terms);
        self.in_core = vec![false; self.terms.len()];
        self.push_obj_row(u);
        self.reload();
        first..first + ns
    }

    fn free(&self, t: &Term) -> bool {
        self.glo[t.col] < self.gup[t.col]
    }

    /// 重み `a` の層: `a` 以下で `a` の半分より大きい重みをまとめ、その最小を閾値にする (重みの種類が多い問題で 1 種ずつ下りない)
    fn set_layer(&mut self, a: f64) {
        self.tau = self.terms.iter().filter(|t| t.w <= a && t.w > a / 2.0 && self.free(t)).map(|t| t.w).fold(a, f64::min);
    }

    /// 次の層へ下りる。無ければ偽
    fn lower_tau(&mut self) -> bool {
        let a = self.terms.iter().filter(|t| t.w < self.tau && t.w > 0.0 && self.free(t)).map(|t| t.w).fold(f64::NEG_INFINITY, f64::max);
        if a.is_finite() {
            self.set_layer(a);
        }
        a.is_finite()
    }

    fn top_tau(&mut self) {
        let m = self.terms.iter().filter(|t| self.free(t)).map(|t| t.w).fold(0.0, f64::max);
        self.set_layer(m);
    }

    /// 木の学んだ節 (大域的に正しいもの。学んだ時の打ち切り値に頼りうる) を探索役に足す。列の番号は元の問題と同じ
    pub(crate) fn import(&mut self, cl: &[Vec<Lit>], limit: f64) -> usize {
        let k = self.eng.import_clauses(&self.q, cl);
        if k > 0 {
            self.dep = self.dep.min(limit);
        }
        k
    }

    /// 文字 `h`: 行き詰まった重い層のうち、戻って試し直すもの。軽い層の核は 1 個の上がりが小さいが尽きないので、下りたままだと重い項がいくつ要るかの
    /// 証明に戻らない (puriri: 重み約 1 万の項が 7 つ要るのに、並びによって 4〜6 つで止まる)。「層の重み ÷ 次の試しの手間 (前の倍)」が、
    /// 今の下界の伸びの速さ (使った手間の後ろ半分) を越える層のうち一番のもの。層を下りてから・前に戻ってから、前の試しと同じ手間を今の層に使うまでは戻らない
    fn heavier(&self) -> Option<usize> {
        let rate = self.hist.forecast(self.work, 0.0).1;
        let v = |e: &(f64, u64, f64)| e.0 / (2.0 * e.2).max(1.0);
        let ok = |e: &(f64, u64, f64)| e.0 > self.tau && self.work - self.back_at >= e.2 && v(e) > rate;
        (0..self.stall.len()).filter(|&i| ok(&self.stall[i])).max_by(|&a, &b| v(&self.stall[a]).total_cmp(&v(&self.stall[b])))
    }

    /// 戻った層を終える。`cost` があれば行き詰まり (次は倍の区切り)、なければその層は解が出た・項がなくなったので外す
    fn leave(&mut self, cost: Option<f64>) {
        if let Some((tau, i)) = self.back.take() {
            match cost {
                Some(c) => self.stall[i] = (self.stall[i].0, self.stall[i].1.saturating_mul(2), c),
                None => {
                    self.stall.swap_remove(i);
                }
            }
            self.tau = tau;
            self.moved = true;
        }
    }

    /// core を 1 本取るか、層を 1 つ動かす。`obj` は元の問題の目的の項
    pub(crate) fn step(&mut self, host: &mut dyn Host, obj: &[(usize, f64)], lim: &Limits) -> Step {
        let k = crate::ticks::total();
        let s = self.step_in(host, obj, lim);
        self.spent(crate::ticks::total() - k);
        if self.heavy && self.lb.is_finite() {
            self.hist.note(self.work, self.lb);
        }
        s
    }

    /// 1 回の手間を足す。層を動かした回は、その回の手間まで含めた所から次の層の手間を数える (含めないと、行き詰まった試し自身の手間で
    /// [`Core2::heavier`] の待ちが満ち、軽い層を一度も試さずに重い層を倍々で繰り返す: rahue・splice1k1 の q1 で核 0 個)
    fn spent(&mut self, d: f64) {
        self.work += d;
        if std::mem::take(&mut self.moved) {
            self.back_at = self.work;
        }
    }

    fn step_in(&mut self, host: &mut dyn Host, obj: &[(usize, f64)], lim: &Limits) -> Step {
        if self.done {
            return Step::Done;
        }
        let t0 = crate::ticks::total();
        let used = move || crate::ticks::total() - t0;
        if self.eng.closed() {
            if !(super::lcgprimal::taint_guard() && self.eng.is_tainted()) {
                let u = self.upper(host);
                self.dep = self.dep.min(u);
                self.close();
            }
            self.done = true;
            return Step::Done;
        }
        if self.eng.is_tainted() {
            // 確かめられない葉を諦めた節に頼る探索役の核は使えない: 溜めを空にして、外した葉も探す範囲に戻す
            self.eng.reset_pool(&self.q, &[]);
        }
        let u = self.upper(host);
        if u != self.row_u && self.round.is_empty() {
            self.pop_obj_row();
            self.push_obj_row(u);
            self.reload();
            if self.done {
                return Step::Done;
            }
        }
        if self.heavy && self.back.is_none() && self.round.is_empty() {
            if let Some(i) = self.heavier() {
                self.back = Some((self.tau, i));
                self.tau = self.stall[i].0;
                self.st.backs += 1;
            }
        }
        let mut assum: Vec<(f64, Lit)> = (0..self.terms.len()).filter(|&i| !self.in_core[i] && self.terms[i].w >= self.tau && self.free(&self.terms[i])).map(|i| (self.terms[i].w, self.terms[i].lit())).collect();
        if assum.is_empty() {
            if !self.round.is_empty() {
                self.finish_round(host, obj, lim, &used);
            } else if self.back.is_some() {
                self.leave(None);
            } else if !self.lower_tau() {
                // 仮定にする項がない: 残るのは打ち切り値より良い解の探索だけで、下界の役の仕事は終わり
                self.top_tau();
                if self.tau <= 0.0 {
                    self.done = true;
                    return Step::Done;
                }
            }
            return Step::More;
        }
        // 重い項から置く (後の方の項ほど核に入りにくい)
        // 同じ重みでは新しい項 (核から作った和) を先に置く: 核が和の列を含み、短いまま続く (splice1k1 で 200 秒の下界が -1157 → -1046)
        assum.reverse();
        assum.sort_by(|a, b| b.0.total_cmp(&a.0));
        let assum: Vec<Lit> = assum.into_iter().map(|e| e.1).collect();
        let nc = self.st.conflicts;
        let span = self.back.map_or(self.span, |(_, i)| self.stall[i].1.saturating_mul(2));
        let r = self.solve(host, obj, &assum, span, lim.ticks, lim);
        let cost = used();
        let nc = self.st.conflicts - nc;
        match r {
            Under::Unsat { core, .. } if core.is_empty() => self.close(),
            Under::Unsat { mut core, .. } => {
                // 縮め: まず仮定を置いて伝播するだけの試し (自由な決定の前で止める) で縮める。手間に上限は置かず、どの文字を
                // 外しても伝播で矛盾しない所まで縮める (1 回の試しは再スタート 1 回まで)。見つけた手間・ほかの手間の累計で抑えると、長い核ほど
                // 縮め足りずに項を一度に使い切り、splice1k1 は核 440 個で行き詰まった。
                // 探して見つけた核 (衝突の数が核の長さより多い) だけは、見つけた手間に届くまで、探す試しもする
                let n0 = core.len();
                for search in [false, true] {
                    if search && nc <= core.len() as u64 {
                        break;
                    }
                    self.eng.set_assume_only(!search);
                    let end = self.minimize(host, obj, &mut core, if search { 2.0 * cost } else { f64::INFINITY }, search, lim, &used);
                    self.eng.set_assume_only(false);
                    if end {
                        self.close();
                        return Step::Done;
                    }
                }
                if has('v') {
                    eprintln!("MIP: CORE2: core {} -> {} (lb {:.6e}, terms {}, conflicts {}, found in {:.3e} ticks, minimized in {:.3e})", n0, core.len(), self.lb, assum.len(), self.st.conflicts, cost, used() - cost);
                }
                let ks = self.core_terms(&core);
                match ks.len() {
                    0 => {}
                    1 => {
                        self.raise(ks[0], 0.0);
                        if !self.done {
                            self.lift(host, obj, ks[0], cost, lim, &used);
                        }
                    }
                    n => {
                        let w = ks.iter().map(|&i| self.terms[i].w).fold(f64::INFINITY, f64::min);
                        let ls: Vec<Lit> = ks.iter().map(|&i| self.terms[i].lit()).collect();
                        for &i in &ks {
                            self.in_core[i] = true;
                            self.terms[i].w -= w;
                        }
                        self.lb += w;
                        self.mag += mag_of(&[w]) * (n + 1) as f64;
                        self.st.cores += 1;
                        self.st.core_len += n as u64;
                        self.round.push((ls, w));
                        // 巡は核が 1 割増えるごとに切る (少なくとも 16 個): 互いに素な核を取り尽くすまで待つと、和を使う短い核を取り損なう
                        if self.round.len() as u64 * 10 >= self.st.cores.max(160) {
                            self.finish_round(host, obj, lim, &used);
                        }
                    }
                }
            }
            Under::Sat(_) => {
                self.st.sats += 1;
                let u = self.upper(host);
                if !self.round.is_empty() {
                    self.finish_round(host, obj, lim, &used);
                } else if self.back.is_some() {
                    self.leave(None);
                } else if !self.lower_tau() {
                    // 一番下の層で解が出た。打ち切り値が締まったなら同じ仮定で続ける (次は矛盾して核が出るか、閉じる)。締まらないなら終わり
                    if self.sat_at == u {
                        self.done = true;
                        return Step::Done;
                    }
                    self.sat_at = u;
                }
            }
            Under::Budget | Under::Cube(_) => {
                self.st.budgets += 1;
                if used() >= lim.ticks || lim.deadline.is_some_and(|d| Instant::now() >= d) || lim.stop.is_some_and(|s| s.load(std::sync::atomic::Ordering::Relaxed)) {
                    return Step::Stopped;
                }
                if !self.round.is_empty() {
                    self.finish_round(host, obj, lim, &used);
                } else if self.back.is_some() {
                    self.leave(Some(cost));
                } else {
                    let tau = self.tau;
                    if self.lower_tau() {
                        let sp = self.stall.iter().filter(|e| e.0 == tau).map(|e| e.1).fold(self.span, u64::max);
                        self.stall.retain(|e| e.0 != tau);
                        self.stall.push((tau, sp, cost));
                        self.moved = true;
                        return Step::More;
                    }
                    self.span = self.span.saturating_mul(2);
                    self.top_tau();
                }
            }
        }
        if self.done {
            Step::Done
        } else {
            Step::More
        }
    }

    /// 核 `core` を、この手番の手間が `top` に届くまで縮める: 順を逆にして解き直し、小さくならなくなったら、半分・4 分の 1 … の塊を外して解き直す。
    /// `search` は自由に探す試し (塊を外した試しは矛盾しないことが多いので、残りの手間を塊の数で割って使う)。仮定なしで矛盾すれば `true`
    fn minimize(&mut self, host: &mut dyn Host, obj: &[(usize, f64)], core: &mut Vec<Lit>, top: f64, search: bool, lim: &Limits, used: &dyn Fn() -> f64) -> bool {
        let (mut at, mut chunk) = (0usize, 0usize);
        while core.len() > 1 && used() < top {
            let a: Vec<Lit> = if chunk == 0 { core.iter().rev().copied().collect() } else { core.iter().enumerate().filter(|(k, _)| *k < at || *k >= at + chunk).map(|e| *e.1).collect() };
            let left = (top - used()).min(lim.ticks - used()).max(0.0);
            let t = if chunk == 0 || !search { left } else { left * chunk as f64 / (core.len() - at) as f64 };
            match self.solve(host, obj, &a, if search { u64::MAX } else { 1 }, t, lim) {
                Under::Unsat { core: c, .. } if c.is_empty() => return true,
                Under::Unsat { core: c, .. } if c.len() < core.len() => *core = c,
                _ if chunk == 0 => chunk = core.len().div_ceil(2),
                _ => at += chunk,
            }
            if chunk > 0 && at >= core.len() {
                if chunk == 1 {
                    break;
                }
                (at, chunk) = (0, chunk.div_ceil(2));
            }
        }
        false
    }

    /// 巡を終え、新しい列の下限を上げる (試しの手間は、その巡の後の 1 回の伝播に見合う分 = 作り直しの手間まで)
    fn finish_round(&mut self, host: &mut dyn Host, obj: &[(usize, f64)], lim: &Limits, used: &dyn Fn() -> f64) {
        let k0 = crate::ticks::total();
        let u = self.upper(host);
        let new = self.end_round(u);
        let t = crate::ticks::total() - k0;
        for i in new {
            if self.done || used() >= lim.ticks {
                break;
            }
            self.lift(host, obj, i, t, lim, used);
        }
        // 重みの分けで上の層に項が残りうる
        if !self.done {
            let m = self.terms.iter().filter(|t| self.free(t)).map(|t| t.w).fold(0.0, f64::max);
            self.tau = self.tau.min(m);
        }
    }

    /// 診断 `l` (CORECUT の段 1): 核の結果を元の列の行 `Σ c x ≥ b` にして返す。
    /// 足した列 s はどれも定義の等式の行を持つ (和 s = Σ 違反、「高々 1 つ」の余り、組の和) ので、s を元の列の式 E に置き換えた `E ≥ (s の大域の下限)` が、
    /// 核 (s ≥ 1) も持ち上げた核も表す。z (違反 v = z + r の 0-1 の側) だけは等しい式がないので、上から押さえる v で書く (z ≤ v)、
    /// r も、v の上限を h として r ≤ v (h − 1) / h で書く (どちらも弱めた印を付ける)。負の向きで入る z・r は書けないので、それを含む式は捨てて数える。戻り値は行と、捨てた数
    pub(crate) fn cuts(&mut self) -> (Vec<CutRow>, usize) {
        let (q, n0) = (&self.q, self.n0);
        let na = q.n - n0;
        self.dep_of.resize(na, (f64::NEG_INFINITY, f64::INFINITY));
        let isz: crate::fixhash::HashSet<usize> = self.zcols.iter().copied().collect();
        // 式 (元の列の係数, 定数, ちょうどか)
        let mut e: Vec<Option<(Vec<(usize, f64)>, f64, bool)>> = Vec::with_capacity(na);
        let (mut out, mut lost) = (Vec::new(), 0usize);
        let mut acc = vec![0.0f64; n0];
        for c in n0..q.n {
            let r = isz.contains(&(c - 1)) && c > n0;
            let i = q.cols[c][0].0;
            let row = &q.rows[i];
            let ac = row.iter().find(|x| x.0 == c).map_or(0.0, |x| x.1);
            let z = isz.contains(&c);
            let mut touched: Vec<usize> = Vec::new();
            let (mut k, mut exact, mut ok) = (q.row_lo[i] / ac, !z && !r, ac != 0.0 && q.row_lo[i] == q.row_up[i]);
            // r の 2 本目の行 `r − (h − 1) z ≤ 0` から h − 1 を読む
            let hr = if r { q.cols[c].get(1).and_then(|x| q.rows[x.0].iter().find(|y| y.0 == c - 1)).map_or(0.0, |y| -y.1) } else { 0.0 };
            if ok {
                for &(j, a) in row {
                    // z・r の行は v − z − r = 0: もう片方を落として z ≤ v、r ≤ v
                    if j == c || z && j == c + 1 || r && j == c - 1 {
                        continue;
                    }
                    let f = -a / ac;
                    if j < n0 {
                        acc[j] += f;
                        touched.push(j);
                    } else {
                        match &e[j - n0] {
                            Some((v, b, ex)) if *ex || f > 0.0 => {
                                for &(l, g) in v {
                                    acc[l] += f * g;
                                    touched.push(l);
                                }
                                k += f * b;
                                exact &= ex;
                            }
                            _ => {
                                ok = false;
                                break;
                            }
                        }
                    }
                }
            }
            touched.sort_unstable();
            touched.dedup();
            let sc = if r { hr / (hr + 1.0) } else { 1.0 };
            k *= sc;
            let v: Vec<(usize, f64)> = touched.iter().map(|&j| (j, sc * std::mem::take(&mut acc[j]))).filter(|x| x.1 != 0.0).collect();
            let g = self.glo[c];
            let d = &mut self.dep_of[c - n0];
            if g > d.0 {
                *d = (g, self.dep);
            }
            if !ok {
                lost += 1;
                e.push(None);
                continue;
            }
            // 箱だけから言える下限なら、行にしても何も言わない
            let triv: f64 = k + v.iter().map(|&(j, a)| if a > 0.0 { a * self.glo[j] } else { a * self.gup[j] }).sum::<f64>();
            if !z && !r && !(triv.is_finite() && g <= triv + 1e-9 * triv.abs().max(1.0)) {
                out.push(CutRow { row: v.clone(), lo: g - k, exact, dep: d.1.is_finite() });
            }
            e.push(Some((v, k, exact)));
        }
        (out, lost)
    }

    /// 元の列の大域の境界 (単独の核の結果)
    pub(crate) fn root_box(&self) -> (&[f64], &[f64]) {
        (&self.glo[..self.n0], &self.gup[..self.n0])
    }

    pub(crate) fn line(&self) -> String {
        let s = &self.st;
        format!(
            "bound {:.10e} (lb {:.10e} dep {:.6e}) terms {} tau {:.4e} span {} calls {} units {} cores {} (avg len {:.1}) lifts {} sats {} budgets {} conflicts {} rebuilds {} backs {} columns +{} deccut {:?} tainted {} done {}",
            self.bound(),
            self.lb,
            self.dep,
            self.terms.len(),
            self.tau,
            self.span,
            s.calls,
            s.units,
            s.cores,
            s.core_len as f64 / s.cores.max(1) as f64,
            s.lifts,
            s.sats,
            s.budgets,
            s.conflicts,
            s.rebuilds,
            s.backs,
            self.q.n - self.n0,
            self.eng.dec_cut_n,
            self.eng.is_tainted(),
            self.done
        )
    }
}

/// 下界の記録 (時計, 下界)。時計はどちらも同じ物差し (複数スレッドは秒、1 スレッドは手間)
#[derive(Default)]
struct Hist(Vec<(f64, f64)>);

impl Hist {
    fn note(&mut self, t: f64, v: f64) {
        if self.0.last().is_none_or(|e| v > e.1) {
            self.0.push((t, v));
        }
    }
    /// 時計 `t` での値
    fn at(&self, t: f64) -> f64 {
        let k = self.0.partition_point(|e| e.0 <= t);
        if k > 0 { self.0[k - 1].1 } else { f64::NEG_INFINITY }
    }
    /// `now` から `h` 先の見込み: 今までの後ろ半分の伸びが続くとした値と、その伸び (1 単位あたり)
    fn forecast(&self, now: f64, h: f64) -> (f64, f64) {
        let v = self.at(now);
        // 値のない間 (根の LP の前の木など) は、最初の値からの伸び
        let (t0, v0) = match self.0.iter().find(|e| e.1.is_finite()) {
            Some(&e) if e.0 > now / 2.0 => e,
            _ => (now / 2.0, self.at(now / 2.0)),
        };
        let r = if now > t0 && v.is_finite() && v0.is_finite() { (v - v0) / (now - t0) } else { 0.0 };
        (v + r * h, r)
    }
}

/// core の役を続けるかの決め (決め打ちの値は置かない): 下界の伸び ÷ 手間を木と比べる。どちらも「使った時計の後ろ半分の伸びが、これまでの経過と
/// 同じ長さ (残りが短ければ残り) 続く」とした下界の見込みを出し、core の見込みが木 (LCG の節の効きを含む全体の下界) を越えるなら続ける。
/// 越えなければ休み、経過が倍になったら 1 回だけ試し直す
#[derive(Default)]
pub(crate) struct Alloc {
    core: Hist,
    tree: Hist,
    /// core の役が使った時計
    pub used: f64,
    /// 休んでいるなら、試し直す経過
    rest: Option<f64>,
    pub rests: u64,
    /// 文字 `g`: 最後に下界が上がった時までの手間 ([`crate::ticks`]) と、その後の空振りの手間がそれに達したか
    hit: f64,
    stall: bool,
    /// 文字 `n`: 最後に回した時点で、残りの時間では木の今の下界に届かない見込みだった ([`Alloc::reach`])
    pub late: bool,
}

impl Alloc {
    pub(crate) fn note_tree(&mut self, elapsed: f64, lb: f64) {
        self.tree.note(elapsed, lb);
    }

    /// 今、役を回すか
    pub(crate) fn want(&self, elapsed: f64) -> bool {
        self.rest.is_none_or(|r| elapsed >= r)
    }

    /// 文字 `g`: 番 ([`Turn`]) のある間に、番の外で続けて回すか。見込みが木より高い所にあるだけでは足りず、下界がまだ伸びていることも要る
    /// (止まった下界は、続けて回しても全体の下界を上げない)。休みの明けの試し直しは番の側に任せる (両方でやると、番の重みを下げた分が戻る)
    pub(crate) fn lead(&self) -> bool {
        self.rest.is_none() && !self.stall
    }

    /// 文字 `g`: 1 回回した後の、役の手間の合計と、この回で下界が上がったか。最後の上がりまでと同じ手間を空振りしたら「止まった」とする
    /// (空振りを、それまでに成果の出た手間以下に抑える。時計ではなく手間なので、台の混み具合で決めが変わらない)
    pub(crate) fn worked(&mut self, total: f64, raised: bool) {
        if raised {
            self.hit = total;
        }
        self.stall = total - self.hit >= self.hit;
    }

    /// 役の下界が `to` に届くまでの手間の見積もり: 使った時計の後ろ半分の伸びのまま進むとする (もう届いていれば 0、伸びていなければ無限)
    fn reach(&self, to: f64) -> f64 {
        let (v, r) = (self.core.at(self.used), self.core.forecast(self.used, 0.0).1);
        if !(to > v) || !v.is_finite() {
            0.0
        } else if r > 0.0 {
            (to - v) / r
        } else {
            f64::INFINITY
        }
    }

    /// 1 回回した後: 使った時計 `dt`・示した下界 `lb` を記し、続けるかを決める。`cap` は打ち切り値 (これ以上の下界は同じ)、`left` は残り
    pub(crate) fn after(&mut self, dt: f64, lb: f64, elapsed: f64, left: f64, cap: f64) {
        self.used += dt;
        self.core.note(self.used, lb);
        let h = elapsed.min(left).max(0.0);
        let (fc, rc) = self.core.forecast(self.used, h);
        let (ft, rt) = self.tree.forecast(elapsed, h);
        let (vc, vt) = (self.core.at(self.used), self.tree.at(elapsed));
        let go = if fc >= cap && ft >= cap {
            // どちらも閉じる見込み: 早く着く方
            (cap - vc) / rc.max(f64::MIN_POSITIVE) <= (cap - vt) / rt.max(f64::MIN_POSITIVE)
        } else {
            fc > ft
        };
        self.late = self.reach(vt) > left;
        self.rest = if go { None } else { Some(2.0 * elapsed) };
        self.rests += !go as u64;
    }
}

/// 役の番の間だけの手間の時計 (文字 `e` の 1 スレッドの配分)。[`crate::ticks::total`] の伝播の分は、余裕が足りて走査を省いた行の長さも数えるので
/// (`Domain::propagate_stop`)、目的の行や長い列の多い問題で実時間より大きく膨らむ (splice1k1 で 49〜60 倍。ほかは 0.9〜3 倍)。伝播の分を
/// 「更新の長さ × 2 + 更新の回数 × 100」に置き換える (役だけの 11 問・1 スレッド・25 秒の「手間 ÷ 壁時計」の対数の絶対値の和を最小にする格子の値。
/// 置き換えた後は 0.70〜1.79。analysis/core2_20261228)。差だけを使う
pub(crate) fn clock() -> f64 {
    let [act, chg, ..] = super::domain::work_counters();
    let w = if super::lcg::lcgtkx() { crate::ticks::lcg_prop_weight() } else { crate::ticks::weights()[crate::ticks::PROP] };
    crate::ticks::total() - w * crate::ticks::raw_one(crate::ticks::PROP) as f64 + 2.0 * act as f64 + 100.0 * chg as f64
}

/// 文字 `e`: 1 スレッドの番の決め ([`super::solver::dwbound::DwRate`] と同じ物差し)。根までの手間だけ木が進んでから始め、番の貯えは「木の手間 × w」
/// (w ≤ 1 なので木に半分以上が残る)。w は、木の終わりまでの割合の進み (閉じた重み + 下界の伸び ÷ 始めの隙間) と、この役の終わりまでの割合の進み
/// (自分の下界の伸び ÷ 自分の始めの隙間) を手間あたりで比べて決める。この役の下界は木よりずっと下から始まりうるので、全体の下界の伸びではなく
/// 自分の下界で測る (全体で測ると、追い付くまでの進みが見えない)
pub(crate) struct Turn {
    rate: super::solver::dwbound::DwRate,
    w: f64,
    credit: f64,
    /// 前の番の終わりの時計と木の下界
    tree0: (f64, f64),
    /// 始めの木の下界・この役の下界
    lb0: f64,
    own0: f64,
    /// 前の番の核 1 個に使った手間の一番大きいもの (貯えがこれに満たなければ番を始めない)
    need: f64,
    /// 最初の番を始めるまでに木が使う手間 (作った時点までの、根の手間)
    first: f64,
    pub turns: u64,
}

impl Turn {
    pub(crate) fn new(now: f64, tree: f64, own: f64, first: f64) -> Turn {
        Turn { rate: Default::default(), w: 1.0, credit: 0.0, tree0: (now, tree), lb0: tree, own0: own, need: 0.0, first, turns: 0 }
    }

    /// 番の手間 (始めないなら `None`)
    pub(crate) fn due(&self, now: f64) -> Option<f64> {
        let c = self.credit + self.w * (now - self.tree0.0);
        (c > 0.0 && c >= self.need && (self.turns > 0 || c >= self.first)).then_some(c)
    }

    /// 複数スレッド: 役の見込みが木を越えていて続けた分は、番の借りにしない (越えなくなった後も、番は木の側の時間 × w で回る)
    pub(crate) fn forgive(&mut self) {
        self.credit = self.credit.max(0.0);
    }

    /// 文字 `f` (複数スレッド): 重みを「役が今までに使った時計 ÷ 根までの時計」で抑える。根と同じ長さだけ木が進むごとに、役は今までに使った分までを
    /// 足せる (成果が続けば持ち分は指数で育ち、終わりの近い木からは 1 区切りの分しか取らない)
    pub(crate) fn ramp(&mut self, used: f64, root: f64) {
        self.w = self.w.min(used / root.max(f64::MIN_POSITIVE));
    }

    /// 番の後: `t` は番の始めと終わりの時計、`used` は番の手間 (1 スレッドは [`clock`])、`tree` は番の前の木の下界、`own` は番の前と後のこの役の下界、`open` は木の残りの重み、
    /// `lim` は打ち切り値、`need` は番の中の 1 回の手間の最大
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn settle(&mut self, t: (f64, f64), used: f64, tree: f64, own: (f64, f64), open: f64, lim: f64, need: f64) {
        let tw = t.0 - self.tree0.0;
        self.credit += self.w * tw - used;
        let gap = lim - self.lb0;
        let gain = |a: f64, b: f64| if b > a && a.is_finite() { b - a } else { 0.0 };
        // この役の進みは、自分の始めの隙間の割合を木の隙間の物差しに直して渡す
        let og = lim - self.own0;
        let up = if og > 0.0 && og.is_finite() && gap.is_finite() { gain(own.0, own.1.min(lim)) / og * gap } else { 0.0 };
        self.w = self.rate.step(self.w, tw, used, open, (gain(self.tree0.1, tree), up), gap);
        self.tree0 = (t.1, tree);
        self.need = need;
        self.turns += 1;
    }

    pub(crate) fn weight(&self) -> f64 {
        self.w
    }
}

use super::lcg::Leaf;
use super::lcgthread::{self, LeafLp};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};

/// 専用のスレッドと主の間の受け渡し箱 (値は定数項を除いた目的の空間の打ち切り値と、定数項込みの下界)
pub(crate) struct Share {
    stop: AtomicBool,
    /// 下界が打ち切り値に届いて終わった (主の待ちをやめさせる)
    pub closed: Arc<AtomicBool>,
    halt: Arc<AtomicBool>,
    limit: AtomicU64,
    /// 示した下界 (定数項込み)
    lb: AtomicU64,
    /// 主が書く全体の下界 (定数項込み)
    tree_lb: AtomicU64,
    /// 主が書く木の残りの重み (文字 `e`)
    open: AtomicU64,
    sol: Mutex<Option<(f64, Vec<f64>)>>,
    phase: Mutex<Option<Vec<f64>>>,
    /// LCG の専用スレッドの受け渡し箱 (打ち切り値を木と同じ速さで読み、木の段では枠を借りる)
    lcg: Mutex<Option<Arc<lcgthread::Shared>>>,
}

impl Share {
    pub(crate) fn lb(&self) -> f64 {
        f64::from_bits(self.lb.load(Ordering::Acquire))
    }
    pub(crate) fn post(&self, limit: f64, tree_lb: f64, open: f64) {
        self.open.store(open.to_bits(), Ordering::Relaxed);
        self.limit.store(limit.to_bits(), Ordering::Relaxed);
        self.tree_lb.store(tree_lb.to_bits(), Ordering::Relaxed);
    }
    pub(crate) fn take_sol(&self) -> Option<Vec<f64>> {
        self.sol.lock().unwrap().take().map(|e| e.1)
    }
    pub(crate) fn post_phase(&self, x: &[f64]) {
        *self.phase.lock().unwrap() = Some(x.to_vec());
    }
    pub(crate) fn set_lcg(&self, l: Option<Arc<lcgthread::Shared>>) {
        *self.lcg.lock().unwrap() = l;
    }
}

pub(crate) struct Handle {
    pub sh: Arc<Share>,
    th: Option<std::thread::JoinHandle<()>>,
    _mg: Option<crate::memguard::Token>,
}

impl Handle {
    pub(crate) fn stop_join(&mut self) {
        self.sh.stop.store(true, Ordering::Relaxed);
        self.sh.halt.store(true, Ordering::Relaxed);
        if let Some(t) = self.th.take() {
            t.thread().unpark();
            let _ = t.join();
        }
        if let Some(l) = self.sh.lcg.lock().unwrap().as_ref() {
            l.core_busy.store(false, Ordering::Release);
        }
    }
}

impl Drop for Handle {
    fn drop(&mut self) {
        self.stop_join();
    }
}

/// 専用のスレッドの探索役からの問い合わせ
struct TH<'a> {
    p: &'a MipProblem,
    sh: &'a Share,
    lcg: Option<Arc<lcgthread::Shared>>,
    own: f64,
    best: f64,
    lp: Option<crate::simplex::mip_lp::TwoStageLp>,
    x0: Vec<f64>,
    deadline: Option<Instant>,
}

impl Host for TH<'_> {
    fn limit(&self) -> f64 {
        let l = self.lcg.as_ref().map_or(f64::INFINITY, |l| l.limit());
        f64::from_bits(self.sh.limit.load(Ordering::Relaxed)).min(l).min(self.own)
    }
    fn on_solution(&mut self, x: &[f64]) {
        let x = &x[..self.p.n];
        let z = self.p.objective(x) - self.p.offset;
        if z < self.best {
            self.best = z;
            let l = self.lcg.as_ref().and_then(|l| l.rule_limit(z + self.p.offset)).unwrap_or(z);
            self.own = self.own.min(l);
            let mut g = self.sh.sol.lock().unwrap();
            if g.as_ref().is_none_or(|e| z < e.0) {
                *g = Some((z, x.to_vec()));
            }
        }
    }
    fn leaf(&mut self, d: &Domain) -> Leaf {
        let limit = self.limit();
        match lcgthread::solve_leaf(&mut self.lp, self.p, &d.lo, &d.up, &self.x0, limit, self.deadline, None, true) {
            LeafLp::Feas(mut x) => {
                // 足した列は行で決まっている (整数列は全部決まった葉)
                x.extend_from_slice(&d.lo[self.p.n..]);
                Leaf::Feasible(x)
            }
            LeafLp::Inf(r) => Leaf::Infeasible(r.map(|(c, rhs, tol)| (c, rhs + tol))),
            LeafLp::Unk => Leaf::Unknown,
        }
    }
}

/// 専用のスレッドを起こす (根の定義域 `dom` から)。写しのメモリを持てなければ起こさない
pub(crate) fn spawn(p: Arc<MipProblem>, dom: Domain, phase: Vec<f64>, max_len: usize, limit: f64, deadline: Option<Instant>, start: Instant, cores: usize, verbose: bool) -> Option<Handle> {
    // `cores` = 求解のスレッドの数 (文字 `i`)
    let mg = if crate::memguard::on() {
        Some(crate::memguard::acquire(crate::memguard::Kind::Worker, crate::memguard::est_copy(p.m, p.n, p.nnz))?)
    } else {
        None
    };
    let sh = Arc::new(Share {
        stop: AtomicBool::new(false),
        closed: Default::default(),
        halt: Default::default(),
        limit: AtomicU64::new(limit.to_bits()),
        lb: AtomicU64::new(f64::NEG_INFINITY.to_bits()),
        tree_lb: AtomicU64::new(f64::NEG_INFINITY.to_bits()),
        open: AtomicU64::new(1.0f64.to_bits()),
        sol: Mutex::new(None),
        phase: Mutex::new(None),
        lcg: Mutex::new(None),
    });
    let sh2 = sh.clone();
    let th = std::thread::Builder::new()
        .name("core2".into())
        .spawn(crate::mip::domain::own(move || {
            crate::cancel::with_deadline(deadline, move || {
                crate::cancel::install_halt(sh2.halt.clone());
                run(&p, dom, phase, max_len, &sh2, deadline, start, cores, verbose);
                // 役の写しと学んだ節を OS に返す (返さないと主の見張り MEMCAP の勘定に残る)
                crate::memguard::trim();
                if let Some(l) = sh2.lcg.lock().unwrap().as_ref() {
                    l.core_busy.store(false, Ordering::Release);
                }
            })
        }))
        .ok()?;
    Some(Handle { sh, th: Some(th), _mg: mg })
}

#[allow(clippy::too_many_arguments)]
fn run(p: &MipProblem, dom: Domain, phase: Vec<f64>, max_len: usize, sh: &Share, deadline: Option<Instant>, start: Instant, cores: usize, verbose: bool) {
    let Some(mut r) = Core2::new(p, &dom, phase) else {
        if verbose {
            eprintln!("MIP: CORE2: not applicable ({:.2}s)", start.elapsed().as_secs_f64());
        }
        return;
    };
    drop(dom);
    if verbose {
        eprintln!("MIP: CORE2: start ({:.2}s) {}", start.elapsed().as_secs_f64(), r.line());
    }
    let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
    let mut h = TH { p, sh, lcg: None, own: f64::INFINITY, best: f64::INFINITY, lp: None, x0: Vec::new(), deadline };
    let mut al = Alloc::default();
    let mut shown = f64::NEG_INFINITY;
    // 1 回の手間の上限: これまでに使った手間 (最初は 1 区切り)
    let mut spent = 0.0f64;
    let mut logged = 0.0f64;
    // 文字 `e`: 見込みが木を越えない間は、休み切らずに LCG の枠の半分までを番で借りる ([`Turn`]。時計は秒)。番の途中なら (始め・木の下界・
    // 自分の下界・番の長さ・見込みが木を越えて続けたか・1 回の最大)
    let own0 = r.bound();
    let mut turn: Option<Turn> = None;
    let mut cur: Option<(f64, f64, f64, f64, bool, f64)> = None;
    // 文字 `f`: 根までの時間 (文字 `b` では始めた時点の半分、[`super::solver`] の `core2_tick`)
    let root = start.elapsed().as_secs_f64() * if has('b') { 0.5 } else { 1.0 };
    let ramp = has('f');
    // 文字 `i`: 自分のスレッドの番号・眠る長さ・休んだ秒の合計
    let (idle_only, me) = (has('i'), lcgthread::own_tid());
    let (mut nap, mut waited) = (std::time::Duration::from_micros(500), 0.0f64);
    let stopped = || sh.stop.load(Ordering::Relaxed) || deadline.is_some_and(|d| Instant::now() >= d);
    while !stopped() {
        h.lcg = sh.lcg.lock().unwrap().clone();
        let now = start.elapsed().as_secs_f64();
        let tree = f64::from_bits(sh.tree_lb.load(Ordering::Relaxed));
        al.note_tree(now, tree);
        // 番の数えは、木の下界が出てから (それまでは枠を借りず、前の規則だけで回る)
        if has('e') && turn.is_none() && tree.is_finite() {
            turn = Some(Turn::new(now, tree, own0, 0.0));
        }
        // 見込みが木を越えていれば続けて回す。文字 `f` では、持ち分が 1 まで育ってから
        let lead = (if has('g') && turn.is_some() { al.lead() } else { al.want(now) }) && (!ramp || al.used >= root);
        let mut go = lead;
        if let Some(t) = &mut turn {
            if let Some((t0, tr, o, b, l, need)) = cur {
                if !lead && now - t0 >= b {
                    t.settle((t0, now), now - t0, tr, (o, r.bound()), f64::from_bits(sh.open.load(Ordering::Relaxed)), r.upper(&h), need.min(b));
                    if l {
                        t.forgive();
                    }
                    if ramp {
                        t.ramp(al.used, root);
                    }
                    if verbose && now >= 1.1 * logged {
                        eprintln!("MIP: CORE2: turn {} at {now:.2}s: {:.2}s, next weight {:.4}", t.turns, now - t0, t.weight());
                    }
                    cur = None;
                }
            }
            if cur.is_none() {
                // 文字 `n`: 残りで木の下界に届かない見込みの間は番を取らない (休みの明けの 1 回の試し直しだけ)
                let due = t.due(now).filter(|_| !(has('n') && al.late));
                // 文字 `f`: 最初の番は 1 区切りだけ、すぐ試す
                let due = if ramp && t.turns == 0 { Some(0.0) } else { due };
                if lead || due.is_some() {
                    cur = Some((now, tree, r.bound(), due.unwrap_or(0.0), lead, 0.0));
                }
            } else if let Some(c) = cur.as_mut() {
                c.4 |= lead;
            }
            go = cur.is_some();
        }
        if !go {
            if let Some(l) = &h.lcg {
                l.core_busy.store(false, Ordering::Release);
            }
            std::thread::park_timeout(std::time::Duration::from_millis(5));
            continue;
        }
        // 文字 `i`: 根の段で、ほかのスレッドがコアを全部使っている間は休む。眠る長さは前の区切りの秒で、止める合図 (`stop_join` が起こす) と期限で起きる
        if idle_only && h.lcg.as_ref().is_some_and(|l| !l.swing.load(Ordering::Relaxed)) && !lcgthread::idle_core(me.as_deref(), cores) {
            let t = Instant::now();
            std::thread::park_timeout(deadline.map_or(nap, |d| nap.min(d.saturating_duration_since(t))));
            waited += t.elapsed().as_secs_f64();
            continue;
        }
        // 木の段では LCG の枠を借りる (LCG のスレッドと入れ替わりのスレッドが休む。使うコアの数は同じ)
        if let Some(l) = h.lcg.as_ref().filter(|l| l.swing.load(Ordering::Relaxed)) {
            l.core_busy.store(true, Ordering::Release);
        }
        if let Some(x) = sh.phase.lock().unwrap().take() {
            r.set_phase(&x);
            h.x0 = x;
        }
        let (t, k0) = (Instant::now(), crate::ticks::total());
        let lim = Limits { ticks: if spent > 0.0 { spent } else { f64::INFINITY }, deadline, stop: Some(&sh.stop), max_len };
        let s = r.step(&mut h, &obj, &lim);
        spent += crate::ticks::total() - k0;
        nap = t.elapsed().max(std::time::Duration::from_micros(500));
        let b = r.bound();
        al.worked(spent, b > shown && shown.is_finite());
        if b > shown {
            shown = b;
            sh.lb.store(b.to_bits(), Ordering::Release);
        }
        let now = start.elapsed().as_secs_f64();
        let left = deadline.map_or(f64::INFINITY, |d| d.saturating_duration_since(Instant::now()).as_secs_f64());
        al.after(t.elapsed().as_secs_f64(), b, now, left, r.upper(&h));
        if let Some(c) = cur.as_mut() {
            c.5 = c.5.max(t.elapsed().as_secs_f64());
        }
        if verbose && now >= 1.1 * logged {
            logged = now;
            eprintln!("MIP: CORE2: {now:.2}s used {:.2}s rests {} tree {:.10e} {}", al.used, al.rests, f64::from_bits(sh.tree_lb.load(Ordering::Relaxed)), r.line());
        }
        if s == Step::Done {
            let u = r.upper(&h);
            sh.closed.store(b >= u - 1e-9 * u.abs().max(1.0), Ordering::Release);
            break;
        }
    }
    if verbose {
        eprintln!("MIP: CORE2: end ({:.2}s) used {:.2}s rests {} {}{}", start.elapsed().as_secs_f64(), al.used, al.rests, r.line(), if idle_only { format!(" root_wait {waited:.2}s") } else { String::new() });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct H<'a> {
        p: &'a MipProblem,
        best: f64,
    }
    impl Host for H<'_> {
        fn limit(&self) -> f64 {
            self.best - 0.5
        }
        fn on_solution(&mut self, x: &[f64]) {
            let z = (0..self.p.n).map(|j| self.p.cost[j] * x[j]).sum::<f64>();
            self.best = self.best.min(z);
        }
        fn leaf(&mut self, _d: &Domain) -> Leaf {
            Leaf::Unknown
        }
    }

    /// 打ち切り値を持たない受け手 (解を受け取らない)
    struct Free;
    impl Host for Free {
        fn limit(&self) -> f64 {
            f64::INFINITY
        }
        fn on_solution(&mut self, _x: &[f64]) {}
        fn leaf(&mut self, _d: &Domain) -> Leaf {
            Leaf::Unknown
        }
    }

    /// 役を終わりまで回す。途中のどの時点の下界も `opt` を越えないことを確かめる
    fn drive(p: &MipProblem, opt: f64, heavy: bool, wide: Wide) -> Option<(Core2, f64)> {
        let mut dom = Domain::new(p);
        if !dom.propagate(p) {
            assert!(opt.is_infinite());
            return None;
        }
        let mut r = Core2::build(p, &dom, p.col_lo.clone(), None, wide)?;
        r.heavy = heavy;
        let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
        let mut h = H { p, best: f64::INFINITY };
        let dl = Instant::now() + std::time::Duration::from_secs(20);
        let lim = Limits { ticks: f64::INFINITY, deadline: Some(dl), stop: None, max_len: 100 };
        while r.step(&mut h, &obj, &lim) == Step::More {
            assert!(r.bound() <= opt + 1e-6, "bound {} > opt {opt}: {}", r.bound(), r.line());
            // 小さな問題では区切りが切れないので、行き詰まった層があったことにして、重い層へ戻る動きを必ず通す
            let top = r.terms.iter().map(|t| t.w).fold(0.0, f64::max);
            if heavy && r.back.is_none() && r.st.backs < 50 && top > r.tau {
                r.stall.retain(|e| e.0 != top);
                r.stall.push((top, 1, 1e-9));
            }
        }
        assert!(r.bound() <= opt + 1e-6, "bound {} > opt {opt}: {}", r.bound(), r.line());
        Some((r, h.best))
    }

    fn run(p: &MipProblem, opt: f64) -> (Core2, f64) {
        drive(p, opt, false, Wide::Off).expect("core role")
    }

    /// 集合被覆: 3 つの要素 {0,1,2} を、集合 A={0,1}・B={1,2}・C={0,2}・D={0,1,2} (費用 1,1,1,3) で覆う。最適は 2 (A+B など)
    #[test]
    fn set_cover_bound_is_optimum() {
        // 列 0..4 = A,B,C,D。行: 要素 e は覆う集合の和 ≥ 1
        let p = MipProblem::from_rows(
            vec![0.0; 4],
            vec![1.0; 4],
            vec![1.0, 1.0, 1.0, 3.0],
            0.0,
            1.0,
            vec![true; 4],
            vec![vec![(0, 1.0), (2, 1.0), (3, 1.0)], vec![(0, 1.0), (1, 1.0), (3, 1.0)], vec![(1, 1.0), (2, 1.0), (3, 1.0)]],
            vec![1.0; 3],
            vec![f64::INFINITY; 3],
        );
        let (r, best) = run(&p, 2.0);
        assert!(r.done);
        // 下界は最適値 2 を越えない。役は最適値まで上げて解を見つけるか、打ち切り値で閉じる
        assert!(r.bound() <= 2.0 + 1e-9, "{}", r.line());
        assert_eq!(best, 2.0, "{}", r.line());
        assert!(r.bound() >= 2.0 - 1e-9 || r.bound() >= best - 0.5 - 1e-9, "{}", r.line());
    }

    /// 重みの違う項と、c < 0 の項 (最大化を最小化にした形): min 2a + 3b − c、a + b ≥ 1、c ≤ a。最適は a=1,b=0,c=1 で 1
    #[test]
    fn weighted_and_negative_terms() {
        let p = MipProblem::from_rows(
            vec![0.0; 3],
            vec![1.0; 3],
            vec![2.0, 3.0, -1.0],
            0.0,
            1.0,
            vec![true; 3],
            vec![vec![(0, 1.0), (1, 1.0)], vec![(0, -1.0), (2, 1.0)]],
            vec![1.0, f64::NEG_INFINITY],
            vec![f64::INFINITY, 0.0],
        );
        let (r, best) = run(&p, 1.0);
        assert!(r.done, "{}", r.line());
        assert_eq!(best, 1.0, "{}", r.line());
        assert!(r.bound() <= 1.0 + 1e-9, "{}", r.line());
    }

    /// 一般の整数列: min x + y、x + y ≥ 5、0 ≤ x, y ≤ 10。最適は 5 (core が 5 回重なって新しい列の値が上がる)
    #[test]
    fn general_integer_stacked_cores() {
        let p = MipProblem::from_rows(vec![0.0; 2], vec![10.0; 2], vec![1.0, 1.0], 0.0, 1.0, vec![true; 2], vec![vec![(0, 1.0), (1, 1.0)]], vec![5.0], vec![f64::INFINITY]);
        let (r, best) = run(&p, 5.0);
        assert!(r.done, "{}", r.line());
        assert_eq!(best, 5.0, "{}", r.line());
        assert!(r.bound() <= 5.0 + 1e-9, "{}", r.line());
    }

    /// 乱数の小さな問題 (0-1 と一般の整数、被覆と詰め込みの行、重みは 1〜4、c < 0 の項も混ぜる) を、目的をそのまま持つ形・1 本の列 z に
    /// 等式でまとめた形・下から押さえる不等式でまとめた形 (符号を裏返した形も) で作り、示した下界が全探索の最適値を越えないこと、
    /// 終わったなら見つけた解が最適値であることを確かめる
    #[test]
    fn random_bound_never_exceeds_optimum() {
        let mut st = 12345u64;
        let mut rnd = |k: u64| {
            st ^= st << 13;
            st ^= st >> 7;
            st ^= st << 17;
            st % k
        };
        let (mut ran, mut cores, mut proved, mut n_cut, mut backs) = (0, 0, 0, 0usize, 0);
        for case in 0..2400 {
            let n = 3 + rnd(5) as usize;
            let m = 1 + rnd(6) as usize;
            let up: Vec<f64> = (0..n).map(|_| if rnd(4) == 0 { 3.0 } else { 1.0 }).collect();
            let cost: Vec<f64> = (0..n).map(|_| (1 + rnd(4)) as f64 * if rnd(5) == 0 { -1.0 } else { 1.0 }).collect();
            let (mut rows, mut rlo, mut rup) = (Vec::new(), Vec::new(), Vec::new());
            for _ in 0..m {
                let row: Vec<(usize, f64)> = (0..n).filter_map(|j| (rnd(2) == 0).then(|| (j, if rnd(6) == 0 { 2.0 } else { 1.0 }))).collect();
                if row.is_empty() {
                    continue;
                }
                let k = row.len() as f64;
                let g = rnd(8);
                if g < 2 {
                    // 「高々 1 つ」(g = 1 なら「ちょうど 1 つ」)、文字の向きは乱数
                    let row: Vec<(usize, f64)> = row.iter().filter(|e| up[e.0] == 1.0).map(|e| (e.0, if rnd(3) == 0 { -1.0 } else { 1.0 })).collect();
                    let b = 1.0 - row.iter().filter(|e| e.1 < 0.0).count() as f64;
                    if !row.is_empty() {
                        rows.push(row);
                        rup.push(b);
                        rlo.push(if g == 1 { b } else { f64::NEG_INFINITY });
                    }
                    continue;
                }
                if g > 3 {
                    rlo.push((1 + rnd(3)) as f64);
                    rup.push(f64::INFINITY);
                } else {
                    rlo.push(f64::NEG_INFINITY);
                    rup.push((k - 1.0).max(1.0));
                }
                rows.push(row);
            }
            // 全探索
            let mut opt = f64::INFINITY;
            let mut pts: Vec<Vec<f64>> = Vec::new();
            let mut x = vec![0.0; n];
            'all: loop {
                let ok = rows.iter().enumerate().all(|(r, row)| {
                    let a: f64 = row.iter().map(|&(j, c)| c * x[j]).sum();
                    a >= rlo[r] - 1e-9 && a <= rup[r] + 1e-9
                });
                if ok {
                    pts.push(x.clone());
                    opt = opt.min((0..n).map(|j| cost[j] * x[j]).sum());
                }
                for j in 0..n {
                    if x[j] < up[j] {
                        x[j] += 1.0;
                        continue 'all;
                    }
                    x[j] = 0.0;
                }
                break;
            }
            let form = case % 4;
            let zc: Vec<f64> = cost.clone();
            let p = if form == 0 {
                MipProblem::from_rows(vec![0.0; n], up, cost, 0.0, 1.0, vec![true; n], rows, rlo, rup)
            } else {
                // 1: z − Σcx = 0、2: z − Σcx ≥ 0、3: 費用 −1 の列 y = −z で y + Σcx ≤ 0
                let s = if form == 3 { -1.0 } else { 1.0 };
                let mut row: Vec<(usize, f64)> = (0..n).map(|j| (j, -s * cost[j])).collect();
                row.push((n, 1.0));
                rows.push(row);
                rlo.push(if form == 3 { f64::NEG_INFINITY } else { 0.0 });
                rup.push(if form == 2 { f64::INFINITY } else { 0.0 });
                let (mut lo, mut u2, mut c2) = (vec![0.0; n + 1], up, vec![0.0; n + 1]);
                lo[n] = -1000.0;
                u2.push(1000.0);
                c2[n] = s;
                let p = MipProblem::from_rows(lo, u2, c2, 0.0, 1.0, vec![true; n + 1], rows, rlo, rup);
                let o = expand(&p, &p.col_lo, &p.col_up);
                assert_eq!((o.n_exp, o.exact, o.c[n]), (1, form == 1, 0.0));
                assert!((0..n).all(|j| o.c[j] == cost[j]), "{:?} {cost:?}", o.c);
                p
            };
            // 核から作った行 ([`Core2::cuts`]) は、どの実行可能解も切らない。打ち切り値を使わない受け手で、途中の全部の時点で見る。
            // 目的を LP の双対の形の弱い式 (元の目的 − 行の余裕の y 倍) に替えても、下界は最適値を越えず、行も正しい
            let wide = [Wide::Off, Wide::Obj, Wide::All][case / 8 % 3];
            for rc in [false, true] {
                let mut dom = Domain::new(&p);
                if !dom.propagate(&p) {
                    break;
                }
                let (mut d, mut off) = (p.cost.clone(), 0.0);
                if rc {
                    for i in 0..p.m {
                        if p.row_lo[i].is_finite() && rnd(2) == 0 {
                            let y = (1 + rnd(3)) as f64 * 0.25;
                            p.rows[i].iter().for_each(|&(j, a)| d[j] -= y * a);
                            off += y * p.row_lo[i];
                        }
                    }
                }
                let Some(mut r) = Core2::build(&p, &dom, p.col_lo.clone(), rc.then_some((&d[..], off)), wide) else { continue };
                r.heavy = case % 8 < 4;
                let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
                let lim = Limits { ticks: f64::INFINITY, deadline: Some(Instant::now() + std::time::Duration::from_secs(20)), stop: None, max_len: 100 };
                for _ in 0..200 {
                    let end = r.step(&mut Free, &obj, &lim) != Step::More;
                    assert!(r.bound() <= opt + 1e-6, "case {case} rc {rc} bound {} > opt {opt}: {}", r.bound(), r.line());
                    if r.bound().is_finite() {
                        let (cuts, _) = r.cuts();
                        n_cut += cuts.len();
                        for x in &pts {
                            // 目的を 1 本の列に持つ形では、その列は Σ c x (符号つき)
                            let z = (0..n).map(|j| zc[j] * x[j]).sum::<f64>() * if form == 3 { -1.0 } else { 1.0 };
                            let val = |j: usize| if j < n { x[j] } else { z };
                            for c in &cuts {
                                let a: f64 = c.row.iter().map(|&(j, v)| v * val(j)).sum();
                                assert!(a >= c.lo - 1e-6, "case {case} rc {rc} cut {:?} >= {} cuts {x:?} ({a})", c.row, c.lo);
                            }
                        }
                    }
                    if end {
                        break;
                    }
                }
            }
            let Some((r, best)) = drive(&p, opt, case % 8 < 4, wide) else { continue };
            ran += 1;
            backs += r.st.backs;
            cores += r.st.cores;
            if r.done && r.exact {
                // 解を見つけたか、解を見つける前に下界が最適値に届いた (項が全部固定された) か
                assert!(best == opt || r.bound() >= opt - 1e-6, "case {case} best {best} opt {opt}: {}", r.line());
                proved += 1;
            }
        }
        // 空回りの試験になっていないこと
        assert!(ran > 300 && cores > 100 && proved > 100 && n_cut > 1000 && backs > 100, "ran {ran} cores {cores} proved {proved} cuts {n_cut} backs {backs}");
    }

    /// 「ちょうど 1 つ」「高々 1 つ」の付け直しと、整数とみなす連続列
    #[test]
    fn shift_and_implied() {
        let inf = f64::INFINITY;
        // x0 + x1 + x2 = 1、費用 5, 7, 9 → 出発の下界 5。y0 + y1 ≤ 1、費用 −3, −4 → −4 (前は −7)
        let mut q = MipProblem::from_rows(vec![0.0; 5], vec![1.0; 5], vec![5.0, 7.0, 9.0, -3.0, -4.0], 0.0, 1.0, vec![true; 5], vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(3, 2.0), (4, 2.0)]], vec![1.0, -inf], vec![1.0, 2.0]);
        let mut o = expand(&q, &q.col_lo, &q.col_up);
        assert_eq!(shift(&mut q, &mut o, Wide::Off), (1, 1));
        // 付け直しの後の費用 0, 2, 4 は「ちょうど 1 つ」の組なので、y = x1 + 2 x2 (重み 2) にまとまる
        assert_eq!((o.base, o.c), (1.0, vec![0.0, 0.0, 0.0, 1.0, 0.0, 4.0, 2.0]));
        // 解のない問題 (x0 + x1 = 1、x0 − x1 = 1、x1 − x0 = 1) でも終わる
        let mut q = MipProblem::from_rows(vec![0.0; 2], vec![1.0; 2], vec![1.0, 1.0], 0.0, 1.0, vec![true; 2], vec![vec![(0, 1.0), (1, 1.0)], vec![(0, 1.0), (1, -1.0)], vec![(0, -1.0), (1, 1.0)]], vec![1.0, 1.0, 1.0], vec![1.0, 1.0, 1.0]);
        let mut o = expand(&q, &q.col_lo, &q.col_up);
        shift(&mut q, &mut o, Wide::Off);
        // max Σ y (y ≤ x0 + x1、y ≤ 1 は連続) は整数とみなせる。行に連続列が 2 本あればみなせない
        let p = MipProblem::from_rows(vec![0.0; 4], vec![1.0; 4], vec![0.0, 0.0, -1.0, -1.0], 0.0, 1.0, vec![true, true, false, false], vec![vec![(0, -1.0), (1, -1.0), (2, 1.0)], vec![(0, -1.0), (3, 1.0)]], vec![-inf; 2], vec![0.0; 2]);
        assert_eq!(implied_ints(&p), vec![true; 4]);
        let p = MipProblem::from_rows(vec![0.0; 4], vec![1.0; 4], vec![0.0, 0.0, -1.0, -1.0], 0.0, 1.0, vec![true, true, false, false], vec![vec![(0, -1.0), (2, 1.0), (3, 1.0)]], vec![-inf], vec![0.0]);
        assert_eq!(implied_ints(&p), vec![true, true, false, false]);
        // 連続列の鎖 y2 ≤ y3 + x0、y3 ≤ x1 はみなせる (正の係数の連続列が行に 1 本)。費用の向きが混じればみなせない
        let ch = |c3: f64| MipProblem::from_rows(vec![0.0; 4], vec![1.0; 4], vec![0.0, 0.0, -1.0, c3], 0.0, 1.0, vec![true, true, false, false], vec![vec![(0, -1.0), (2, 1.0), (3, -1.0)], vec![(1, -1.0), (3, 1.0)]], vec![-inf; 2], vec![0.0; 2]);
        assert_eq!(implied_ints(&ch(0.0)), vec![true; 4]);
        assert_eq!(implied_ints(&ch(1.0)), vec![true, true, false, false]);
    }

    /// 一般の行の倍数での付け直し: 等式・不等式・一般の係数、書き換えの後も全部の実行可能解で目的値が同じ (落としたときは以下) こと
    #[test]
    fn row_shift_bounds() {
        let inf = f64::INFINITY;
        // 2 x0 + 3 x1 + 4 x2 = 6 (0 ≤ x ≤ 3)、費用 4, 6, 9 → t = 2 で費用 0, 0, 1、定数 12
        let mut q = MipProblem::from_rows(vec![0.0; 3], vec![3.0; 3], vec![4.0, 6.0, 9.0], 0.0, 1.0, vec![true; 3], vec![vec![(0, 2.0), (1, 3.0), (2, 4.0)]], vec![6.0], vec![6.0]);
        let mut o = Obj { c: q.cost.clone(), base: 0.0, exact: true, n_exp: 0, mag: 0.0 };
        assert_eq!(row_shift(&mut q, &mut o, 1, Wide::Obj), (1, 0, 12.0));
        assert_eq!((o.c, o.base, o.exact), (vec![0.0, 0.0, 1.0], 12.0, true));
        // 2 x0 + 2 x1 ≥ 4 (0 ≤ x ≤ 2)、費用 1, 3 → t = 0.5 で上がり 2 (費用 0, 2)、t = 1.5 (費用 −2, 0) も 2 で同点。余りの列の費用は 1
        let mut q = MipProblem::from_rows(vec![0.0; 2], vec![2.0; 2], vec![1.0, 3.0], 0.0, 1.0, vec![true; 2], vec![vec![(0, 2.0), (1, 2.0)]], vec![4.0], vec![inf]);
        let mut o = Obj { c: q.cost.clone(), base: 0.0, exact: true, n_exp: 0, mag: 0.0 };
        assert_eq!(row_shift(&mut q, &mut o, 1, Wide::Obj), (1, 1, 2.0));
        assert_eq!((o.c.clone(), o.base, o.exact, q.n, q.m), (vec![0.0, 2.0, 0.5], 2.0, true, 3, 2));
        // 目的にない列のある行は、どの行でもの範囲でだけ使う
        let mk = || MipProblem::from_rows(vec![0.0; 2], vec![1.0; 2], vec![1.0, 0.0], 0.0, 1.0, vec![true; 2], vec![vec![(0, 1.0), (1, 1.0)]], vec![2.0], vec![inf]);
        let ob = || Obj { c: vec![1.0, 0.0], base: 0.0, exact: true, n_exp: 0, mag: 0.0 };
        assert_eq!(row_shift(&mut mk(), &mut ob(), 1, Wide::Obj), (0, 0, 0.0));
        // 乱数の行と費用: 書き換えの後の目的値は、行を満たす全部の点で元と同じ
        let mut st = 99u64;
        let mut rnd = |k: u64| {
            st ^= st << 13;
            st ^= st >> 7;
            st ^= st << 17;
            (st % k) as f64
        };
        let mut n_used = 0;
        for _ in 0..500 {
            let up: Vec<f64> = (0..4).map(|_| 1.0 + rnd(3)).collect();
            let c: Vec<f64> = (0..4).map(|_| rnd(9) - 2.0).collect();
            let rows: Vec<Vec<(usize, f64)>> = (0..3).map(|_| (0..4).map(|j| (j, rnd(7) - 2.0)).filter(|e| e.1 != 0.0).collect()).collect();
            let lo: Vec<f64> = (0..3).map(|_| rnd(6) - 1.0).collect();
            let hi: Vec<f64> = lo.iter().map(|&l| if rnd(3) == 0.0 { l } else if rnd(2) == 0.0 { l + 2.0 } else { inf }).collect();
            let mut q = MipProblem::from_rows(vec![0.0; 4], up.clone(), c.clone(), 0.0, 1.0, vec![true; 4], rows.clone(), lo.clone(), hi.clone());
            let mut o = Obj { c: c.clone(), base: 0.0, exact: true, n_exp: 0, mag: 0.0 };
            let start = |c: &[f64], q: &MipProblem| c.iter().enumerate().map(|(j, c)| if *c > 0.0 { c * q.col_lo[j] } else if *c < 0.0 { c * q.col_up[j] } else { 0.0 }).sum::<f64>();
            let s0 = start(&o.c, &q);
            let (used, _, gain) = row_shift(&mut q, &mut o, 3, Wide::All);
            n_used += used;
            assert!((o.base + start(&o.c, &q) - s0 - gain).abs() < 1e-6 && gain >= 0.0);
            for k in 0..256usize {
                let mut x: Vec<f64> = (0..4).map(|j| (k >> (2 * j) & 3) as f64).collect();
                let val = |r: &[(usize, f64)], x: &[f64]| r.iter().map(|&(j, a)| a * x[j]).sum::<f64>();
                if (0..4).any(|j| x[j] > up[j]) || (0..3).any(|i| val(&rows[i], &x) < lo[i] || val(&rows[i], &x) > hi[i]) {
                    continue;
                }
                let z = (0..4).map(|j| c[j] * x[j]).sum::<f64>();
                for i in 3..q.m {
                    let &(s, a) = q.rows[i].last().unwrap();
                    assert_eq!((s, a), (x.len(), -1.0));
                    let v = val(&q.rows[i][..q.rows[i].len() - 1], &x) - q.row_lo[i];
                    assert!(v >= 0.0 && v <= q.col_up[s], "surplus {v}");
                    x.push(v);
                }
                let y = o.base + o.c.iter().zip(&x).map(|(c, x)| c * x).sum::<f64>();
                assert!(if o.exact { (y - z).abs() < 1e-6 } else { y <= z + 1e-6 }, "{y} {z}");
            }
        }
        assert!(n_used > 300, "{n_used}");
    }

    /// 効く側の行が 2 本ある列 (min-max) は展開しない。連続列の定義も展開する
    #[test]
    fn expand_conditions() {
        let inf = f64::INFINITY;
        // z ≥ x0 + x1、z ≥ x2 (2 本)
        let p = MipProblem::from_rows(vec![0.0; 4], vec![1.0, 1.0, 1.0, 9.0], vec![0.0, 0.0, 0.0, 1.0], 0.0, 1.0, vec![true; 4], vec![vec![(0, -1.0), (1, -1.0), (3, 1.0)], vec![(2, -1.0), (3, 1.0)]], vec![0.0; 2], vec![inf; 2]);
        assert_eq!(expand(&p, &p.col_lo, &p.col_up).n_exp, 0);
        // 連続の z = 2 x0 + 3 x1 + 1、費用 2 → 4 x0 + 6 x1 + 2
        let p = MipProblem::from_rows(vec![0.0; 3], vec![1.0, 1.0, 9.0], vec![0.0, 0.0, 2.0], 0.0, 1.0, vec![true, true, false], vec![vec![(0, -2.0), (1, -3.0), (2, 1.0)]], vec![1.0], vec![1.0]);
        let o = expand(&p, &p.col_lo, &p.col_up);
        assert_eq!((o.c, o.base, o.exact), (vec![4.0, 6.0, 0.0], 2.0, true));
    }

    /// 文字 `h`: 戻った層で行き詰まったら、その試しと同じ手間を元の層に使うまでは戻らない
    #[test]
    fn heavier_waits_for_the_lighter_layer() {
        let p = MipProblem::from_rows(vec![0.0; 2], vec![1.0; 2], vec![1.0, 2.0], 0.0, 1.0, vec![true; 2], vec![vec![(0, 1.0), (1, 1.0)]], vec![1.0], vec![f64::INFINITY]);
        let (mut c, _) = drive(&p, 1.0, true, Wide::Off).unwrap();
        c.tau = 5.0;
        (c.hist, c.work, c.back_at, c.moved) = (Hist::default(), 100.0, 0.0, false);
        c.stall = vec![(7.0, 1, 10.0)];
        c.back = Some((5.0, 0));
        c.leave(Some(20.0));
        c.spent(20.0);
        assert!(c.heavier().is_none());
        c.spent(19.0);
        assert!(c.heavier().is_none());
        c.spent(1.0);
        assert_eq!(c.heavier(), Some(0));
    }

    /// 文字 `g`: 木より高い所で止まった下界では続けて回さず、休みの明けでも番の外では回さない
    #[test]
    fn lead_needs_a_growing_bound() {
        let mut a = Alloc::default();
        a.note_tree(1.0, 0.0);
        let run = |a: &mut Alloc, t: usize, lb: f64, raised: bool| {
            a.after(1.0, lb, t as f64, 100.0, 1.0e6);
            a.worked(t as f64, raised);
        };
        for t in 1..=4 {
            run(&mut a, t, 10.0 * t as f64, true);
            assert!(a.lead());
        }
        // 上がりが止まる: 最後の上がりまでと同じ手間 (4) を空振りするまでは続ける
        for t in 5..=8 {
            run(&mut a, t, 40.0, false);
            assert_eq!(a.lead(), t < 8);
        }
        assert!(a.want(8.0));
        // また上がれば戻る
        run(&mut a, 9, 50.0, true);
        assert!(a.lead());
        // 木に越されれば休み、明けても番の外では回さない
        a.note_tree(10.0, 1.0e4);
        run(&mut a, 10, 51.0, true);
        assert!(!a.lead() && a.want(20.0));
    }

    /// 配分: 木の方が伸びていれば休み、経過が倍になるまで試し直さない。core だけが伸びていれば続ける
    #[test]
    fn alloc_follows_yield() {
        let mut a = Alloc::default();
        a.note_tree(1.0, 0.0);
        a.note_tree(10.0, 9.0);
        a.after(1.0, 1.0, 10.0, 1000.0, f64::INFINITY);
        assert!(!a.want(19.0) && a.want(20.0));
        let mut a = Alloc::default();
        a.note_tree(1.0, 0.0);
        for t in 1..10 {
            a.after(1.0, t as f64, t as f64, 1000.0, f64::INFINITY);
            assert!(a.want(t as f64));
        }
        // 届くまでの見積もり: 1 単位に 1 ずつ伸びて 9、木は 109 なら残り 100
        let run = |tree: f64, left: f64| {
            let mut a = Alloc::default();
            a.note_tree(0.5, tree);
            (1..10).for_each(|t| a.after(1.0, t as f64, t as f64, left, f64::INFINITY));
            a.late
        };
        // 文字 `f`: 重みは使った時計 ÷ 根まで。根と同じ長さだけ木が進むと、次の番は今までに使った分だけ取れる
        let mut t = Turn::new(20.0, 0.0, 0.0, 0.0);
        t.settle((20.0, 20.5), 0.5, 0.0, (0.0, 1.0), 1.0, 10.0, 0.0);
        t.ramp(0.5, 10.0);
        assert!((t.weight() - 0.05).abs() < 1e-12 && t.due(30.0).is_none() && (t.due(40.5).unwrap() - 0.5).abs() < 1e-9);
        assert!(!run(5.0, 1.0) && !run(100.0, 100.0) && run(1000.0, 100.0));
        // 伸びていない役は、どれだけ残っていても届かない
        let mut a = Alloc::default();
        a.note_tree(0.5, 10.0);
        (1..10).for_each(|t| a.after(1.0, 3.0, t as f64, 1e9, f64::INFINITY));
        assert!(a.late);
    }
}
