//! 決め打ちの値を「上限なし・下限なし・片方の道に固定」に置く印 `ENOMOTO_MIP_NOCONST` (analysis/dynparam_20261223/noconst.md)。
//! 束 `b1` ([`B1`]、LP の 7 個) と `b2` ([`B2`]、伝播・衝突の 3 個) は既定で入る (2026-12-25 に既定化)。`ENOMOTO_MIP_NOCONST=0` (または `off`) で前の形に戻る。
//! ほかの値は `,` 区切りの名前 ([`NAMES`]) で足す。`0` と並べれば書いた値だけになる (`0,b1` は b1 だけ)。
//! 足す形にしたのは、[`crate::noconst_pre`] の `b3` なども同じ環境変数で読むので、それを書いただけで既定の束が切れないようにするため。
//! 知らない名前は無視する。値ごとの環境変数 (`ENOMOTO_T_*`) を明示すれば、そちらが勝つ (この印は既定の値だけを替える)。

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
    Xb "xb",            // `x_B` のずれの検査の間隔を行の数によらず同じにする (`XB_CHECK_CADENCE_LARGE_*`)。束から抜いた (stormG2_1000 が 4 倍遅い)
    Short "short",      // chuzr の遅延ヒープと全走査の切り替えを行の数によらず同じにする (`CHUZR_HEAP_MIN_M`)。束から抜いた (大きい LP で chuzr が増える)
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
    CppZ "cppz",        // 同、効き目がちょうど 0 のときだけ止める (`_MIN_RATE`・刈りの重み)。束から抜いた (gen-ip002 の 1 ノードの秒が増える)
    CPass "cpass",      // カットの池の伝播の周回の上限なし (`CUTPOOL_PROP_PASSES`)。4T 種 1 で b2 が遅かったのと glass4 の遅れ (1T 種 3) で束から抜いた (元かどうかは分けていない)
    KFrac "kfrac",      // 被約費用の行に入れる列の下限なし (`RCSTRONG_KFRAC`)
    KMax "kmax",        // 被約費用の行の列の数の上限なし (`RCSTRONG_KMAX`)
    Pool "pool",        // LCG の節の溜めの上限なし (`POOL_CAP`)。束から抜いた。残す理由: 4T で 1 万を超えて溜まる問題がある
}

/// 束 `b1`・`b2` (どちらも既定で入る) の中身 (値ごとの確かめで決めた。2 倍を超えて遅くなった `scale`・`heavy`・`cset` は抜く)。
/// `tau`・`cwork`・`clen` は切り分け (qiu・eil33-2 の種 3〜7) で遅れの元と分かって抜いた (noconst/res3.jsonl)。
/// `xb`・`short` は大きい純粋な LP の切り分けで抜いた (noconst/res_biglp.jsonl)。
/// `cppz` は gen-ip002 の切り分けで抜いた (noconst/res_genip.jsonl)
const B1: &[&str] = &["ft", "nit", "topk", "pf1", "flip", "g5", "bgmin"];
const B2: &[&str] = &["crow1", "kfrac", "kmax"];

/// 印の文字列から、外す値の組を作る。`b1`・`b2` は `0`・`off` がなければいつも入る
fn mask(v: &str) -> u64 {
    let bit = |n: &str| NAMES.iter().filter(|e| e.0 == n).fold(0u64, |a, e| a | 1 << e.1 as u32);
    let set = |b: &[&str]| b.iter().fold(0, |a, n| a | bit(n));
    let names = || v.split(',').map(str::trim);
    let base = if names().any(|n| n == "0" || n == "off") { 0 } else { set(B1) | set(B2) };
    names().fold(base, |a, n| {
        a | match n {
            "b1" => set(B1),
            "b2" => set(B2),
            _ => bit(n),
        }
    })
}

/// この値を外すか
#[inline]
pub(crate) fn nc(i: Nc) -> bool {
    static M: OnceLock<u64> = OnceLock::new();
    let m = *M.get_or_init(|| mask(&std::env::var("ENOMOTO_MIP_NOCONST").unwrap_or_default()));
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mask_default_and_off() {
        let has = |v: &str, i: Nc| mask(v) >> (i as u32) & 1 != 0;
        // 既定は b1 と b2。抜いた xb・short・cppz は入らない
        assert_eq!(mask("").count_ones() as usize, B1.len() + B2.len());
        assert!(has("", Nc::Ft) && has("", Nc::BgMin) && has("", Nc::CRow1) && has("", Nc::KFrac) && has("", Nc::KMax) && !has("", Nc::Xb) && !has("", Nc::Short) && !has("", Nc::CppZ));
        // 0・off で前の形
        assert_eq!(mask("0"), 0);
        assert_eq!(mask("off"), 0);
        // ほかの束 (知らない名前) を書いても既定の束は切れない
        assert_eq!(mask("b3"), mask(""));
        assert_eq!(mask("b1"), mask(""));
        assert_eq!(mask("cppz").count_ones(), mask("").count_ones() + 1);
        // 0 と並べれば書いた値だけ
        assert_eq!(mask("0, b2").count_ones() as usize, B2.len());
        assert_eq!(mask("0,b1,b2"), mask(""));
        assert_eq!(mask("0,b1").count_ones() as usize, B1.len());
    }
}
