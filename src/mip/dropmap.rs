//! 試作 `ENOMOTO_MIP_DROPFIXED_CARRY` (既定は切、analysis/memtree_20261224 の 5.25 節): 再スタートで固定された列を落とす
//! [`super::restart_drop_fixed`] は、擬似費用・含意・対称性の表のどれかを次の求解へ渡すときは見送っていた (既定の RSTLOOSE が前の 2 つを
//! 渡すので、ほとんど働いていない)。それらを詰めた番号に写して渡し、見送らないようにする。文字:
//! - `p`: 擬似費用 ([`super::pseudocost::Pseudocost::select`])
//! - `i`: 含意。片側が固定で決まったものは残る整数列の境界にし、残る列どうしのものは番号だけ替える
//! - `s`: 対称性の表。orbitope・lex-leader・SST の表が動かす列は、固定されていても落とさずに残す (番号を替えるだけで済み、表は何も失わない)。
//!   orbital fixing の生成元は、固定された列を自由な列 (か値の違う固定) に写すものは再スタートの後の確かめ直しで必ず外れるので、
//!   先に外す。残りは固定された列の中で閉じているので、残す列に触れるものだけ全部の列を残し、ほかは落とす列を除いて写す
//!
//! `1` は全部 (`n` は入らない)。`n` は写す物ではなく、落とした列の数を [`super::solver::MipParams::lost_cols`] に足して、列の数で決まる線 (証明の密度など) を
//! 落とす前と同じにする。写す文字と一緒に置く (`pisn`)。
use super::problem::MipProblem;
use super::symdyn::SignedGen;
use super::symmetry::{Orbitope, SstLevel};
use super::*;
use std::rc::Rc;

pub(crate) fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_DROPFIXED_CARRY").is_some_and(|v| v == "1" || v.contains(c))
}

/// 値に `n`: 列の数で決まる線を、列を落とす前と同じにする
pub(crate) fn keep_lines() -> bool {
    env_str!("ENOMOTO_MIP_DROPFIXED_CARRY").is_some_and(|v| v.contains('n'))
}

type Gens = Option<Rc<Vec<Vec<usize>>>>;

/// 求解をまたぐ対称性の表の全部 ([`super::SYM_ORIG`] は別に扱う)
#[derive(Clone)]
pub(crate) struct Tables {
    orb: Option<Rc<Vec<Orbitope>>>,
    lex: Gens,
    sst: Option<Rc<Vec<SstLevel>>>,
    of: Gens,
    all: Gens,
    cut: Gens,
    refl: Vec<SignedGen>,
}

/// 写しの数え (診断)
#[derive(Default, Debug, PartialEq)]
pub(crate) struct Stats {
    /// 対称性のために残した固定列
    pub held: usize,
    /// orbital fixing の生成元 (反転を含む) の数と、固定で崩れていて外した数
    pub gens: usize,
    pub dead: usize,
}

impl Tables {
    pub(crate) fn load() -> Tables {
        Tables {
            orb: ORBITOPES.with(|t| t.borrow().clone()),
            lex: SYM_LEX_GENS.with(|t| t.borrow().clone()),
            sst: SYM_SST_CHAIN.with(|t| t.borrow().clone()),
            of: SYM_OF_GENS.with(|t| t.borrow().clone()),
            all: SYM_ALL_GENS.with(|t| t.borrow().clone()),
            cut: SYM_CUT_GENS.with(|t| t.borrow().clone()),
            refl: symdyn::refl_gens(),
        }
    }

    /// 何も持たない表 ([`Self::store`] で全部を空にする)
    pub(crate) fn none() -> Tables {
        Tables { orb: None, lex: None, sst: None, of: None, all: None, cut: None, refl: Vec::new() }
    }

    pub(crate) fn store(self) {
        ORBITOPES.with(|t| *t.borrow_mut() = self.orb);
        SYM_LEX_GENS.with(|t| *t.borrow_mut() = self.lex);
        SYM_SST_CHAIN.with(|t| *t.borrow_mut() = self.sst);
        SYM_OF_GENS.with(|t| *t.borrow_mut() = self.of);
        SYM_ALL_GENS.with(|t| *t.borrow_mut() = self.all);
        SYM_CUT_GENS.with(|t| *t.borrow_mut() = self.cut);
        if self.refl.is_empty() {
            symdyn::reset();
        } else {
            symdyn::set_refl(self.refl);
        }
    }

    /// 求解に効く表 (見送りの判定に使う。`all` は確かめ直してから使うので含めない) が空か
    pub(crate) fn is_empty(&self) -> bool {
        let e = |g: &Gens| g.as_ref().is_none_or(|g| g.is_empty());
        self.orb.as_ref().is_none_or(|o| o.is_empty()) && self.sst.as_ref().is_none_or(|o| o.is_empty()) && e(&self.lex) && e(&self.of) && e(&self.cut) && self.refl.is_empty()
    }

    /// 表の番号が全部 `n` 列の問題のものか (違えば写せない)
    pub(crate) fn fits(&self, n: usize) -> bool {
        let g = |g: &Gens| g.iter().flat_map(|g| g.iter()).all(|g| g.len() == n);
        g(&self.lex)
            && g(&self.of)
            && self.sst.iter().flat_map(|c| c.iter()).all(|l| l.fits(n))
            && self.refl.iter().all(|s| s.moves.iter().all(|m| (m.0 as usize) < n && (m.1 as usize) < n))
            && self.orb.iter().flat_map(|o| o.iter()).all(|o| {
                o.vars.iter().flatten().all(|&j| j < n)
                    && o.swaps.iter().all(|s| s.2.len() == n)
                    && o.hidden.iter().all(|(&j, _)| j < n)
            })
    }

    /// 境界 `lo`・`up` で固定された列のうち、残すものに印を付け (自由な列は全部印つき)、固定で崩れた生成元を表から外す
    pub(crate) fn needed(&mut self, lo: &[f64], up: &[f64]) -> (Vec<bool>, Stats) {
        let n = lo.len();
        let free: Vec<bool> = (0..n).map(|j| lo[j] < up[j]).collect();
        let mut need = free.clone();
        // 自由な列は初めから残す印が付いているが、表のたどりには「表が動かす列」だけを使う
        let mut touched = vec![false; n];
        for o in self.orb.iter().flat_map(|o| o.iter()) {
            o.mark_cols(&mut touched);
        }
        for g in self.lex.iter().flat_map(|g| g.iter()) {
            (0..n).filter(|&j| g[j] != j).for_each(|j| touched[j] = true);
        }
        for l in self.sst.iter().flat_map(|c| c.iter()) {
            l.moved_cols().for_each(|j| touched[j] = true);
        }
        (0..n).filter(|&j| touched[j]).for_each(|j| need[j] = true);
        // (a, b): 列 a が列 b に写る。片方だけ固定、または値の違う固定なら崩れている
        let ok = |a: usize, b: usize| free[a] == free[b] && (free[a] || lo[a] == lo[b]);
        let mut st = Stats { gens: self.of.as_ref().map_or(0, |g| g.len()) + self.refl.len(), ..Default::default() };
        if let Some(g) = self.of.take() {
            self.of = Some(Rc::new(g.iter().filter(|g| (0..n).all(|j| ok(j, g[j]))).cloned().collect()));
        }
        self.refl.retain(|s| s.moves.iter().all(|m| ok(m.0 as usize, m.1 as usize)));
        st.dead = st.gens - self.of.as_ref().map_or(0, |g| g.len()) - self.refl.len();
        // 残す固定列に触れる生成元は、動かす固定列を全部残す (増えなくなるまで)
        let fixed_moves: Vec<Vec<usize>> = self
            .of
            .iter()
            .flat_map(|g| g.iter())
            .map(|g| (0..n).filter(|&j| g[j] != j && !free[j]).collect())
            .chain(self.refl.iter().map(|s| s.moves.iter().map(|m| m.0 as usize).filter(|&j| !free[j]).collect()))
            .collect();
        loop {
            let mut grew = false;
            for mv in &fixed_moves {
                if mv.iter().any(|&j| need[j]) && mv.iter().any(|&j| !need[j]) {
                    mv.iter().for_each(|&j| need[j] = true);
                    grew = true;
                }
            }
            if !grew {
                break;
            }
        }
        st.held = (0..n).filter(|&j| need[j] && !free[j]).count();
        (need, st)
    }

    /// 詰めた番号の表 (`keep`: 新しい列 -> 元の列、`map`: 元の列 -> 新しい列か `usize::MAX`)
    pub(crate) fn renumber(&self, keep: &[usize], map: &[usize]) -> Tables {
        let perm = |g: &Vec<usize>| -> Option<Vec<usize>> {
            // 残す列が落とす列へ写るものは写せない ([`Self::needed`] の後の `lex`・`of` にはない。`all` だけで起きる)
            (g.len() == map.len() && keep.iter().all(|&j| map[g[j]] != usize::MAX)).then(|| keep.iter().map(|&j| map[g[j]]).collect())
        };
        let gens = |g: &Gens| g.as_ref().map(|g| Rc::new(g.iter().filter_map(perm).filter(|g: &Vec<usize>| g.iter().enumerate().any(|(j, &k)| j != k)).collect::<Vec<_>>()));
        Tables {
            orb: self.orb.as_ref().map(|o| Rc::new(o.iter().map(|o| o.renumber(keep, map)).collect())),
            lex: gens(&self.lex),
            sst: self.sst.as_ref().map(|c| Rc::new(c.iter().map(|l| l.renumber(map)).collect())),
            of: gens(&self.of),
            all: gens(&self.all),
            // 根のカットの像は最初の求解でしか作らない
            cut: None,
            refl: self
                .refl
                .iter()
                .filter_map(|s| {
                    let moves: Vec<(u32, u32, bool)> = s.moves.iter().filter(|m| map[m.0 as usize] != usize::MAX).map(|&(v, b, r)| (map[v as usize] as u32, map[b as usize] as u32, r)).collect();
                    (!moves.is_empty()).then_some(SignedGen { moves })
                })
                .collect(),
        }
    }
}

/// 固定で決まる含意を境界にした後の境界 (矛盾すれば `None`)
pub(crate) fn implied(p: &MipProblem) -> Option<(Vec<f64>, Vec<f64>)> {
    let (mut lo, mut up) = (p.col_lo.clone(), p.col_up.clone());
    subcompact::apply_implications(p, &mut lo, &mut up, false)?;
    Some((lo, up))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tab(of: Vec<Vec<usize>>, lex: Vec<Vec<usize>>) -> Tables {
        Tables { orb: None, lex: Some(Rc::new(lex)), sst: None, of: Some(Rc::new(of)), all: None, cut: None, refl: Vec::new() }
    }

    /// 固定列どうし・自由列どうしの生成元は制限して写し、混ざるものは外す。lex の表が動かす固定列は残す
    #[test]
    fn generators_are_restricted_and_lex_columns_are_held() {
        // 列 0..=3 は自由、4・5 は 0、6・7 は 1 に固定
        let (lo, up) = (vec![0., 0., 0., 0., 0., 0., 1., 1.], vec![1., 1., 1., 1., 0., 0., 1., 1.]);
        let of = vec![vec![1, 0, 2, 3, 5, 4, 6, 7], vec![4, 1, 2, 3, 0, 5, 6, 7], vec![0, 1, 2, 3, 6, 5, 4, 7]];
        let mut t = tab(of, vec![vec![0, 1, 6, 3, 4, 5, 2, 7]]);
        let (need, st) = t.needed(&lo, &up);
        assert_eq!(st, Stats { held: 1, gens: 3, dead: 2 });
        let keep: Vec<usize> = (0..8).filter(|&j| need[j]).collect();
        assert_eq!(keep, vec![0, 1, 2, 3, 6]);
        let mut map = vec![usize::MAX; 8];
        keep.iter().enumerate().for_each(|(k, &j)| map[j] = k);
        let u = t.renumber(&keep, &map);
        assert_eq!(**u.of.as_ref().unwrap(), vec![vec![1, 0, 2, 3, 4]]);
        assert_eq!(**u.lex.as_ref().unwrap(), vec![vec![0, 1, 4, 3, 2]]);
        assert!(u.fits(5));
    }

    /// 残す固定列に触れる orbital fixing の生成元は、動かす固定列を全部残す
    #[test]
    fn held_columns_close_under_the_generators() {
        let (lo, up) = (vec![0.; 6], vec![1., 1., 0., 0., 0., 0.]);
        let mut t = tab(vec![vec![0, 1, 3, 2, 4, 5], vec![0, 1, 2, 4, 3, 5]], vec![vec![2, 1, 0, 3, 4, 5]]);
        let (need, st) = t.needed(&lo, &up);
        assert_eq!(need, vec![true, true, true, true, true, false]);
        assert_eq!((st.held, st.dead), (3, 0));
    }

    /// orbitope は、成分と、隠れた列の式・併合の相手まで残して番号を替える
    #[test]
    fn orbitopes_keep_every_column_they_read() {
        let o = Orbitope {
            vars: vec![vec![0, 2]],
            packing: true,
            row_packing: vec![true],
            swaps: vec![(0, 1, std::sync::Arc::new(vec![2, 1, 0, 3, 4]))],
            local: false,
            static_pp: false,
            hidden: Default::default(),
        };
        let mut t = tab(vec![], vec![]);
        t.orb = Some(Rc::new(vec![o]));
        let (need, _) = t.needed(&[0., 0., 0., 0., 0.], &[1., 0., 0., 1., 0.]);
        assert_eq!(need, vec![true, false, true, true, false]);
        let u = t.renumber(&[0, 2, 3], &[0, usize::MAX, 1, 2, usize::MAX]);
        let o = &u.orb.unwrap()[0];
        assert_eq!((o.vars.clone(), (*o.swaps[0].2).clone()), (vec![vec![0, 1]], vec![1, 0, 2]));
    }
}
