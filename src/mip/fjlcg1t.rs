//! 試作 `ENOMOTO_MIP_FJLCG1T` (既定は切、analysis/structheur_20261218 の 8・9 節。HEAD5 経由の利用者の判断 (i)、2026-12-18): 1 スレッドの
//! 求解でも FJLCG (FJ・Local-MIP・LCG と、構造を使う解探しの腕 [`super::fjlcg::XArm`]) を回す。
//!
//! きっかけ: 4T では PRECHAIN のスレッドの FJLCG が根の間ずっと回る (ns1760995 は 76 秒で Local-MIP が −253.6 → −488.7)。1T では FJLCG が
//! 回らず、根の LP が 300 秒終わらない間 Local-MIP に時間がまったく回らない (同じ問題が 1T では −253.6 のまま)。
//!
//! 形: PRECHAIN の worker を 1 本立て ([`super::prechain::Baton`])、主が「渡す所」で秒を渡すと worker がその秒だけ腕を回して返す
//! (同時に動く CPU は常に 1 本。worker の腕の配分はそのまま FJLCG の成果 ÷ 秒の Thompson 抽出)。渡す所は
//! - 根の LP の反復の合間 ([`crate::cancel::with_yield`])
//! - 根のカットのループの各ラウンドの受け取り口 (worker の解を主が受け取る所)
//!
//! 何秒渡すか (新しい閾値・率は置かない):
//! - worker の取り分 w = (当たった回 + 2 m0) / (渡した回 + 2)。当たりは 1 回の間に連鎖の最良が良くなったこと (T1PRIMAL の h と同じ)。事前の平均 m0 は「一般の線形 (general linear) でない行の割合」(型の判定 [`super::structype`])。0-1 の列を含む行が
//!   多いほど局所探索の当たりを見込む (型の割合は事前にだけ使う)。
//! - 根に入ってからの主の秒 T と、worker が使った秒 S について、w T − S (貯え) が腕の 1 回の長さ (FJ の 1 切れ
//!   `ENOMOTO_T_MIP_FJ_MIX_SLICE`、0.2 秒) 以上たまったら、貯えの分を渡す (T1PRIMAL と同じ貯えの形)。易しい問題では貯えがたまる前に根が終わる。
//!   (始めの版は 1 回の長さを直前の 1 回が使った秒にしていた。最初の 1 回は版の用意 (FJ_P3 の問題・Local-MIP を作る) を含んで長く、
//!   ns1760995 では 9 秒 → 37 秒と伸びて、根の LP の 134 秒で 2 回しか渡らなかった。用意は腕の 1 回の長さではないので外した)
//! - 木に入ったら連鎖は今の 4T と同じに止まる (PRECHAIN の `r` なら続く)。
use std::cell::RefCell;
use std::time::Instant;

/// 試作を使うか (`ENOMOTO_MIP_FJLCG1T`、`0`・`off` は切)
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_FJLCG1T").is_some_and(|v| v != "0" && v != "off")
}

/// 値の文字 (analysis/structheur_20261218 の 13 節、易しい問題で上乗せを出さない形の試作。HEAD5 経由の利用者の依頼):
/// - `s`: 貯えのもとの主の秒 T を、主の側の成果 (暫定解の改善・全体の下界の上がり) が止まっていた秒だけにする。受け取り口 (根のカットの
///   各ラウンド) ごとに、前の口から暫定解か下界が動いていれば、その間の秒は数えない。根の LP の合間 (下界・暫定解が見えない) は止まっている側に数える。
///   主が自分で進んでいる間は worker に時間を回さない (易しい問題は根のカットで下界が毎回動く)。
/// - `g`: 取り分 w に、最後に見た相対ギャップ g (0〜1、暫定解がなければ 1) を掛ける。ギャップが小さい (ほぼ解けた) 問題では渡さない。
/// - `u`: 最初の 1 回は、貯えが worker の用意の秒の見積もり (前処理の 1 スレッドの FJ・Local-MIP の窓が使った秒、
///   [`super::prechain::pre1t_secs`]) 以上になってから渡す (rent-or-buy: 用意は 1 回きりの買いの費用)。最初の 1 回は版を替えて探し
///   始める用意 (FJ_P3 の問題・Local-MIP を作る) を含み、渡した秒を越えて使われた (air03 1T で 2.3 秒、nw04 で 3.7 秒)。
/// - `a`: 当たりを 0/1 でなく、縮めたギャップの割合で数える: (主の暫定解 − 新しい連鎖の最良) ÷ (主の暫定解 − 全体の下界)、0〜1。
///   主の暫定解がない、または下界が見えていない (根の LP の合間で受け取り口をまだ通っていない) ときは 1。主より良くならない回は 0 (今と同じ)。
///   易しい問題 (exp-1-500-5-5 は当たり 7 回なのに時間もノードも得なし) で、小さな改善が当たり 1 と数えられて取り分が高いままになるのを抑える。
///   (13 節の始めの「改善の量 (相対)」は、前の連鎖の最良に対する目的値の相対の差で、ギャップの割合ではなかった)
/// `p`: 交互の連鎖の worker は FJ_P3 の問題を作らず、根の問題のまま探す (作る秒が最初の 1 回を渡した秒より長くした。air03 1T で 2.26 秒)
pub(crate) fn skip_p3() -> bool {
    has('p')
}

fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_FJLCG1T").is_some_and(|v| v.contains(c))
}

struct St {
    /// 根に入った時刻 (主の秒を数える始め)
    t0: Instant,
    /// worker が使った秒・渡した回・成果の和・腕の 1 回の長さ (FJ の 1 切れ)
    spent: f64,
    n: f64,
    gain: f64,
    unit: f64,
    /// 事前の平均 (一般の線形でない行の割合)
    m0: f64,
    /// 計測: 根の LP の合間で渡した回
    n_lp: u64,
    /// `s`・`g`: 前の口の時刻 (worker の秒を除くため、渡した後に置き直す)、主の成果が止まっていた秒の和、前の口で見た (暫定解, 下界)、
    /// 最後に見た相対ギャップ
    last_t: Instant,
    stalled: f64,
    last_sig: Option<(Option<f64>, f64)>,
    gap: f64,
    verbose: bool,
}

thread_local! {
    static ST: RefCell<Option<St>> = const { RefCell::new(None) };
}

/// 根に入ったとき (連鎖を根の問題に付け替えた後) に呼ぶ。`p` は根の問題
pub(crate) fn begin(p: &super::problem::MipProblem, verbose: bool) {
    let st = super::structype::analyze(p);
    let m0 = (1.0 - st.class_share(super::structype::RowClass::GeneralLinear)).clamp(0.0, 1.0);
    let slice = tunable!("ENOMOTO_T_MIP_FJ_MIX_SLICE", 0.2, f64).max(0.01);
    ST.with(|s| *s.borrow_mut() = Some(St { t0: Instant::now(), spent: 0.0, n: 0.0, gain: 0.0, unit: slice, m0, n_lp: 0, verbose, last_t: Instant::now(), stalled: 0.0, last_sig: None, gap: 1.0 }));
    if verbose {
        eprintln!("MIP: FJLCG1T: started at the root (prior share {m0:.3} = 1 - general linear rows)");
    }
}

/// 渡す所で呼ぶ。貯えが 1 回の長さ以上なら worker に渡す。`in_lp` は根の LP の合間か (計測)
/// `sig` は受け取り口で主が見た (暫定解の目的値, 全体の下界)。根の LP の合間は `None`
pub(crate) fn tick(in_lp: bool, sig: Option<(Option<f64>, f64)>) {
    let due = ST.with(|s| {
        let mut s = s.borrow_mut();
        let s = s.as_mut()?;
        // `s`: 前の口から主の成果が動いていなければ、その間の秒を止まっていた秒に足す
        let now = Instant::now();
        let dt = now.saturating_duration_since(s.last_t).as_secs_f64();
        s.last_t = now;
        let moved = match (sig, s.last_sig) {
            (Some((z, lb)), Some((z0, lb0))) => z.zip(z0).map_or(z.is_some() && z0.is_none(), |(a, b)| a < b) || lb > lb0,
            _ => false,
        };
        if !moved {
            s.stalled += dt;
        }
        if let Some((z, lb)) = sig {
            s.last_sig = Some((z, lb));
            s.gap = super::gapalloc::gap(z, lb).min(1.0);
        }
        let main = if has('s') { s.stalled } else { s.t0.elapsed().as_secs_f64() - s.spent };
        let mut w = (s.gain + 2.0 * s.m0) / (s.n + 2.0);
        if has('g') {
            w *= s.gap;
        }
        let bank = w * main - s.spent;
        let need = if has('u') && s.n == 0.0 { s.unit.max(super::prechain::pre1t_secs()) } else { s.unit };
        (bank >= need).then_some(bank)
    });
    let Some(secs) = due else { return };
    if !super::prechain::baton_on() {
        return;
    }
    let z0 = super::prechain::chain_best_z();
    let used = super::prechain::baton_give(secs);
    let z1 = super::prechain::chain_best_z();
    // 当たり (1 回の間に連鎖の最良が良くなったか)。改善の量 (相対) にすると、少しずつ良くなる回が外れに近く数えられて
    // 取り分が下がり続けた (ns1760995 1T: 9 回で成果の和 0.8、取り分 0.25)。主の側の当たりの率と比べる形ではないので、当たりの率にする
    // 当たりは主の暫定解 (最後に受け取り口で見た値) より良くなった時だけ (連鎖が自分の系統を磨いて主より悪いまま良くなった回は数えない。
    // qnet1 1T: 主より悪い改善を当たりに数えて、取り分が 0.66 のまま 5 回渡していた)
    let (zm, lbm) = ST.with(|s| s.borrow().as_ref().and_then(|s| s.last_sig).map_or((None, None), |(z, lb)| (z, Some(lb))));
    let hit = |b: f64| -> f64 {
        // `a`: 縮めたギャップの割合 (主の暫定解か下界が見えていなければ 1)
        match (has('a'), zm, lbm) {
            (true, Some(m), Some(lb)) if lb.is_finite() && m - lb > 0.0 => ((m - b) / (m - lb)).clamp(0.0, 1.0),
            _ => 1.0,
        }
    };
    let r: f64 = match (z0, z1) {
        (None, Some(b)) if zm.is_none_or(|m| b < m) => hit(b),
        (Some(a), Some(b)) if b < a && zm.is_none_or(|m| b < m) => hit(b),
        _ => 0.0,
    };
    ST.with(|s| {
        if let Some(s) = s.borrow_mut().as_mut() {
            s.spent += used;
            s.n += 1.0;
            s.gain += r;
            s.n_lp += u64::from(in_lp);
            // worker の秒は主の秒に数えない
            s.last_t = Instant::now();
        }
    });
}

/// 根の LP を解く `f` を、反復の合間に [`tick`] を呼ぶ形で回す (試作が切・連鎖がなければそのまま)
pub(crate) fn with_root_lp<R>(f: impl FnOnce() -> R) -> R {
    if !ST.with(|s| s.borrow().is_some()) || !super::prechain::baton_on() {
        return f();
    }
    crate::cancel::with_yield(Box::new(|| tick(true, None)), f)
}

/// 連鎖を止めるとき (根の終わり) に呼ぶ: 記録を出して片付ける
pub(crate) fn end() {
    if let Some(s) = ST.with(|s| s.borrow_mut().take()) {
        if s.verbose {
            eprintln!(
                "MIP: FJLCG1T: {} slices ({} in the root LP), worker {:.2}s of {:.2}s, gain {:.3}, share {:.3}, stalled {:.2}s, gap {:.3}",
                s.n,
                s.n_lp,
                s.spent,
                s.t0.elapsed().as_secs_f64(),
                s.gain,
                (s.gain + 2.0 * s.m0) / (s.n + 2.0),
                s.stalled,
                s.gap
            );
        }
    }
}
