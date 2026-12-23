//! `ENOMOTO_MIP_ROWKEEP` (2026-12-22 に既定化、`=0`・`off` で前の 3 つの仕組みに戻る。analysis/rowkeep_20261222、利用者の承認済みの HEAD5 の依頼 2026-12-22):
//! 木の中で効いていないカットの行を外す 3 つの仕組み (年齢の上限 [`Solver::remove_aged_cuts`] の 0.5 × 元の行・30〜300、
//! `NODEROWS_ADAPT` の取り出したときの片づけ [`Solver::node_cleanup_rows`] の σ(16.9 (φ − 0.49))、`TREEROWS` の a
//! [`Solver::tr_make_room`] の上限 A (1 + r)) を、行ごとの 1 つの物差し (ski-rental) に置き換える。外す時点は今の 3 か所のままで、
//! どの行を外すかの判定だけを替える。入れたときは 3 つの判定を止める。
//!
//! - 持ち続ける手間 H (行ごと): 木のノードの LP の後 (年齢を数えるのと同じ所、[`Solver::age_cuts`]) で、緩んでいる (論理変数が基底で
//!   活動が右辺より小さい) カットの行に「前に数えたときからの手間 (ticks) × その行の非零 / LP 全体の非零」を足す (LP の手間は非零に
//!   ほぼ比例するとみて、行がある分だけ重くなる手間を非零の割合で按分する)。効いている (論理変数が非基底) か右辺に張り付いていれば 0 に戻す。
//! - 外して要るようになったときの損 B = p × c̄。
//!   - c̄ (戻す 1 本あたりの損): 木のプールのラウンドごとに、戻した行の数 k、戻してから次の LP の結果までの手間 W、その解き直しの
//!     下界の伸び Δ (LP で切れたなら切る値まで) を数え、c̄ = (Σ W + Σ Δ / g + w̄) / (Σ k + 1)。Δ / g は、行がないために弱くなった
//!     下界を、木が分枝で同じだけ伸ばすのに要る手間に換えたもの (外した損は戻す手間ではなく LP が弱くてノードが増えること、neos-911970)。
//!     g は木の交換比: 普通のノードの最初の LP の下界の伸び (親から受けた下界から。LP で切れたなら切る値まで) の和 / そこまでの手間の和。
//!     事前の観測として、木の側にラウンド 1 回の平均を足す (木が自力で伸びないときも有限)。w̄ (ノード 1 個の平均の手間) は、ラウンドの
//!     観測がないうちの事前の観測 (1 本分)。
//!   - p (外した行がまた要るようになる見込み): 全体では p̄ = (戻った + 1) / (戻った + 戻らず + 2)。外した行 (プールにある行だけ。
//!     プールにない行は戻りようがないので数えない) を、外した後のプールの確かめ (木のプールのラウンドで、プールの破られたカットを
//!     走査するたび) で見て、破られていれば (ラウンドで選ばれなくても) 「戻った」に数える。分母には、外した後に確かめを一度でも経た行だけを
//!     入れる (確かめは毎ノードではないので、確かめを経ずに数えると「戻らない = 要らない」に偏る)。確かめの前に分離で同じ行がまた
//!     加わったときも「戻った」。行ごとには、その行 (プールの鍵) が戻った回数 n から p = (n + p̄) / (n + 1)。
//! - 外す条件: H ≥ B。対象は LP の全てのカットの行 (根のカット・再スタートで持ち越した行も同じ物差し)。外さないのは
//!   [`Solver::merged_cuts`]・局所カット・待ち行列の保護 (`ENOMOTO_MIP_PROTECT_QUEUE_CUTS`、既定は切) の行と、今の基底で効いている行だけ。
//! - 外す時点 (今の 3 か所): 年齢の削除の時点 (20 ノードごと・ノードの分離の前)、取り出したときの片づけ (置いた基底で基底にある行。
//!   NODEROWS_ADAPT の再スタートの持ち込みの記録 `k`・`3` はそのまま)、木のカットの行を足す前 (TREEROWS の a の場所)。
//!   LP の行の安全の上限 ([`Solver::remove_inactive_cuts`]) はそのまま。サブ MIP では使わない (今の形)。
//! - 新しい決め打ちの値はない。手間は決定的な手間の単位 ([`crate::ticks::total`]) で数えるので、1 スレッドで同じ種なら結果は決まる。
//!   木の再スタートでは、行ごとの数え (H・外した行・戻った回数) を捨てる (前処理で列が変わり鍵が合わない)。c̄・g・p̄ の和は残す。
//! - 数: 詳しい表示のとき、終わりに `MIP: ROWKEEP stats` の行。

use super::Solver;
use crate::mip::lp::VarStatus;
use crate::mip::lp_api::MipLp;
use std::collections::{HashMap, HashSet};

/// 使うか (`ENOMOTO_MIP_ROWKEEP`、既定は `1` (形 t)。"0" か "off" なら使わず、前の 3 つの仕組み (年齢の上限・NODEROWS_ADAPT の割合・TREEROWS の a) に戻る。
/// 2026-12-22 に既定化 (持ち込み `3` をつなぐ形、analysis/rowkeep_20261222/README.md))
pub(crate) fn on() -> bool {
    val().is_some()
}

/// `ENOMOTO_MIP_ROWKEEP` の値 (付けていなければ既定の `1`、`0`・`off` なら `None`)
fn val() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_ROWKEEP", "1")
}

/// 診断 `ENOMOTO_MIP_ROWKEEP_DIAG=1` (道筋は変えない): 試作を入れない腕でも、木の LP の行の数 (平均・最大) と、木の中で外したカットの行の数
/// (どの仕組みで外したかを問わない) を数え、終わりに `MIP: ROWKEEP stats` の行を出す (比べのため)
pub(crate) fn diag() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_ROWKEEP_DIAG").is_some_and(|v| v != "0" && v != "off"))
}

/// `ENOMOTO_MIP_ROWKEEP` の文字 (試す形、HEAD5 の指摘 2026-12-22): `e` = 年齢の削除の時点 (20 ノードごと) を毎ノードにする。
/// `m` = 解き直しの下界の伸び Δ を、そのラウンドで戻した行の数で割らず、ラウンドごとに 1 本分の損とする (1 本だけが効いた場合に、その行の損を小さく見ない)
/// `b` = H に積む手間を β 倍する (β = ノードの最初の LP の手間を LP の行数に回帰した ln-ln の傾き。LP の手間が行数に比例以上で増えるなら、
/// 1 行を外して減る手間は平均の持ち分より大きい。HEAD5 の指摘 2026-12-22)
/// `t` = 「戻った」を、プールの確かめで破られた・分離でまた加わったときではなく、戻して次の LP で張り付いた (基底の外) ときに数える。
/// 次の LP で緩んでいれば「戻らず」に数える (HEAD5 の指摘 2026-12-22: 破られただけでは効いた割合の倍ほどに数える)
/// `q` = 待ち行列のノードが保存した基底で効いている行 (`queue.is_protected`) は外さない (外してもそのノードへ移るときに d2b で足し直される。
/// mas76 では戻りの半分がこの足し直しだった)
/// `l` = 診断 (道筋は変えない): 外れている行が LP の解で破られていた観測の回と手間を数え、戻して張り付いたかで分けて出す (損の項の机上の数え)
/// `t` は既定の形 (`=1` でも入る。HEAD5 の依頼 2026-12-22)。`o` を付けると t を切り、破られた・また加わったときに「戻った」と数える前の形になる
pub(crate) fn has(c: char) -> bool {
    val().is_some_and(|v| if c == 't' { !v.contains('o') } else { v.contains(c) })
}

/// 診断 `ENOMOTO_MIP_ROWKEEP_TRACE=1`: 外した・戻った行を 1 本ずつ時間の順に `RKT` の行で出す (HEAD5 の依頼 2026-12-22、
/// 行ごとに外した回数・戻った回数と、外した時点の H・B を突き合わせるため)
pub(crate) fn trace() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_ROWKEEP_TRACE").is_some_and(|v| v != "0" && v != "off"))
}

/// 診断 `ENOMOTO_MIP_ROWKEEP_TIME=1` (道筋は変えない。HEAD5 の依頼 2026-12-22: 毎ノードの数えの手間が全体の何割か): `rk_*` の数えにかかった
/// 時間を関数ごとに測り、終わりに `MIP: ROWKEEP time` の行を出す (スレッドごと)
pub(crate) fn time_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_ROWKEEP_TIME").is_some_and(|v| v != "0" && v != "off"))
}

/// [`time_on`] の段: 観測 (H を積む)・外す・プールの確かめ・また加わった・刈られた LP・番号の付け替え・ラウンドと木の観測・取り出したときの片づけ
const TM_NAMES: [&str; 8] = ["observe", "remove", "check", "readd", "pruned", "rekey", "round/tree", "cleanup"];

thread_local! {
    /// [`time_on`] の段ごとの [秒, 回]
    static TM: std::cell::Cell<[[f64; 2]; 8]> = const { std::cell::Cell::new([[0.0; 2]; 8]) };
}

/// [`time_on`] の測り: 落ちるときに段 `.0` に経った時間を足す
pub(crate) struct TmGuard(usize, Option<std::time::Instant>);

impl Drop for TmGuard {
    fn drop(&mut self) {
        if let Some(t) = self.1 {
            let k = self.0;
            TM.with(|c| {
                let mut a = c.get();
                a[k][0] += t.elapsed().as_secs_f64();
                a[k][1] += 1.0;
                c.set(a);
            });
        }
    }
}

/// [`time_on`] のとき段 `k` の測りを始める
pub(crate) fn tm(k: usize) -> TmGuard {
    TmGuard(k, if time_on() { Some(std::time::Instant::now()) } else { None })
}

/// 診断の表の段の数: 外した時点の H / B (1〜2、2〜4、4〜8、8 以上) と、外した時点のノードの数 (log2 の段)
const HB_BINS: usize = 4;
const ND_BINS: usize = 24;

/// 状態と数
#[derive(Default)]
pub(crate) struct RowKeep {
    /// 前に H を数えたときの手間 (木の再スタートで `None`)
    last_tk: Option<f64>,
    /// カットの番号 → 緩んでいる間に積んだ持ち続ける手間 H
    h: HashMap<u64, f64>,
    /// 外した行 (プールの鍵) → (外したときのプールの確かめの番号, H / B の段, ノードの数の段)
    out: HashMap<u64, (u64, u8, u8)>,
    /// 診断の表: H / B の段ごとの [外した, 戻った]、ノードの数の段ごとの [外した, 戻った]
    tab_hb: [[u64; 2]; HB_BINS],
    tab_nd: [[u64; 2]; ND_BINS],
    /// H と LP の手間の関係の確かめ: ln(前の観測からの手間) を ln(LP の非零) に回帰する [数, Σx, Σy, Σxx, Σxy]
    reg: [f64; 5],
    /// 行 1 本あたりの限界の手間の確かめ: ln(ノードの最初の LP の手間) を ln(LP の行数) に回帰する [数, Σx, Σy, Σxx, Σxy]
    reg_t: [f64; 5],
    /// プールの確かめで戻ったとした行の鍵 (LP に加わるまで)
    pend: HashMap<u64, (u8, u8)>,
    /// 戻して LP に加えた行のカットの番号 (次の LP で張り付いたかを見るまで)
    probe: HashMap<u64, (u64, u8, u8)>,
    /// 戻した後: [次の LP を見た行, そのうち張り付いた (基底の外), 次の LP の前に外れた]
    eff: [u64; 3],
    /// 戻して次の LP が刈られた (目的の上限・実行不能) 行: [見た, そのうち証明に使われた (双対値・Farkas の重みが 0 でない)]
    effp: [u64; 2],
    /// 診断 `l` (損の項の机上の数え、HEAD5 の依頼 2026-12-22): 外れている行 (鍵) → (LP の解で破られていた観測の回, その観測までの手間の和)
    lossacc: HashMap<u64, (u32, f64)>,
    /// [戻して張り付いた行の数, その破られていた観測の回の和, 手間の和, 張り付かなかった行の数, その回の和, 手間の和]
    loss: [f64; 6],
    /// LP の行がノードの分離の行数の上限 (元の行 + max(2 × 元の行, 500)) 以上だった観測の回
    capped: u64,
    /// プールの鍵 → 戻った回数
    back: HashMap<u64, u32>,
    /// プールの確かめの回数
    checks: u64,
    /// 外した行のうち戻った数、確かめを経て戻らずにプールから消えた (または再スタートで捨てた) 数
    ret: u64,
    gone: u64,
    /// 木の交換比: 普通のノードの最初の LP の下界の伸びの和・手間の和・数
    tree: [f64; 3],
    /// 木のプールのラウンド: 手間の和、下界の伸びの和、戻した行の数、回
    round: [f64; 4],
    /// [外した行, そのうちプールにない行, 外した回 (呼び出し), H を数えた回, LP の行の和, LP の行の最大, 戻った (分離でまた加わった),
    /// 外した時点別 (年齢・取り出し・足す前), 木の中で外したカットの行 (どの仕組みでも)]
    pub(super) stats: [f64; 11],
}

impl<L: MipLp> Solver<'_, L> {
    /// (p̄, c̄): 外した行がまた要るようになる見込み (全体) と、戻す 1 本あたりの損
    fn rk_thresholds(&self) -> (f64, f64) {
        let rk = &self.rk;
        let exposed_out = rk.out.values().filter(|v| v.0 < rk.checks).count() as f64;
        let nret = rk.gone as f64 + exposed_out;
        let pbar = (rk.ret as f64 + 1.0) / (rk.ret as f64 + nret + 2.0);
        let [wr, gr, kr, nr] = rk.round;
        let [gt, wt, nt] = rk.tree;
        let wbar = if nt > 0.0 { wt / nt } else { 0.0 };
        let (gp, wp) = if nr > 0.0 { (gr / nr, wr / nr) } else { (0.0, 0.0) };
        let g = if wt + wp > 0.0 { (gt + gp) / (wt + wp) } else { 0.0 };
        let weak = if g > 0.0 { gr / g } else { 0.0 };
        let cbar = if has('m') { (wr + wbar) / (kr + 1.0) + if nr > 0.0 { weak / nr } else { 0.0 } } else { (wr + weak + wbar) / (kr + 1.0) };
        (pbar, cbar)
    }

    /// 回帰の傾き ([数, Σx, Σy, Σxx, Σxy] から。点が 3 つ未満か x が動かなければ NaN)
    fn rk_slope(r: [f64; 5]) -> f64 {
        let den = r[0] * r[3] - r[1] * r[1];
        if r[0] > 2.0 && den.abs() > 1e-12 { (r[0] * r[4] - r[1] * r[2]) / den } else { f64::NAN }
    }

    /// LP の行 `i` のプールの鍵 (並べたままの鍵、なければ列の順に並べた鍵。どちらもプールになければ `None`)
    fn rk_row_key(&self, i: usize) -> Option<u64> {
        let (_, up) = self.lp.row_bounds(i);
        if !up.is_finite() {
            return None;
        }
        let mut c = self.lp.row(i);
        let k = crate::mip::separation::pool_key(&c, up);
        if self.cut_pool_keys.contains_key(&k) {
            return Some(k);
        }
        c.sort_by_key(|&(j, _)| j);
        let k = crate::mip::separation::pool_key(&c, up);
        self.cut_pool_keys.contains_key(&k).then_some(k)
    }

    /// LP の行 `i` (カットの番号 `id`、基底にある) を外すか: H ≥ p × c̄
    fn rk_due(&self, i: usize, id: u64, pbar: f64, cbar: f64) -> bool {
        let h = self.rk.h.get(&id).copied().unwrap_or(0.0);
        if h <= 0.0 || h < pbar * cbar {
            return false;
        }
        if h >= cbar {
            return true;
        }
        let n = self.rk_row_key(i).and_then(|k| self.rk.back.get(&k)).copied().unwrap_or(0) as f64;
        h >= (n + pbar) / (n + 1.0) * cbar
    }

    /// LP の行 `i` を外す前に呼ぶ: プールにあれば外した行として覚える (診断の表に、外した時点の H / B とノードの数の段を付ける)
    fn rk_mark_removed(&mut self, i: usize, pbar: f64, cbar: f64) {
        self.rk.stats[0] += 1.0;
        match self.rk_row_key(i) {
            Some(k) => {
                let h = self.cut_ids.get(i - self.p.m).and_then(|id| self.rk.h.get(id)).copied().unwrap_or(0.0);
                let n = self.rk.back.get(&k).copied().unwrap_or(0) as f64;
                let b = (n + pbar) / (n + 1.0) * cbar;
                let hb = if b > 0.0 { (h / b).max(1.0).log2().floor() as usize } else { HB_BINS - 1 };
                let hb = hb.min(HB_BINS - 1);
                let nd = ((self.nodes.max(1) as f64).log2().floor() as usize).min(ND_BINS - 1);
                self.rk.tab_hb[hb][0] += 1;
                self.rk.tab_nd[nd][0] += 1;
                let c = self.rk.checks;
                self.rk.out.insert(k, (c, hb as u8, nd as u8));
                if trace() {
                    eprintln!("RKT rm {} {:016x} h {:.4e} b {:.4e} n {} pbar {:.4} cbar {:.4e} rows {}", self.nodes, k, h, b, n, pbar, cbar, self.lp.num_rows());
                }
            }
            None => self.rk.stats[1] += 1.0,
        }
    }

    /// 外さない行 (merged_cuts・局所カット・待ち行列の保護) か
    fn rk_exempt(&self, id: u64, local: &HashSet<u64>) -> bool {
        self.merged_cuts.contains(&id) || local.contains(&id) || ((self.prot_aging_on() || has('q')) && self.queue.is_protected(id))
    }

    /// 取り出したときの片づけ ([`Solver::node_cleanup_rows`]) 用: カットの位置 `k` の行を外す候補にするか
    pub(super) fn rk_cleanup_due(&self, k: usize, pbar: f64, cbar: f64, local: &HashSet<u64>) -> bool {
        let _tm = tm(7);
        let id = self.cut_ids[k];
        !self.rk_exempt(id, local) && self.rk_due(self.p.m + k, id, pbar, cbar)
    }

    /// 片づけ用の準備: (p̄, c̄, 局所カットの番号)
    pub(super) fn rk_prep(&self) -> (f64, f64, HashSet<u64>) {
        let _tm = tm(7);
        let (p, c) = self.rk_thresholds();
        (p, c, self.local_cut_ids.iter().copied().collect())
    }

    /// 取り出したときの片づけで外す行を覚える (外す前に呼ぶ)
    pub(super) fn rk_cleanup_mark(&mut self, i: usize, pbar: f64, cbar: f64) {
        let _tm = tm(7);
        self.rk_mark_removed(i, pbar, cbar);
        self.rk.stats[8] += 1.0;
    }

    /// 年齢の削除・行を足す前の時点で、H ≥ B の基底の行を外す (`at` = 7: 年齢の削除の時点、9: 足す前)。外した数
    pub(crate) fn rk_remove(&mut self, at: usize) -> usize {
        let _tm = tm(1);
        if self.params.submip {
            return 0;
        }
        self.sync_cut_age();
        let m0 = self.p.m;
        let mr = self.lp.num_rows();
        if mr <= m0 || self.rk.h.is_empty() {
            return 0;
        }
        let (pbar, cbar, local) = self.rk_prep();
        let mut remove = vec![false; mr];
        let mut cnt = 0usize;
        {
            let b = self.lp.basis_ref();
            if b.row.len() != mr {
                return 0;
            }
            for k in 0..self.cut_ids.len().min(mr - m0) {
                if b.row[m0 + k] == VarStatus::Basic && self.rk_cleanup_due(k, pbar, cbar, &local) {
                    remove[m0 + k] = true;
                    cnt += 1;
                }
            }
        }
        if cnt == 0 {
            return 0;
        }
        // `NODEROWS_ADAPT` の `3` (再スタートの持ち込みを、既定の年齢の上限に届いていない外した行に絞る): ROWKEEP が年齢の時点 (7)・
        // 足す前 (9) で外した行も、取り出したときの片づけ ([`Solver::node_cleanup_rows`]) と同じく外したときの年齢を記録する
        // (記録しないと、片づけで外した行しか持ち込まれない)
        let rec3 = super::nra_on() && super::nra_has('3');
        for i in m0..mr {
            if remove[i] {
                self.rk_mark_removed(i, pbar, cbar);
                if rec3 {
                    let age = self.cut_age.get(i - m0).copied().unwrap_or(0);
                    self.nra_rec_removed_age(i, age);
                }
            }
        }
        self.rk.stats[2] += 1.0;
        self.rk.stats[at] += cnt as f64;
        self.delete_lp_rows(&remove);
        cnt
    }

    /// ノードの LP の後 ([`Solver::age_cuts`] から): 緩んでいるカットの行の H に、前に数えたときからの手間の非零の割合の分を足す
    pub(crate) fn rk_observe(&mut self) {
        let _tm = tm(0);
        if !(on() || diag()) || self.params.submip || self.nodes == 0 {
            return;
        }
        let mr = self.lp.num_rows();
        self.rk.stats[3] += 1.0;
        self.rk.stats[4] += mr as f64;
        self.rk.stats[5] = self.rk.stats[5].max(mr as f64);
        if mr >= self.p.m + (2 * self.p.m).max(500) {
            self.rk.capped += 1;
        }
        if !on() {
            return;
        }
        let tk = crate::ticks::total();
        let w = self.rk.last_tk.map_or(0.0, |t| (tk - t).max(0.0));
        self.rk.last_tk = Some(tk);
        let m0 = self.p.m;
        if mr <= m0 {
            return;
        }
        let nnz: usize = (0..mr).map(|i| self.lp.row_ref(i).len()).sum();
        if nnz == 0 {
            return;
        }
        if w > 0.0 {
            let (x, y) = ((nnz as f64).ln(), w.ln());
            let r = &mut self.rk.reg;
            r[0] += 1.0;
            r[1] += x;
            r[2] += y;
            r[3] += x * x;
            r[4] += x * y;
        }
        // 診断 'l': 外れている行が今の LP の解で破られていれば、その行に観測の回と手間 (前の観測からの手間) を積む
        if has('l') && !self.rk.out.is_empty() {
            let x = self.lp.col_values();
            let keys: Vec<u64> = self.rk.out.keys().copied().collect();
            for key in keys {
                let Some(&k) = self.cut_pool_keys.get(&key) else { continue };
                if k >= self.cut_pool.len() || k + 1 >= self.pool_start.len() {
                    continue;
                }
                let (s0, e0) = (self.pool_start[k] as usize, self.pool_start[k + 1] as usize);
                let mut act = 0.0;
                for t in s0..e0 {
                    act += self.pool_val[t] * x[self.pool_idx[t] as usize];
                }
                let r = self.cut_pool[k].1;
                let eff = (act - r) / self.cut_pool[k].2.max(1e-12);
                if eff > 1e-4 && act - r > 1e-6 * (1.0 + r.abs()) {
                    let e = self.rk.lossacc.entry(key).or_insert((0, 0.0));
                    e.0 += 1;
                    e.1 += w;
                }
            }
        }
        // 'b': 1 行を外して減る手間は平均の持ち分の β 倍 (β = 行数に対する LP の手間の伸びの実測の傾き、測れるまでは 1)
        let w = if has('b') {
            let beta = Self::rk_slope(self.rk.reg_t);
            if beta.is_finite() { w * beta.max(0.0) } else { w }
        } else {
            w
        };
        let b = self.lp.basis_ref();
        let act = self.lp.row_activities_ref();
        let probing = !self.rk.probe.is_empty();
        let mut done: Vec<(u64, u8, u8, bool)> = Vec::new();
        for k in 0..self.cut_ids.len().min(mr - m0) {
            let i = m0 + k;
            let id = self.cut_ids[k];
            let (_, up) = self.lp.row_bounds(i);
            let slack = b.row[i] == VarStatus::Basic && act[i] < up - 1e-6 * (1.0 + up.abs());
            if probing {
                if let Some((key, hb, nd)) = self.rk.probe.remove(&id) {
                    self.rk.eff[0] += 1;
                    let tight = b.row[i] != VarStatus::Basic;
                    if tight {
                        self.rk.eff[1] += 1;
                    }
                    done.push((key, hb, nd, tight));
                }
            }
            if slack {
                *self.rk.h.entry(id).or_insert(0.0) += w * self.lp.row_ref(i).len() as f64 / nnz as f64;
            } else {
                self.rk.h.remove(&id);
            }
        }
        drop(b);
        drop(act);
        for (key, hb, nd, tight) in done {
            self.rk_probe_done(key, hb, nd, tight, "next");
        }
        if probing && !self.rk.probe.is_empty() {
            // 次の LP の前に外れた行
            if trace() {
                let live: HashSet<u64> = self.cut_ids.iter().copied().collect();
                for (id, (key, _, _)) in &self.rk.probe {
                    eprintln!(
                        "RKT miss {} {:016x} id {} next_id {} in_cut_ids {} cut_ids {} lp_cut_rows {}",
                        self.nodes, key, id, self.next_cut_id, live.contains(id), self.cut_ids.len(), mr - m0
                    );
                }
            }
            self.rk.eff[2] += self.rk.probe.len() as u64;
            self.rk.probe.clear();
        }
        if self.rk.h.len() > 2 * mr + 1000 {
            let live: HashSet<u64> = self.cut_ids.iter().copied().collect();
            self.rk.h.retain(|id, _| live.contains(id));
        }
    }

    /// 加えた行のカットの番号を書き換える所 (保存した基底の行の足し直し) から: 戻した行として見ている番号 `from` を `to` に付け替える
    pub(super) fn rk_rekey(&mut self, from: u64, to: u64) {
        let _tm = tm(5);
        if let Some(v) = self.rk.probe.remove(&from) {
            self.rk.probe.insert(to, v);
        }
    }

    /// 戻した行の次の LP の結果: 't' なら張り付いた (刈られた LP では証明に使われた) とき「戻った」、そうでなければ「戻らず」に数える
    fn rk_probe_done(&mut self, key: u64, hb: u8, nd: u8, tight: bool, at: &str) {
        if let Some((n, w)) = self.rk.lossacc.remove(&key) {
            let o = if tight { 0 } else { 3 };
            self.rk.loss[o] += 1.0;
            self.rk.loss[o + 1] += n as f64;
            self.rk.loss[o + 2] += w;
        }
        if has('t') {
            if tight {
                self.rk.ret += 1;
                self.rk.tab_hb[hb as usize][1] += 1;
                self.rk.tab_nd[nd as usize][1] += 1;
                *self.rk.back.entry(key).or_insert(0) += 1;
            } else {
                self.rk.gone += 1;
            }
        }
        if trace() {
            eprintln!("RKT {at} {} {:016x} {}", self.nodes, key, if tight { "tight" } else { "slack" });
        }
    }

    /// LP で刈られたノード (目的の上限 `ObjectiveBound`・実行不能 `infeasible`) の後: 戻した行のうち LP にあるものを、
    /// 証明に使われたか (目的の上限なら行の双対値、実行不能なら Farkas の重みが 0 でない) で張り付きと同じに数える (HEAD5 の指摘 2026-12-22)
    pub(super) fn rk_observe_pruned(&mut self, infeasible: bool) {
        let _tm = tm(4);
        if !on() || self.params.submip || self.rk.probe.is_empty() {
            return;
        }
        let m0 = self.p.m;
        let mr = self.lp.num_rows();
        if mr <= m0 {
            return;
        }
        let w = if infeasible { self.lp.farkas_ray().unwrap_or_else(|| self.lp.row_duals()) } else { self.lp.row_duals() };
        let scale = w.iter().take(mr).fold(0.0f64, |a, v| a.max(v.abs()));
        let tol = 1e-9 * scale.max(1e-300);
        for k in 0..self.cut_ids.len().min(mr - m0) {
            let id = self.cut_ids[k];
            if let Some((key, hb, nd)) = self.rk.probe.remove(&id) {
                let used = w.get(m0 + k).is_some_and(|v| v.abs() > tol);
                self.rk.effp[0] += 1;
                if used {
                    self.rk.effp[1] += 1;
                }
                self.rk_probe_done(key, hb, nd, used, if infeasible { "pruned-infeas" } else { "pruned-bound" });
            }
        }
    }

    /// 木のプールのラウンドの確かめ (プールの破られたカット `viol` = (効き目, 番号)): 外した行が破られていれば戻ったに数える
    pub(crate) fn rk_check(&mut self, viol: &[(f64, usize)]) {
        let _tm = tm(2);
        if !on() || self.params.submip || self.nodes == 0 {
            return;
        }
        if !self.rk.out.is_empty() {
            for &(_, k) in viol {
                let key = self.pool_hash[k];
                if let Some((_, hb, nd)) = self.rk.out.remove(&key) {
                    if !has('t') {
                        self.rk.ret += 1;
                        self.rk.tab_hb[hb as usize][1] += 1;
                        self.rk.tab_nd[nd as usize][1] += 1;
                        *self.rk.back.entry(key).or_insert(0) += 1;
                    }
                    self.rk.pend.insert(key, (hb, nd));
                    if trace() {
                        eprintln!("RKT back {} {:016x} pool", self.nodes, key);
                    }
                }
            }
            // プールから消えた行はもう戻らない: 確かめを経ていれば「戻らず」に数えて捨てる
            if self.rk.out.len() > self.cut_pool.len() {
                let (keys, c) = (&self.cut_pool_keys, self.rk.checks);
                let mut gone = 0u64;
                self.rk.out.retain(|key, v| {
                    let keep = keys.contains_key(key);
                    if !keep && v.0 < c {
                        gone += 1;
                    }
                    keep
                });
                self.rk.gone += gone;
            }
            if self.rk.back.len() > 2 * self.cut_pool.len() + 1000 {
                let keys = &self.cut_pool_keys;
                self.rk.back.retain(|key, _| keys.contains_key(key));
            }
        }
        self.rk.checks += 1;
    }

    /// LP に加える行 ([`Solver::add_cut_rows`] から): 外した行が (分離で) また加わったら戻ったに数える
    #[track_caller]
    pub(crate) fn rk_readd(&mut self, rows: &[(Vec<(usize, f64)>, f64, f64)]) {
        let _tm = tm(3);
        if self.rk.out.is_empty() && self.rk.pend.is_empty() {
            return;
        }
        // 加える行の番号は next_cut_id から順に付く。先に LP とカットの番号の長さを合わせておく
        // ([`Solver::add_cut_rows`] の中の sync_cut_age が、ほかの道で加わった行に先に番号を振ると、見込んだ番号がずれる)
        self.sync_cut_age();
        for (j, (c, _, up)) in rows.iter().enumerate() {
            if !up.is_finite() {
                continue;
            }
            let id = self.next_cut_id + j as u64;
            let mut key = crate::mip::separation::pool_key(c, *up);
            if !self.rk.out.contains_key(&key) && !self.rk.pend.contains_key(&key) {
                let mut s = c.clone();
                s.sort_by_key(|&(j, _)| j);
                key = crate::mip::separation::pool_key(&s, *up);
            }
            if let Some((hb, nd)) = self.rk.pend.remove(&key) {
                if trace() {
                    eprintln!("RKT add {} {:016x} id {} cut_ids {} lp_cut_rows {} at {}", self.nodes, key, id, self.cut_ids.len(), self.lp.num_rows() - self.p.m, std::panic::Location::caller());
                }
                self.rk.probe.insert(id, (key, hb, nd));
                continue;
            }
            if let Some((_, hb, nd)) = self.rk.out.remove(&key) {
                self.rk.probe.insert(id, (key, hb, nd));
                self.rk.stats[6] += 1.0;
                if !has('t') {
                    self.rk.ret += 1;
                    self.rk.tab_hb[hb as usize][1] += 1;
                    self.rk.tab_nd[nd as usize][1] += 1;
                    *self.rk.back.entry(key).or_insert(0) += 1;
                }
                if trace() {
                    eprintln!("RKT back {} {:016x} sep {}", self.nodes, key, std::panic::Location::caller());
                }
            }
        }
    }

    /// 普通のノードの最初の LP: 下界の伸び `gain` とそこまでの手間 `w` (木の交換比 g)
    pub(super) fn rk_tree_obs(&mut self, gain: f64, w: f64) {
        let _tm = tm(6);
        if on() && !self.params.submip {
            self.rk.tree[0] += gain.max(0.0);
            self.rk.tree[1] += w.max(0.0);
            self.rk.tree[2] += 1.0;
            let mr = self.lp.num_rows();
            if w > 0.0 && mr > 0 {
                let (x, y) = ((mr as f64).ln(), w.ln());
                let r = &mut self.rk.reg_t;
                r[0] += 1.0;
                r[1] += x;
                r[2] += y;
                r[3] += x * x;
                r[4] += x * y;
            }
        }
    }

    /// 木の交換比 g (下界の伸びの和 ÷ 手間の和)。観測がない (ROWKEEP が切・まだノードがない) なら None
    /// (試作 `ENOMOTO_MIP_TSBE` が分離の速さと比べる)
    pub(super) fn rk_tree_rate(&self) -> Option<f64> {
        (self.rk.tree[2] > 0.0 && self.rk.tree[1] > 0.0).then(|| self.rk.tree[0] / self.rk.tree[1])
    }

    /// 木のプールのラウンドの結果: 戻した行の数 `k`、解き直しの下界の伸び `gain`、手間 `w`
    pub(super) fn rk_round_obs(&mut self, gain: f64, w: f64, k: u64) {
        let _tm = tm(6);
        if k == 0 {
            return;
        }
        self.rk.round[0] += w.max(0.0);
        self.rk.round[1] += gain.max(0.0);
        self.rk.round[2] += k as f64;
        self.rk.round[3] += 1.0;
    }

    /// 木の再スタート: 行ごとの数えを捨てる (前処理で列が変わり鍵が合わない)。確かめを経た外した行は「戻らず」に数える
    pub(super) fn rk_restart(&mut self) {
        if !on() {
            return;
        }
        let c = self.rk.checks;
        self.rk.gone += self.rk.out.values().filter(|v| v.0 < c).count() as u64;
        self.rk.out.clear();
        self.rk.back.clear();
        self.rk.pend.clear();
        self.rk.probe.clear();
        self.rk.lossacc.clear();
        self.rk.h.clear();
        self.rk.last_tk = None;
    }

    /// [`Solver::delete_lp_rows`] から (`trace` のとき): 戻して次の LP を見る前に消える行を、消した場所とともに出す
    pub(crate) fn rk_trace_drop(&mut self, remove: &[bool], loc: &std::panic::Location<'_>) {
        if !trace() || self.rk.probe.is_empty() {
            return;
        }
        let m0 = self.p.m;
        for (k, &id) in self.cut_ids.iter().enumerate() {
            if remove.get(m0 + k).copied().unwrap_or(false) {
                if let Some((key, _, _)) = self.rk.probe.get(&id) {
                    eprintln!("RKT drop {} {:016x} {}:{}", self.nodes, key, loc.file(), loc.line());
                }
            }
        }
    }

    /// [`Solver::delete_lp_rows`] から: 木の中で外すカットの行を数える (`on` か `diag` のとき)
    pub(crate) fn rk_count_deleted(&mut self, n: usize) {
        if (on() || diag()) && !self.params.submip && self.nodes > 0 {
            self.rk.stats[10] += n as f64;
        }
    }

    pub(super) fn rk_report(&self) {
        if time_on() {
            let a = TM.with(|c| c.get());
            let tot: f64 = a.iter().map(|v| v[0]).sum();
            let el = self.start.elapsed().as_secs_f64();
            let parts: Vec<String> = a.iter().zip(TM_NAMES).map(|(v, n)| format!("{n} {:.3}s/{}", v[0], v[1] as u64)).collect();
            eprintln!("MIP: ROWKEEP time: total {:.3}s of {:.3}s ({:.2}%) nodes {} | {}", tot, el, 100.0 * tot / el.max(1e-9), self.nodes, parts.join(" "));
        }
        let s = self.rk.stats;
        let (pbar, cbar) = self.rk_thresholds();
        let [wr, gr, kr, nr] = self.rk.round;
        let [gt, wt, nt] = self.rk.tree;
        eprintln!(
            "MIP: ROWKEEP stats: tree cut rows deleted (any cause) {} | removed {} (not in the pool {}; at aging {} cleanup {} before adding {}) calls {} | returned {} (re-separated {}) not returned {} out {} checks {} pbar {:.3} | cbar {:.4e} rounds {} rows back {} round work {:.4e} round gain {:.4e} | tree nodes {} gain {:.4e} work {:.4e} | LP rows mean {:.1} max {} observes {} at the node separation row cap {}",
            s[10], s[0], s[1], s[7], s[8], s[9], s[2], self.rk.ret, s[6], self.rk.gone, self.rk.out.len(), self.rk.checks, pbar, cbar, nr, kr, wr, gr, nt, gt, wt,
            if s[3] > 0.0 { s[4] / s[3] } else { 0.0 }, s[5], s[3], self.rk.capped
        );
        if on() {
            // 診断: 外した時点の H / B の段 (1〜2、2〜4、4〜8、8 以上) とノードの数の段 (2^k〜) ごとの 外した/戻った、
            // ln(手間) を ln(LP の非零) に回帰した傾き β (手間 ∝ 非零^β なら H の按分の当てはまり)
            let hb: Vec<String> = self.rk.tab_hb.iter().map(|v| format!("{}/{}", v[0], v[1])).collect();
            let nd: Vec<String> = self.rk.tab_nd.iter().enumerate().filter(|(_, v)| v[0] > 0).map(|(k, v)| format!("2^{k}:{}/{}", v[0], v[1])).collect();
            let beta = Self::rk_slope(self.rk.reg);
            let beta_t = Self::rk_slope(self.rk.reg_t);
            let e = self.rk.eff;
            eprintln!(
                "MIP: ROWKEEP table: removed/returned by H/B [1,2) [2,4) [4,8) [8,inf) {} | by nodes {} | work-vs-nnz slope {:.3} (n {}) | node-LP-work-vs-rows slope {:.3} (n {}) | returned rows seen at next LP {} tight {} dropped before {} pending {} | at a pruned LP {} used in the proof {}",
                hb.join(" "), nd.join(" "), beta, self.rk.reg[0], beta_t, self.rk.reg_t[0], e[0], e[1], e[2], self.rk.pend.len(), self.rk.effp[0], self.rk.effp[1]
            );
            if has('l') {
                // 診断 'l': 戻して張り付いた行が、外れている間に LP の解で破られていた観測の回と手間 (前の観測からの手間) の和。
                // 1 本あたりの手間を c̄ (戻す 1 本あたりの損) と比べる。戻ったノードの観測 (プールのラウンドの前) も 1 回入る
                let l = self.rk.loss;
                let per = |w: f64, n: f64| if n > 0.0 { w / n } else { 0.0 };
                eprintln!(
                    "MIP: ROWKEEP loss: tight returns {} violated observes {} work {:.4e} (per row {:.4e}) | slack returns {} violated observes {} work {:.4e} (per row {:.4e}) | cbar {:.4e} | rows still out with violations {}",
                    l[0], l[1], l[2], per(l[2], l[0]), l[3], l[4], l[5], per(l[5], l[3]), cbar, self.rk.lossacc.len()
                );
            }
        }
    }
}
