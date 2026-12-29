//! `ENOMOTO_MIP_OBJUB` (既定は `kql3h`、`0` で切、analysis/objub_20261226): 解の値 U を、目的の列の境界として前処理と伝播に使う。
//!
//! 目的が連続の列 1 本 z だけの問題 (最小最大の形など) が対象 (`m` でそのほかも)。c x <= U − 定数項 は、U より良い解を 1 つも失わない。文字:
//! - `a`: 前処理の終わりに解があれば、z の境界に U を入れて前処理をかけ直す (いつも)。再スタートに渡す問題にも入れる
//! - `k`: `a` と同じだが、かけ直しも再スタートに渡す境界も、縮みの見積もり ([`estimate`]) が見合うときだけ ([`lap_pays`]・[`restart_pays`])
//! - `l`: z の境界を LP にも残す (文字がなければ LP からは外す)
//! - `n`: ノードの伝播でも z の境界に打ち切り値を入れる
//! - `c`: 解が良くなったら縮みを見積もり直し ([`new_shrink`])、再スタートの損得の式 (`Solver::rr2_value`) で見合えば再スタートする (`a`・`k` と合わせて使う)
//! - `m`: 目的がほかの形の問題にも広げる: 行 Σ c x <= U を足して前処理をかけ、前処理の終わりに外す ([`drop_row`]。`l` なら残す)
//! - `p`: 目的の形を問わず、一時の写しに行 Σ c x <= U (1 列なら境界) を足して伝播とプロービングをかけ、決まった列の境界
//!   だけを問題に写す ([`bounds`])。非零は増えず、外す行もない。目的が連続の列 1 本なら、その境界にも U を入れる ([`put_kept`])
//! - `o`: `c` の見積もりを一番外の元の問題でも測り、そちらで見合えば ([`again_value`]) 今の求解を打ち切って元の問題からやり直す ([`take_again`])。
//!   前処理の済んだ問題では行をまとめ直せないので、同じ解でも縮みが見えない (neos-4532248-waihi の解 167: 0.02 と 0.6)
//! - `f`: 前処理の前に、元の問題で短く解を探し ([`first_solution`])、その値を境界に入れてから前処理する (`a`・`k` と合わせて使う)
//! - `3`: `k` のかけ直しを 1 回で終えず、縮んだ問題での Local-MIP ([`improve`]) → 解が良くなり、縮みが見合えばまたかけ直す、をくり返す
//!   (根の LP の前なので 1 周が軽い。analysis/objub_20261226 の 12 節)
//! - `q`: 縮みの見積もりの中では、全部の 0-1 列を試す LCG のプロービングを飛ばす (早めの 64 本のプロービングは残す)。見積もりの手間のほとんどが
//!   このプロービングだった (piperout-08 で 14 秒のうち 13 秒)。`k` のかけ直しの判定は、見合わなければ、解なしで同じ軽い前処理をした問題とも比べ、
//!   それでも見合わず、プロービングが軽いと見込めれば ([`probe_cheap`])、プロービングも入れて見積もる
//! - `h` (`3` と使う): `3` で見つけた解でかけ直さなければ、その解も捨てる (かけ直さない問題の道筋を既定と同じにする)
//! - `s`: `c` の縮みを、決まる整数列 ÷ 自由な整数列でも測り、非零の割合と大きいほうを使う (既定の `ENOMOTO_MIP_RR2FIX` の `S` と同じ物差し。
//!   残る列が密だと、mushroom-best のように整数列の 97% が決まっても非零の割合は 0.045 にしかならない)
//! - `b`・`d`・`w` (`n` と使う、[`side`]): 目的の列に入れた打ち切り値が理由に入る矛盾の扱い。`b` は分枝の衝突の点数を上げない、`d` は衝突を
//!   溜めに足さない (刈るだけ)、`w` はそれで落ちた子を、LP で打ち切り値に達した子と同じ葉 (`objlim_leaves`) に数える
//! - `e` (`n` と使う): 目的の列の締めを矛盾の検出だけに使う。伝播して矛盾しなければ、締まった境界をその場で全部戻す (LP・分枝・子には渡さない)
//! - `v`: 前の再スタートを決めた時より解が良くなり、見積もりの縮みも大きければ、`ENOMOTO_MIP_RSTPREV` で再スタートを止めない
//!
//! LP から外してよいのは z 自身の境界だけ (z から締まったほかの列の境界は、それを根拠に消えた行があるので残す)。外した LP の点が
//! z > U なら目的の値が打ち切り値を超えるので、刈られる。前処理が目的をほかの列へ移した問題では [`sole`] が `None` になり、外さない。

use super::problem::MipProblem;

fn mode() -> Option<&'static str> {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    V.get_or_init(|| Some(env_str!("ENOMOTO_MIP_OBJUB").unwrap_or("kql3h")).filter(|v| *v != "0" && *v != "off").map(|v| v.to_string())).as_deref()
}

pub(crate) fn has(c: char) -> bool {
    mode().is_some_and(|m| m.contains(c))
}

pub(crate) fn on() -> bool {
    mode().is_some()
}

/// 求解の中に、列の番号で引く記憶や元の問題を持つ文字を使っている ([`super::finaldrop`] が列の番号を詰めると合わなくなる)。`k`・`q`・`l`・`3`・`h` だけなら、
/// 覚えるのは解の値と手間だけで、目的の列は今の問題から毎回探すので、詰めてよい (詰めないと、働かない問題でも既定と道筋が分かれる)
pub(crate) fn keeps_columns() -> bool {
    mode().is_some_and(|m| m.chars().any(|c| !"kql3h".contains(c)))
}

/// `b`・`d`・`w` で見る境界 (目的の列, 上限か, 打ち切り値を使わずに問題の行の伝播だけで出る境界): `n` で、目的が連続の列 1 本のときだけ
pub(crate) fn side(p: &MipProblem) -> Option<(usize, bool, f64)> {
    if !has('n') {
        return None;
    }
    let j = sole(p)?;
    let upper = p.cost[j] > 0.0;
    // 前処理・再スタートが U を入れた境界は、元の境界と区別できないので外してから伝播する (`a`・`k` のとき)
    let mut q = p.clone();
    if pre_on() {
        if upper { q.col_up[j] = f64::INFINITY } else { q.col_lo[j] = f64::NEG_INFINITY }
    }
    let mut d = super::domain::Domain::new(&q);
    d.propagate(&q);
    Some((j, upper, if upper { d.up[j] } else { d.lo[j] }))
}

thread_local! {
    /// 今の衝突の解析で見る境界 ([`side`])。解析の間だけ置く
    pub(crate) static CUT_SIDE: std::cell::Cell<Option<(usize, bool, f64)>> = const { std::cell::Cell::new(None) };
    /// 今の衝突の解析の説明に、打ち切り値から出た目的の列の境界が入った
    pub(crate) static CUT_USED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 前処理に U を入れるか (`a`・`k`)
pub(crate) fn pre_on() -> bool {
    has('a') || has('k')
}

thread_local! {
    /// U を入れた前処理のかけ直しの中か (かけ直しは 1 回だけ)
    pub(crate) static AGAIN: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

thread_local! {
    /// 最後に見積もった (または境界に入れた) 解の値と、見積もりに使った手間の合計
    static LAST: std::cell::Cell<(f64, f64)> = const { std::cell::Cell::new((f64::INFINITY, 0.0)) };
}

thread_local! {
    /// `3`: 求解の始めの手間 ([`begin`])
    static TK0: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
    /// 採らなかった見積もり・解探しの手間の合計 (ns、手間の時計から引いた分。[`unuse`])
    static UNUSED: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
    /// この求解でもう境界を入れたか (前処理のかけ直し・再スタート)。入れた後の再スタートは、見積もらずに新しい解の値を入れる
    static WORKED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

thread_local! {
    /// `p`: 見積もりで求めた境界 (問題の列・行・非零の数, 下限, 上限)。再スタートがそのまま使う。小さい解の値で求め直すまで正しい
    /// (U より良い解だけを残す境界は、より小さい U に対しても正しい)
    static FOUND: std::cell::RefCell<Option<([usize; 3], Vec<f64>, Vec<f64>)>> = const { std::cell::RefCell::new(None) };
}

thread_local! {
    /// `o`: 一番外の元の問題
    static ORIG: std::cell::RefCell<Option<std::rc::Rc<MipProblem>>> = const { std::cell::RefCell::new(None) };
    /// `o`: 元の問題からやり直すと決めた印
    static FROM_ORIG: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `o`: 一番外の求解の始めに元の問題を置く (終わりに `None` を渡して外す)
pub(crate) fn set_orig(p: Option<&MipProblem>) {
    FROM_ORIG.with(|f| f.set(false));
    ORIG.with(|c| *c.borrow_mut() = p.map(|p| std::rc::Rc::new(p.clone())));
}

/// `o`: 元の問題からのやり直しが見合うか。やり直すと木の進みを全部捨てる。後に続く手間を今までと同じ w と見ると、続ければ w、やり直せば縮んだ問題で
/// 初めから 2w (1 − f) なので、縮み `f` が半分を超えるとき。捨てる分を根の LP までの手間だけと見ていた式は、小さい縮みで何度もやり直した
/// (P58 の timtab1 が 7 回・mas74 が 4 回で時間切れ)
pub(crate) fn again_value(f: f64) -> bool {
    f > 0.5
}

/// `o`: 元の問題からやり直すと決めたか (決めたら、求解はそのまま打ち切って返る)
pub(crate) fn from_orig() -> bool {
    FROM_ORIG.with(|f| f.get())
}

pub(crate) fn ask_again() {
    FROM_ORIG.with(|f| f.set(true));
}

/// 印を読んで下ろす
pub(crate) fn take_again() -> bool {
    FROM_ORIG.with(|f| f.replace(false))
}

/// `3`: 一番外の求解の始め (`f` の解探しの前) の手間を記す
pub(crate) fn begin() {
    TK0.with(|c| c.set(crate::ticks::total()));
    UNUSED.with(|c| c.set(0.0));
    PROBE_WORK.with(|c| c.set((0.0, 0.0)));
    BASE.with(|c| c.set(None));
}

/// 採らなかった見積もり・解探しの始めの手間の時計
pub(crate) struct Clock(crate::ticks::Snap, f64);

pub(crate) fn clock() -> Clock {
    Clock(crate::ticks::snap(), crate::ticks::total())
}

/// 見積もり・解探しの結果を採らなかった: 手間の時計を `c` の時点に戻し、使った手間は `OBJUB` の勘定 ([`UNUSED`]) にだけ足す。時計に残すと、手間で決まる
/// 後の段の予算が動き、何も働かない回でも道筋が変わる (HEAD5 の指示 2026-12-27)。実時間の期限は実時間で見るので、超えることはない
pub(crate) fn unuse(c: Clock) {
    let used = crate::ticks::total() - c.1;
    crate::ticks::restore(&c.0);
    UNUSED.with(|u| u.set(u.get() + used));
}

/// 前処理をもう 1 周かけ直すのが見合うか。縮みは `f`、直前の 1 周の手間は `work` (ns)。後に続く手間を今までと同じ w と見て、減る分 f w が、次の周の手間
/// (縮んだ問題なので `work` × (1 − f)) 以上のとき。`3` では w を求解の始めからの手間の全部にする (2 周目からは 1 周が軽いので、直前の周だけを w と見ると、
/// 縮みが半分ないと止まる: waihi の `f` の後は縮み 0.29〜0.34 で止まり、自由な列が 8 千まで減るところを 1.3〜1.5 万のまま解いていた)。
/// 次の周の終わりにも見積もりが要るので、見積もりの手間 `est` (ns) も周の手間に数える (数えないと、前処理が数秒で見積もりが 6〜11 秒の piperout で
/// 何周もしていた)。`3` がなければ 1 周目だけで、次の見積もりはないので w = `work`
pub(crate) fn lap_pays(f: f64, work: f64, est: f64) -> bool {
    if !has('3') {
        return f >= 1.0 - f;
    }
    let w = (crate::ticks::total() - TK0.with(|c| c.get()) + UNUSED.with(|c| c.get())).max(work);
    f > 0.0 && f * w >= (1.0 - f) * (work + est)
}

/// この求解でもう境界を入れたか ([`WORKED`])
pub(crate) fn in_use() -> bool {
    on() && WORKED.with(|c| c.get())
}

/// 解の値を境界に入れた ([`WORKED`])
pub(crate) fn worked() {
    WORKED.with(|c| c.set(true));
}

thread_local! {
    /// `q`: 求解の始めから、全部の 0-1 列のプロービングに使った手間 (ns。本物の前処理の分, 見積もりの分)
    static PROBE_WORK: std::cell::Cell<(f64, f64)> = const { std::cell::Cell::new((0.0, 0.0)) };
    /// `q`: 前に求めた解なしの縮み ([`base_estimate`])
    static BASE: std::cell::Cell<Option<(([usize; 6], [u64; 2]), f64)>> = const { std::cell::Cell::new(None) };
    /// `q`: 見積もりの中でもプロービングを回す ([`with_probe`])
    static FULL: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `q`: 見積もりの中の全部の 0-1 列のプロービングを飛ばすか
pub(crate) fn skip_probe() -> bool {
    has('q') && !FULL.with(|c| c.get())
}

/// `q`: 全部の 0-1 列のプロービングに使った手間を足す
pub(crate) fn note_probe(ns: f64) {
    let est = FULL.with(|c| c.get());
    PROBE_WORK.with(|c| {
        let (a, b) = c.get();
        c.set(if est { (a, b + ns) } else { (a + ns, b) });
    });
}

/// `q`: プロービングも入れた見積もりをしてよいか。手間は本物の前処理のプロービングと同じだけかかると見て、見積もりに使った分との合計が全体の
/// 1/20 まで ([`new_shrink`] と同じ割合)
pub(crate) fn probe_cheap() -> bool {
    let (a, b) = PROBE_WORK.with(|c| c.get());
    (a + b) * 20.0 <= crate::ticks::total() - TK0.with(|c| c.get()) + UNUSED.with(|c| c.get())
}

/// `q`: 解の値を入れないときの縮み ([`estimate`] の割合)。前処理をかけ直す元の問題 `q` と今の問題 `p` が同じなら、前の値を使う
/// (1 周に、手持ちの解と `3` の解で 2 回聞かれる。timok では 1 回 6 秒)
pub(crate) fn base_estimate(p: &MipProblem, q: &MipProblem) -> f64 {
    let b = sole(q).map_or((0.0, 0.0), |j| (q.col_lo[j], q.col_up[j]));
    let key = ([p.n, p.m, p.nnz, q.n, q.m, q.nnz], [b.0.to_bits(), b.1.to_bits()]);
    if let Some((k, f)) = BASE.with(|c| c.get()) {
        if k == key {
            return f;
        }
    }
    let f = estimate(p, q.clone(), None).0;
    BASE.with(|c| c.set(Some((key, f))));
    f
}

/// `q`: `f` の間だけ、見積もりの中でもプロービングを回す
pub(crate) fn with_probe<T>(f: impl FnOnce() -> T) -> T {
    FULL.with(|c| c.set(true));
    let r = f();
    FULL.with(|c| c.set(false));
    r
}

/// 再スタートに渡す境界 `lo`・`up` (問題 `p` の列) に、解の値 `z` も入れるか (HEAD5 の指示 2026-12-27: 見積もりが見合うときだけ)。再スタート自体は
/// もう決まっているので、`z` を入れたときと入れないときの縮みの差 f だけを見る。`cost` は再スタートの手間、`now` は今までの手間 (どちらも秒。後に続く
/// 手間と見る) で、`c` と同じ式 f × now >= cost。`a` か、もう入れた後なら見積もらずに真。使わなければ手間の時計は戻す
pub(crate) fn restart_pays(p: &MipProblem, lo: &[f64], up: &[f64], z: f64, now: f64, cost: f64, verbose: bool) -> bool {
    if has('a') || WORKED.with(|c| c.get()) {
        return true;
    }
    if !z.is_finite() || (sole(p).is_none() && !any_objective()) {
        return false;
    }
    let (t, clk) = (std::time::Instant::now(), clock());
    let mut q = p.clone();
    q.col_lo.copy_from_slice(lo);
    q.col_up.copy_from_slice(up);
    let base = estimate(p, q.clone(), None).0;
    let f = estimate(p, q, Some(z)).0 - base;
    let go = f > 0.0 && f * now >= cost;
    if verbose {
        eprintln!("MIP: OBJUB: restart: the solution value {z:.10e} would reduce {f:.4} more of the nonzeros (estimate {:.3}s), work so far {now:.2}s, restart cost {cost:.2}s; {}", t.elapsed().as_secs_f64(), if go { "used" } else { "not used" });
    }
    if go {
        worked();
    } else {
        unuse(clk);
    }
    go
}

/// 一番外の求解の始めに呼ぶ
pub(crate) fn reset() {
    WORKED.with(|c| c.set(false));
    LAST.with(|c| c.set((f64::INFINITY, 0.0)));
    FOUND.with(|c| *c.borrow_mut() = None);
}

/// `f`: 元の問題 `p` で FJ + Local-MIP を短く回し (枠は 1 スレッドの前処理の中の解探しと同じ)、見つけた解の値を目的の列の境界に入れた問題と、値・解を返す。
/// 開始解や打ち切り値をもらっているとき・解が見つからないとき・境界が締まらないときは `None`
pub(crate) fn first_solution(p: &MipProblem, params: &super::solver::MipParams, t0: std::time::Instant) -> Option<(MipProblem, f64, Vec<f64>)> {
    if (sole(p).is_none() && !has('m')) || params.cutoff.is_finite() || super::RESTART_SOL.with(|s| s.borrow().is_some()) || super::heuristics::fj_feas_extend(p) {
        return None;
    }
    let win = tunable!("ENOMOTO_T_MIP_PRE1T_FJ_MAX", 5.0, f64);
    let cap = if params.time_limit.is_finite() { win.min(tunable!("ENOMOTO_T_MIP_FJ_TIME_FRAC", 0.05, f64) * params.time_limit) } else { win };
    let x = super::prechain::fj_first(p, cap, params.seed ^ 0x3C6E_F372_FE94_F82B);
    let mut q = p.clone();
    let u = x.as_ref().map(|x| p.objective(x));
    let moved = u.is_some_and(|u| put_kept(&mut q, u));
    if params.verbose {
        eprintln!("MIP: OBJUB f: {} before the presolve ({:.2}s){}", u.map_or("no solution".to_string(), |u| format!("solution {u:.10e}")), t0.elapsed().as_secs_f64(), if moved { "; its value bounds the objective column" } else { "" });
    }
    moved.then(|| (q, u.unwrap(), x.unwrap()))
}

/// `3`: 前処理の後の問題 `q` で、値 `z` (なければ最初の解) より良い解を Local-MIP で探す。手間は、この周の前処理の手間 `work` (ns) と、
/// 1 スレッドの前処理の中の解探しの枠の小さい方まで。手間の時計で止めるので、1 スレッドでは走るたびに同じ。`left` は残りの秒 (番人)
pub(crate) fn improve(q: &MipProblem, z: Option<f64>, params: &super::solver::MipParams, work: f64, left: f64) -> Option<Vec<f64>> {
    let win = tunable!("ENOMOTO_T_MIP_PRE1T_FJ_MAX", 5.0, f64);
    let base = params.tl_base.min(params.time_limit);
    let cap = if base.is_finite() { win.min(tunable!("ENOMOTO_T_MIP_FJ_TIME_FRAC", 0.05, f64) * base) } else { win };
    let budget = (cap * 1e9).min(work);
    if budget <= 0.0 || left <= 0.0 || (0..q.n).all(|j| q.col_lo[j] == q.col_up[j]) {
        return None;
    }
    let mut b = q.clone();
    if let Some(z) = z {
        put_kept(&mut b, z);
    }
    let (t, tk) = (std::time::Instant::now(), crate::ticks::total());
    let vprev = crate::ticks::vclock();
    crate::ticks::set_vclock(true);
    let end = t + crate::cancel::secs(left.min(1e9));
    let x = super::localmip::LocalMip::new(&b, &b.col_lo, &b.col_up, params.seed ^ 0xA54F_F53A_5F1D_36F1, true).and_then(|mut lm| {
        lm.count_full = true;
        lm.run_work_until(budget, end, None, &|_| {});
        lm.res.best.take()
    });
    crate::ticks::set_vclock(vprev);
    let x = x.filter(|x| q.is_feasible(x, 1e-6));
    if params.verbose {
        eprintln!(
            "MIP: OBJUB 3: Local-MIP in the presolved problem from {}: {} ({:.2}s, {:.3} of {:.3} tick-s)",
            z.map_or("nothing".to_string(), |z| format!("{z:.10e}")),
            x.as_ref().map_or("no solution".to_string(), |x| format!("{:.10e}", q.objective(x))),
            t.elapsed().as_secs_f64(),
            (crate::ticks::total() - tk) * 1e-9,
            budget * 1e-9
        );
    }
    x
}

/// 目的がどの形でも使うか (`m`・`p`)
pub(crate) fn any_objective() -> bool {
    has('m') || has('p')
}

/// `p`: 解の値 `z` より悪い点を捨てたときに成り立つ列の境界。`p` の写しにだけ目的の行を足し ([`put`])、行の伝播・早いプロービング
/// ([`super::quick_probe_fixings`])・LCG のプロービング ([`super::prelcg::lcg_probe`]) をかける。連続列は 1 点に決まったときだけ締める
/// (打ち切り値を連続列の境界に言い直しただけのものは LP に入ると害がある: objprop_20261124 の mas76)。`z` を与えた解は残る。
/// 目的の行を足せなければ `None`、`z` 以下の点がないと示せれば `Some(None)`
pub(crate) fn bounds(p: &MipProblem, z: f64, verbose: bool) -> Option<Option<(Vec<f64>, Vec<f64>)>> {
    let _keep = super::EstimateGuard::new();
    let mut q = p.clone();
    // (1 列の境界は、呼び出し側がもう入れていることがある)
    if !put(&mut q, z) && sole(p).is_none() {
        return None;
    }
    if super::quick_probe_fixings(&mut q, false, false).is_none() {
        return Some(None);
    }
    // (この写しの結果が、前処理のプロービングの使い回しと「最初の P か」の印に混ざらないようにする)
    let r = super::prelcg::isolated_probe(&q, verbose, "OBJUB p");
    if !r.root_ok || r.out.infeasible {
        return Some(None);
    }
    // 並べたプロービングの写し (スレッドごと) の空きは、解放しても OS に戻らない
    if super::solver::mip_threads() > 1 {
        crate::memguard::trim();
    }
    let (mut lo, mut up) = (p.col_lo.clone(), p.col_up.clone());
    for j in 0..p.n {
        let (l, u) = (q.col_lo[j].max(r.slo[j]), q.col_up[j].min(r.sup[j]));
        if p.is_int[j] {
            let (l, u) = ((l - 1e-6).ceil(), (u + 1e-6).floor());
            if l > u {
                return Some(None);
            }
            lo[j] = lo[j].max(l);
            up[j] = up[j].min(u);
        } else if lo[j] < up[j] && l >= u {
            let v = (0.5 * (l + u)).clamp(lo[j], up[j]);
            (lo[j], up[j]) = (v, v);
        }
    }
    Some(Some((lo, up)))
}

/// `p`: 解の値 `z` で決まる境界を問題 `q` に写す。締まった列があれば真
pub(crate) fn tighten(q: &mut MipProblem, z: f64, verbose: bool) -> bool {
    // 見積もりで求めた境界があれば使う (同じ問題・同じ値)
    let id = [q.n, q.m, q.nnz];
    let b = FOUND.with(|c| c.borrow_mut().take()).filter(|f| f.0 == id).map(|(_, l, u)| (l, u)).or_else(|| bounds(q, z, verbose).flatten());
    let Some((lo, up)) = b else { return false };
    let k = (0..q.n).filter(|&j| lo[j] > q.col_lo[j] || up[j] < q.col_up[j]).count();
    let fx = (0..q.n).filter(|&j| q.col_lo[j] < q.col_up[j] && lo[j] >= up[j]).count();
    if verbose {
        eprintln!("MIP: OBJUB p: the solution value {z:.10e} tightens {k} columns ({fx} fixed) without a row");
    }
    (q.col_lo, q.col_up) = (lo, up);
    k > 0
}

/// `p`: 再スタートに渡す境界 `glo`・`gup` (問題 `p` の列) に、見積もりで求めた境界を重ねる。見積もりがなければ `z` で求める。
/// 締まった列の数を返す
pub(crate) fn apply_to_restart(p: &MipProblem, glo: &mut [f64], gup: &mut [f64], z: f64, verbose: bool) -> usize {
    let id = [p.n, p.m, p.nnz];
    let b = FOUND.with(|c| c.borrow_mut().take()).filter(|f| f.0 == id).map(|(_, l, u)| (l, u)).or_else(|| {
        if !(z < LAST.with(|c| c.get()).0) {
            return None;
        }
        let mut q = p.clone();
        q.col_lo.copy_from_slice(glo);
        q.col_up.copy_from_slice(gup);
        bounds(&q, z, verbose).flatten()
    });
    let Some((lo, up)) = b else { return 0 };
    let mut k = 0;
    for j in 0..p.n {
        let (l, u) = (glo[j].max(lo[j]), gup[j].min(up[j]));
        if l <= u && (l > glo[j] || u < gup[j]) {
            (glo[j], gup[j]) = (l, u);
            k += 1;
        }
    }
    k
}

/// 値 `z` を境界に入れたことを記す (同じ値で見積もり直さない)
pub(crate) fn note(z: f64) {
    LAST.with(|c| c.set((c.get().0.min(z), c.get().1)));
}

/// `c`: 解の値 `z` が前に見積もった値より良ければ、今の大域的な境界 `lo`・`up` にそれを足した縮みを見積もって返す (許容誤差の分しか良くなっていなければ `None`)。
/// 見積もりの手間の合計は全体の 1/20 まで (届かなければ後の機会に回す)。`now` は求解の始めからの秒 (1 スレッドは手間の秒、2 スレッド以上は経過秒。
/// 見積もりの手間には、並べたプロービングを待った手間も入れる ([`crate::ticks::total_with_wait`]。入れないと、swath1 で 1 秒の見積もりが 0.085 秒に見えていた))
pub(crate) fn new_shrink(p: &MipProblem, lo: &[f64], up: &[f64], z: f64, now: impl Fn() -> f64) -> Option<((f64, usize, usize), Option<f64>)> {
    let (last, work) = LAST.with(|c| c.get());
    if !(z < last - super::domain::FEASTOL * z.abs().max(1.0)) || work * 20.0 > now() {
        return None;
    }
    if sole(p).is_none() && !any_objective() {
        return None;
    }
    // 手間は、並べたプロービングを待った分も入れて数える (経過秒で測ると、台の混み具合で見積もりの回数が変わる)
    let t0 = crate::ticks::total_with_wait();
    let mut q = p.clone();
    q.col_lo.copy_from_slice(lo);
    q.col_up.copy_from_slice(up);
    // `s`: 整数列の割合と大きいほう
    let pick = |(f, cols, rows, ints): (f64, usize, usize, f64)| (if has('s') { f.max(ints) } else { f }, cols, rows);
    // `o`: 元の問題からやり直したときの縮みも、今の問題に対して測る (プロービングは重いので、軽い前処理だけで)
    let orig = ORIG.with(|c| c.borrow().clone()).map(|o| pick(estimate_int(&q, (*o).clone(), Some(z), false)).0);
    let r = pick(estimate_int(p, q, Some(z), true));
    LAST.with(|c| c.set((z, work + (crate::ticks::total_with_wait() - t0) * 1e-9)));
    Some((r, orig))
}

/// 目的が決まっていない連続の列 1 本だけなら、その列。決まった列の費用は定数なので見ない
pub(crate) fn sole(p: &MipProblem) -> Option<usize> {
    let mut it = (0..p.n).filter(|&j| p.cost[j] != 0.0 && p.col_lo[j] < p.col_up[j]);
    let j = it.next()?;
    (it.next().is_none() && !p.is_int[j]).then_some(j)
}

/// 目的の値 `z` に当たる列 `j` の値 (決まった列の費用を引く)
pub(crate) fn col_value(p: &MipProblem, j: usize, z: f64) -> f64 {
    let fixed: f64 = (0..p.n).filter(|&k| k != j && p.cost[k] != 0.0).map(|k| p.cost[k] * p.col_lo[k]).sum();
    (z - p.offset - fixed) / p.cost[j]
}

/// 列 `j` の境界を、目的が悪くなる側だけ `v` まで締める。締まったら真
pub(crate) fn clamp(cost: f64, lo: &mut f64, up: &mut f64, v: f64) -> bool {
    if !v.is_finite() {
        return false;
    }
    // 計算の丸め (62.000000000000114 など) を落とす。境界が整数でないと暗黙の整数列でなくなり、目的の刻みを失う (fuzz_objub.py 種 1235)
    let r = (v * 1024.0).round() / 1024.0;
    let v = if (v - r).abs() <= 1e-9 * v.abs().max(1.0) { r } else { v };
    if cost > 0.0 && v < *up {
        *up = v.max(*lo);
        true
    } else if cost < 0.0 && v > *lo {
        *lo = v.min(*up);
        true
    } else {
        false
    }
}

/// 解の値 `z` を問題 `q` に入れる: 目的が連続の列 1 本ならその境界、そうでなければ (`m`) 行 Σ c x <= z。締まれば真
pub(crate) fn put(q: &mut MipProblem, z: f64) -> bool {
    if let Some(j) = sole(q) {
        let v = col_value(q, j, z);
        return clamp(q.cost[j], &mut q.col_lo[j], &mut q.col_up[j], v);
    }
    let Some((r, b)) = row(q, z) else { return false };
    let (mut rows, mut lo, mut up) = (q.rows.clone(), std::mem::take(&mut q.row_lo), std::mem::take(&mut q.row_up));
    rows.push(r);
    lo.push(f64::NEG_INFINITY);
    up.push(b);
    let mut n = MipProblem::from_rows(std::mem::take(&mut q.col_lo), std::mem::take(&mut q.col_up), std::mem::take(&mut q.cost), q.offset, q.sense_sign, std::mem::take(&mut q.is_int), rows, lo, up);
    n.conflict_edges = std::mem::take(&mut q.conflict_edges);
    n.implied_bounds = std::mem::take(&mut q.implied_bounds);
    *q = n;
    true
}

/// 前処理に渡す問題 `q` に、解の値 `z` を入れる: 目的が連続の列 1 本ならいつもその境界 (大 M の係数を締めるのに要る)、そうでなければ
/// `m` のときだけ目的の行 (`p` だけなら入れない)。締まれば真
pub(crate) fn put_kept(q: &mut MipProblem, z: f64) -> bool {
    (sole(q).is_some() || has('m')) && put(q, z)
}

/// `m`: 目的の行 (係数, 上限)。上限は `z` の丸めの分だけ緩める (`z` を与えた解を外さないため)。自由な費用つきの列がなければ `None`
pub(crate) fn row(p: &MipProblem, z: f64) -> Option<(Vec<(usize, f64)>, f64)> {
    if !any_objective() || !z.is_finite() || !(0..p.n).any(|j| p.cost[j] != 0.0 && p.col_lo[j] < p.col_up[j]) {
        return None;
    }
    let r: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
    let b = z - p.offset;
    Some((r, b + 1e-9 * b.abs().max(1.0)))
}

/// `m`: 前処理の終わりに、目的の行を外す。自由な列の係数が費用の定数倍で、右辺が打ち切り値 `cutoff` 以上 (= 打ち切り値で必ず守られる) の
/// 行だけを外すので、前処理が代入などで形を変えていても正しい (係数を締められて定数倍でなくなった行は残る)。外した行の数を返す
pub(crate) fn drop_row(p: MipProblem, cutoff: f64, verbose: bool) -> MipProblem {
    if !has('m') || has('l') || !cutoff.is_finite() {
        return p;
    }
    let free = |j: usize| p.col_lo[j] < p.col_up[j];
    let nc = (0..p.n).filter(|&j| p.cost[j] != 0.0 && free(j)).count();
    let base: f64 = p.offset + (0..p.n).filter(|&j| p.cost[j] != 0.0 && !free(j)).map(|j| p.cost[j] * p.col_lo[j]).sum::<f64>();
    let is_obj = |i: usize| {
        let (mut k, mut cnt, mut act) = (0.0f64, 0usize, 0.0f64);
        for &(j, a) in &p.rows[i] {
            if !free(j) {
                act += a * p.col_lo[j];
                continue;
            }
            if p.cost[j] == 0.0 {
                return false;
            }
            let r = a / p.cost[j];
            if cnt == 0 {
                k = r;
            } else if (r - k).abs() > 1e-12 * k.abs() {
                return false;
            }
            cnt += 1;
        }
        // k > 0 なら上限だけ、k < 0 なら下限だけの行 (反対側もあれば目的の下限を兼ねるので残す)
        let (b, other) = if k > 0.0 { (p.row_up[i], p.row_lo[i] == f64::NEG_INFINITY) } else { (p.row_lo[i], p.row_up[i] == f64::INFINITY) };
        nc >= 2 && cnt == nc && other && (b - act) / k + base >= cutoff - 1e-9 * cutoff.abs().max(1.0)
    };
    let keep: Vec<bool> = (0..p.m).map(|i| !is_obj(i)).collect();
    let gone = keep.iter().filter(|&&k| !k).count();
    if verbose {
        eprintln!("MIP: OBJUB m: {gone} objective rows removed after the presolve ({nc} free columns with a cost)");
    }
    if gone == 0 { p } else { super::keep_rows(p, &keep) }
}

/// LP で外す境界 (列, 上限か, LP に見せる値)。打ち切り値が今の境界以下なら、境界を超えた点は打ち切り値で必ず刈られるので無限にする。
/// そうでなければ問題の境界のまま据える (後から伝播で締まっても LP には渡さない)
/// 打ち切り値がなく問題の境界も無限なら、呼び出し側が始めの伝播の後の境界に替える (`x` のように働く文字のない値を与えると、この処理だけになる)
pub(crate) fn lp_hide(p: &MipProblem, cutoff: f64) -> Option<(usize, bool, f64)> {
    if !on() || has('l') {
        return None;
    }
    let j = sole(p)?;
    let upper = p.cost[j] > 0.0;
    let b = if upper { p.col_up[j] } else { p.col_lo[j] };
    let v = if cutoff.is_finite() { col_value(p, j, cutoff) } else { f64::NAN };
    let tol = 1e-9 * v.abs().max(1.0);
    let covered = if upper { v <= b + tol } else { v >= b - tol };
    Some((j, upper, if !covered { b } else if upper { f64::INFINITY } else { f64::NEG_INFINITY }))
}

/// 縮みの見積もり: `z` があれば解の値として入れて ([`put`]、`p` なら決まった境界も写して)、写しに軽い前処理 (プロービング・LP なし) と早い
/// プロービング ([`super::quick_probe_fixings`]) を実際にかけ、減る非零の割合 (決まる列の分と、いつも成り立つようになる行の分) を返す。
/// `(割合, 新しく決まる列, 要らなくなる行)`。実行不能なら割合 1。伝播とプロービングだけでは足りない: neos-4532248-waihi では、前処理が
/// 大 M の係数を U まで締めて (8.8 万個) 行をまとめた後のプロービングで初めて 76187 列が決まる (締める前は LCG のプロービングでも 1750 列)
/// `q` は前処理をかけ直すことになる問題 (再スタートなら `p` の境界を今の大域的なものにした写し、前処理の終わりなら元の問題)。減る割合は
/// 今の問題 `p` に対して数える (元の問題のほうが大きければ負にもなる)
pub(crate) fn estimate(p: &MipProblem, q: MipProblem, z: Option<f64>) -> (f64, usize, usize) {
    let (f, cols, rows, _) = estimate_int(p, q, z, true);
    (f, cols, rows)
}

/// [`estimate`] に、新しく決まる整数列 ÷ 今の問題の自由な整数列を足したもの。`probe` が偽なら `p` のプロービング ([`bounds`]) をしない
/// 前処理の記憶は残さない ([`super::EstimateGuard`])
fn estimate_int(p: &MipProblem, mut q: MipProblem, z: Option<f64>, probe: bool) -> (f64, usize, usize, f64) {
    let _keep = super::EstimateGuard::new();
    // 今の境界で残る非零・行・列の数 (決まった列と、いつも成り立つ行を除く)
    let live = |q: &MipProblem| {
        let mut d = super::domain::Domain::new(q);
        if !d.propagate(q) {
            return None;
        }
        let (mut nnz, mut rows) = (0usize, 0usize);
        for i in 0..q.m {
            let (mut lo, mut up, mut k) = (0.0f64, 0.0f64, 0usize);
            for &(c, a) in &q.rows[i] {
                k += (d.lo[c] < d.up[c]) as usize;
                let (l, u) = if a > 0.0 { (a * d.lo[c], a * d.up[c]) } else { (a * d.up[c], a * d.lo[c]) };
                lo += l;
                up += u;
            }
            let side = |b: f64| if b.is_finite() { b.abs() } else { 0.0 };
            let t = 1e-9 * (1.0 + side(q.row_lo[i]).max(side(q.row_up[i])));
            if k > 0 && !(lo >= q.row_lo[i] - t && up <= q.row_up[i] + t) {
                nnz += k;
                rows += 1;
            }
        }
        crate::ticks::add(crate::ticks::PRE, q.nnz as u64);
        let free = |c: &usize| d.lo[*c] < d.up[*c];
        Some((nnz, rows, (0..q.n).filter(free).count(), (0..q.n).filter(free).filter(|&c| q.is_int[c]).count()))
    };
    // 診断 `ENOMOTO_MIP_DEBUG_ESTSTAGE`: 段ごとの縮みと手間 (実時間・手間の時計) を出す。数えの分は時計から戻す
    let diag = env_str!("ENOMOTO_MIP_DEBUG_ESTSTAGE").is_some();
    let mut mark = (std::time::Instant::now(), crate::ticks::total_with_wait());
    let mut stage = |name: &str, a: usize, q: &MipProblem| {
        if diag {
            let (s, k) = (mark.0.elapsed().as_secs_f64(), (crate::ticks::total_with_wait() - mark.1) * 1e-9);
            let c = crate::ticks::snap();
            let f = live(q).map_or(1.0, |b| 1.0 - b.0 as f64 / a.max(1) as f64);
            crate::ticks::restore(&c);
            eprintln!("MIP: ESTSTAGE {name}: solution {}, reduction {f:.4}, {s:.3}s, {k:.3} tick-s ({} of {} nonzeros)", z.map_or("none".to_string(), |z| format!("{z:.6e}")), q.nnz, p.nnz);
            mark = (std::time::Instant::now(), crate::ticks::total_with_wait());
        }
    };
    let Some(a) = live(p) else { return (1.0, p.n, p.m, 1.0) };
    stage("count", a.0, &q);
    let share = |b: (usize, usize, usize, usize)| (1.0 - b.0 as f64 / a.0.max(1) as f64, a.2.saturating_sub(b.2), a.1.saturating_sub(b.1), a.3.saturating_sub(b.3) as f64 / a.3.max(1) as f64);
    // `p`: 実際に写す境界を求めて、再スタートのために取っておく
    if let (true, Some(z)) = (has('p') && probe, z) {
        match bounds(&q, z, false) {
            Some(Some((lo, up))) => {
                FOUND.with(|c| *c.borrow_mut() = Some(([q.n, q.m, q.nnz], lo.clone(), up.clone())));
                (q.col_lo, q.col_up) = (lo, up);
            }
            Some(None) => return share((0, 0, 0, 0)),
            None => {}
        }
    }
    if let Some(z) = z {
        put_kept(&mut q, z);
    }
    stage("bound", a.0, &q);
    let Some(mut q) = super::light_presolve(q) else { return share((0, 0, 0, 0)) };
    stage("light", a.0, &q);
    // (`q` では、軽い前処理の中でもうかけた早めのプロービングをくり返さない)
    if !skip_probe() && super::quick_probe_fixings(&mut q, false, false).is_none() {
        return share((0, 0, 0, 0));
    }
    stage("probe", a.0, &q);
    // (足した目的の行は数えない)
    let q = match z {
        Some(z) => drop_row(q, z, false),
        None => q,
    };
    share(live(&q).unwrap_or((0, 0, 0, 0)))
}

/// 診断 `ENOMOTO_MIP_DEBUG_ESTLEAK`: 元の問題 `p` と前処理の後の問題 `q` で見積もりを空回しし、手間の時計を元へ戻す
pub(crate) fn estimate_dry(p: &MipProblem, q: &MipProblem, verbose: bool) {
    let t0 = std::time::Instant::now();
    let clock = crate::ticks::snap();
    let (a, b) = (estimate(q, p.clone(), None), estimate(q, q.clone(), None));
    crate::ticks::restore(&clock);
    if verbose {
        eprintln!("MIP: ESTLEAK: dry estimates {:.4} and {:.4} ({:.3}s)", a.0, b.0, t0.elapsed().as_secs_f64());
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 最小最大の形: z >= 10 y_i、U = 5 なら y は全部 0 に決まり、行も要らなくなる
    #[test]
    fn estimate_counts_the_big_m_columns() {
        let rows: Vec<Vec<(usize, f64)>> = (1..5).map(|k| vec![(0, 1.0), (k, -10.0)]).collect();
        let p = MipProblem::from_rows(vec![0.0; 5], vec![f64::INFINITY, 1.0, 1.0, 1.0, 1.0], vec![1.0, 0.0, 0.0, 0.0, 0.0], 0.0, 1.0, vec![false, true, true, true, true], rows, vec![0.0; 4], vec![f64::INFINITY; 4]);
        assert_eq!(sole(&p), Some(0));
        assert_eq!(col_value(&p, 0, 5.0), 5.0);
        let (f, c, r) = estimate(&p, p.clone(), Some(5.0));
        assert_eq!((f, r), (1.0, 4));
        assert!(c >= 4);
        // 緩い上限は、上限なしと同じ縮み (この問題は軽い前処理の双対の固定だけでも縮むので、0 にはならない)
        assert_eq!(estimate(&p, p.clone(), Some(20.0)), estimate(&p, p.clone(), None));
        // 整数列は 4 本とも決まる
        assert_eq!(estimate_int(&p, p.clone(), Some(5.0), true).3, 1.0);
    }
}
