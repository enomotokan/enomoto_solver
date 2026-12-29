//! 診断 `ENOMOTO_MIP_DEBUG_LEAFROW_CUTS` (既定は切、解き方は変えない。analysis/lcgform_20261229): 根のカットを LCG の伝播の行に渡したら何が新しく出るかを、
//! 種類ごとに影で数える。[`super::leafrow`] の影の溜めを種類の数だけ持ち、今ある伝播が全部止まった節点で調べる。
//!
//! - 受け渡し: 根のカットのループで LP に足すと決まったカットを、ここの置き場に種類の印つきで置く。LCG の探索役は区切りの頭で、同じ問題
//!   (行・目的・整数の印の中身の指紋で見分ける) のものを取り込む。1 スレッド・4 スレッドとも同じ。
//! - 種類: 分離器の印 ([`super::separation::sepprof`] の `SRC_*`) と、元の行 1 本の分離の中の種類から決める。溜めから戻ったカットは前に付いた種類のまま。
//! - カットは打ち切り値で締めた大域の境界の上で作りうる。LCG も同じか良い打ち切り値を使うので、影の数えには差し支えない。
use super::problem::MipProblem;
use crate::fixhash::{HashMap, HashSet};
use std::sync::{Arc, Mutex};

/// 種類の名前 (番号の順。11 の flowsplit は外した試作の席で、記録の番号をずらさないために残す)
pub(crate) const NAMES: [&str; 14] = ["clique", "implbd", "cover", "cmir1", "flowcover", "zerohalf", "path", "mcf", "tableau", "mtz", "psplit", "flowsplit", "balcut", "other"];
pub(crate) const CLIQUE: u8 = 0;
pub(crate) const IMPLBD: u8 = 1;
pub(crate) const COVER: u8 = 2;
pub(crate) const CMIR1: u8 = 3;
pub(crate) const FLOWCOVER: u8 = 4;
pub(crate) const ZEROHALF: u8 = 5;
pub(crate) const PATH: u8 = 6;
pub(crate) const MCF: u8 = 7;
pub(crate) const TABLEAU: u8 = 8;
pub(crate) const MTZ: u8 = 9;
pub(crate) const PSPLIT: u8 = 10;
pub(crate) const BALCUT: u8 = 12;
pub(crate) const OTHER: u8 = 13;

pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| super::leafrow::every() > 0 && env_str!("ENOMOTO_MIP_DEBUG_LEAFROW_CUTS").is_some_and(|v| !matches!(v, "" | "0" | "off")))
}

/// 置いたカット 1 本 `Σ coefs x ≤ rhs` と、作ったときの刈りの上限
#[derive(Clone)]
pub(crate) struct Item {
    pub kind: u8,
    pub coefs: Arc<Vec<(usize, f64)>>,
    pub rhs: f64,
    pub limit: f64,
}

#[derive(Default)]
struct Reg {
    keys: HashSet<u64>,
    items: Vec<Item>,
}

/// 問題の指紋ごとの置き場
static REG: Mutex<Option<HashMap<u64, Reg>>> = Mutex::new(None);
/// 印が付かない道のカット (離接の分割など) の、係数の指紋 → 種類
static MARK: Mutex<Option<HashMap<u64, u8>>> = Mutex::new(None);

/// 問題の中身の指紋 (番地は使わない: LCG のスレッドは写しを持つ)
pub(crate) fn sig(p: &MipProblem) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut h = std::collections::hash_map::DefaultHasher::new();
    (p.n, p.m).hash(&mut h);
    for (i, r) in p.rows.iter().enumerate() {
        for &(j, a) in r.iter() {
            (j as usize, a.to_bits()).hash(&mut h);
        }
        (p.row_lo[i].to_bits(), p.row_up[i].to_bits()).hash(&mut h);
    }
    for j in 0..p.n {
        (p.cost[j].to_bits(), p.is_int[j]).hash(&mut h);
    }
    h.finish()
}

fn key(c: &[(usize, f64)], rhs: f64) -> u64 {
    super::separation::cut_fingerprint(c, rhs)
}

/// この係数・右辺のカットの種類を先に決めておく
pub(crate) fn mark(c: &[(usize, f64)], rhs: f64, kind: u8) {
    if on() {
        MARK.lock().unwrap().get_or_insert_with(Default::default).insert(key(c, rhs), kind);
    }
}

/// カットを置く (同じものは 1 度だけ)
pub(crate) fn offer<'a>(p: &MipProblem, cuts: impl Iterator<Item = (u8, Vec<(usize, f64)>, f64)> + 'a, limit: f64) {
    if !on() {
        return;
    }
    let s = sig(p);
    let mk = MARK.lock().unwrap();
    let mut g = REG.lock().unwrap();
    let r = g.get_or_insert_with(Default::default).entry(s).or_default();
    for (kind, mut c, rhs) in cuts {
        c.sort_unstable_by_key(|e| e.0);
        let k = key(&c, rhs);
        if c.is_empty() || c.iter().any(|e| e.0 >= p.n) || !r.keys.insert(k) {
            continue;
        }
        let kind = mk.as_ref().and_then(|m| m.get(&k)).copied().unwrap_or(kind);
        r.items.push(Item { kind, coefs: Arc::new(c), rhs, limit });
    }
}

/// 問題 `s` の、`from` 番目から後のカット
pub(crate) fn since(s: u64, from: usize) -> Vec<Item> {
    REG.lock().unwrap().as_ref().and_then(|g| g.get(&s)).map_or(Vec::new(), |r| r.items.get(from..).map_or(Vec::new(), |v| v.to_vec()))
}
