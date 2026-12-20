//! 試作 `ENOMOTO_MIP_TCUTPROMO` (既定では使わない。analysis/slow_coll_20261219/gaula.md 10 節、利用者の案・HEAD5 の依頼 2026-12-20):
//! 木の LP で張り付き続けている大域のカットの行を、再スタートを待たずに、木の中でいつでも「捨てない行」に格上げする。
//! `TCUTPIN` (再スタートの代わりに一度に固める比べの形) を正式な形にしたもの。
//!
//! - いつ・どれを見るか: ノードの LP の後のカットの年齢の更新 ([`Solver::age_cuts`]) のたびに、LP のカットの行 (問題の行より後、
//!   格上げ済み・局所カット (`LOCALCUT`)・支配のカットを除く) が効いているか (論理変数が非基底か。年齢を 0 に戻すのと同じ判定) を数える。
//!   数えるのはノードごとに 1 回 (同じノードで分離のラウンドを重ねたときは、そのノードの最後の LP の状態で置き換える)。
//!   根 (ノード 0) は数えない (木の LP だけ)。
//! - 「張り付き続ける」の判定: 本数や回数の閾値は置かない。その行が LP にあったノードのうち効いていたノードの割合 `t/n` について、
//!   Wilson の 95% 下側信頼限界が 1/2 を超えたら (効いているノードの方が多いと言えたら) 候補にする。
//!   根拠: 効いている方が多い行は、外してもたいていまた分離かプールから戻る (外して戻す手間と、戻るまでの弱い LP の損) ので、残した方が
//!   得。効いていない方が多い行は残すと LP が太るだけ (NODEROWS_ADAPT・年齢で外す方が得)。境目は「どちらが多いか」の 1/2 で、
//!   見たノードが少ないうちは信頼限界が下がるので、回数を決め打ちせずに見た数に応じて慎重になる (全て効いていても 4 ノード要る)。
//! - 格上げの前の確かめ (候補ごとに一度だけ。通らなければ以後は見ない):
//!   1. 大域のカットプールにある行だけ (局所カット・LP にだけある行は除く)。プールの鍵 ([`crate::mip::separation::pool_key`]) で探す。
//!   2. knowscope の印: プールのそのカットの印 `pool_u` (成り立つのはその値より良い解) が今の刈りの上限以上 (木がまだ探す解の全てで
//!      成り立つ) であること。格上げした行の印は控え (`u`) に残す。再スタートで行を持ち越すときの印 (`know_cut_u`) はプールの印、
//!      プールから追い出されていれば今の刈りの上限 (印より小さいので安全側) になる。
//!   3. 解のプール (`sol_pool`) のどの解も破らないこと。
//!   4. 係数の比 (最大 / 最小の絶対値) が `ENOMOTO_T_MIP_TCUTPROMO_DYN` (既定 1e6、カットを作るときに捨てる基準と同じ) 以下。
//!   通ったら [`Solver::merged_cuts`] に入れる (年齢・効いていない行の片づけ・NODEROWS_ADAPT・ノードの片づけのどれでも外さない)。
//! - スレッド: サブ MIP 以外の全ての木のスレッド (各スレッドが自分の LP の行について判定する。プールのカットは大域で正しいので、
//!   どのスレッドの LP に置いてもよい)。
//! - 数: 詳しい表示のとき、終わりに `MIP: TCUTPROMO stats` の行。

use super::Solver;
use crate::mip::lp::VarStatus;
use crate::mip::lp_api::MipLp;

/// 試作を使うか (`ENOMOTO_MIP_TCUTPROMO`、"0" か "off" なら使わない)
pub(super) fn on() -> bool {
    env_str!("ENOMOTO_MIP_TCUTPROMO").is_some_and(|v| v != "0" && v != "off")
}

/// 状態と数
#[derive(Default)]
pub(crate) struct TcPromo {
    /// カットの番号 → (見たノードの数, 効いていたノードの数, 最後に見たノード, 最後に見たときに効いていたか)
    obs: std::collections::HashMap<u64, (u32, u32, u64, bool)>,
    /// 確かめを済ませた (格上げした・通らなかった) カットの番号
    done: std::collections::HashSet<u64>,
    /// 格上げしたカットの番号 → 印 (プールのカットの `pool_u`)
    pub(super) u: std::collections::HashMap<u64, f64>,
    /// プールの鍵を並べ替えた係数で作り直した表 (LP の行の並びがプールと違うとき用) と、作ったときのプールの (本数, 非零)
    sorted_keys: Option<(std::collections::HashMap<u64, usize>, (usize, usize))>,
    /// [候補, 格上げ, プールにない, 印が刈りの上限より小さい, 解のプールの解を破る, 係数の比, 秒, 鍵を作り直した回数]
    pub(super) stats: [f64; 8],
}

/// Wilson の 95% 下側信頼限界 (割合 t/n)
fn wilson_lo(t: u32, n: u32) -> f64 {
    if n == 0 {
        return 0.0;
    }
    let (n, p) = (n as f64, t as f64 / n as f64);
    let z2 = 1.96f64 * 1.96;
    (p + z2 / (2.0 * n) - 1.96 * (p * (1.0 - p) / n + z2 / (4.0 * n * n)).sqrt()) / (1.0 + z2 / n)
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// [`Self::age_cuts`] から呼ぶ: 張り付きを数え、判定を満たした行を確かめて格上げする
    pub(crate) fn tcp_observe(&mut self) {
        if !on() || self.params.submip || self.nodes == 0 {
            return;
        }
        let t0 = std::time::Instant::now();
        let m0 = self.p.m;
        let mr = self.lp.num_rows();
        if mr <= m0 {
            return;
        }
        let node = self.nodes;
        let mut cand: Vec<usize> = Vec::new();
        {
            let b = self.lp.basis_ref();
            if b.row.len() != mr {
                return;
            }
            for k in 0..self.cut_ids.len().min(mr - m0) {
                let id = self.cut_ids[k];
                if self.tcp.done.contains(&id) || self.merged_cuts.contains(&id) {
                    continue;
                }
                let tight = b.row[m0 + k] != VarStatus::Basic;
                let e = self.tcp.obs.entry(id).or_insert((0, 0, u64::MAX, false));
                if e.2 == node {
                    // 同じノードの次のラウンド: 最後の状態で置き換える
                    e.1 = e.1 - e.3 as u32 + tight as u32;
                } else {
                    e.0 += 1;
                    e.1 += tight as u32;
                    e.2 = node;
                }
                e.3 = tight;
                if tight && wilson_lo(e.1, e.0) > 0.5 {
                    cand.push(k);
                }
            }
        }
        // LP にない行の数えは捨てる (番号は振り直さないので、外れた行はもう戻らない)
        if self.tcp.obs.len() > 4 * mr + 1000 {
            let live: std::collections::HashSet<u64> = self.cut_ids.iter().copied().collect();
            self.tcp.obs.retain(|id, _| live.contains(id));
        }
        for k in cand {
            self.tcp_check(m0 + k, self.cut_ids[k]);
        }
        self.tcp.stats[6] += t0.elapsed().as_secs_f64();
    }

    /// 候補の行 `i` (番号 `id`) を確かめ、通れば捨てない行にする
    fn tcp_check(&mut self, i: usize, id: u64) {
        self.tcp.done.insert(id);
        self.tcp.obs.remove(&id);
        self.tcp.stats[0] += 1.0;
        if self.local_cut_ids.contains(&id) || self.is_dom_row(i) {
            return;
        }
        let (l, up) = self.lp.row_bounds(i);
        let mut r = self.lp.row(i);
        // `coefs x <= rhs` の形にする
        let rhs = if up.is_finite() {
            up
        } else if l.is_finite() {
            for c in r.iter_mut() {
                c.1 = -c.1;
            }
            -l
        } else {
            return;
        };
        // 4. 係数の比
        let cmax = r.iter().fold(0.0f64, |m, &(_, c)| m.max(c.abs()));
        let cmin = r.iter().fold(f64::INFINITY, |m, &(_, c)| if c != 0.0 { m.min(c.abs()) } else { m });
        if r.is_empty() || cmax / cmin > tunable!("ENOMOTO_T_MIP_TCUTPROMO_DYN", 1e6, f64) {
            self.tcp.stats[5] += 1.0;
            return;
        }
        // 1. 大域のカットプールにあるか (LP の行の並びのままの鍵、並べ替えた鍵、プールを並べ替えて作り直した表の順に探す)
        let mut k = self.cut_pool_keys.get(&crate::mip::separation::pool_key(&r, rhs)).copied();
        if k.is_none() {
            r.sort_by_key(|&(j, _)| j);
            let key = crate::mip::separation::pool_key(&r, rhs);
            k = self.cut_pool_keys.get(&key).copied();
            if k.is_none() {
                let sig = (self.cut_pool.len(), self.cut_pool_nnz);
                if self.tcp.sorted_keys.as_ref().is_none_or(|(_, s)| *s != sig) {
                    let mut m = std::collections::HashMap::with_capacity(self.cut_pool.len());
                    for q in 0..self.cut_pool.len() {
                        let mut c = self.cut_pool[q].0.to_vec();
                        c.sort_by_key(|&(j, _)| j);
                        m.insert(crate::mip::separation::pool_key(&c, self.cut_pool[q].1), q);
                    }
                    self.tcp.sorted_keys = Some((m, sig));
                    self.tcp.stats[7] += 1.0;
                }
                k = self.tcp.sorted_keys.as_ref().and_then(|(m, _)| m.get(&key).copied());
            }
        }
        let Some(k) = k.filter(|&k| k < self.cut_pool.len() && !self.pool_prop.get(k).copied().unwrap_or(false)) else {
            self.tcp.stats[2] += 1.0;
            return;
        };
        // 2. knowscope の印: 木がまだ探す解 (刈りの上限より良い解) の全てで成り立つか
        let u = self.pool_u.get(k).copied().unwrap_or(f64::NEG_INFINITY);
        if u < self.prune_limit() {
            self.tcp.stats[3] += 1.0;
            return;
        }
        // 3. 解のプールのどの解も破らないか
        let tol = 1e-6 * (1.0 + rhs.abs());
        if self.sol_pool.iter().any(|(_, x)| x.len() == self.p.n && r.iter().map(|&(j, c)| c * x[j]).sum::<f64>() > rhs + tol) {
            self.tcp.stats[4] += 1.0;
            if self.params.verbose {
                eprintln!("MIP: TCUTPROMO: cut {id} (pool mark {u:.6e}) is violated by a solution in the solution pool; not promoted");
            }
            return;
        }
        self.merged_cuts.insert(id);
        self.tcp.u.insert(id, u);
        self.tcp.stats[1] += 1.0;
    }

    /// 終わりの表示
    pub(super) fn tcp_report(&self) {
        let s = self.tcp.stats;
        eprintln!(
            "MIP: TCUTPROMO stats: candidates {} promoted {} not in the pool {} mark below the prune limit {} violated by a pool solution {} dynamism {} secs {:.3} key rebuilds {} (merged rows now {})",
            s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7], self.merged_cuts.len()
        );
    }
}
