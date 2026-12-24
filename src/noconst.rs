//! 試作 `ENOMOTO_MIP_NOCONST` (既定は切、analysis/dynparam_20261223/noconst.md): 決め打ちの値を「上限なし・下限なし・片方の道に固定」に置く印。
//! 値は `,` 区切りの名前 ([`NAMES`])。束の名 `b1` (LP)・`b2` (伝播・衝突) は [`B1`]・[`B2`] の組に開く。知らない名前は無視する。
//! 値ごとの環境変数 (`ENOMOTO_T_*`) を明示すれば、そちらが勝つ (この印は既定の値だけを替える)。

use std::sync::OnceLock;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

macro_rules! items {
    ($($id:ident $name:literal),* $(,)?) => {
        #[derive(Clone, Copy, PartialEq, Eq)]
        #[allow(clippy::upper_case_acronyms)]
        pub(crate) enum Nc { $($id),* }
        const NAMES: &[(&str, Nc)] = &[$(($name, Nc::$id)),*];
    };
}

items! {
    // B1 (LP)
    Ft "ft",            // FT 更新の回数の上限なし (再分解は `LU_REFAC_BAL` の釣り合い)
    NodeIt "nit",       // ノードの LP の反復の上限なし (手間の上限は残る)
    Topk "topk",        // chuzc1 の上位候補の選択 (`CHUZC1_TOPK`・`_MIN_CANDS`・`_FAST_PROBE`) を使わず全体ヒープ
    Pf0 "pf0",          // 先読みを使わない (`PREFETCH_*`)
    Pf1 "pf1",          // 先読みを列の数によらず使う (`PREFETCH_MIN_COLS`)
    Tau "tau",          // 部分 tau を行の数によらず使う (`PARTIAL_TAU_MIN_M`)。qiu の遅れの元で束から抜いた
    Flip "flip",        // 合成フリップ列の非零の記録を行の数によらず使う (`FLIP_TRACK_MIN_M`)
    Xb "xb",            // `x_B` のずれの検査の間隔を行の数によらず同じにする (`XB_CHECK_CADENCE_LARGE_*`)
    Short "short",      // chuzr の遅延ヒープと全走査の切り替えを行の数によらず同じにする (`CHUZR_HEAP_MIN_M`)
    Scale "scale",      // 尺度の行の数の下限なし (`*_SCALE_MIN_M`)。遅いので束に入れない
    G5Size "g5",        // 二段解法 → 内点法の順の大きさの下限なし (`G5SEQ_SIZE`)
    Heavy "heavy",      // 重いノードの LP の印の反復の下限なし (`NODELP_HEAVY`)。10teams の遅れで抜いた。10teams の揺れが直ってから見直す (保留)
    BgMin "bgmin",      // 重いノードの LP の印を見始めるまでのノードの LP の数の下限なし (`NODELP_BG_MIN`)
    // B2 (伝播・衝突)
    CWork "cwork",      // 衝突の解析 1 回の手間の上限なし (`CONFLICT_WORK`)。`clen` と合わせて eil33-2 の遅れの元で束から抜いた
    CSet "cset",        // 解析の組の上限 `4 × 長さ + 100` なし。遅いので束に入れない
    CLen "clen",        // 旧形の衝突の長さの上限なし (`CONFLICT_LEN`・`_MAXLEN`)。qiu・eil33-2 の遅れの元で束から抜いた
    CRow0 "crow0",      // 旧形の衝突を行にせず、いつもリテラルで持つ (`CONFLICT_ROW_MAXLEN`)
    CRow1 "crow1",      // 旧形の衝突をいつも行にする (同)
    Cpp1 "cpp1",        // カットの池の伝播を止めない (`CUTPOOL_PROP_TRIAL`・`_MIN_RATE`・刈りの重み)
    CppZ "cppz",        // 同、効き目がちょうど 0 のときだけ止める (`_MIN_RATE`・刈りの重み)
    CPass "cpass",      // カットの池の伝播の周回の上限なし (`CUTPOOL_PROP_PASSES`)。4T 種 1 で b2 が遅かったのと glass4 の遅れ (1T 種 3) で束から抜いた (元かどうかは分けていない)
    KFrac "kfrac",      // 被約費用の行に入れる列の下限なし (`RCSTRONG_KFRAC`)
    KMax "kmax",        // 被約費用の行の列の数の上限なし (`RCSTRONG_KMAX`)
    Pool "pool",        // LCG の節の溜めの上限なし (`POOL_CAP`)。束から抜いた。残す理由: 4T で 1 万を超えて溜まる問題がある
}

/// 束 `b1`・`b2` の中身 (値ごとの確かめで決めた。2 倍を超えて遅くなった `scale`・`heavy`・`cset` は抜く)。
/// `tau`・`cwork`・`clen` は切り分け (qiu・eil33-2 の種 3〜7) で遅れの元と分かって抜いた (noconst/res3.jsonl)
const B1: &[&str] = &["ft", "nit", "topk", "pf1", "flip", "xb", "short", "g5", "bgmin"];
const B2: &[&str] = &["crow1", "cppz", "kfrac", "kmax"];

/// この値を外すか
#[inline]
pub(crate) fn nc(i: Nc) -> bool {
    static M: OnceLock<u64> = OnceLock::new();
    let m = *M.get_or_init(|| {
        let bit = |n: &str| NAMES.iter().filter(|e| e.0 == n).fold(0u64, |a, e| a | 1 << e.1 as u32);
        std::env::var("ENOMOTO_MIP_NOCONST").map_or(0, |v| {
            v.split(',').map(str::trim).fold(0, |a, n| {
                a | match n {
                    "b1" => B1.iter().fold(0, |a, n| a | bit(n)),
                    "b2" => B2.iter().fold(0, |a, n| a | bit(n)),
                    _ => bit(n),
                }
            })
        })
    });
    m >> (i as u32) & 1 != 0
}

/// 外すなら `off`、そうでなければ今の既定 `def`
#[inline]
pub(crate) fn or<T>(i: Nc, off: T, def: T) -> T {
    if nc(i) { off } else { def }
}

/// 診断 (印のどれかを立てた走だけ): カットの池の伝播の [周回の合計, 1 回の最大, 10 周以上, 100 周以上]、[衝突の溜め・一次の節の溜めの枠の最大]
static PASS: [AtomicU64; 4] = [const { AtomicU64::new(0) }; 4];
static POOL: [AtomicU64; 2] = [const { AtomicU64::new(0) }; 2];

fn diag() -> bool {
    static D: OnceLock<bool> = OnceLock::new();
    *D.get_or_init(|| std::env::var_os("ENOMOTO_MIP_NOCONST").is_some())
}

/// カットの池の伝播の `pass` 番目 (0 から) の周回に入った
#[inline]
pub(crate) fn see_pass(pass: usize) {
    if diag() {
        PASS[0].fetch_add(1, Relaxed);
        PASS[1].fetch_max(pass as u64 + 1, Relaxed);
        PASS[2].fetch_add((pass == 9) as u64, Relaxed);
        PASS[3].fetch_add((pass == 99) as u64, Relaxed);
    }
}

/// 溜め `k` (0 = 衝突、1 = 一次の節) の枠の数
#[inline]
pub(crate) fn see_pool(k: usize, len: usize) {
    if diag() {
        POOL[k].fetch_max(len as u64, Relaxed);
    }
}

/// 終わりのログに診断を印字する
pub(crate) fn report() {
    if diag() {
        let g = |a: &AtomicU64| a.load(Relaxed);
        eprintln!(
            "NOCONST diag: cut pool passes total {} max {} calls>=10 {} calls>=100 {}; pool max conflicts {} linear {}",
            g(&PASS[0]), g(&PASS[1]), g(&PASS[2]), g(&PASS[3]), g(&POOL[0]), g(&POOL[1])
        );
    }
}
