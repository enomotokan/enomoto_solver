//! 求解をまたいで残る状態の始末 (analysis/infeas_20261224 の「不具合 (a)」の続き)。
//!
//! 静的変数・スレッドごとの欄のうち、中身が問題に依存し、正しさに効きうるもの (行・節・境界・置換・固定) を、一番外の求解の始めに捨てる
//! ([`begin`])。どれも本来は使う側で受け取るか終わりに消すが、時間切れや早い戻り道で残ると、同じプロセスで続けて解く次の問題に、
//! 前の問題の行や境界が渡りうる。新しく置く欄はここに足すこと。
//!
//! 番地と寸法を鍵にした控えは、解放した番地に別の問題が来ると取り違える (1 つの求解の中のサブ MIP どうしでも起きる)。問題から作る控えの鍵には
//! [`RowsKey`] (行・境界・整数性の写し) を使う。
use super::problem::MipProblem;

/// 問題の行・境界・整数性の写し (控えの鍵。指紋ではなく中身で比べる)
#[derive(PartialEq)]
pub(crate) struct RowsKey {
    rows: Vec<Vec<(usize, f64)>>,
    row: (Vec<f64>, Vec<f64>),
    col: (Vec<f64>, Vec<f64>),
    is_int: Vec<bool>,
}

impl RowsKey {
    pub(crate) fn of(p: &MipProblem) -> Self {
        RowsKey { rows: p.rows[..p.m].to_vec(), row: (p.row_lo.clone(), p.row_up.clone()), col: (p.col_lo.clone(), p.col_up.clone()), is_int: p.is_int.clone() }
    }

    /// `p` の中身が写しと同じか
    pub(crate) fn is(&self, p: &MipProblem) -> bool {
        self.is_int == p.is_int && self.col.0 == p.col_lo && self.col.1 == p.col_up && self.row.0 == p.row_lo && self.row.1 == p.row_up && self.rows[..] == p.rows[..p.m]
    }
}

/// `Option` を入れた欄を空にし、残っていれば名前を足す
macro_rules! drop_left {
    ($left:ident, $($t:path),* $(,)?) => {
        $(
            if $t.with(|c| c.borrow_mut().take()).is_some() {
                $left.push(stringify!($t));
            }
        )*
    };
}

/// 一番外の求解の始め: 前の求解が残した状態を捨てる。診断 `ENOMOTO_MIP_STATE_DIAG` で、残っていたものの名前を出す
pub(crate) fn begin() {
    let mut left: Vec<&'static str> = Vec::new();
    // 合同式・目的の格子 (引く側も前提を照らすので、残っていても誤答にはならない。道筋を求解の順に依らせないために捨てる)
    super::hnf::clear();
    super::HNF_PENDING.with(|f| f.set(false));
    drop_left!(
        left,
        // 再スタートの持ち越し (学んだ節・カット・流れの網・擬似費用・基底)
        super::RESTART_LITS,
        super::RESTART_CUTS,
        super::RESTART_MCF,
        super::RESTART_PC,
        super::solver::RESTART_BASIS,
        super::solver::RESTART_X,
        // 根の基底
        super::solver::ROOT_BASIS,
        super::solver::ROOT_DSE,
        super::solver::ROOT_BASIS_ROWS,
        super::solver::ROOT_BASIS_SAVED,
        // 開始解・手掛かり (使う側で実行可能かを確かめるが、次の問題には意味がない)
        super::solver::START_SOL,
        super::solver::REF_SOL,
        super::solver::FJ_HINT,
        super::solver::SUBMIP_BASIS,
        super::solver::SUBMIP_PC,
        super::FEAS_FJ_SOL,
        super::VBCLQ_E_SOL,
        // 前処理・根の控え
        super::PRR_TIGHT_PREV,
        super::PREMARG_DOM,
        super::liftspp::POOL,
        super::BIGMCYC_CL,
        super::STRUCTCUT_PAIRS,
    );
    if !super::PROBE_EQUIV.with(|e| std::mem::take(&mut *e.borrow_mut())).is_empty() {
        left.push("PROBE_EQUIV");
    }
    if !super::liftspp::take_raw().is_empty() {
        left.push("liftspp::RAW");
    }
    if !super::proprow::take_pending().is_empty() {
        left.push("proprow::PENDING");
    }
    if super::xolazy::clear() {
        left.push("xolazy");
    }
    if super::cycrule::clear() {
        left.push("cycrule::CACHE");
    }
    if super::grpact::clear() {
        left.push("grpact::CACHE");
    }
    if super::mtz::clear() {
        left.push("mtz::DATA");
    }
    if super::balcut::clear() {
        left.push("balcut::DATA");
    }
    if super::rowsym::clear() {
        left.push("rowsym::HEUR");
    }
    if super::propb::clear() {
        left.push("propb");
    }
    super::linpre::reset();
    if !left.is_empty() && env_str!("ENOMOTO_MIP_STATE_DIAG").is_some() {
        eprintln!("STATE_DIAG: left by the previous solve: {}", left.join(" "));
    }
}
