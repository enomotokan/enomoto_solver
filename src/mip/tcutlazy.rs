//! 試作 `ENOMOTO_MIP_TCUTLAZY` (既定では使わない。analysis/regr1t_20261219/tcutlazy.md): 木のノードの LP からカットの行を軽くする。
//! supportcase33・wachplan の 1T の退化 (根のカットプールの倍増でノードの LP が重い) への案 (3)。
//!
//! - 外す: 木のノードの LP を解いた後、`ENOMOTO_T_MIP_TCUTLAZY_EVERY` (既定 20) ノードごとに、そのノードの LP で働いていない
//!   カットの行 (論理変数が基底で行に余裕がある = 年齢 [`Solver::age_cuts`] が 1 以上) を全部 LP から外し、中身 (係数, 下限, 上限) を
//!   一覧に控える。閾値は置かない (年齢の上限 `ENOMOTO_T_MIP_CUT_AGE_LIMIT` を待たない)。非基底の行 (張り付いている・双対値の付く行) は
//!   外さない (基底が崩れ、ノードの LP の反復が増える)。まとめた行 (`merged_cuts`) と待ち行列の保護の行も外さない。
//! - 戻す: ノードの LP を解くたびに (整数の判定・分枝の前に) 控えた行を全部確かめ、LP 解が破る
//!   (活動が上限 + 1e-6 (1 + |上限|) を超える、または下限を割る) 行をカットの行として戻して解き直す。戻した行は一覧から消す
//!   (次の外しでまた外れうる)。同じノードの解き直しの中では外さないので、回り続けない。
//! - 根の界は変えない (木のループの中だけで働く。サブ MIP では使わない)。
//! - 数: `MIP: TCUTLAZY stats` の行 (詳しい表示のとき)。値 `stat` は外さずに数えるだけ (対照)。外した回数・行数、確かめた回数、戻した行数、解き直し、ノードの LP のカットの行の平均。

use super::Solver;
use crate::mip::lp::VarStatus;
use crate::mip::lp_api::MipLp;

/// 試作を使うか (`ENOMOTO_MIP_TCUTLAZY`、"0" か "off" なら使わない)
pub(super) fn on() -> bool {
    env_str!("ENOMOTO_MIP_TCUTLAZY").is_some_and(|v| v != "0" && v != "off")
}

/// 実際に外すか (`stat` なら数えるだけで外さない。既定の側のノードの LP のカットの行の平均を測る対照)
pub(super) fn active() -> bool {
    on() && env_str!("ENOMOTO_MIP_TCUTLAZY") != Some("stat")
}

/// 外す間隔 (ノード数)
pub(super) fn every() -> u64 {
    tunable!("ENOMOTO_T_MIP_TCUTLAZY_EVERY", 20u64, u64).max(1)
}

/// 外した行の控え
#[derive(Default)]
pub(crate) struct TcutLazy {
    /// (係数, 下限, 上限)
    rows: Vec<(Vec<(usize, f64)>, f64, f64)>,
    /// [外した回数, 外した行, 確かめた回数, 戻した行, 解き直し, ノードの LP のカットの行の和, ノードの LP の数, 外した非零]
    pub(super) stats: [u64; 8],
}

impl<L: MipLp> Solver<'_, L> {
    /// 今の LP で働いていないカットの行を外して控える (木のループから `every()` ノードごとに呼ぶ。[`Self::age_cuts`] の後)
    pub(super) fn tcl_drop(&mut self) {
        self.sync_cut_age();
        let m0 = self.p.m;
        let mr = self.lp.num_rows();
        if mr <= m0 {
            return;
        }
        let mut remove = vec![false; mr];
        let mut cnt = 0u64;
        {
            let b = self.lp.basis_ref();
            for k in 0..self.cut_ids.len().min(mr - m0) {
                let id = self.cut_ids[k];
                if self.cut_age[k] >= 1 && b.row[m0 + k] == VarStatus::Basic && !self.merged_cuts.contains(&id) && !self.tcl_prot(id) {
                    remove[m0 + k] = true;
                    cnt += 1;
                }
            }
        }
        if cnt == 0 {
            return;
        }
        for i in m0..mr {
            if remove[i] {
                let (lo, up) = self.lp.row_bounds(i);
                let r = self.lp.row(i);
                self.tcl.stats[7] += r.len() as u64;
                self.tcl.rows.push((r, lo, up));
            }
        }
        self.delete_lp_rows(&remove);
        self.tcl.stats[0] += 1;
        self.tcl.stats[1] += cnt;
    }

    /// 待ち行列の保護 (`ENOMOTO_MIP_PROTECT_QUEUE_CUTS`) のある行か
    fn tcl_prot(&self, id: u64) -> bool {
        self.prot_aging_on() && self.queue.is_protected(id)
    }

    /// 控えた行のうち今の LP 解が破るものを戻す。戻したら真 (呼び出し側が解き直す)
    pub(super) fn tcl_restore(&mut self) -> bool {
        self.tcl.stats[5] += self.lp.num_rows().saturating_sub(self.p.m) as u64;
        self.tcl.stats[6] += 1;
        if self.tcl.rows.is_empty() {
            return false;
        }
        self.tcl.stats[2] += 1;
        let x = self.lp.col_values();
        let mut back = Vec::new();
        let mut keep = Vec::with_capacity(self.tcl.rows.len());
        for (c, lo, up) in std::mem::take(&mut self.tcl.rows) {
            let act: f64 = c.iter().map(|&(j, a)| a * x[j]).sum();
            if act > up + 1e-6 * (1.0 + up.abs()) || act < lo - 1e-6 * (1.0 + lo.abs()) {
                back.push((c, lo, up));
            } else {
                keep.push((c, lo, up));
            }
        }
        self.tcl.rows = keep;
        if back.is_empty() {
            return false;
        }
        self.tcl.stats[3] += back.len() as u64;
        self.tcl.stats[4] += 1;
        self.add_cut_rows(&back);
        true
    }

    /// 終わりの表示
    pub(super) fn tcl_report(&self) {
        let s = self.tcl.stats;
        if s[6] == 0 {
            return;
        }
        eprintln!(
            "MIP: TCUTLAZY stats tid {}: drops {} dropped rows {} (nnz {}) checks {} restored {} resolves {} still dropped {} node LPs {} mean cut rows {:.1}",
            self.pool_tid,
            s[0],
            s[1],
            s[7],
            s[2],
            s[3],
            s[4],
            self.tcl.rows.len(),
            s[6],
            s[5] as f64 / s[6].max(1) as f64
        );
    }
}
