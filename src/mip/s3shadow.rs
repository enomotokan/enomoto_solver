//! 診断 `ENOMOTO_MIP_DIAG_S3SHADOW=1` (既定は切、道筋は変えない、analysis/dynparam_20261223/s3prop.md の候補 AB):
//! ノードの行の伝播で連続列の締めを採る幅の下限 (`ENOMOTO_T_MIP_S3PROP_CONT_FRAC` 0.3) が捨てている締めを採っていたら、そのノードで何が起きたかを数える。
//! ノードの伝播が終わって生き残ったノードごとに、定義域の写しで、全部の行を待ち行列に入れ直して下限を [`FRACS`] の順に緩めながら伝播する
//! (先頭は既定の値で、行を入れ直しただけで起きる分を除くための照らし)。段ごとの数えは、その段で新しく起きた分だけ。
//! 影の伝播の後の LP (本物) の結果と突き合わせ、影で刈れたノードを LP も刈ったか、影の整数列の締めが LP の解を切るかも数える。
//! 手間の時計は影の前に戻す。主の木だけ (サブ MIP は数えない)。`solve_mip` の終わりに `S3SHADOW {...}` を 1 行出す。

use std::sync::Mutex;

/// 緩めていく下限 (今の幅に対する割合)
pub(super) const FRACS: [f64; 4] = [0.3, 0.15, 0.05, 0.0];

const NF: usize = 14;
const NAMES: [&str; NF] = [
    // 段を回したノード / 実行不能になった / 整数列が締まった / 連続列だけ締まった / 何も起きなかった
    "nodes", "inf", "int", "cont_only", "none",
    // 整数列の締めの数 / うち固定 / 連続列の締めの数 / 手間の上限で切れた / 伝播の手間 (手間の時計)
    "n_int", "n_fix", "n_cont", "cap", "work",
    // 実行不能のうち本物の LP も刈った / 刈らなかった / 整数列が締まったノードのうち、LP が刈らず、LP の解がその締めを破っていた / 実行不能のノードの LP の手間
    "inf_lp_pruned", "inf_lp_alive", "int_cuts_lp", "inf_lp_work",
];

static ST: Mutex<([[f64; NF]; 4], [f64; 3])> = Mutex::new(([[0.0; NF]; 4], [0.0; 3]));

pub(super) fn on() -> bool {
    env_str!("ENOMOTO_MIP_DIAG_S3SHADOW").is_some_and(|v| !v.is_empty() && v != "0")
}

/// 1 段の結果 ([`super::domain::Domain::s3_shadow`])
#[derive(Clone, Default)]
pub(super) struct Step {
    pub(super) ran: bool,
    pub(super) inf: bool,
    pub(super) cap: bool,
    pub(super) n_cont: usize,
    pub(super) n_fix: usize,
    pub(super) work: f64,
    /// 整数列の締め (列, 上限か, 値)
    pub(super) ints: Vec<(usize, bool, f64)>,
}

/// 影の伝播の結果を足す
pub(super) fn note(r: &[Step; 4]) {
    let mut g = ST.lock().unwrap();
    for (a, s) in g.0.iter_mut().zip(r).filter(|e| e.1.ran) {
        a[0] += 1.0;
        a[if s.inf { 1 } else if !s.ints.is_empty() { 2 } else if s.n_cont > 0 { 3 } else { 4 }] += 1.0;
        a[5] += s.ints.len() as f64;
        a[6] += s.n_fix as f64;
        a[7] += s.n_cont as f64;
        a[8] += s.cap as u8 as f64;
        a[9] += s.work;
    }
}

/// そのノードの最初の LP の後: `pruned` は LP で刈れたか、`x` は LP の解、`work` は LP の手間
pub(super) fn note_lp(r: &[Step; 4], pruned: bool, x: Option<&[f64]>, work: f64) {
    let mut g = ST.lock().unwrap();
    g.1[0] += 1.0;
    g.1[1] += pruned as u8 as f64;
    g.1[2] += work;
    for (a, s) in g.0.iter_mut().zip(r).filter(|e| e.1.ran) {
        if s.inf {
            a[if pruned { 10 } else { 11 }] += 1.0;
            a[13] += work;
        } else if let (false, Some(x)) = (pruned, x) {
            if s.ints.iter().any(|&(j, up, v)| if up { x[j] > v + 1e-6 } else { x[j] < v - 1e-6 }) {
                a[12] += 1.0;
            }
        }
    }
}

pub(super) fn line() -> Option<String> {
    if !on() {
        return None;
    }
    let g = std::mem::replace(&mut *ST.lock().unwrap(), ([[0.0; NF]; 4], [0.0; 3]));
    let mut s = format!("S3SHADOW {{\"lp\":{:.0},\"lp_pruned\":{:.0},\"lp_work\":{:.0}", g.1[0], g.1[1], g.1[2]);
    for (f, a) in FRACS.iter().zip(&g.0) {
        s.push_str(&format!(",\"{f}\":{{{}}}", NAMES.iter().zip(a).map(|(n, v)| format!("\"{n}\":{v:.0}")).collect::<Vec<_>>().join(",")));
    }
    s.push('}');
    Some(s)
}
