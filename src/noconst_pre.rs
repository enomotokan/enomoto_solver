//! `ENOMOTO_MIP_NOCONST` の前処理・解探しの分 (analysis/noconst_20261224/pre.md)。印の読み方は [`crate::noconst`] と同じ:
//! 束 [`B3`]・[`B4`]・[`B9`] (13 個、analysis/noconst_20261224) と [`B6`]・[`B7`] (21 個、analysis/removeC_20261224) は既定で入る。
//! `ENOMOTO_MIP_NOCONST=0` (または `off`) で前の形に戻る (13 個だけを戻すなら `0,b1,b2,b6,b7`、21 個だけを戻すなら `0,b1,b2,b3,b4,b9`)。ほかの値は書けば足され、`0` と並べれば書いた値だけになる。
//! `,` 区切りの名前で、束の名 `b3` (前処理)・`b4` (解探し)・`b6`・`b7` (根拠の記録がなかった値。`b7` は 4T だけ)・`b9` (片側に固定) は [`B3`]・[`B4`]・[`B6`]・[`B7`]・[`B9`] の組に開く。`b4-s3gap` のように
//! 束の名の後に `-名前` を続けると、束からその値を抜く。知らない名前は無視する (LP・伝播の名前は [`crate::noconst`] が読む)。
//! 値ごとの環境変数 (`ENOMOTO_T_*`) を明示すれば、そちらが勝つ (この印は既定の値だけを替える)。

use std::sync::OnceLock;

macro_rules! items {
    ($($id:ident $name:literal),* $(,)?) => {
        #[derive(Clone, Copy, PartialEq, Eq)]
        pub(crate) enum Np { $($id),* }
        const NAMES: &[(&str, Np)] = &[$(($name, Np::$id)),*];
    };
}

items! {
    // B3 (前処理。束 `B3` の 4 個は既定で入る)
    DStk "dstk",        // 二項等式の消去を空振りで止めない (`DOUBLETON_STRIKES`)
    PStk "pstk",        // 平行な列を空振りで止めない (`PARALLELCOLS_STRIKES`)
    EqR "eqr",          // 等式行の伝播の外側ラウンドの上限なし (`EQPROP_ROUNDS`)
    ClqEdge "clqedge",  // 衝突グラフの 1 行の辺の数の上限なし (`CLQ_ROW_EDGES`)
    ClqExt "clqext",    // クリーク行の拡張の 1 行の文字数の上限なし (`CLIQUE_EXTEND_MAX`)
    PEqR "peqr",        // 同値な列の代入のかけ直しの回数の上限なし (`PROBE_EQUIV_ROUNDS`)
    PWork "pwork",      // サブ MIP のプロービングの「非零の 20 倍」の上限なし (`PROBE_WORK_SUB`。手間の時計の上限は残る)
    LRow0 "lrow0",      // 不等式行の列シングルトンを行の数によらず使わない (`LARGE_PRESOLVE_MIN_ROWS`)
    LRow1 "lrow1",      // 同、行の数によらず使う
    ForcEq "forceq",    // 強制行から作る 2 項等式の行の長さの上限なし (`FORCEQ_MAXLEN`)
    RepW "repw",        // 静的なオービトープの後のプロービングの手間の上限なし (`ORBPP_REPROBE_WORK`)
    PrrMax "prrmax",    // プロービングの後のかけ直しの回数の上限なし (`PROBE_REPRESOLVE_MAX`)
    FoldOne "foldone",  // 縮みが少しでもあれば畳む (`FOLD_MAX_RATIO` 0.95 → 1 − ε。ちょうど 1.0 だと何も縮まない畳みも通る)
    // B4 (解探し。束 `B4` の 8 個は既定で入る)
    S3Gap "s3gap",      // 小さい間隙で根の重い解探しを省く門なし (`S3GAP`)
    RmMult "rmmult",    // RENS のやり直しのノードの上限なし (`RENS_MORE_NODES_MULT`。時間の枠は残る)
    RensF "rensf",      // RENS の固定率の下限なし (`RENS_OLD_FILL`)
    NrLow "nrlow",      // 暫定解なしの RENS のやり直しの目標の下限なし (`NOINC_RENS_LOW`)
    SfRetry "sfretry",  // SUBFIX のやり直しの目標の下限なし (`SUBFIX_RETRY_MIN`)
    RLurk "rlurk",      // 根の被約費用のサブ MIP の候補の割合の下限なし (`RRC_LURK`)
    ToPass "topass",    // 2 列の入れ替えの巡の上限なし (`TWOOPT_PASSES`)
    WcTo "wcto",        // 2 列の入れ替えの手間の上限なし (`WC_TWOOPT`。全体の期限を見る)
    WcR "wcr",          // 丸めの伝播の手間の上限なし (`WC_ROUND`)
    WcRo "wcro",        // 同、OBJPROBE の中 (`WC_ROUND_OBJP`)
    WcF "wcf",          // 固定を積む伝播の手間の上限なし (`WC_FIX`)
    WcRrc "wcrrc",      // 根の被約費用の固定の手間の上限なし (`WC_RRC`)
    WcVb "wcvb",        // vbounds の固定の手間の上限なし (`WC_VB01`)
    WcSp "wcsp",        // Shift-and-Propagate の手間の上限なし (`WC_SHIFTPROP`。上界を見る札。束に入れない。analysis/perm_vbtie_20261227)
    WcFs "wcfs",        // locks・clique・vbounds の固定の手間の上限なし (`WC_FIXSUB`。同)
    LmR "lmr",          // Local-MIP を行き詰まりでやり直さない (`LOCALMIP_RESTART`)
    Alns "alns",        // ALNS の腕の得を、回数によらずいつも平均で持つ (`ALNS_CALLS100`)
    OpT "opt",          // OBJPROBE の乱択丸めの時間の上限なし (`OBJPROBE_RR_TIME_FRAC`)
    Gap1R "gap1r",      // 間隙 1 のプロービングの回りの上限なし (`GAP1_PROBE_ROUNDS`。固定が出なくなれば終わる)
    RopMin "ropmin",    // 根の目的のプロービングの候補の数の下限なし (`ROOT_OBJ_PROBE_MIN_CANDS`)
    RopKeep "ropkeep",  // 同、下限をなくし、学んだ含意は固定か証明が出たときだけ残す (どちらもなければ表を元に戻す)
    FpIt "fpit",        // Feasibility Pump の回数 100 の上限なし (LP の反復の予算と循環の検査は残る)
    // B6 (既定で入る。removable.md 6 節: 根拠の記録がなかった値。analysis/removeC_20261224)
    FjTot "fjtot",      // FJ2 の 1 回の手間の上限「非零の 1024 倍」なし (停滞の 256 倍で止まる)
    LmRow "lmrow",      // Local-MIP の破れた行の標本の上限なし (`LOCALMIP_SAMPLE_ROWS`。手の数の上限は残る)。1T の blend2 が遅くなるので束に入れない
    LmDep "lmdep",      // Local-MIP の続けて動かす深さの上限なし (`LOCALMIP_CHAIN_DEPTH`)
    LmSp "lmsp",        // Local-MIP の重みをならす確率を 0 にする (`LOCALMIP_SP`)
    SfCh "sfch",        // SUBFIX の丸め幅の和の上限 0.5 なし
    SfStep "sfstep",    // SUBFIX の 1 段の幅を 0.1 でなく目標までにする
    Sf16 "sf16",        // SUBFIX の固定率を 16 列ごとでなく毎回見る。整数列の数え直しは差分で持つので、1 列ごとでも重くない (`heur_subfix.rs` の `FixCount`)
    Alpha1 "alpha1",    // 内点の中心の丸めを中心だけにする (5 点の混ぜ方なし)
    LnsMin "lnsmin",    // 大近傍探索の時間の割合の下限なし (`LNS_TIME_MIN`)
    ToCand "tocand",    // 2 列の入れ替えの相手の数の上限なし (`TWOOPT_CANDS`)
    Ph2Par "ph2par",    // カットの選びの 2 段目の平行度の上限なし (`CUT_PHASE2_MAXPAR`)
    RstNnz "rstnnz",    // 再スタートの縮みの下限なし (`RSTCRIT_NNZ`。手間の比べ ROOTRESTART2 が決める)
    RstMax "rstmax",    // 再スタートの回数の上限なし (`MAX_RESTARTS`)
    // B7 (同、既定で入る。4T だけの値)
    HMu "hmu",          // 解探し役の入れ替えの判断の余裕と観測の下限なし (`HEUR_MU_HYST`・`_STAGNANT` 1、`_MIN_OBS`・`_ROLE_MIN_OBS` 1)
    HTrig "htrig",      // 解探し役を起こすまでの温まりなし (`HEUR_TRIG_WARM_FRAC`・`_NODES`。1 秒は残る)
    Spawn "spawn",      // 従を最初のノードから始める (`TREE_SPAWN_NODES`)。根の強分枝を 4 スレッドで分けられなくなる (app1-2 で 4〜8 秒 → 16〜26 秒) ので束に入れない
    HDiv "hdiv",        // 暫定解のないときの役の数を割らない (`TREE_HEUR_DIV_NOINC`)
    HPat "hpat",        // 解探し役をやめるまでの失敗の回数の上限なし (`HEUR_ROLE_PATIENCE`)
    // B9 (片側に固定・ほかの仕組みに含める)
    Dens "dens",        // 等式の階数の判定をいつも疎な消去で行う (`DENSE_DENSITY_THRESHOLD`)
    RrOne "rrone",      // ランダム丸めは乱数なしの丸めを 1 回だけ試す (`RR_TRIES`、試しの数としきい値の乱数の幅をなくす)
    RstExp "rstexp",    // 裏のカットの再スタートの見込みを ROOTRESTART2 の式で決める (`restart_expected` の 0.01、4T だけ)
}

/// 束の中身 (どれも既定で入る)。`B3`・`B4`・`B9` は P58 1T・4T で値を絞った後の形 (analysis/noconst_20261224/README.md §5〜§9)
/// (どこでも道筋の変わらなかった 7 値は 2026-12-24 に消した)。
/// 抜いた値の理由は README §2・§9・§11 (`ropmin` は neos-1456979 の木が 2.4 倍になる、`wcvb` は savsched1 の 4T の解が悪くなる、`peqr` は neos8 が道筋の同じまま 4.4 → 5.5 秒)。`clqedge` は記憶の暴走止めとして残す (なくすと nw04 で 14 GB に膨らむ)。
/// `lrow0`・`lrow1` は MIP の前処理では通らず LP 単独と FJ だけに効くので入れない
const B3: &[&str] = &["pstk", "clqext", "forceq", "dstk"];
const B4: &[&str] = &["nrlow", "topass", "wcro", "lmr", "alns", "wcf", "sfretry", "fpit"];
const B6: &[&str] = &["fjtot", "lmdep", "lmsp", "sfch", "sfstep", "sf16", "alpha1", "lnsmin", "tocand", "ph2par", "rstnnz", "rstmax", "rlurk"];
const B7: &[&str] = &["hmu", "htrig", "hdiv", "hpat"];
const B9: &[&str] = &["rstexp"];

/// 印の文字列から、外す値の組を作る。束 `b3`・`b4`・`b6`・`b7`・`b9` は `0`・`off` がなければいつも入る
fn parse(v: &str) -> u64 {
    let bit = |n: &str| NAMES.iter().filter(|e| e.0 == n).fold(0u64, |a, e| a | 1 << e.1 as u32);
    let group = |g: &[&str]| g.iter().fold(0u64, |a, n| a | bit(n));
    let items = || v.split(',').map(str::trim);
    let base = if items().any(|n| n == "0" || n == "off") { 0 } else { [B3, B4, B6, B7, B9].iter().fold(0, |a, g| a | group(g)) };
    items().fold(base, |acc, item| {
        let mut parts = item.split('-').map(str::trim);
        let head = match parts.next().unwrap_or("") {
            "b3" => group(B3),
            "b4" => group(B4),
            "b6" => group(B6),
            "b7" => group(B7),
            "b9" => group(B9),
            n => bit(n),
        };
        acc | parts.fold(head, |a, n| a & !bit(n))
    })
}

/// この値を外すか
#[inline]
pub(crate) fn np(i: Np) -> bool {
    static M: OnceLock<u64> = OnceLock::new();
    let m = *M.get_or_init(|| parse(&std::env::var("ENOMOTO_MIP_NOCONST").unwrap_or_default()));
    m >> (i as u32) & 1 != 0
}

/// 外すなら `off`、そうでなければ今の既定 `def`
#[inline]
pub(crate) fn or<T>(i: Np, off: T, def: T) -> T {
    if np(i) { off } else { def }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn names_fit_and_groups_open() {
        assert!(NAMES.len() <= 64);
        for g in [B3, B4, B6, B7, B9] {
            assert!(g.iter().all(|n| NAMES.iter().any(|e| e.0 == *n)));
        }
        // 既定は束の値だけ (ropmin・wcvb・lmrow・spawn は入らない)。知らない名前を書いても切れない
        assert_eq!(parse(""), parse("0,b3,b4,b6,b7,b9"));
        assert_eq!(parse("").count_ones() as usize, [B3, B4, B6, B7, B9].iter().map(|g| g.len()).sum::<usize>());
        assert_eq!(parse("") & (1u64 << Np::RopMin as u32 | 1 << Np::WcVb as u32 | 1 << Np::LmRow as u32 | 1 << Np::Spawn as u32), 0);
        assert_eq!(parse("b1,ft"), parse(""));
        // 0・off で前の形、0 と並べれば書いた値だけ
        assert_eq!(parse("0"), 0);
        assert_eq!(parse("off"), 0);
        assert_eq!(parse("0,b1"), 0);
        assert_eq!(parse("0,dens"), 1 << Np::Dens as u32);
        assert_eq!(parse("0,b3-pstk"), parse("0,b3") & !parse("0,pstk"));
        assert_eq!(parse("0,b3,s3gap"), parse("0,b3") | parse("0,s3gap"));
    }
}
