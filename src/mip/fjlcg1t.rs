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
    ST.with(|s| *s.borrow_mut() = Some(St { t0: Instant::now(), spent: 0.0, n: 0.0, gain: 0.0, unit: slice, m0, n_lp: 0, verbose }));
    if verbose {
        eprintln!("MIP: FJLCG1T: started at the root (prior share {m0:.3} = 1 - general linear rows)");
    }
}

/// 渡す所で呼ぶ。貯えが 1 回の長さ以上なら worker に渡す。`in_lp` は根の LP の合間か (計測)
pub(crate) fn tick(in_lp: bool) {
    let due = ST.with(|s| {
        let s = s.borrow();
        let s = s.as_ref()?;
        let main = s.t0.elapsed().as_secs_f64() - s.spent;
        let w = (s.gain + 2.0 * s.m0) / (s.n + 2.0);
        let bank = w * main - s.spent;
        (bank >= s.unit).then_some(bank)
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
    let r: f64 = match (z0, z1) {
        (None, Some(_)) => 1.0,
        (Some(a), Some(b)) if b < a => 1.0,
        _ => 0.0,
    };
    ST.with(|s| {
        if let Some(s) = s.borrow_mut().as_mut() {
            s.spent += used;
            s.n += 1.0;
            s.gain += r;
            s.n_lp += u64::from(in_lp);
        }
    });
}

/// 根の LP を解く `f` を、反復の合間に [`tick`] を呼ぶ形で回す (試作が切・連鎖がなければそのまま)
pub(crate) fn with_root_lp<R>(f: impl FnOnce() -> R) -> R {
    if !ST.with(|s| s.borrow().is_some()) || !super::prechain::baton_on() {
        return f();
    }
    crate::cancel::with_yield(Box::new(|| tick(true)), f)
}

/// 連鎖を止めるとき (根の終わり) に呼ぶ: 記録を出して片付ける
pub(crate) fn end() {
    if let Some(s) = ST.with(|s| s.borrow_mut().take()) {
        if s.verbose {
            eprintln!(
                "MIP: FJLCG1T: {} slices ({} in the root LP), worker {:.2}s of {:.2}s, gain {:.3}, share {:.3}",
                s.n,
                s.n_lp,
                s.spent,
                s.t0.elapsed().as_secs_f64(),
                s.gain,
                (s.gain + 2.0 * s.m0) / (s.n + 2.0)
            );
        }
    }
}
