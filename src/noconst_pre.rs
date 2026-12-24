//! 試作 `ENOMOTO_MIP_NOCONST` (既定は切) の前処理・解探しの分 (analysis/noconst_20261224/pre.md)。印の読み方は [`crate::noconst`] と同じ:
//! `,` 区切りの名前で、束の名 `b3` (前処理)・`b4` (解探し)・`b9` (片側に固定) は [`B3`]・[`B4`]・[`B9`] の組に開く。`b4-s3gap` のように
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
    // B3 (前処理)
    DStk "dstk",        // 二項等式の消去を空振りで止めない (`DOUBLETON_STRIKES`)
    PStk "pstk",        // 平行な列を空振りで止めない (`PARALLELCOLS_STRIKES`)
    EqR "eqr",          // 等式行の伝播の外側ラウンドの上限なし (`EQPROP_ROUNDS`)
    ClqLit "clqlit",    // 衝突グラフの 1 行の文字数の上限なし (`CLQ_ROW_LITS`)
    ClqEdge "clqedge",  // 衝突グラフの 1 行の辺の数の上限なし (`CLQ_ROW_EDGES`)
    ClqExt "clqext",    // クリーク行の拡張の 1 行の文字数の上限なし (`CLIQUE_EXTEND_MAX`)
    PEqR "peqr",        // 同値な列の代入のかけ直しの回数の上限なし (`PROBE_EQUIV_ROUNDS`)
    PWork "pwork",      // サブ MIP のプロービングの「非零の 20 倍」の上限なし (`PROBE_WORK_SUB`。手間の時計の上限は残る)
    LRow0 "lrow0",      // 不等式行の列シングルトンを行の数によらず使わない (`LARGE_PRESOLVE_MIN_ROWS`)
    LRow1 "lrow1",      // 同、行の数によらず使う
    ForcEq "forceq",    // 強制行から作る 2 項等式の行の長さの上限なし (`FORCEQ_MAXLEN`)
    OrbR "orbr",        // 静的なオービトープの行の数の下限なし (`ORBPP_MIN_ROWS`)
    OrbC "orbc",        // 静的にするかを列の数で決めず、どれも写しでの固定の増えで決める (`ORBPP_MIN_COLS`)
    RepW "repw",        // 静的なオービトープの後のプロービングの手間の上限なし (`ORBPP_REPROBE_WORK`)
    PrrMax "prrmax",    // プロービングの後のかけ直しの回数の上限なし (`PROBE_REPRESOLVE_MAX`)
    LiftRow "liftrow",  // 持ち上げの行の長さの上限なし (`LIFTSPP_ROWLEN`)
    FoldOne "foldone",  // 縮みが少しでもあれば畳む (`FOLD_MAX_RATIO` 0.95 → 1 − ε。ちょうど 1.0 だと何も縮まない畳みも通る)
    // B4 (解探し)
    S3Gap "s3gap",      // 小さい間隙で根の重い解探しを省く門なし (`S3GAP`)
    RmGap "rmgap",      // RENS のやり直しの間隙の門なし (`RENS_MORE_NODES_GAP`)
    RmMult "rmmult",    // RENS のやり直しのノードの上限なし (`RENS_MORE_NODES_MULT`。時間の枠は残る)
    RinsF "rinsf",      // RINS の足しの一致の割合の下限なし (`RINS_FILL_MIN`)
    RensF "rensf",      // RENS の固定率の下限なし (`RENS_OLD_FILL`)
    NrLow "nrlow",      // 暫定解なしの RENS のやり直しの目標の下限なし (`NOINC_RENS_LOW`)
    SfNb "sfnb",        // SUBFIX の戻りの回数の上限なし (`SUBFIX_NBACK`。同じ失敗の繰り返しで止める)
    SfRetry "sfretry",  // SUBFIX のやり直しの目標の下限なし (`SUBFIX_RETRY_MIN`)
    RLurk "rlurk",      // 根の被約費用のサブ MIP の候補の割合の下限なし (`RRC_LURK`)
    ToPass "topass",    // 2 列の入れ替えの巡の上限なし (`TWOOPT_PASSES`)
    WcTo "wcto",        // 2 列の入れ替えの手間の上限なし (`WC_TWOOPT`。全体の期限を見る)
    WcR "wcr",          // 丸めの伝播の手間の上限なし (`WC_ROUND`)
    WcRo "wcro",        // 同、OBJPROBE の中 (`WC_ROUND_OBJP`)
    WcF "wcf",          // 固定を積む伝播の手間の上限なし (`WC_FIX`)
    WcRrc "wcrrc",      // 根の被約費用の固定の手間の上限なし (`WC_RRC`)
    WcVb "wcvb",        // vbounds の固定の手間の上限なし (`WC_VB01`)
    LmR "lmr",          // Local-MIP を行き詰まりでやり直さない (`LOCALMIP_RESTART`)
    Alns "alns",        // ALNS の腕の得を、回数によらずいつも平均で持つ (`ALNS_CALLS100`)
    OpT "opt",          // OBJPROBE の乱択丸めの時間の上限なし (`OBJPROBE_RR_TIME_FRAC`)
    Gap1R "gap1r",      // 間隙 1 のプロービングの回りの上限なし (`GAP1_PROBE_ROUNDS`。固定が出なくなれば終わる)
    RopMin "ropmin",    // 根の目的のプロービングの候補の数の下限なし (`ROOT_OBJ_PROBE_MIN_CANDS`)
    RopPass "roppass",  // 同、回りの数の上限なし (`ROOT_OBJ_PROBE_PASSES`。固定が出なくなれば終わる)
    FpIt "fpit",        // Feasibility Pump の回数 100 の上限なし (LP の反復の予算と循環の検査は残る)
    Fp3 "fp3",          // Feasibility Pump の第 3 段の 10 秒の上限なし (残り時間の 1 割は残る)
    // B9 (片側に固定・ほかの仕組みに含める)
    Dens "dens",        // 等式の階数の判定をいつも疎な消去で行う (`DENSE_DENSITY_THRESHOLD`)
    DomRep "domrep",    // 支配の固定があればいつもかけ直す (`DOMCOL_REPRESOLVE_FRAC`、`DOMCOL_MIN_FRAC` に含める)
    RrOne "rrone",      // ランダム丸めは乱数なしの丸めを 1 回だけ試す (`RR_TRIES`、試しの数としきい値の乱数の幅をなくす)
    RstExp "rstexp",    // 裏のカットの再スタートの見込みを ROOTRESTART2 の式で決める (`restart_expected` の 0.01、4T だけ)
}

/// 束の中身 (値ごとの確かめの後に決めた。`lrow0`・`lrow1` は MIP の前処理では通らず LP 単独と FJ だけに効くので、束に入れない)
const B3: &[&str] = &["dstk", "pstk", "eqr", "clqlit", "clqedge", "clqext", "peqr", "pwork", "forceq", "orbr", "orbc", "repw", "prrmax", "liftrow", "foldone"];
const B4: &[&str] = &[
    "s3gap", "rmgap", "rmmult", "rinsf", "rensf", "nrlow", "sfnb", "sfretry", "rlurk", "topass", "wcto", "wcr", "wcro", "wcf", "wcrrc", "wcvb", "lmr", "alns", "opt", "gap1r", "ropmin", "roppass", "fpit", "fp3",
];
const B9: &[&str] = &["dens", "domrep", "rrone", "rstexp"];

fn parse(v: &str) -> u64 {
    let bit = |n: &str| NAMES.iter().filter(|e| e.0 == n).fold(0u64, |a, e| a | 1 << e.1 as u32);
    let group = |g: &[&str]| g.iter().fold(0u64, |a, n| a | bit(n));
    v.split(',').map(str::trim).fold(0, |acc, item| {
        let mut parts = item.split('-').map(str::trim);
        let head = match parts.next().unwrap_or("") {
            "b3" => group(B3),
            "b4" => group(B4),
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
    let m = *M.get_or_init(|| std::env::var("ENOMOTO_MIP_NOCONST").map_or(0, |v| parse(&v)));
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
        for g in [B3, B4, B9] {
            assert!(g.iter().all(|n| NAMES.iter().any(|e| e.0 == *n)));
        }
        assert_eq!(parse(""), 0);
        assert_eq!(parse("b1,ft"), 0);
        assert_eq!(parse("dens"), 1 << Np::Dens as u32);
        assert_eq!(parse("b9-dens"), parse("b9") & !parse("dens"));
        assert_eq!(parse("b3,s3gap"), parse("b3") | parse("s3gap"));
    }
}
