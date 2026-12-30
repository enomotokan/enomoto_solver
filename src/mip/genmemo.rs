//! `ENOMOTO_MIP_GENMEMO` (既定 `1`、`0` で切、`c` で突き合わせ): 経路集約の 1 段目 (LP の行 1 本だけ) の [`super::cuts::generate_cuts`] で、
//! 「この行からはカットが 1 本も出ない」ことを覚えて、同じ計算をくり返さない (analysis/hloss_20261226 の 10・11 節)。
//!
//! 1 段目の集約行は ±(行 i と活動量の列) で、経路の両方の向きの始点で 2 回、LP の点が動いていなければ次のラウンドでもまた作る。
//! 出力は、行の中身と、行の列・その変数上下限の相手の列の、値・境界・整数の印だけで決まる。
//!
//! - 鍵も指紋も使わない。[`GenMemo::begin`] で列を前の回とビットで比べ、変わったものに回の番号の印をつける。覚えた後に印の
//!   ついた列が行に 1 つでもあれば使わない。行の中身も覚えたときのものとビットで比べる
//! - 手間 ([`crate::ticks`]) は覚えた分を足し直すので、手間で決まる判断は変わらない。道筋は同じ
//! - メモリは覚えた行の写し (1 項 12 バイト、多くても LP の行 1 つ分) と、列・行に比例する配列
//! - 2 段目からの集約行も覚える最初の形 (指紋で引いて中身を比べる) は、引く手間が節約を上回って遅かった (11 節)
//!
//! 出力がほかの状態 (クリークの表・合同式の表) にもよる試作の間と、呼び出しごとの診断の間は使わない ([`on`])。

use super::cuts::{CutVars, VarBounds};
use std::sync::Arc;

fn mode() -> u8 {
    static M: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    *M.get_or_init(|| match env_def!("ENOMOTO_MIP_GENMEMO", "1") {
        Some(v) if v.contains('c') => 2,
        Some(_) => 1,
        None => 0,
    })
}

/// 覚えを使わずに作り直して突き合わせるか
pub(crate) fn check() -> bool {
    mode() == 2
}

/// 使えるか。[`super::cuts::generate_cuts`] の出力が [`CutVars`] と行だけで決まるときだけ
pub(crate) fn on() -> bool {
    mode() != 0
        && !super::hnfcut::on()
        && !super::cutclq::on()
        && !super::cutclq::gub_on()
        && !super::cutclq::diag_on()
        && !super::cuts::cmirclq_on()
        && !super::dyncount_cuts::recording()
        && env_str!("ENOMOTO_MIP_DEBUG_SEPPROF").is_none()
}

/// 1 本の行の覚え
#[derive(Default)]
struct RowMemo {
    /// 覚えたときの行の中身 (列・係数)
    idx: Vec<u32>,
    val: Vec<f64>,
    /// どちらの向きでもカットが出ないと分かった回 (0 = 分かっていない) と、両方の向きの手間の合計
    epoch: u32,
    tk: u32,
}

impl RowMemo {
    fn same(&self, row: &[(usize, f64)]) -> bool {
        self.idx.len() == row.len() && row.iter().zip(self.idx.iter().zip(&self.val)).all(|(a, (&k, v))| a.0 == k as usize && a.1.to_bits() == v.to_bits())
    }
}

#[derive(Default)]
pub(crate) struct GenMemo {
    epoch: u32,
    lo: Vec<f64>,
    up: Vec<f64>,
    x: Vec<f64>,
    int: Vec<bool>,
    imp: Option<Vec<bool>>,
    /// 前の回の変数上下限の表 (求解の持つ表の共有。写さない)
    vb: Option<Arc<VarBounds>>,
    /// 列そのものが最後に変わった回と、変数上下限の相手まで含めて最後に変わった回
    own: Vec<u32>,
    chg: Vec<u32>,
    /// 行の番号ごとの覚え
    rows: Vec<RowMemo>,
    /// 引いた回数・使えた回数
    pub(crate) stat: [u64; 2],
}

/// 分離の状態の控え (選び方の比べなど) には中身を写さない (なくても答えは同じ)
impl Clone for GenMemo {
    fn clone(&self) -> Self {
        GenMemo::default()
    }
}

fn differ(a: f64, b: f64) -> bool {
    a.to_bits() != b.to_bits()
}

impl GenMemo {
    /// 点・境界・変数上下限を前の回と比べ、変わった列に印をつける。1 つの点での分離の始めに呼ぶ
    /// `vb` は `vars.vb` を持つ `Arc` (なければ中身を写して持つ)
    pub(crate) fn begin(&mut self, vars: &CutVars, nrows: usize, vb: Option<&Arc<VarBounds>>) {
        let vb = vb.filter(|a| vars.vb.is_some_and(|v| std::ptr::eq(v, Arc::as_ptr(a))));
        let nt = vars.x.len();
        if self.epoch == u32::MAX - 1 {
            *self = GenMemo { stat: self.stat, ..GenMemo::default() };
        }
        self.epoch += 1;
        let e = self.epoch;
        let imp_same = self.imp.as_deref() == vars.imp;
        let old = self.x.len();
        self.own.resize(nt, e);
        for k in 0..nt.min(old) {
            if !imp_same || differ(self.x[k], vars.x[k]) || differ(self.lo[k], vars.lo[k]) || differ(self.up[k], vars.up[k]) || self.int[k] != vars.is_int[k] {
                self.own[k] = e;
            }
        }
        for (d, s) in [(&mut self.lo, vars.lo), (&mut self.up, vars.up), (&mut self.x, vars.x)] {
            d.clear();
            d.extend_from_slice(s);
        }
        self.int.clear();
        self.int.extend_from_slice(vars.is_int);
        if !imp_same {
            self.imp = vars.imp.map(|v| v.to_vec());
        }
        // 変数上下限の表 (ふつうは求解の間変わらない)
        let lists = |v: &VarBounds, k: usize| -> [Vec<(usize, f64, f64)>; 4] { [&v.vub, &v.vlb, &v.ivub, &v.ivlb].map(|l| l.get(k).cloned().unwrap_or_default()) };
        let same = match (&self.vb, vars.vb) {
            (None, None) => true,
            // 同じ実体 (`Arc` を持っている間は中身は変わらない)
            (Some(a), Some(b)) if std::ptr::eq(Arc::as_ptr(a), b) => true,
            (Some(a), Some(b)) => a.hi == b.hi && a.vub == b.vub && a.vlb == b.vlb && a.ivub == b.ivub && a.ivlb == b.ivlb,
            _ => false,
        };
        if !same {
            let empty = VarBounds::default();
            let (a, b) = (self.vb.as_deref().unwrap_or(&empty), vars.vb.unwrap_or(&empty));
            for k in 0..nt {
                if a.hi != b.hi || lists(a, k) != lists(b, k) {
                    self.own[k] = e;
                }
            }
            self.vb = None;
        }
        // 中身が同じでも、写しを持っていれば共有に替える
        match vb {
            Some(a) => self.vb = Some(a.clone()),
            None if !same => self.vb = vars.vb.map(|v| Arc::new(v.clone())),
            None => {}
        }
        self.chg.clear();
        self.chg.extend_from_slice(&self.own);
        if let Some(vb) = vars.vb {
            for l in [&vb.vub, &vb.vlb, &vb.ivub, &vb.ivlb] {
                for (k, v) in l.iter().enumerate() {
                    for t in v {
                        self.chg[k] = self.chg[k].max(self.own[t.0]);
                    }
                }
            }
        }
        self.rows.resize_with(nrows, RowMemo::default);
    }

    /// 行 `i` (中身は `row`、活動量の列は `slack`) だけの集約行から、どちらの向きでもカットが出ないと分かっていれば、その手間
    pub(crate) fn known(&mut self, i: usize, row: &[(usize, f64)], slack: usize) -> Option<u64> {
        self.stat[0] += 1;
        let m = &self.rows[i];
        let e = m.epoch;
        // 行の番号はカットの出入りでずれるので、中身も比べる
        if e == 0 || self.chg[slack] > e || row.iter().any(|t| self.chg[t.0] > e) || !m.same(row) {
            return None;
        }
        self.stat[1] += 1;
        Some(m.tk as u64)
    }

    /// 行 `i` だけの集約行の結果 (カットがどちらの向きにも無ければ手間の合計) を覚える
    pub(crate) fn put(&mut self, i: usize, row: &[(usize, f64)], tk: Option<u64>) {
        let m = &mut self.rows[i];
        match tk {
            Some(t) if t <= u32::MAX as u64 => {
                (m.epoch, m.tk) = (self.epoch, t as u32);
                if !m.same(row) {
                    m.idx.clear();
                    m.idx.extend(row.iter().map(|t| t.0 as u32));
                    m.val.clear();
                    m.val.extend(row.iter().map(|t| t.1));
                }
            }
            _ => m.epoch = 0,
        }
    }

    /// 覚えのためのメモリ (バイト)
    pub(crate) fn bytes(&self) -> usize {
        self.rows.iter().map(|m| m.idx.capacity() * 4 + m.val.capacity() * 8 + std::mem::size_of::<RowMemo>()).sum::<usize>() + self.x.capacity() * 33
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 点・境界を少しずつ動かしながら同じ行を何度も通し、覚えが「空」と言う行は作り直しても空で、手間も同じ
    #[test]
    fn genmemo_empty_as_fresh() {
        let mut s = 0x1234_5678_9abc_def1u64;
        let mut rnd = || {
            s ^= s << 13;
            s ^= s >> 7;
            s ^= s << 17;
            (s >> 11) as f64 / (1u64 << 53) as f64
        };
        let n = 12;
        let is_int: Vec<bool> = (0..n).map(|k| k < 7).collect();
        let lo = vec![0.0; n];
        let mut up: Vec<f64> = (0..n).map(|k| if k < 7 { 1.0 } else { 10.0 }).collect();
        let mut x: Vec<f64> = (0..n).map(|k| if k < 7 { rnd() } else { 5.0 * rnd() }).collect();
        let mut vb = VarBounds { vub: vec![Vec::new(); n], vlb: vec![Vec::new(); n], ..VarBounds::default() };
        for k in 7..n {
            vb.vub[k].push((k - 7, 10.0, 0.0));
        }
        let mut rows: Vec<Vec<(usize, f64)>> = (0..60)
            .map(|_| {
                let mut r: Vec<(usize, f64)> = (0..n).map(|k| (k, if rnd() < 0.4 { (rnd() * 13.0).floor() - 6.0 } else { 0.0 })).filter(|t| t.1 != 0.0).collect();
                if r.is_empty() {
                    r.push((0, 1.0));
                }
                r
            })
            .collect();
        let mut memo = GenMemo::default();
        let (mut ncut, mut nempty) = (0, 0);
        for round in 0..200 {
            let k = (rnd() * n as f64) as usize % n;
            x[k] = if k < 7 { (rnd() * 3.0).floor() / 2.0 } else { 5.0 * rnd() };
            if round % 9 == 0 {
                up[7 + round % 5] = 3.0 + (rnd() * 8.0).floor();
            }
            if round % 23 == 0 {
                vb.vub[7 + round % 5][0].1 = 4.0 + (rnd() * 6.0).floor();
            }
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: Some(&vb), imp: None, rc: None };
            // 行の番号のずれ・中身の変わり
            if round % 31 == 0 {
                let r = rows.remove(round % 7);
                rows.push(r);
            }
            memo.begin(&vars, rows.len(), None);
            for (i, r) in rows.iter().enumerate() {
                let neg: Vec<(usize, f64)> = r.iter().map(|&(k, a)| (k, -a)).collect();
                let slack = r[0].0;
                let t0 = crate::ticks::raw_parts();
                let cuts: usize = [r, &neg].iter().map(|b| super::super::cuts::generate_cuts(&vars, b, 0.0, true, false).len()).sum();
                let d = crate::ticks::raw_parts()[crate::ticks::SEP] - t0[crate::ticks::SEP];
                if let Some(t) = memo.known(i, r, slack) {
                    assert!(cuts == 0 && t == d);
                }
                memo.put(i, r, (cuts == 0).then_some(d));
                ncut += cuts;
                nempty += (cuts == 0) as usize;
            }
        }
        assert!(ncut > 100 && nempty > 1000, "cuts {ncut} empty {nempty}");
        assert!(memo.stat[1] > 1000, "hits {}", memo.stat[1]);
    }
}
