//! 診断 `ENOMOTO_MIP_DIAG_ROOTCUTS=1` (既定では使わない、道筋は変えない。analysis/proofcmp_20261222 の 8.4 節、HEAD5 の依頼 2026-12-22):
//! 木の中で根のカットの行が LP に何本残っているかを、外した場所 (呼び出し元) 別に数える。
//!
//! - 主の求解 (サブ MIP でない) が初めて木のノードの分離に入る所 (`ts2_id0` を置く所) で、そのとき LP にあるカットの行とカットのプールのカットを「根のカット」として
//!   指紋 ([`super::separation::cut_fingerprint`]、係数と右辺) で覚える。カットの行は外して戻すと新しい番号が付くので、番号ではなく指紋で追う。
//! - 行を消すとき ([`super::Solver::delete_lp_rows`]) は、根のカットなら呼び出し元 (ファイル:行) ごとに数え、外したときのノード数を覚える。
//! - 行を足すとき ([`super::Solver::add_cut_rows`]) は、外した根のカットが戻ったら数え、戻るまでのノード数を足す。
//! - 進みのログの行ごと (2 秒おき) に `ROOTCUTS:` の行で、根のカットの数・いま LP にある数・外れている数・戻った回数・戻るまでの平均と最大のノード数・
//!   外した場所ごとの累計を出す。再スタートの後の求解では、その求解の木に入る所で数え直す (行の中身が変わるため)。
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};

#[derive(Default)]
struct St {
    on: bool,
    root: HashSet<u64>,
    /// 外れている根のカット: 指紋 → 外したときのノード数
    out: HashMap<u64, u64>,
    /// 外した場所 → 回数
    by: HashMap<String, u64>,
    readd: u64,
    /// 木に入ったときに LP になかった根のカット (プールにいたもの) で、まだ LP に入っていないもの
    pool_only: HashSet<u64>,
    /// そのうち木の中で初めて LP に入った回数
    entered: u64,
    gap_sum: u64,
    gap_max: u64,
    restarts: u32,
}

thread_local! {
    static S: RefCell<St> = RefCell::new(St::default());
}

pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_DIAG_ROOTCUTS").is_some_and(|v| v != "0" && v != "off"))
}

/// 行の指紋 (`lo ≤ c x ≤ up`。上が有限なら (c, up)、そうでなければ (−c, −lo))
pub(crate) fn fp(c: &[(usize, f64)], lo: f64, up: f64) -> u64 {
    if up.is_finite() {
        super::separation::cut_fingerprint(c, up)
    } else {
        let neg: Vec<(usize, f64)> = c.iter().map(|&(j, a)| (j, -a)).collect();
        super::separation::cut_fingerprint(&neg, -lo)
    }
}

/// 木に入る所で、いま LP にあるカットの行の指紋を根のカットとして覚える
pub(crate) fn start(lp_fps: Vec<u64>, pool_fps: Vec<u64>, restarts: u32) {
    S.with(|s| {
        let mut s = s.borrow_mut();
        let in_lp: HashSet<u64> = lp_fps.into_iter().collect();
        let pool_only: HashSet<u64> = pool_fps.into_iter().filter(|f| !in_lp.contains(f)).collect();
        let root = in_lp.union(&pool_only).copied().collect();
        *s = St { on: true, root, pool_only, restarts, ..St::default() };
    });
}

pub(crate) fn dropped(f: u64, nodes: u64, at: &std::panic::Location<'_>) {
    S.with(|s| {
        let mut s = s.borrow_mut();
        if !s.on || !s.root.contains(&f) {
            return;
        }
        let file = at.file().rsplit('/').next().unwrap_or(at.file());
        *s.by.entry(format!("{}:{}", file.trim_end_matches(".rs"), at.line())).or_insert(0) += 1;
        s.out.insert(f, nodes);
    });
}

pub(crate) fn added(f: u64, nodes: u64) {
    S.with(|s| {
        let mut s = s.borrow_mut();
        if !s.on {
            return;
        }
        if s.pool_only.remove(&f) {
            s.entered += 1;
        } else if let Some(n0) = s.out.remove(&f) {
            let g = nodes.saturating_sub(n0);
            s.readd += 1;
            s.gap_sum += g;
            s.gap_max = s.gap_max.max(g);
        }
    });
}

/// 進みのログの行 (`in_lp` は呼ぶ側が LP の行から数えた、いま LP にある根のカットの数)
pub(crate) fn print(t: f64, nodes: u64, lp_rows: usize, in_lp: usize) {
    S.with(|s| {
        let s = s.borrow();
        if !s.on {
            return;
        }
        let mut by: Vec<(&String, &u64)> = s.by.iter().collect();
        by.sort();
        let by: Vec<String> = by.iter().map(|(k, v)| format!("{k}={v}")).collect();
        eprintln!(
            "ROOTCUTS: t {t:.2} restarts {} nodes {nodes} lp_rows {lp_rows} root {} in_lp {in_lp} pool_never_in_lp {} entered {} out {} readded {} gap_mean {:.1} gap_max {} dropped_by {}",
            s.restarts,
            s.root.len(),
            s.pool_only.len(),
            s.entered,
            s.out.len(),
            s.readd,
            if s.readd > 0 { s.gap_sum as f64 / s.readd as f64 } else { 0.0 },
            s.gap_max,
            by.join(" ")
        );
    });
}

/// いま覚えている根のカットの指紋の集まりに `f` が入っているか
pub(crate) fn is_root(f: u64) -> bool {
    S.with(|s| {
        let s = s.borrow();
        s.on && s.root.contains(&f)
    })
}
