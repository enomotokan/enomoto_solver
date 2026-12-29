//! 代入の消去 (`doubleton`・`colsingleton`) の直後の `G` を、行列を組まずに持つ形。
//!
//! 消去の後の `G` は `[多変数の行; 残った列の境界の行; 境界を写した行]` で、境界の行が大半を占める (snp-02-004-104 は列 22.8 万に
//! 対し多変数の行 1.8 万)。以前は回りごとに行列を組み、すぐ [`propagate::extract_bounds`] でほどき、
//! [`redundancy::reduce_inequalities`] で境界の行までハッシュしていた。ここでは境界を列ごとの配列、代入で出た 1 列の行を短い一覧で持ち、
//! 同じ結果を直接求める (analysis/slowsolved_20261229/preround)。
//!
//! 多変数の行は呼び手が `cur_real_rows` に持つ (どれも 2 項以上・列は狭義昇順・0 の係数なし)。行列にしたときの行の順は
//! `[多変数の行と pre; 列ごとの上限・下限の行; post]` で、結果は同じ列の 1 列の行どうしの順にだけよるので、それを保つ。

use crate::presolve::propagate::single_bound;
use crate::sparse::{CsrRowBuilder, FaerCsr};

/// 1 列の行 `coeff * x_var <= rhs`
#[derive(Clone, Copy, Debug)]
pub struct Single {
    pub var: usize,
    pub coeff: f64,
    pub rhs: f64,
}

/// 多変数の行のほかの、`G` の 1 列の行 (モジュールの説明)
pub struct LazyG {
    /// 境界の行 `-x_j <= -lb_j` の下限 (-∞ は行なし)
    lb: Vec<f64>,
    /// 境界の行 `x_j <= ub_j` の上限 (+∞ は行なし)
    ub: Vec<f64>,
    /// 境界の行より前にある 1 列の行 (書き換えで 1 列に縮んだ行)
    pre: Vec<Single>,
    /// 境界の行より後の 1 列の行 (消した列の境界を写した行)
    post: Vec<Single>,
}

/// 行を、多変数の行 (そのまま行列に積まれる形) か 1 列の行に分ける。空の行・0 の係数・列の順の乱れがあれば `None` (行列を組む従来の道に任せる)
fn classify(n: usize, row: &[(usize, f64)]) -> Option<bool> {
    let ok = !row.is_empty() && row.iter().all(|&(j, v)| v != 0.0 && j < n) && row.windows(2).all(|w| w[0].0 < w[1].0);
    ok.then_some(row.len() > 1)
}

/// `rows`/`rhs` から 1 列の行を抜き出して返す。扱えない行があれば何も変えずに `None`
fn take_singles(n: usize, rows: &mut Vec<Vec<(usize, f64)>>, rhs: &mut Vec<f64>) -> Option<Vec<Single>> {
    let mut singles = 0usize;
    for r in rows.iter() {
        singles += usize::from(!classify(n, r)?);
    }
    let mut out = Vec::with_capacity(singles);
    if singles > 0 {
        let mut k = 0;
        rhs.retain(|&h| {
            let r = &rows[k];
            k += 1;
            if r.len() == 1 {
                out.push(Single { var: r[0].0, coeff: r[0].1, rhs: h });
            }
            r.len() > 1
        });
        rows.retain(|r| r.len() > 1);
    }
    Some(out)
}

impl LazyG {
    /// 境界 `lb`/`ub` だけの形 (多変数の行は呼び手が持つ)。分離形式の `G` から始めるとき
    pub fn from_bounds(lb: &[f64], ub: &[f64]) -> Self {
        LazyG { lb: lb.to_vec(), ub: ub.to_vec(), pre: Vec::new(), post: Vec::new() }
    }

    /// 書き換えた後の多変数の行 `rows`/`rhs` から、1 列に縮んだ行を境界の行の前の行として引き取る。扱えない行があれば `false` (何も変えない)
    pub fn absorb_rows(&mut self, n: usize, rows: &mut Vec<Vec<(usize, f64)>>, rhs: &mut Vec<f64>) -> bool {
        debug_assert!(self.pre.is_empty());
        take_singles(n, rows, rhs).map(|s| self.pre = s).is_some()
    }

    /// 消した列の 1 列の行を除く
    pub fn drop_vars(&mut self, vars: impl Iterator<Item = usize>, eliminated: &[bool]) {
        for j in vars {
            self.lb[j] = f64::NEG_INFINITY;
            self.ub[j] = f64::INFINITY;
        }
        self.pre.retain(|s| !eliminated[s.var]);
        self.post.retain(|s| !eliminated[s.var]);
    }

    /// 末尾に行 `extra`/`extra_h` を足す (多変数の行は `rows`/`rhs` へ)。扱えない行があれば `false` (何も変えない)
    pub fn append(&mut self, n: usize, mut extra: Vec<Vec<(usize, f64)>>, mut extra_h: Vec<f64>, rows: &mut Vec<Vec<(usize, f64)>>, rhs: &mut Vec<f64>) -> bool {
        let Some(s) = take_singles(n, &mut extra, &mut extra_h) else { return false };
        self.post.extend(s);
        rows.append(&mut extra);
        rhs.append(&mut extra_h);
        true
    }

    /// `extra` をどれも [`Self::append`] で足せるか
    pub fn can_append(n: usize, extra: &[Vec<(usize, f64)>]) -> bool {
        extra.iter().all(|r| classify(n, r).is_some())
    }

    /// 1 列の行の数 (行列にしたときの、多変数の行のほかの行の数で、非零の数でもある)
    pub fn singles(&self) -> usize {
        let fin = |v: &[f64]| v.iter().filter(|x| x.is_finite()).count();
        fin(&self.lb) + fin(&self.ub) + self.pre.len() + self.post.len()
    }

    /// 行列にして [`super::propagate::extract_bounds`] をかけたときの境界 `(lb, ub)`
    pub fn bounds(&self) -> (Vec<f64>, Vec<f64>) {
        let ints = crate::presolve::int_mask();
        let ints = ints.as_deref();
        let mut lb = self.lb.clone();
        let mut ub = self.ub.clone();
        if let Some(m) = ints {
            // 動くのは、整数列の整数でない境界だけ ([`single_bound`])
            let whole = |x: f64| x as i64 as f64 == x;
            for (j, ((l, u), _)) in lb.iter_mut().zip(ub.iter_mut()).zip(m).enumerate().filter(|(_, (_, &int))| int) {
                if !whole(*u) && u.is_finite() {
                    *u = single_bound(ints, j, 1.0, *u);
                }
                if !whole(*l) && l.is_finite() {
                    *l = single_bound(ints, j, -1.0, -*l);
                }
            }
        }
        // 同じ値なら行列で先にある行の値を採る (0 の符号まで同じにする)。`pre` は境界の行より前なので、逆順に「以下」で当てる
        for s in self.pre.iter().rev() {
            let v = single_bound(ints, s.var, s.coeff, s.rhs);
            if s.coeff > 0.0 {
                if v <= ub[s.var] {
                    ub[s.var] = v;
                }
            } else if v >= lb[s.var] {
                lb[s.var] = v;
            }
        }
        for s in &self.post {
            let v = single_bound(ints, s.var, s.coeff, s.rhs);
            if s.coeff > 0.0 {
                if v < ub[s.var] {
                    ub[s.var] = v;
                }
            } else if v > lb[s.var] {
                lb[s.var] = v;
            }
        }
        (lb, ub)
    }

    /// 1 列の行に [`super::redundancy::reduce_inequalities`] と同じ重複の削除をかける (同じ列で、`|係数|` で割った係数がビット単位で同じ行の
    /// うち、割った右辺の最も小さい最初の行だけを残す)。境界の行どうしは重ならないので、`pre`・`post` のある列だけを見る
    pub fn reduce(&mut self) {
        // (列, 位置の段, 番号): 段 0 = pre、1 = 上限、2 = 下限、3 = post。行列の行の順と同じ
        let mut at: Vec<(usize, u8, usize)> = Vec::with_capacity(3 * (self.pre.len() + self.post.len()));
        for (t, list) in [(0u8, &self.pre), (3u8, &self.post)] {
            for (k, s) in list.iter().enumerate() {
                at.push((s.var, t, k));
                at.push((s.var, 1, 0));
                at.push((s.var, 2, 0));
            }
        }
        at.sort_unstable();
        at.dedup();
        let mut drop_pre = vec![false; self.pre.len()];
        let mut drop_post = vec![false; self.post.len()];
        // 同じ列の類: (割った係数のビット, 残している行, その割った右辺)
        let mut classes: Vec<(u64, (u8, usize), f64)> = Vec::new();
        let mut last = usize::MAX;
        for (j, t, k) in at {
            if j != last {
                classes.clear();
                last = j;
            }
            let (v, h) = match t {
                0 => (self.pre[k].coeff, self.pre[k].rhs),
                1 if self.ub[j].is_finite() => (1.0, self.ub[j]),
                2 if self.lb[j].is_finite() => (-1.0, -self.lb[j]),
                3 => (self.post[k].coeff, self.post[k].rhs),
                _ => continue,
            };
            let inv = 1.0 / v.abs();
            let (sig, nh) = ((v * inv).to_bits(), h * inv);
            let gone = match classes.iter_mut().find(|c| c.0 == sig) {
                None => {
                    classes.push((sig, (t, k), nh));
                    continue;
                }
                Some(c) if nh < c.2 => {
                    c.2 = nh;
                    std::mem::replace(&mut c.1, (t, k))
                }
                Some(_) => (t, k),
            };
            match gone.0 {
                0 => drop_pre[gone.1] = true,
                1 => self.ub[j] = f64::INFINITY,
                2 => self.lb[j] = f64::NEG_INFINITY,
                _ => drop_post[gone.1] = true,
            }
        }
        let mut k = drop_pre.iter();
        self.pre.retain(|_| !*k.next().unwrap());
        let mut k = drop_post.iter();
        self.post.retain(|_| !*k.next().unwrap());
    }

    /// 行列の形 `(G, h)` にする (扱えない行が出たときの従来の道・試作の段のため)
    pub fn materialize(&self, n: usize, rows: &[Vec<(usize, f64)>], rhs: &[f64]) -> (FaerCsr, Vec<f64>) {
        let singles = self.singles();
        let nnz = rows.iter().map(|r| r.len()).sum::<usize>() + singles;
        let mut b = CsrRowBuilder::with_capacity(n, rows.len() + singles, nnz);
        let mut h = Vec::with_capacity(rows.len() + singles);
        for (r, &v) in rows.iter().zip(rhs) {
            assert!(b.push_row(r), "LazyG: 多変数の行に重複した列がある");
            h.push(v);
        }
        for s in &self.pre {
            b.push_singleton(s.var, s.coeff);
            h.push(s.rhs);
        }
        for j in 0..n {
            if self.ub[j].is_finite() {
                b.push_singleton(j, 1.0);
                h.push(self.ub[j]);
            }
            if self.lb[j].is_finite() {
                b.push_singleton(j, -1.0);
                h.push(-self.lb[j]);
            }
        }
        for s in &self.post {
            b.push_singleton(s.var, s.coeff);
            h.push(s.rhs);
        }
        (b.finish(), h)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::presolve::{propagate, redundancy};

    /// 乱数の `G` で、境界の取り出し・重複の削除・行と非零の数が、行列を組んだ形とビット単位で同じ
    #[test]
    fn lazy_g_matches_the_matrix() {
        let mut seed = 0x2545_f491_4f6c_dd1du64;
        let mut rnd = move |m: usize| {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed >> 20) as usize % m
        };
        let coef = [1.0, -1.0, 3.0, -3.0, 0.1, -0.1, 7.0, 1.0 / 3.0, -49.0];
        let (mut dropped, mut fallbacks) = (0, 0);
        for case in 0..3000 {
            let n = 1 + rnd(6);
            let mask: Vec<bool> = (0..n).map(|_| rnd(2) == 0).collect();
            let _guard = (case % 3 != 0).then(|| crate::presolve::set_int_mask_for_test(mask));
            let val = |r: &mut dyn FnMut(usize) -> usize| (r(13) as f64 - 6.0) * [1.0, 0.1, 1.0 / 3.0, 1.0 + 1e-9][r(4)];
            let mut row = |empty_ok: bool| -> Vec<(usize, f64)> {
                let k = if empty_ok && rnd(40) == 0 { 0 } else { 1 + rnd(3) };
                let mut c: Vec<usize> = (0..k).map(|_| rnd(n)).collect();
                c.sort_unstable();
                c.dedup();
                c.into_iter().map(|j| (j, coef[rnd(coef.len())])).collect()
            };
            let mut rows: Vec<_> = (0..4).map(|_| row(true)).collect();
            let extra: Vec<_> = (0..4).map(|_| row(true)).collect();
            let mut rhs: Vec<f64> = (0..4).map(|_| val(&mut rnd)).collect();
            let extra_h: Vec<f64> = (0..4).map(|_| val(&mut rnd)).collect();
            let lb: Vec<f64> = (0..n).map(|_| if rnd(3) == 0 { f64::NEG_INFINITY } else { val(&mut rnd) - 4.0 }).collect();
            let ub: Vec<f64> = (0..n).map(|_| if rnd(3) == 0 { f64::INFINITY } else { val(&mut rnd) + 4.0 }).collect();
            let elim: Vec<bool> = (0..n).map(|_| rnd(5) == 0).collect();
            // 行列の形 (doubleton・colsingleton が組んでいた順)
            let mut all: Vec<Vec<(usize, f64)>> = Vec::new();
            let mut h = Vec::new();
            let mut push = |r: Vec<(usize, f64)>, v: f64| {
                if !(r.len() == 1 && elim[r[0].0]) {
                    all.push(r);
                    h.push(v);
                }
            };
            for (r, &v) in rows.iter().zip(&rhs) {
                push(r.clone(), v);
            }
            for j in 0..n {
                if ub[j].is_finite() {
                    push(vec![(j, 1.0)], ub[j]);
                }
                if lb[j].is_finite() {
                    push(vec![(j, -1.0)], -lb[j]);
                }
            }
            // 足す行は消した列を含まない
            for (r, &v) in extra.iter().zip(&extra_h).filter(|(r, _)| r.iter().all(|t| !elim[t.0])) {
                push(r.clone(), v);
            }
            let g = crate::sparse::csr_from_rows(&all, n);

            let mut lz = LazyG::from_bounds(&lb, &ub);
            let any_empty = rows.iter().any(|r| r.is_empty());
            assert_eq!(lz.absorb_rows(n, &mut rows, &mut rhs), !any_empty);
            if any_empty {
                fallbacks += 1;
                continue;
            }
            lz.drop_vars((0..n).filter(|&j| elim[j]), &elim);
            let (ex, eh): (Vec<_>, Vec<_>) = extra.into_iter().zip(extra_h).filter(|(r, _)| r.iter().all(|t| !elim[t.0])).unzip();
            let ok = LazyG::can_append(n, &ex);
            assert_eq!(lz.append(n, ex, eh, &mut rows, &mut rhs), ok);
            if !ok {
                fallbacks += 1;
                continue;
            }
            let bits = |v: &[f64]| v.iter().map(|x| x.to_bits()).collect::<Vec<_>>();
            let mut same = |g: &FaerCsr, h: &[f64], lz: &LazyG, rows: &Vec<Vec<(usize, f64)>>, rhs: &Vec<f64>| {
                let (l, u, r, v) = propagate::extract_bounds(n, g, h);
                let (ll, lu) = lz.bounds();
                assert_eq!((bits(&l), bits(&u), &r, bits(&v)), (bits(&ll), bits(&lu), rows, bits(rhs)), "case {case}");
                assert_eq!(g.nrows(), rows.len() + lz.singles());
                assert_eq!(g.compute_nnz(), rows.iter().map(|r| r.len()).sum::<usize>() + lz.singles());
            };
            same(&g, &h, &lz, &rows, &rhs);
            let (mg, mh) = lz.materialize(n, &rows, &rhs);
            same(&mg, &mh, &lz, &rows, &rhs);
            let (rg, rh) = redundancy::reduce_inequalities(&g, &h, n);
            dropped += g.nrows() - rg.nrows();
            if let Some(keep) = redundancy::reduce_inequality_rows(&rows, &rhs) {
                let mut k = keep.iter();
                rows.retain(|_| *k.next().unwrap());
                let mut k = keep.iter();
                rhs.retain(|_| *k.next().unwrap());
            }
            lz.reduce();
            same(&rg, &rh, &lz, &rows, &rhs);
        }
        assert!(dropped > 500 && fallbacks > 50, "dropped {dropped} fallbacks {fallbacks}");
    }
}
