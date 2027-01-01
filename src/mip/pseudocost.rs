//! pseudocost (分枝による目的値の増加の単位あたりの平均) と分枝スコア
//! (HiGHS の `HighsPseudocost` を簡略化したもの)。

/// `ENOMOTO_MIP_GAP1` の値 (0.1.7 から既定 `u`、束 cand1114。2026-12-04 から既定 `uw` (candp2_20261203)。`0` で空)。analysis/gap1_tree_20261109.md
pub fn gap1() -> &'static str {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| std::env::var("ENOMOTO_MIP_GAP1").map(|v| if v == "0" || v == "off" { String::new() } else { v }).unwrap_or_else(|_| "uw".to_string()))
}

/// 列ごとの pseudocost と観測回数。
/// 診断用 (試作 `ENOMOTO_T_MIP_CONFLICT_WEIGHT_FLAT`): [hybrid のスコアの数, そのうち手がかりなしの判定が真だった数] (全スレッド・サブ MIP 込み)。
static FLAT_CALLS: [std::sync::atomic::AtomicU64; 2] = [const { std::sync::atomic::AtomicU64::new(0) }; 2];
/// 診断 `ENOMOTO_MIP_HYDIAG` ([`hydiag_line`]、振る舞いは変えない。analysis/hynormw_20261209): [`Pseudocost::hybrid`] の呼び出しごとの数え
/// (呼び出し, 今の下限 0.1 が平均に効いた, 新しい平均 (psa) が 0, 両向きとも 1e-6 以下, 片向きだけ 1e-6 以下, 両向きとも観測のない列,
/// そのうち擬似費用の項が 0, 推論・打ち切り・衝突の項の占める割合の和 (×1e6), 擬似費用の項が 0 の呼び出し)
static HYDIAG: [std::sync::atomic::AtomicU64; 9] = [const { std::sync::atomic::AtomicU64::new(0) }; 9];

fn hydiag() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| std::env::var("ENOMOTO_MIP_HYDIAG").is_ok_and(|v| !v.is_empty() && v != "0"))
}

/// 診断 `ENOMOTO_MIP_HYDIAG` の 1 行 (全スレッドの合計。切なら None)
pub fn hydiag_line() -> Option<String> {
    if !hydiag() {
        return None;
    }
    let v: Vec<u64> = HYDIAG.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
    let n = v[0].max(1) as f64;
    Some(format!(
        "HYDIAG calls={} floor_binding={} psa_zero={} both_zero={} one_zero={} unobs={} unobs_ps0={} other_share={:.4} ps0={}",
        v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7] as f64 / 1e6 / n, v[8]
    ))
}

#[derive(Clone)]
pub struct Pseudocost {
    sum_up: Vec<f64>,
    n_up: Vec<u32>,
    sum_down: Vec<f64>,
    n_down: Vec<u32>,
    /// 試作 `ENOMOTO_MIP_PCL` の `c` (analysis/disj_20261119.md の 11 節): 単位あたりの値の 2 乗の和 (列・向きごと、ばらつきの信頼区間に使う)
    sq_up: Vec<f64>,
    sq_down: Vec<f64>,
    /// 試作 `ENOMOTO_MIP_PCL` の `b`: 似た列の組 (列 → 組の番号、組 → 列)。観測のない列の費用を同じ組の観測のある列の平均で埋める
    pub groups: Option<std::sync::Arc<(Vec<u32>, Vec<Vec<u32>>)>>,
    /// 全列の平均 (未観測の列の代わりに使う)。
    total_up: f64,
    total_n_up: u64,
    total_down: f64,
    total_n_down: u64,
    /// 分枝後に片側が実行不能/打ち切りになった回数 (cutoff スコア)。
    cutoff_up: Vec<u32>,
    cutoff_down: Vec<u32>,
    /// これ以上観測があれば信頼する。
    pub min_reliable: u32,
    /// 分枝後の伝播で締まった境界の数 (推論) の和と回数 (列・向きごと)。
    inf_sum: [Vec<f64>; 2],
    inf_n: [Vec<u32>; 2],
    inf_total: f64,
    inf_total_n: u64,
    /// 試作 `ENOMOTO_T_MIP_CONFLICT_WEIGHT_FLAT` の判定用: 目的の利得が正 (1e-9 より大きい) だった観測の数 (上下合計)。
    n_pos_gain: u64,
    /// `ENOMOTO_MIP_CONFLICT_WEIGHT_RAMP` (p2inf_20261119): 解いている途中で上げた衝突の重み (0 なら上げていない)。木の様子を見て
    /// [`super::solver`] が設定する
    pub cw_dyn: f64,
    /// 試作 `ENOMOTO_MIP_CWM`: 今のノードの衝突の重みの倍率 (`cw_dyn` に掛ける。既定 1)
    pub cw_mult: f64,
    /// 試作 `ENOMOTO_MIP_SB_ADAPT` (analysis/sbadapt_20261124): 衝突の重みの床 (0.01 × f。[`super::solver`] が設定する、既定 0)
    pub cw_floor: f64,
    /// 試作 `ENOMOTO_MIP_CWM=ab` (p2inf_20261119 7 節): 今のノードで上書きする分枝のスコアの係数 (番号は [`super::cwm::AB_COEFS`], 値)
    pub ab: Option<(usize, f64)>,
    /// 実行不能で終わった葉と、目的値で打ち切った葉の数 (スコアの動的な重み)。
    pub infeasible_leaves: u64,
    pub objlim_leaves: u64,
    /// 衝突スコア (VSIDS と同じ): 衝突に現れた列・向きに `conflict_inc` を足し、`conflict_inc` を衝突ごとに 2% 増やす
    /// (古い衝突の重みが相対的に下がる)。`[0]` は下向き (`x <= v` のリテラル)、`[1]` は上向き (`x >= v`)。
    conflict: [Vec<f64>; 2],
    pub(super) conflict_inc: f64,
    conflict_total: f64,
    /// 列の数 (試作 `ENOMOTO_MIP_BRROW` では、後ろに行の分が続く。[`Self::set_rows`])
    ncol: usize,
    /// 試作 `ENOMOTO_MIP_S4_DEGSCORE` (既定では使わない): 今のノードの LP の退化の度合い (HiGHS の `computeLPDegneracy` に倣う。1 = 退化なし)。
    /// [`Self::hybrid`] の擬似費用の項をこれで割る (退化したノードでは推論・打ち切りの点数で選ぶ)
    pub degen_fac: f64,
    /// `ENOMOTO_MIP_DEGEN_BRANCH` (既定 `l`、`=0` で切る。analysis/degenbr_20261130): 木でたどった頂点の双対退化の率から決めた重み w (0〜1、既定 0)。
    /// [`Self::hybrid`] で推論・打ち切り・衝突の項の重みを w の分だけ 1 に寄せ、擬似費用の項を (1 − w) 倍にする。[`Self::hybrid_score`] の
    /// 端数 f を w の分だけ 0.5 に寄せる (頂点の分数の値に頼らず、単位あたりの伸びで比べる形)
    pub degen_w: f64,
    /// `ENOMOTO_MIP_DEGEN_BRANCH=l` (利用者の案、線形に混ぜる形): 擬似費用の項を (1 − w) S_f + w S_u にする ([`Self::hybrid_score`])。
    /// S_f は今の点数 (端数 f を掛けた伸びの積を平均の積 × 0.25 で割ったもの)、S_u は単位あたりの伸びの積だけ (f を使わない) を平均の積で割ったもの。
    /// 0.25 は今の正規化 (`ps_avg`) にある値で、新しい定数ではない。端数を 0.5 に寄せる形 (`=1`) は使わない
    pub degen_lin: bool,
    /// 試作 `ENOMOTO_MIP_LCGACT` ([`lcgact`]): LCG の探索役の列ごとの活動度 (VSIDS、[`super::lcg::Engine::activity`]) の写しと、
    /// 整数列の活動度の平均 (問題ごとの正規化)。[`Self::hybrid`] で SCIP の hybrid branching の衝突の項と同じ形 `w s(a_j, 平均)` を足す。
    /// 写しは 1 スレッドでは LCG を回した後、複数スレッドでは LCG のスレッドが区切りごとに置いたものを木のスレッドが読む ([`super::solver`])
    pub lcg_act: Option<std::sync::Arc<Vec<f64>>>,
    pub lcg_act_avg: f64,
    /// 試作 `ENOMOTO_MIP_HYNORM` ([`hynorm_mode`]): 観測のある列 (分枝の観測か打ち切りが 1 つでもある列) の、打ち切りの率の両向きの積の和と、その列の数。
    /// 観測・打ち切りを足すたびに差で直し、スレッドの間の共有・再スタートの写しの後は数え直す ([`Self::cut_recount`])
    cut_sum: f64,
    cut_cols: u64,
    /// 試作 `ENOMOTO_MIP_HYNORM` ([`hynorm_mode`]) の部品の文字。空なら使わない (作るときに読む。テストで切り替える)
    pub norm: &'static str,
    /// 数え `ENOMOTO_MIP_DYNCOUNT` ([`super::dyncount_branch`]): 点数を付け直すとき、この番号の値にこの倍率を掛ける (ふだんは番号なしで倍率 1)
    pub(super) dcb: (u8, f64),
    /// 同: 衝突の点数の増し 1.02 を 1.01・1.04 にした影 (切なら `None`)
    dcb_conf: Option<Box<[super::dyncount_branch::ConfShadow; 2]>>,
}

/// 試作 `ENOMOTO_MIP_HYNORM` (既定は切。親の依頼 (3)、analysis/lcgtree_20261209 の 3 節): [`Pseudocost::hybrid`] の項の正規化をそろえる。
/// 全部の項を s(v, 平均) = 1 − 1/(1 + v/平均) (平均が 0 なら 0) の同じ形にし、絶対値の下限・定数で割るのをやめる:
/// - 擬似費用の項: 下限 0.1 (`ENOMOTO_T_MIP_HY_PS_FLOOR`、絶対値) を使わず、平均の積 × 0.25 で割る。向きの値の下限も平均の 1e-6 倍 (相対)。
///   観測のない向きの平均は他方の平均、両方なければ項は 0 (今は 1.0 を平均にしていた)。目的を定数倍しても点数は変わらない。
/// - 打ち切りの項: 定数 0.01 で割るのをやめ、観測のある列の打ち切りの率の両向きの積の平均で割る。
/// - 推論・衝突の項: 今と同じく平均の 2 乗で割るが、`s` の床 0.1 を使わない (平均が 0 なら 0)。
/// 重み (推論・打ち切り 1e-4、衝突の RAMP、dynw) は変えない
/// 値の文字で変更を 1 つずつ選べる (負ける問題の切り分け用、analysis/hynormw_20261209): `p` 擬似費用の項、`c` 打ち切りの項、`i` 推論・衝突の項
/// (`s` の床 0.1 をやめる)。`1` (や文字を含まない値) は全部 (`pci`)。`p` はさらに `e` (向きの値の下限を平均の 1e-6 倍にするだけ) と
/// `f` (平均の下限 0.1 をやめ、観測の向きの平均の積で割るだけ) に分けられる (`p` = `ef`)。`g` は `f` のうち下限 0.1 をやめるだけ
/// (平均は今と同じ [`Pseudocost::avg_down`]・[`Pseudocost::avg_up`] (観測のない向きは 1.0) で、候補の見積り (`cost_down`・`cost_up`) と同じもの)。
/// `h` は観測のない向きの平均を他方の向きの平均にする (見積りと正規化の両方で。下限 0.1 は今のまま)
/// 返り値は部品の文字 (切なら空)
pub fn hynorm_mode() -> &'static str {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| match std::env::var("ENOMOTO_MIP_HYNORM") {
        Ok(v) if !v.is_empty() && v != "0" && v != "off" => {
            let m: String = v.chars().filter(|c| "pciefgh".contains(*c)).collect();
            if m.is_empty() { "pci".to_string() } else { m }
        }
        // 束 B5 ([`super::rmb5`]) の `f`・`s` (`s` は既定): 床をなくす部品。`ENOMOTO_MIP_HYNORM` で部品を選んだときはそちらを使う
        _ => format!("{}{}", if super::rmb5::on('f') { "g" } else { "" }, if super::rmb5::on('s') { "ic" } else { "" }),
    })
}

/// 試作 `ENOMOTO_MIP_LCGACT` (既定は切。親の依頼、analysis/lcgtree_20261209): 分枝の点数 ([`Pseudocost::hybrid`]) に LCG の活動度を使う。
/// 値の文字 (組み合わせてよい):
/// - `c`: 今の衝突の点数 (木の衝突、`conflict`) に LCG の活動度を足す。向きごとの点数を x_d = 木の衝突 / 木の平均 + a_j / ā (どちらも自分の平均で割る)
///   とし、衝突の項を w_c s(x_0 x_1, m²) にする (m は x_d の平均 = 木の衝突があれば 2、なければ 1)。重み w_c は今の衝突の項のまま
///   (既定の `CONFLICT_WEIGHT_RAMP` の 0.1 σ)。
/// - `r`: `CONFLICT_WEIGHT_RAMP` の r̄ (窓ごとの「作った衝突 / ノード」) の数えに、窓の間に木に入った LCG の節の数を足す ([`super::solver`])。
/// - `s`: 比べの形。衝突の項とは別に w s(a_j, ā) を足す。w は SCIP の hybrid branching の衝突の重み (`branching/relpscost/conflictweight` = 0.01)。
/// - `i`: `s` と同じ形で、重みを推論の項と同じ (`ENOMOTO_T_MIP_HY_INF_W`、既定 1e-4。同点を崩す程度)。
/// - `1` は `c` と同じ。
/// s(v, 平均) = 1 − 1/(1 + v/平均)。新しい決め打ちの値は置かない
pub fn lcgact() -> Option<&'static str> {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    V.get_or_init(|| match std::env::var("ENOMOTO_MIP_LCGACT") {
        Ok(v) if v == "1" => Some("c".to_string()),
        Ok(v) if !v.is_empty() && v != "0" && v != "off" => Some(v),
        _ => None,
    })
    .as_deref()
}

/// [`lcgact`] の文字 `c` があるか
pub fn lcgact_has(c: char) -> bool {
    lcgact().is_some_and(|v| v.contains(c))
}

impl Pseudocost {
    pub fn new(n: usize) -> Self {
        Pseudocost {
            sq_up: vec![0.0; n],
            sq_down: vec![0.0; n],
            groups: None,
            sum_up: vec![0.0; n],
            n_up: vec![0; n],
            sum_down: vec![0.0; n],
            n_down: vec![0; n],
            total_up: 0.0,
            total_n_up: 0,
            total_down: 0.0,
            total_n_down: 0,
            cutoff_up: vec![0; n],
            cutoff_down: vec![0; n],
            min_reliable: tunable!("ENOMOTO_T_MIP_MINREL", 8u32, u32),
            inf_sum: [vec![0.0; n], vec![0.0; n]],
            inf_n: [vec![0; n], vec![0; n]],
            inf_total: 0.0,
            inf_total_n: 0,
            n_pos_gain: 0,
            cw_dyn: 0.0,
            cw_floor: 0.0,
            cw_mult: 1.0,
            ab: None,
            infeasible_leaves: 0,
            objlim_leaves: 0,
            conflict: [vec![0.0; n], vec![0.0; n]],
            conflict_inc: 1.0,
            conflict_total: 0.0,
            ncol: n,
            degen_fac: 1.0,
            degen_w: 0.0,
            degen_lin: false,
            lcg_act: None,
            lcg_act_avg: 0.0,
            cut_sum: 0.0,
            cut_cols: 0,
            norm: hynorm_mode(),
            dcb: (u8::MAX, 1.0),
            dcb_conf: super::dyncount_branch::main_on().then(|| super::dyncount_branch::ConfShadow::pair(n)),
        }
    }

    /// 数え用の倍率 ([`Self::dcb`]、ふだんは 1)
    #[inline]
    fn dm(&self, k: super::dyncount_branch::K) -> f64 {
        if self.dcb.0 == k as u8 { self.dcb.1 } else { 1.0 }
    }

    /// 数え用: 両側の積 ([`gain_prod`])。重みの偏り 0.2 (0.8・1.2) を倍にして比べる
    fn dc_prod(&self, a: f64, b: f64) -> f64 {
        if self.dcb.0 == super::dyncount_branch::K::WProd as u8 {
            let d = 0.2 * self.dcb.1;
            return a.min(b).powf(1.0 - d) * a.max(b).powf(1.0 + d);
        }
        gain_prod(a, b)
    }

    /// 列の数。
    pub fn len(&self) -> usize {
        self.n_up.len()
    }

    /// 観測の量 (診断用): (上向きの観測のある列, 下向きの観測のある列, 両向きのある列, 上向きの観測の総数, 下向きの観測の総数)。
    pub fn observation_counts(&self) -> (usize, usize, usize, u64, u64) {
        let up = self.n_up.iter().filter(|&&k| k > 0).count();
        let down = self.n_down.iter().filter(|&&k| k > 0).count();
        let both = self.n_up.iter().zip(&self.n_down).filter(|&(&u, &d)| u > 0 && d > 0).count();
        let su: u64 = self.n_up.iter().map(|&k| k as u64).sum();
        let sd: u64 = self.n_down.iter().map(|&k| k as u64).sum();
        (up, down, both, su, sd)
    }

    /// `ENOMOTO_MIP_RESTART_PC` (試作): 再スタートの前処理の後の問題へ写す。前処理は列の番号を保ち、尺度 `d` を掛ける (x = d x')
    /// ので、残った列 (`keep`) は単位あたりの値に d を掛けて観測の数ごと写し、消えた列は観測を捨てる。全体の平均は残った列から数え直す
    pub fn remap_for_restart(&mut self, keep: &[bool], d: &[f64]) {
        for j in 0..self.len().min(keep.len()) {
            if keep[j] {
                let s = d.get(j).copied().unwrap_or(1.0);
                self.sum_up[j] *= s;
                self.sum_down[j] *= s;
                self.sq_up[j] *= s * s;
                self.sq_down[j] *= s * s;
            } else {
                self.sum_up[j] = 0.0;
                self.n_up[j] = 0;
                self.sq_up[j] = 0.0;
                self.sq_down[j] = 0.0;
                self.sum_down[j] = 0.0;
                self.n_down[j] = 0;
                self.cutoff_up[j] = 0;
                self.cutoff_down[j] = 0;
                for k in 0..2 {
                    self.inf_sum[k][j] = 0.0;
                    self.inf_n[k][j] = 0;
                    self.conflict[k][j] = 0.0;
                }
            }
        }
        self.total_up = self.sum_up.iter().sum();
        self.total_n_up = self.n_up.iter().map(|&k| k as u64).sum();
        self.total_down = self.sum_down.iter().sum();
        self.total_n_down = self.n_down.iter().map(|&k| k as u64).sum();
        self.inf_total = self.inf_sum.iter().flatten().sum();
        self.inf_total_n = self.inf_n.iter().flatten().map(|&k| k as u64).sum();
        self.conflict_total = self.conflict.iter().flatten().sum();
        self.cut_recount();
    }

    /// 試作 `ENOMOTO_MIP_BRROW`: 列の後ろに行 `m` 本分の置き場を付ける (0 なら外す)。全体の平均は列と行で共有し、変えない
    pub fn set_rows(&mut self, m: usize) {
        let t = self.ncol + m;
        if t == self.len() {
            return;
        }
        for v in [&mut self.sum_up, &mut self.sum_down, &mut self.sq_up, &mut self.sq_down].into_iter().chain(&mut self.inf_sum).chain(&mut self.conflict) {
            v.truncate(self.ncol);
            v.resize(t, 0.0);
        }
        for v in [&mut self.n_up, &mut self.n_down, &mut self.cutoff_up, &mut self.cutoff_down].into_iter().chain(&mut self.inf_n) {
            v.truncate(self.ncol);
            v.resize(t, 0);
        }
        self.cut_recount();
    }

    /// 診断用: 列 `j` の向き `up` の (0 = 衝突の点数、1 = 推論の数の平均、2 = 打ち切りの率)
    pub fn side_rate(&self, j: usize, up: bool, what: usize) -> f64 {
        let k = up as usize;
        match what {
            0 => self.conflict[k][j],
            1 => self.inf_sum[k][j] / (self.inf_n[k][j] as f64).max(1.0),
            _ => {
                let (c, n) = if up { (self.cutoff_up[j], self.n_up[j]) } else { (self.cutoff_down[j], self.n_down[j]) };
                c as f64 / ((c + n) as f64).max(1.0)
            }
        }
    }

    /// 列の後ろの置き場を全部で `t` まで延ばす (今の中身は残す)
    pub fn grow_to(&mut self, t: usize) {
        if t <= self.len() {
            return;
        }
        for v in [&mut self.sum_up, &mut self.sum_down, &mut self.sq_up, &mut self.sq_down].into_iter().chain(&mut self.inf_sum).chain(&mut self.conflict) {
            v.resize(t, 0.0);
        }
        for v in [&mut self.n_up, &mut self.n_down, &mut self.cutoff_up, &mut self.cutoff_down].into_iter().chain(&mut self.inf_n) {
            v.resize(t, 0);
        }
    }

    /// `ENOMOTO_MIP_SUBCOMPACT` (既定、[`super::subcompact`]): 列を `keep` (新しい列 -> 元の列) だけにする。落とした列にも観測はあったので、
    /// 正規化に使う全体の平均は落とす前のままにする (列の数で割る衝突の合計だけ、平均が同じになるよう縮める)
    pub fn select(&mut self, keep: &[usize]) {
        fn s<T: Copy>(v: &mut Vec<T>, keep: &[usize]) {
            *v = keep.iter().map(|&j| v[j]).collect();
        }
        let f = keep.len() as f64 / self.len().max(1) as f64;
        for v in [&mut self.sum_up, &mut self.sum_down, &mut self.sq_up, &mut self.sq_down].into_iter().chain(&mut self.inf_sum).chain(&mut self.conflict) {
            s(v, keep);
        }
        for v in [&mut self.n_up, &mut self.n_down, &mut self.cutoff_up, &mut self.cutoff_down].into_iter().chain(&mut self.inf_n) {
            s(v, keep);
        }
        self.conflict_total *= f;
        self.ncol = keep.len();
        if let Some(sh) = self.dcb_conf.as_mut() {
            for x in sh.iter_mut() {
                x.c.iter_mut().for_each(|v| s(v, keep));
                x.total *= f;
            }
        }
        if let Some(a) = self.lcg_act.as_mut() {
            *a = std::sync::Arc::new(keep.iter().map(|&j| a.get(j).copied().unwrap_or(0.0)).collect());
        }
        if let Some(g) = self.groups.as_mut() {
            let col: Vec<u32> = keep.iter().map(|&j| g.0[j]).collect();
            let mut m = vec![Vec::new(); g.1.len()];
            for (k, &c) in col.iter().enumerate() {
                m[c as usize].push(k as u32);
            }
            *g = std::sync::Arc::new((col, m));
        }
    }

    /// 試作 `ENOMOTO_MIP_HYNORM`: 列 `j` に観測 (分枝の観測か打ち切り) があるか
    fn cut_has(&self, j: usize) -> bool {
        self.n_up[j] + self.n_down[j] + self.cutoff_up[j] + self.cutoff_down[j] > 0
    }

    /// 試作 `ENOMOTO_MIP_HYNORM`: 列 `j` の打ち切りの率の両向きの積
    fn cut_prod(&self, j: usize) -> f64 {
        self.cutoff_rate(j, false) * self.cutoff_rate(j, true)
    }

    /// 試作 `ENOMOTO_MIP_HYNORM`: 打ち切りの率の積の和と列の数を数え直す
    fn cut_recount(&mut self) {
        let (mut s, mut k) = (0.0, 0u64);
        for j in 0..self.len() {
            if self.cut_has(j) {
                s += self.cut_prod(j);
                k += 1;
            }
        }
        self.cut_sum = s;
        self.cut_cols = k;
    }

    /// 試作 `ENOMOTO_MIP_HYNORM`: 列 `j` を変える前の (積, 観測があったか) を引き、`f` で変えた後のものを足す
    fn cut_update(&mut self, j: usize, f: impl FnOnce(&mut Self)) {
        let (p0, h0) = (self.cut_prod(j), self.cut_has(j));
        f(self);
        let (p1, h1) = (self.cut_prod(j), self.cut_has(j));
        self.cut_sum += p1 - p0;
        self.cut_cols = self.cut_cols + u64::from(h1) - u64::from(h0);
    }

    /// スレッドの間での共有: 前回の共有の時点の自分 `base` から増えた観測を共有の `shared` に足し、自分を `shared` の
    /// 観測に揃える (`base` も揃えた後の値にする)。衝突スコア (古いものほど軽くする重み) はスレッドごとのまま。
    pub fn merge_shared(&mut self, base: &mut Pseudocost, shared: &mut Pseudocost) {
        fn mf(a: &mut [f64], b: &mut [f64], s: &mut [f64]) {
            for k in 0..a.len() {
                s[k] += a[k] - b[k];
                a[k] = s[k];
                b[k] = s[k];
            }
        }
        fn mu(a: &mut [u32], b: &mut [u32], s: &mut [u32]) {
            for k in 0..a.len() {
                s[k] = s[k].saturating_add(a[k].saturating_sub(b[k]));
                a[k] = s[k];
                b[k] = s[k];
            }
        }
        fn sf(a: &mut f64, b: &mut f64, s: &mut f64) {
            *s += *a - *b;
            *a = *s;
            *b = *s;
        }
        fn su(a: &mut u64, b: &mut u64, s: &mut u64) {
            *s = s.saturating_add(a.saturating_sub(*b));
            *a = *s;
            *b = *s;
        }
        mf(&mut self.sum_up, &mut base.sum_up, &mut shared.sum_up);
        mf(&mut self.sq_up, &mut base.sq_up, &mut shared.sq_up);
        mf(&mut self.sq_down, &mut base.sq_down, &mut shared.sq_down);
        mu(&mut self.n_up, &mut base.n_up, &mut shared.n_up);
        mf(&mut self.sum_down, &mut base.sum_down, &mut shared.sum_down);
        mu(&mut self.n_down, &mut base.n_down, &mut shared.n_down);
        sf(&mut self.total_up, &mut base.total_up, &mut shared.total_up);
        su(&mut self.total_n_up, &mut base.total_n_up, &mut shared.total_n_up);
        sf(&mut self.total_down, &mut base.total_down, &mut shared.total_down);
        su(&mut self.total_n_down, &mut base.total_n_down, &mut shared.total_n_down);
        mu(&mut self.cutoff_up, &mut base.cutoff_up, &mut shared.cutoff_up);
        mu(&mut self.cutoff_down, &mut base.cutoff_down, &mut shared.cutoff_down);
        for d in 0..2 {
            mf(&mut self.inf_sum[d], &mut base.inf_sum[d], &mut shared.inf_sum[d]);
            mu(&mut self.inf_n[d], &mut base.inf_n[d], &mut shared.inf_n[d]);
        }
        sf(&mut self.inf_total, &mut base.inf_total, &mut shared.inf_total);
        su(&mut self.inf_total_n, &mut base.inf_total_n, &mut shared.inf_total_n);
        su(&mut self.infeasible_leaves, &mut base.infeasible_leaves, &mut shared.infeasible_leaves);
        su(&mut self.objlim_leaves, &mut base.objlim_leaves, &mut shared.objlim_leaves);
        self.cut_recount();
        base.cut_recount();
        shared.cut_recount();
    }

    /// 列 `j` の衝突スコア (上・下の向きの和。試作 `LCGNODE` の診断が読む)
    pub fn conflict_col(&self, j: usize) -> f64 {
        self.conflict[0].get(j).copied().unwrap_or(0.0) + self.conflict[1].get(j).copied().unwrap_or(0.0)
    }

    /// 衝突 (リテラル (列, 上限か) の組) を衝突スコアに加える。
    pub fn add_conflict(&mut self, lits: &[(usize, bool, f64)]) {
        for &(j, upper, _) in lits {
            let d = (!upper) as usize;
            self.conflict[d][j] += self.conflict_inc;
            self.conflict_total += self.conflict_inc;
        }
        if let Some(sh) = self.dcb_conf.as_mut() {
            for s in sh.iter_mut() {
                // (増しを足してから上げる既定との 1 回分の違いは比に効かない)
                s.bump(lits.iter().map(|l| (l.0, l.1)), 1.0);
            }
        }
        self.conflict_inc *= if super::rmb5::on('b') { 1.0 } else { 1.02 };
        // 桁あふれを防ぐため、大きくなったら全体を縮める (比だけが意味を持つ)
        if self.conflict_inc > 1e100 {
            let f = 1e-100;
            for v in self.conflict.iter_mut().flat_map(|c| c.iter_mut()) {
                *v *= f;
            }
            self.conflict_inc *= f;
            self.conflict_total *= f;
        }
    }

    /// 分枝の観測を加える: 列 `j` を `delta` (>0) だけ動かしたら目的値が `gain` (>=0) 増えた。
    /// HiGHS の `increaseConflictWeight` + `increaseConflictScoreUp/Down`: 1 回の衝突解析で説明に使った境界の変更
    /// (列, 上限か) の列の衝突スコアを今の重みだけ上げ、重みを 1.02 倍にする (下限の変更は上への分枝の側)。
    pub fn bump_conflict(&mut self, chg: &[(usize, bool)]) {
        self.bump_conflict_scaled(chg, 1.0);
    }

    /// [`Self::bump_conflict`] の、1 列あたりの上げ幅を今の重みの `f` 倍にする形 (`ENOMOTO_MIP_CONFBUMP` の `b` (既定) は f = 1 / 説明の長さ。
    /// f = 1 は [`Self::bump_conflict`] と同じ値)
    pub fn bump_conflict_scaled(&mut self, chg: &[(usize, bool)], f: f64) {
        if let Some(sh) = self.dcb_conf.as_mut() {
            for s in sh.iter_mut() {
                s.bump(chg.iter().copied(), f);
            }
        }
        self.conflict_inc *= if super::rmb5::on('b') { 1.0 } else { 1.02 };
        let inc = self.conflict_inc * f;
        for &(j, upper) in chg {
            let d = (!upper) as usize;
            self.conflict[d][j] += inc;
            self.conflict_total += inc;
        }
        if self.conflict_inc > 1e100 {
            let f = 1e-100;
            for v in self.conflict.iter_mut().flat_map(|c| c.iter_mut()) {
                *v *= f;
            }
            self.conflict_inc *= f;
            self.conflict_total *= f;
        }
    }

    pub fn add_observation(&mut self, j: usize, up: bool, delta: f64, gain: f64) {
        if delta <= 1e-9 || !gain.is_finite() {
            return;
        }
        let unit = gain.max(0.0) / delta;
        if gain > 1e-9 {
            self.n_pos_gain += 1;
        }
        self.cut_update(j, |s| s.add_observation_unit(j, up, unit));
    }

    fn add_observation_unit(&mut self, j: usize, up: bool, unit: f64) {
        if up {
            self.sq_up[j] += unit * unit;
            self.sum_up[j] += unit;
            self.n_up[j] += 1;
            self.total_up += unit;
            self.total_n_up += 1;
        } else {
            self.sq_down[j] += unit * unit;
            self.sum_down[j] += unit;
            self.n_down[j] += 1;
            self.total_down += unit;
            self.total_n_down += 1;
        }
    }

    /// 片側が実行不能/打ち切りになった記録。
    pub fn add_cutoff(&mut self, j: usize, up: bool) {
        self.cut_update(j, |s| {
            if up {
                s.cutoff_up[j] += 1;
            } else {
                s.cutoff_down[j] += 1;
            }
        });
    }

    /// 観測のない向きの平均は 1.0。試作 `ENOMOTO_MIP_HYNORM` の `h` ([`hynorm_mode`]) では、他方の向きに観測があればその平均を使う
    /// (候補の見積り `cost_up`・`cost_down` と、点数の正規化の平均の両方で同じもの。両方なければ 1.0 のまま)
    fn avg_up(&self) -> f64 {
        if self.total_n_up > 0 {
            self.total_up / self.total_n_up as f64
        } else if self.total_n_down > 0 && hynorm_mode().contains('h') {
            self.total_down / self.total_n_down as f64
        } else {
            self.dm(super::dyncount_branch::K::Avg1)
        }
    }

    fn avg_down(&self) -> f64 {
        if self.total_n_down > 0 {
            self.total_down / self.total_n_down as f64
        } else if self.total_n_up > 0 && hynorm_mode().contains('h') {
            self.total_up / self.total_n_up as f64
        } else {
            self.dm(super::dyncount_branch::K::Avg1)
        }
    }

    /// 上向きの単位あたりコスト (観測が少なければ全体平均と混ぜる)。
    pub fn cost_up(&self, j: usize) -> f64 {
        let n = self.n_up[j];
        let avg = self.avg_up();
        if n == 0 {
            return self.group_mean(j, true).unwrap_or(avg);
        }
        let own = self.sum_up[j] / n as f64;
        if super::rmb5::on('m') {
            return own;
        }
        let w = (0.9 + 0.1 * n as f64 / (self.min_reliable as f64 * self.dm(super::dyncount_branch::K::MinRel))).min(1.0);
        w * own + (1.0 - w) * avg
    }

    pub fn cost_down(&self, j: usize) -> f64 {
        let n = self.n_down[j];
        let avg = self.avg_down();
        if n == 0 {
            return self.group_mean(j, false).unwrap_or(avg);
        }
        let own = self.sum_down[j] / n as f64;
        if super::rmb5::on('m') {
            return own;
        }
        let w = (0.9 + 0.1 * n as f64 / (self.min_reliable as f64 * self.dm(super::dyncount_branch::K::MinRel))).min(1.0);
        w * own + (1.0 - w) * avg
    }

    /// 列・向きの打ち切りの回数 (診断 `ENOMOTO_MIP_PCLOG` 用)。
    pub fn cutoff_count(&self, j: usize, up: bool) -> u32 {
        if up { self.cutoff_up[j] } else { self.cutoff_down[j] }
    }

    /// 列・向きの観測の数 (診断 `ENOMOTO_MIP_PCLOG` 用)。
    pub fn n_obs(&self, j: usize, up: bool) -> u32 {
        if up { self.n_up[j] } else { self.n_down[j] }
    }

    /// 試作 `ENOMOTO_MIP_PCL` の `b`: 同じ組の観測のある列 (最大 64 本を見る) の単位あたりの値の平均。組がなければ `None`
    fn group_mean(&self, j: usize, up: bool) -> Option<f64> {
        let g = self.groups.as_ref()?;
        let (sum, n) = if up { (&self.sum_up, &self.n_up) } else { (&self.sum_down, &self.n_down) };
        let (mut acc, mut k) = (0.0, 0usize);
        for &m in g.1[g.0[j] as usize].iter().take(64) {
            let m = m as usize;
            if m != j && n[m] > 0 {
                acc += sum[m] / n[m] as f64;
                k += 1;
            }
        }
        (k > 0).then(|| acc / k as f64)
    }

    /// 試作 `ENOMOTO_MIP_PCL` の `c`: 両向きとも観測が 2 回以上あり、単位あたりの値の平均の 95% 信頼区間の半幅 (2 sd / √n) が平均の
    /// `rel` 倍以下なら信頼する (観測の数でなくばらつきで決める)
    pub fn ci_reliable(&self, j: usize, rel: f64) -> bool {
        let ok = |sum: f64, sq: f64, n: u32| {
            if n < 2 {
                return false;
            }
            let nf = n as f64;
            let mean = sum / nf;
            let var = ((sq - sum * sum / nf) / (nf - 1.0)).max(0.0);
            2.0 * (var / nf).sqrt() <= rel * mean.abs().max(1e-12)
        };
        ok(self.sum_up[j], self.sq_up[j], self.n_up[j]) && ok(self.sum_down[j], self.sq_down[j], self.n_down[j])
    }

    /// 両側とも十分観測されているか。
    pub fn is_reliable(&self, j: usize) -> bool {
        self.min_observations(j) >= self.min_reliable
    }

    /// 両側の観測回数の少ない方。
    /// `ENOMOTO_MIP_PC_COUNT_CUTOFF` (試作、既定では使わない): 子が実行不能・打ち切りになった回数も観測に数える (CBC の
    /// CbcSimpleIntegerDynamicPseudoCost.cpp の `INFEAS == 1` は実行不能の子も `numberTimesDown_` に数える)。子がよく切れる列が
    /// 強分岐の対象に残り続けないようにする
    pub fn min_observations(&self, j: usize) -> u32 {
        if env_str!("ENOMOTO_MIP_PC_COUNT_CUTOFF").is_some() {
            return (self.n_up[j] + self.cutoff_up[j]).min(self.n_down[j] + self.cutoff_down[j]);
        }
        self.n_up[j].min(self.n_down[j])
    }

    /// 分枝スコア (product score。小数部 `frac` = x - floor(x))。
    pub fn score(&self, j: usize, frac: f64) -> f64 {
        let up = self.cost_up(j) * (1.0 - frac);
        let down = self.cost_down(j) * frac;
        let eps = 1e-6;
        let cost = gain_prod(up.max(eps), down.max(eps));
        // 片側が打ち切りになりやすい列を少し優先する。
        let cut = (self.cutoff_up[j] + self.cutoff_down[j]) as f64;
        cost * (1.0 + 1e-2 * cut.min(100.0))
    }

    /// 分枝 (列 `j`、向き `up`) の後の伝播で締まった境界の数を記録する。
    pub fn add_inference(&mut self, j: usize, up: bool, count: f64) {
        let d = up as usize;
        self.inf_sum[d][j] += count;
        self.inf_n[d][j] += 1;
        self.inf_total += count;
        self.inf_total_n += 1;
    }

    /// 診断用: 記録した分枝の数と、1 回あたりの推論の数の平均。
    pub fn inference_count(&self) -> u64 {
        self.inf_total_n
    }

    /// 診断用: (FLAT の判定の呼び出し (全スレッド), 真だった数 (全スレッド), 利得が正の観測 (このスレッド), 観測の数)。
    pub fn flat_diag(&self) -> (u64, u64, u64, u64) {
        use std::sync::atomic::Ordering::Relaxed;
        (FLAT_CALLS[0].load(Relaxed), FLAT_CALLS[1].load(Relaxed), self.n_pos_gain, self.total_n_down + self.total_n_up)
    }

    pub fn inference_mean(&self) -> f64 {
        if self.inf_total_n > 0 { self.inf_total / self.inf_total_n as f64 } else { 0.0 }
    }

    pub fn inference(&self, j: usize, up: bool) -> f64 {
        let d = up as usize;
        let avg = if self.inf_total_n > 0 { self.inf_total / self.inf_total_n as f64 } else { 0.0 };
        if self.inf_n[d][j] > 0 { self.inf_sum[d][j] / self.inf_n[d][j] as f64 } else { avg }
    }

    /// 打ち切り率 (分枝した子が実行不能/打ち切りになった割合)。
    fn cutoff_rate(&self, j: usize, up: bool) -> f64 {
        let (c, n) = if up { (self.cutoff_up[j], self.n_up[j]) } else { (self.cutoff_down[j], self.n_down[j]) };
        c as f64 / (c + n + 1) as f64
    }

    /// SCIP の relpscost のスコア (branch_relpscost.c `calcScore`):
    /// `dyn * (1e-4 s(推論) + 1e-4 s(打ち切り)) + s(pseudocost) / dyn`。`s(v, avg) = 1 - 1/(1 + v/max(avg, 0.1))`、
    /// `dyn = (実行不能の葉 + 1) / (打ち切りの葉 + 1)` (暫定解がない間は推論・打ち切りの比重が大きくなる)。
    /// `down`/`up` は両側の目的値の増加の見積り (pseudocost × 小数部、または強分岐の実測値)。
    fn hybrid(&self, j: usize, down: f64, up: f64) -> f64 {
        self.hybrid_x(j, down, up, None)
    }

    /// [`Self::hybrid`] の本体。`unit` が `Some((c_down, c_up))` なら `ENOMOTO_MIP_DEGEN_BRANCH=l` ([`Self::degen_lin`]) の形で、擬似費用の項の比を
    /// (1 − w) S_f + w S_u (S_u は単位あたりの伸び c_down・c_up の積を平均の積で割ったもの) にする
    fn hybrid_x(&self, j: usize, down: f64, up: f64, unit: Option<(f64, f64)>) -> f64 {
        use super::dyncount_branch::K;
        let s_floor = 0.1 * self.dm(K::SFloor);
        let s = |v: f64, avg: f64| 1.0 - 1.0 / (1.0 + v / avg.max(s_floor));
        let eps = 1e-6;
        let ps = self.dc_prod(down.max(eps), up.max(eps));
        let ps_avg = self.dc_prod(self.avg_down().max(eps), self.avg_up().max(eps)) * 0.25;
        let diag = hydiag();
        if diag {
            use std::sync::atomic::Ordering::Relaxed;
            let ad = if self.total_n_down > 0 { self.total_down / self.total_n_down as f64 } else { 0.0 };
            let au = if self.total_n_up > 0 { self.total_up / self.total_n_up as f64 } else { 0.0 };
            let fl = if gap1().contains('s') { 1e-6 } else { tunable!("ENOMOTO_T_MIP_HY_PS_FLOOR", 0.1, f64) };
            let unobs = self.n_down[j] == 0 && self.n_up[j] == 0;
            for (k, c) in [(0, true), (1, ps_avg < fl), (2, ad.max(au) <= 0.0), (3, down <= eps && up <= eps), (4, (down <= eps) != (up <= eps)), (5, unobs), (6, unobs && (ad.max(au) <= 0.0 || (down <= 0.0 && up <= 0.0)))] {
                if c {
                    HYDIAG[k].fetch_add(1, Relaxed);
                }
            }
        }
        // 診断: 推論・打ち切り・衝突の項 (other) と擬似費用の項 (pst) の割合を足す
        let rec = |other: f64, pst: f64| {
            if diag {
                use std::sync::atomic::Ordering::Relaxed;
                let t = other + pst;
                if t > 0.0 {
                    HYDIAG[7].fetch_add((other / t * 1e6) as u64, Relaxed);
                }
                if pst <= 0.0 {
                    HYDIAG[8].fetch_add(1, Relaxed);
                }
            }
        };
        let inf = self.inference(j, false).max(eps) * self.inference(j, true).max(eps);
        let inf_avg = if self.inf_total_n > 0 { (self.inf_total / self.inf_total_n as f64).max(eps).powi(2) } else { 1.0 };
        let cut = self.cutoff_rate(j, false).max(eps) * self.cutoff_rate(j, true).max(eps);
        let dynw = (self.infeasible_leaves + 1) as f64 / (self.objlim_leaves + 1) as f64;
        // 衝突スコア (SCIP の conflictweight は 0.01。ここでは既定 0: misc07・rout で下界の伸びが悪くなった): 両側の積を、全列の平均の 2 乗で正規化する
        let n = self.ncol.max(1) as f64;
        let (cf, conflict_total) = match &self.dcb_conf {
            Some(sh) if self.dcb.0 == K::Bump as u8 => {
                let x = &sh[(self.dcb.1 > 1.0) as usize];
                (&x.c, x.total)
            }
            _ => (&self.conflict, self.conflict_total),
        };
        let conf_avg = (conflict_total / (2.0 * n)).max(eps);
        let conf = cf[0][j].max(eps * conf_avg) * cf[1][j].max(eps * conf_avg);
        let mut wc = tunable!("ENOMOTO_T_MIP_CONFLICT_WEIGHT", 0.0, f64);
        // 試作 `ENOMOTO_T_MIP_CONFLICT_WEIGHT_FLAT` = w (p2inf_20261119、既定 0 で使わない): 擬似費用の平均が上下とも 0 (目的の利得の手がかりが
        // ない: bnatt400 は LP の値が最後まで 0) のときだけ衝突の重みを w にする。一律の 0.1 は bnatt400 を解くが、擬似費用に意味のある
        // mas76・pk1 を 1.3〜1.6 倍遅くした (衝突の項が擬似費用の選び方を乱す)
        wc = wc.max(self.cw_dyn * self.cw_mult * self.dm(K::RampW)).max(self.cw_floor);
        let wflat = tunable!("ENOMOTO_T_MIP_CONFLICT_WEIGHT_FLAT", 0.0, f64);
        // 判定: 観測のうち目的の利得が正だったものが `ENOMOTO_T_MIP_CONFLICT_WEIGHT_FLAT_FRAC` (既定 5%) 以下 (観測がなければ手がかりなしとみなす)。
        // 平均が厳密に 0 という判定では、目的の列の分枝などで少し利得が出るとすぐ外れ、bnatt400 の 4 スレッドが 900 秒で解けなかった
        let nobs = self.total_n_down + self.total_n_up;
        let flat = nobs == 0 || (self.n_pos_gain as f64) <= tunable!("ENOMOTO_T_MIP_CONFLICT_WEIGHT_FLAT_FRAC", 0.05, f64) * nobs as f64;
        if wflat > 0.0 {
            FLAT_CALLS[0].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            FLAT_CALLS[1].fetch_add(flat as u64, std::sync::atomic::Ordering::Relaxed);
        }
        if wflat > 0.0 && flat {
            wc = wc.max(wflat);
        }
        let conf_term = if self.conflict_total > 0.0 { wc * s(conf, conf_avg * conf_avg) } else { 0.0 };
        // 試作 `ENOMOTO_MIP_LCGACT` の `c` ([`lcgact`]): 衝突の点数に LCG の活動度を足す (自分の平均で割ってから足し、同じ重み w_c で)
        let lcgc = self.lcg_act.is_some() && self.lcg_act_avg > 0.0 && lcgact_has('c');
        let (conf, conf_avg, conf_term) = match (&self.lcg_act, lcgact_has('c')) {
            (Some(a), true) if self.lcg_act_avg > 0.0 => {
                let al = a.get(j).copied().unwrap_or(0.0).max(0.0) / self.lcg_act_avg;
                let t = self.conflict_total > 0.0;
                let (x0, x1) = if t { (self.conflict[0][j] / conf_avg + al, self.conflict[1][j] / conf_avg + al) } else { (al, al) };
                let m = if t { 2.0 } else { 1.0 };
                let v = x0.max(eps) * x1.max(eps);
                // `s` の床 0.1 は使わない (どちらも平均で割った後の比なので、平均の 2 乗 m² で割る)
                (v, m, wc * (1.0 - 1.0 / (1.0 + v / (m * m))))
            }
            _ => (conf, conf_avg, conf_term),
        };
        // `ENOMOTO_MIP_GAP1` (試作、既定では使わない。analysis/gap1_tree_20261109.md): 文字で部品を選ぶ。
        // `s`: 擬似費用の項の正規化の下限を 0.1 から 1e-6 にする (HiGHS の `getScore` は `max(1e-6, cost_total^2)`)。目的値の刻みが
        // 1e-4 程度の問題 (neos-957323) では、0.1 の下限で擬似費用の項が 1e-9 程度に潰れ、推論の項 (1e-4) だけで列を選んでいた。
        // `w`: SCIP の動的な重み `dynw` を 1 にする (HiGHS にはない)。
        let g1 = gap1();
        let dynw = if g1.contains('w') { 1.0 } else { dynw };
        // 係数 (p2inf_20261119 7 節の入れ切りの確かめ): 推論の項・打ち切りの項の重み (既定 1e-4)、dynw に掛ける倍率 (1。環境変数は 2026-12-24 に消した。`Self::ab` の試しだけが変える)、
        // 擬似費用の項の正規化の下限 (既定 0.1)。`ENOMOTO_T_MIP_HY_*` で全体を、[`Self::ab`] でノードごとに上書きする
        let ov = |c: usize, d: f64| match self.ab {
            Some((k, v)) if k == c => v,
            _ => d,
        };
        let w0 = if super::rmb5::on('i') { 0.0 } else { 1.0 };
        let w_inf = w0 * ov(0, tunable!("ENOMOTO_T_MIP_HY_INF_W", 1e-4, f64)) * self.dm(K::InfW);
        let w_cut = w0 * ov(1, tunable!("ENOMOTO_T_MIP_HY_CUT_W", 1e-4, f64)) * self.dm(K::CutW);
        let dynw = dynw * ov(2, 1.0) * self.dm(K::DynW);
        let ps_floor = ov(3, tunable!("ENOMOTO_T_MIP_HY_PS_FLOOR", 0.1, f64)) * self.dm(K::PsFloor);
        // `ENOMOTO_MIP_DEGEN_BRANCH` ([`Self::degen_w`]): 推論・打ち切り・衝突の項の重みを w の分だけ 1 に寄せ、擬似費用の項を (1 − w) 倍にする
        let a = self.degen_w;
        let (w_inf, w_cut) = (w_inf + a * (1.0 - w_inf), w_cut + a * (1.0 - w_cut));
        let conf_term = if a > 0.0 && self.conflict_total > 0.0 { (wc + a * (1.0 - wc)) * s(conf, conf_avg * conf_avg) } else { conf_term };
        // 試作 `ENOMOTO_MIP_LCGACT` ([`lcgact`]): LCG の活動度の項 (SCIP の衝突の項と同じ形、平均で正規化)
        let lcg_term = match (lcgact().filter(|m| m.contains('s') || m.contains('i')), &self.lcg_act) {
            (Some(m), Some(a)) if self.lcg_act_avg > 0.0 => {
                let w = if m.contains('i') { w_inf } else { 0.01 };
                // `s` の床 0.1 は使わない (活動度の大きさは問題・増分で変わるので、平均だけで割る)
                w * (1.0 - 1.0 / (1.0 + a.get(j).copied().unwrap_or(0.0).max(0.0) / self.lcg_act_avg))
            }
            _ => 0.0,
        };
        let conf_term = conf_term + lcg_term;
        // 試作 `ENOMOTO_MIP_HYNORM` ([`hynorm_mode`]): 全部の項を s(v, 平均) の同じ形にする (絶対値の下限・定数で割るのをやめる。重みは同じ)
        if !self.norm.is_empty() {
            let sn = |v: f64, avg: f64| if avg > 0.0 && avg.is_finite() { 1.0 - 1.0 / (1.0 + v.max(0.0) / avg) } else { 0.0 };
            let ad = (self.total_n_down > 0).then(|| self.total_down / self.total_n_down as f64);
            let au = (self.total_n_up > 0).then(|| self.total_up / self.total_n_up as f64);
            let (ad, au) = match (ad, au) {
                (Some(d), Some(u)) => (d, u),
                (Some(d), None) => (d, d),
                (None, Some(u)) => (u, u),
                (None, None) => (0.0, 0.0),
            };
            let psn = gain_prod(down.max(eps * ad), up.max(eps * au));
            let psa = gain_prod(ad, au) * 0.25;
            let inf_n = if self.inf_total_n > 0 { (self.inf_total / self.inf_total_n as f64).powi(2) } else { 0.0 };
            let infv = self.inference(j, false) * self.inference(j, true);
            let cut_avg = if self.cut_cols > 0 { self.cut_sum / self.cut_cols as f64 } else { 0.0 };
            let cutv = self.cut_prod(j);
            // 衝突: `LCGACT` の `c` なら (conf, conf_avg) は合わせた値と m (どちらも平均で割った後)
            let conf_s = if lcgc || self.conflict_total > 0.0 { sn(conf, conf_avg * conf_avg) } else { 0.0 };
            let wcf = if a > 0.0 { wc + a * (1.0 - wc) } else { wc };
            // 部品の文字 ([`hynorm_mode`]): 選ばれていない項は今の形のまま
            let has = |c: char| self.norm.contains(c);
            let fl = if g1.contains('s') { 1e-6 } else { ps_floor };
            let inf_t = if has('i') { sn(infv, inf_n) } else { s(inf, inf_avg) };
            let cut_t = if has('c') { sn(cutv, cut_avg) } else { s(cut, 0.0) };
            let conf_t = if has('i') { wcf * conf_s + lcg_term } else { conf_term };
            let other = dynw * (w_inf * inf_t + w_cut * cut_t + conf_t);
            // `p` = `e` (向きの値の下限を平均の 1e-6 倍に) + `f` (平均の下限 0.1 をやめ、観測の向きの平均の積で割る)
            let (he, hf) = (has('p') || has('e'), has('p') || has('f'));
            let num = if he { psn } else { ps };
            let df = 1.0 / (dynw * self.degen_fac.max(1.0));
            if let Some((cd, cu)) = unit {
                let cc = if he { cd.max(eps * ad) * cu.max(eps * au) } else { cd.max(eps) * cu.max(eps) };
                let x = if !hf && has('g') {
                    (1.0 - a) * num / ps_avg + a * cc / (4.0 * ps_avg)
                } else if !hf {
                    (1.0 - a) * num / ps_avg.max(fl) + a * cc / (4.0 * ps_avg).max(fl)
                } else if psa > 0.0 {
                    (1.0 - a) * num / psa + a * cc / (4.0 * psa)
                } else {
                    0.0
                };
                let ps_s = 1.0 - 1.0 / (1.0 + x);
                rec(other, ps_s * df);
                return other + ps_s * df;
            }
            // `g`: 平均は今のまま (見積りと同じ)、下限 0.1 だけやめる
            let den = if has('g') && !hf { ps_avg } else { ps_avg.max(fl) };
            let ps_s = if hf { sn(num, psa) } else { 1.0 - 1.0 / (1.0 + num / den) };
            rec(other, (1.0 - a) * ps_s * df);
            return other + (1.0 - a) * ps_s * df;
        }
        let fl = if g1.contains('s') { 1e-6 } else { ps_floor };
        if let Some((cd, cu)) = unit {
            // `=l`: S_f = ps / ps_avg (今の比)、S_u = c_down c_up / (平均の積)。平均の積は ps_avg / 0.25 (同じ下限で)
            let x = (1.0 - a) * ps / ps_avg.max(fl) + a * cd.max(eps) * cu.max(eps) / (4.0 * ps_avg).max(fl);
            let ps_s = 1.0 - 1.0 / (1.0 + x);
            let other = dynw * (w_inf * s(inf, inf_avg) + w_cut * s(cut, 0.0) + conf_term);
            rec(other, ps_s / (dynw * self.degen_fac.max(1.0)));
            return other + ps_s / (dynw * self.degen_fac.max(1.0));
        }
        let ps_s = 1.0 - 1.0 / (1.0 + ps / ps_avg.max(fl));
        let other = dynw * (w_inf * s(inf, inf_avg) + w_cut * s(cut, 0.0) + conf_term);
        rec(other, (1.0 - a) * ps_s / (dynw * self.degen_fac.max(1.0)));
        other + (1.0 - a) * ps_s / (dynw * self.degen_fac.max(1.0))
    }

    /// pseudocost による [`Self::hybrid`] スコア (小数部 `frac`)。
    pub fn hybrid_score(&self, j: usize, frac: f64) -> f64 {
        if self.degen_lin {
            let (cd, cu) = (self.cost_down(j), self.cost_up(j));
            return self.hybrid_x(j, cd * frac, cu * (1.0 - frac), Some((cd, cu)));
        }
        let frac = frac + self.degen_w * (0.5 - frac);
        self.hybrid(j, self.cost_down(j) * frac, self.cost_up(j) * (1.0 - frac))
    }

    /// [`Self::hybrid_score`] の、単位あたりの伸びを (下, 上) で渡す版 (`ENOMOTO_MIP_BRROW` の `b`)
    pub fn hybrid_score_unit(&self, j: usize, frac: f64, (cd, cu): (f64, f64)) -> f64 {
        if self.degen_lin {
            return self.hybrid_x(j, cd * frac, cu * (1.0 - frac), Some((cd, cu)));
        }
        let frac = frac + self.degen_w * (0.5 - frac);
        self.hybrid(j, cd * frac, cu * (1.0 - frac))
    }

    /// 片側 (`up` なら上) の目的の伸びの観測の数
    pub fn side_observations(&self, j: usize, up: bool) -> u32 {
        if up { self.n_up[j] } else { self.n_down[j] }
    }

    /// 強分岐の実測値による [`Self::hybrid`] スコア。
    pub fn hybrid_score_with_gains(&self, j: usize, down: f64, up: f64) -> f64 {
        self.hybrid(j, down, up)
    }

    /// 診断 `ENOMOTO_MIP_RANKDIAG` ([`super::rankdiag`]) の予測: [擬似費用の見積もりの積, 推論の数の積, 推論・打ち切り・衝突の項の和 (w = 1)]
    pub(crate) fn rank_preds(&mut self, j: usize, frac: f64) -> [f64; 3] {
        let pc = (self.cost_down(j) * frac).max(1e-6) * (self.cost_up(j) * (1.0 - frac)).max(1e-6);
        let inf = self.inference(j, false).max(1e-6) * self.inference(j, true).max(1e-6);
        let save = std::mem::replace(&mut self.degen_w, 1.0);
        let oth = self.hybrid(j, 0.0, 0.0);
        self.degen_w = save;
        [pc, inf, oth]
    }

    /// 推定値への寄与 (両側のうち小さい方の増加)。
    pub fn estimate_gain(&self, j: usize, frac: f64) -> f64 {
        (self.cost_up(j) * (1.0 - frac)).min(self.cost_down(j) * frac)
    }
}

/// `ENOMOTO_MIP_WPROD` (2026-12-03 に重み付き幾何平均の形で既定化。利用者の判断、analysis/candp_20261203・survey_20261202 の 3・4 節。
/// `=0`・`off` で以前の積 a·b): 分枝の得点の両側の積 D·U を替える。正規化 (平均の積との比、`hybrid_x`) の次数を変えないよう、
/// どの形も D・U の 2 次の同次式で返す (共通の倍率 c で c² 倍)
/// - `r` (Le Bodic & Nemhauser 2017 "An abstract model for branching and its application to mixed integer programming" の比の規則):
///   φ^(−l) + φ^(−r) = 1 を満たす φ > 1 が小さい列ほど良い。ln φ は (l, r) を c 倍すると 1/c 倍になるので、1/ln φ は 1 次の同次式で、
///   その 2 乗を返す (並びは φ の小さい順と同じ)。片側が無限 (実行不能の子) なら φ = 1 なので最大値 (f64::MAX) を返す。
///   計算は [`ratio_rule_y`] (大きい方で割って、ニュートン法と二分法の組み合わせ)
/// - 既定 (付けない、または `0`・`off`・`r` 以外の値。analysis/survey_20261202 の案 1): Xpress 10 の重み付き幾何平均 min(D,U)^0.4·max(D,U)^0.6 (Shah & Dey
///   arXiv 2507.09455) の 2 乗 min^0.8·max^1.2 (並びは重み付き幾何平均と同じ)
pub(crate) fn gain_prod(a: f64, b: f64) -> f64 {
    static MODE: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    match *MODE.get_or_init(|| match std::env::var("ENOMOTO_MIP_WPROD") {
        Err(_) => 1,
        Ok(v) if v == "r" => 2,
        Ok(v) if v == "0" || v == "off" => 0,
        Ok(_) => 1,
    }) {
        0 => a * b,
        1 => {
            let (lo, hi) = if a < b { (a, b) } else { (b, a) };
            lo.powf(0.8) * hi.powf(1.2)
        }
        _ => {
            let (lo, hi) = if a < b { (a, b) } else { (b, a) };
            if !hi.is_finite() {
                return f64::MAX;
            }
            if hi <= 0.0 || lo <= 0.0 {
                return 0.0;
            }
            let g = hi / ratio_rule_y(lo / hi);
            g * g
        }
    }
}

/// 比の規則の式 e^(−a y) + e^(−y) = 1 (0 < a ≤ 1、大きい方を 1 にそろえた形) の根 y > 0 (= ln φ × 大きい方)。f(y) は減る凸の
/// 関数で、根は [ln 2, ln 2 / a] にある。左端から始めたニュートン法は根を越えないが、a が小さいと遅いので、括りの中点との
/// 二分法も混ぜる。初期値は a が小さいときの近似の根。括りかニュートンの一歩が相対 1e-12 か、100 回で止める
pub(crate) fn ratio_rule_y(a: f64) -> f64 {
    let ln2 = std::f64::consts::LN_2;
    let a = a.clamp(1e-300, 1.0);
    let (mut lo, mut hi) = (ln2, ln2 / a);
    // 初期値: t = e^(−y) と置くと t^a + t = 1。a が小さければ t^a ≈ 1 + a ln t より t ≈ a ln(1/t) で、t ≈ a ln(1/a) から 1 回だけ
    // 代入した値を使う (a が 1 に近ければ ln 2 側に切る)
    let t0 = (a * (1.0 / a).ln()).max(1e-300);
    let t1 = (a * (1.0 / t0).ln()).max(1e-300);
    let mut y = (-t1.min(0.5).ln()).clamp(lo, hi);
    for _ in 0..100 {
        let (ea, e1) = ((-a * y).exp(), (-y).exp());
        let f = ea + e1 - 1.0;
        if f > 0.0 {
            lo = y;
        } else {
            hi = y;
        }
        if hi - lo <= 1e-12 * lo || f == 0.0 {
            break;
        }
        let d = -a * ea - e1;
        let step = f / d;
        // ニュートンの一歩が相対 1e-12 より小さければ根に着いた (片側からしか近づかないので括りは縮まない)
        if step.abs() <= 1e-12 * y {
            y -= step;
            break;
        }
        let yn = y - step;
        // ニュートンの一歩が括りの外なら二分法
        y = if yn > lo && yn < hi { yn } else { 0.5 * (lo + hi) };
    }
    y
}

#[cfg(test)]
mod ratio_rule_tests {
    use super::ratio_rule_y;

    #[test]
    fn ratio_rule_root() {
        // a = 1: e^(−y) = 1/2
        assert!((ratio_rule_y(1.0) - std::f64::consts::LN_2).abs() < 1e-10);
        for &a in &[1e-12, 1e-6, 1e-3, 0.1, 0.37, 0.9] {
            let y = ratio_rule_y(a);
            let f = (-a * y).exp() + (-y).exp() - 1.0;
            assert!(f.abs() < 1e-9, "a {a} y {y} f {f}");
        }
        // 1 回の計算の手間の目安 (cargo test -- --nocapture で表示)
        let t = std::time::Instant::now();
        let mut s = 0.0;
        for k in 0..100_000 {
            s += ratio_rule_y(1e-6 + (k as f64) * 1e-5);
        }
        eprintln!("ratio_rule_y: {:.0} ns per call ({s:.3})", t.elapsed().as_nanos() as f64 / 1e5);
    }
}

#[cfg(test)]
mod hynorm_tests {
    use super::Pseudocost;

    /// 試作 `ENOMOTO_MIP_HYNORM`: 目的を定数倍 (k = 1e-4・1e4) しても、点数の順位 (と値) が変わらない。今の形 (下限 0.1) では k = 1e-4 で変わる
    #[test]
    fn hynorm_score_is_scale_free() {
        let build = |k: f64, norm: &'static str| {
            let mut pc = Pseudocost::new(5);
            pc.norm = norm;
            let gains = [(0, 3.0, 1.0), (1, 0.5, 0.4), (2, 2.0, 2.0), (3, 0.1, 5.0), (4, 1.0, 0.2)];
            for &(j, d, u) in &gains {
                for r in 0..3 {
                    pc.add_observation(j, false, 0.5, k * d * (1.0 + 0.1 * r as f64));
                    pc.add_observation(j, true, 0.5, k * u * (1.0 + 0.2 * r as f64));
                }
            }
            pc.add_cutoff(1, true);
            pc.add_cutoff(3, false);
            pc.add_cutoff(3, true);
            for j in 0..5 {
                pc.add_inference(j, true, (j + 1) as f64);
                pc.add_inference(j, false, (5 - j) as f64);
            }
            pc
        };
        let rank = |pc: &Pseudocost| {
            let sc: Vec<f64> = (0..5).map(|j| pc.hybrid_score(j, 0.3 + 0.1 * j as f64)).collect();
            let mut ix: Vec<usize> = (0..5).collect();
            ix.sort_by(|&a, &b| sc[b].total_cmp(&sc[a]));
            (ix, sc)
        };
        let (r1, s1) = rank(&build(1.0, "pci"));
        for k in [1e-4, 1e4] {
            let (rk, sk) = rank(&build(k, "pci"));
            assert_eq!(r1, rk, "rank changed with scale {k}");
            for (a, b) in s1.iter().zip(&sk) {
                assert!((a - b).abs() <= 1e-9 * a.abs().max(1.0), "score changed with scale {k}: {a} vs {b}");
            }
        }
        // 今の形では、尺度を小さくすると擬似費用の項が下限 0.1 で潰れて点数が変わる (この試作の動機)
        let (_, o1) = rank(&build(1.0, ""));
        let (_, ok) = rank(&build(1e-4, ""));
        assert!(o1.iter().zip(&ok).any(|(a, b)| (a - b).abs() > 1e-6));
    }
}
