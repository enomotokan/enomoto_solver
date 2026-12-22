//! 試作 `ENOMOTO_MIP_PLUNGEDEEP` (既定は切。HEAD5 の依頼・利用者の承認、analysis/plunge_20261222): `ENOMOTO_MIP_DFSBB=2` (HiGHS 型、既定) の
//! 外側の木の潜り方を変える。値の文字 (`l`・`t`・`r` のどれか 1 つ):
//! - `l`: 底まで潜る。潜りの途中ではノード数 (`ENOMOTO_T_MIP_HGS_PLUNGE_NODES`、100) でも深さ (`ENOMOTO_T_MIP_PLUNGE_DEPTH_MAX`、200) でも
//!   止めない。100 は、1 本の潜りが終わった後に兄弟へ戻るか待ち行列へ移るかの判断にだけ使う。HiGHS v1.16.1 の `dive` と同じ形
//!   (HighsSearch.cpp:1790-1805 は葉か刈り込みまで進み、深さの上限はない。`plungeLimit` の 100 は `processWorkerNodes` で潜りの後に
//!   見るだけ、HighsMipSolver.cpp:925-936。analysis/treeinc_20261222/highs_tree.md の 1.1・1.2 節)。1 本の潜りのノード数の上限は HiGHS の
//!   1 スレッドの `nodeLim` と同じ `ENOMOTO_T_MIP_HGS_DIVE_NODES` (10000、HighsMipSolver.cpp:501-503, 853-855) だけ。
//!   子の下界が打ち切り値を超えたら潜らない (今のまま)。
//! - `t`: `l` の上で、1 本の潜りが終わるたびに {兄弟へ続ける, 待ち行列へ移る} をトンプソン抽出で選ぶ (利用者の発案)。100 は使わない。
//!   選ぶのは、今の兄弟の戻りと同じ条件 (下界が打ち切り値未満) を満たす兄弟があるときだけ (なければ待ち行列へ。選んだ回に数えない)。
//! - `r`: `t` と同じ場面で、学ばずに半々で選ぶ (学習の効き目を分ける対照)。
//!
//! 1 本の潜り (以下「1 回」) は、待ち行列から取ったか兄弟へ戻ったノード s から、潜りが終わる (子に潜らない) までのノードの列。腕は s の取り方。
//! 1 回で処理したノードはすべて s の部分木にあり、子に潜り続けるので、閉じるノードは最後の 1 つだけ。
//!
//! `t` の成果 (1 回ごと): 片付いた残りの仕事の量 = 閉じた木の重み + 刈れた待ち行列の重み (どちらも Σ 0.5^深さ。SCIP の木の重みと同じ単位)。
//! - 閉じた木の重み: 最後に閉じたノードの 0.5^深さ (子に潜らずに終わった回だけ) と、1 回の中で待ち行列に積んで、終わりにはもう
//!   刈られていた子の 0.5^深さ の和 (= s の部分木の重みから、積んで残っている子の重みを引いたもの。引き算では深い潜りで桁が落ちて
//!   0 になったので、閉じた分を直接足す)。
//! - 刈れた待ち行列の重み: 1 回の中で打ち切り値が下がったとき (暫定解の改善) に `Solver::prune_queue` で刈った重み。暫定解の値打ちを、
//!   それで片付いた仕事の量として数える (別の重みや決め打ちの値を置かない)。
//! - 手間: 1 回の決定的な手間 ([`crate::ticks::total`] の差。秒は使わない)。
//!
//! 偏り (数えた表は analysis/plunge_20261222/README.md 2 節、r の 13 問 × 120 秒): 生の重み / 手間 は、始めの深さが深さの帯 (8) 1 つ
//! 深くなるごとに 2〜3 桁落ち、始めの深さで桁が決まる (浅いノードを取る待ち行列の腕が深さだけで勝つ)。部分木の中の割合 (閉じた重み /
//! 0.5^d(s)) に直すと桁は消えるが、深いほど大きい傾きが残る問題がある (tr12-30 の待ち行列の腕で深さ 0 → 48 で 5 桁)。一方、多くの問題
//! (rocI-4-11・mcsched・noswot・timtab1・tr12-30・supportcase33 など) では同じ深さの帯に両方の腕の回がある。そこで当たりは、
//! 同じ始めの深さの回どうしで比べる (下)。深さが同じなら生の重みと割合は定数倍しか違わないので、どちらで比べても同じ。
//! `f` を足すと成果を割合の形にする (診断、`tf`。当たりは同じで、数えの表示だけが変わる)。
//!
//! 選び方 (`t`): 既にある [`super::hybrid::thompson_pick`] (Beta(当たり + 1, 外れ + 1)、一様な事前) を使い回す。1 回の当たりは
//! 「その回の成果 / 手間 が、それまでの同じ始めの深さの**もう一方の腕**の回の Σ成果 / Σ手間 を超えた」(機会費用: その場面で移った場合に
//! 期待できる速さとの比べ)。その深さにもう一方の腕の回がまだなければ、当たりも外れも数えない (比べる相手がない。始めのノードを LP の前に
//! 閉じた回も深さが分からないので数えない)。深さの帯の幅のような決め打ちの値は置かない。大きさの違う成果を尺度なしで比べられる。
//! 試しの初版 (同じ深さの両腕を合わせた比と比べる形) では、腕の始めの深さがほとんど重ならない問題で、各腕が自分の過去と比べることになり、
//! ばらつきの小さい腕 (すぐ葉を閉じる兄弟) の当たりが多くなった (tr12-30 で兄弟の当たり 71%・待ち行列 47%、兄弟ばかり選んで下界が悪化)。成果が 0 の続く腕も、事前の幅で時々選ばれる (正規分布で分散を推すと、成果が 0 の腕の
//! 分散が 0 になり、二度と選ばれなかった。試しの初版)。乱数は種 (`MipParams::seed`) から作るこのモジュールだけのもので、ほかの乱数を
//! 動かさない。1 スレッドで同じ種なら結果は決まる。腕の数えは全部の回 (選ばずに待ち行列へ移った回も) を入れる。
//!
//! 暫定解がない間: 同じ式で数える。打ち切り値がなければ刈り込みは起きず、閉じるのは実行不能か整数解の葉だけ。暫定解が初めて出た回には、
//! それで刈れた待ち行列の重みが成果に入る (暫定解を見つける値打ちを、それで片付く仕事として測る)。

use super::hybrid::ArmStats;

/// `ENOMOTO_MIP_PLUNGEDEEP` の型 (`l`・`t`・`r`・`n` = 必要の見込みを掛けた `t`) と、`f` (成果を割合の形に) があるか。なければ `None`
pub(crate) fn mode() -> Option<(char, bool)> {
    static V: std::sync::OnceLock<Option<(char, bool)>> = std::sync::OnceLock::new();
    *V.get_or_init(|| {
        let v = env_str!("ENOMOTO_MIP_PLUNGEDEEP")?.to_ascii_lowercase();
        v.chars().find(|c| matches!(c, 'l' | 't' | 'r' | 'n')).map(|m| (m, v.contains('f')))
    })
}

/// 腕ごとの数え (偏りを見るための生の重み・割合・手間・始めの深さの和)
#[derive(Clone, Copy, Default, Debug)]
pub(crate) struct ArmAcc {
    pub n: f64,
    /// 生の重みの成果の和
    pub raw: f64,
    /// 割合の成果の和
    pub frac: f64,
    /// 手間の和
    pub w: f64,
    /// 始めのノードの深さの和
    pub depth: f64,
    /// 必要の見込み (`n`) の和と、暫定解がなかった回
    pub need: f64,
    pub noinc: f64,
}

/// 1 回の潜りの途中の状態
#[derive(Clone, Debug, Default)]
pub(crate) struct Ep {
    /// 0 = 兄弟へ戻った、1 = 待ち行列から取った
    arm: u8,
    t0: f64,
    pub nodes0: u64,
    depth: Option<usize>,
    /// 最後に処理したノードの深さ
    last: usize,
    /// 1 回の中で待ち行列に積んだ子の (枠, 世代, 深さ)
    pushed: Vec<(usize, u64, usize)>,
    /// 刈れた待ち行列の重み (生) と割合
    pruned_raw: f64,
    pruned_frac: f64,
    /// 子に潜らなかった理由 (0 = なし、1 = ノード数の上限、2 = 深さの上限、3 = 子の下界が打ち切り値超え)
    cut: u8,
    inf0: u64,
    obj0: u64,
    /// 始めのノードの下界
    lb: f64,
    /// Φ の数え: 始めの打ち切り値 (無限なら Φ が決まらない回)、1 回の中の打ち切り値の低下で減った Φ (0.5^深さ と 1 の 2 つの重み)、
    /// 積んだ子の (積んだときの打ち切り値, 積んだときの下界) (`pushed` と同じ並び)
    lim0: f64,
    phi_u: f64,
    phi_u1: f64,
    pushed_at: Vec<(f64, f64)>,
    /// 見込みの重み (残りノード 2^((U − 下界)/δ)) での、1 回の中の打ち切り値の低下で減った分の log2 (δ の倍率 0.5・1・2)。
    /// 回の前からあったノードの分だけ (1 回の中で積んだ子は引く)
    phi_ul: [f64; 3],
}

/// 始めの深さの区切り (偏りの表)。深さ 8 ずつ、最後は 120 以上
const DB: usize = 16;
const DW: usize = 8;

pub(crate) struct Plunge {
    /// `l`・`t`・`r`、数えるだけなら `'-'`
    pub mode: char,
    /// 成果を割合の形にする (`f`)
    frac: bool,
    rng: u64,
    pub cur: Option<Ep>,
    pub arms: [ArmAcc; 2],
    /// Thompson 抽出の当たりの数え ([兄弟, 待ち行列])
    hits: [ArmStats; 2],
    /// 始めの深さごと・腕ごとの成果と手間の和 (当たりの基準)
    tot: Vec<[(f64, f64); 2]>,
    /// 始めの深さの区切りごと・腕ごとの (回数, 生の重み, 割合, 手間)
    by_depth: [[(f64, f64, f64, f64); 2]; DB],
    /// 直前の打ち切り値 (`prune_queue` で下がったときだけ重みを数える)
    pub last_lim: f64,
    /// 終わり方: [ノード数の上限, 深さの上限, 子の下界が打ち切り値超え, 実行不能の葉, 刈り込み (目的の上限), そのほか (整数解など)]
    pub ends: [u64; 6],
    /// 選んだ回 [兄弟, 待ち行列]、兄弟がなく待ち行列へ移った回
    pub choices: [u64; 2],
    pub forced: u64,
    pub open_max: usize,
    /// Φ の段 1 の数え: 始めの深さの帯ごと・腕ごとの [回, 減り, 閉じた, 下界の伸び, 打ち切り値の低下, 手間, 減り (重み 1), 低下のあった回]
    pub phi: [[[f64; 8]; 2]; DB],
    /// Φ が決まらず数えなかった回 (始めに暫定解がない)、打ち切り値の低下の回数
    pub phi_skip: u64,
    pub phi_udrops: u64,
    /// `ENOMOTO_MIP_PLUNGEDEEP_TRACE` があれば 1 回ごとの行をそのファイルに書く
    trace: Option<std::io::BufWriter<std::fs::File>>,
    /// 見込みの重みの δ: 分けたノードの LP 値の、受け継いだ下界からの伸びの和と数 (1 段あたりの下界の伸びの平均)
    pub gain_sum: f64,
    pub gain_n: f64,
}

/// 見込みの重みの δ の倍率 (見積もりのずれが両方の腕に同じだけかかるかを見る)
const PHI_DM: [f64; 3] = [0.5, 1.0, 2.0];

/// log2(2^a + 2^b)
fn lse2(a: f64, b: f64) -> f64 {
    let (hi, lo) = if a >= b { (a, b) } else { (b, a) };
    if hi == f64::NEG_INFINITY { hi } else { hi + (1.0 + (lo - hi).exp2()).log2() }
}

/// log2(2^a − 2^b) (負や 0 なら −∞)
fn lsub2(a: f64, b: f64) -> f64 {
    if b == f64::NEG_INFINITY { return a; }
    if b >= a { return f64::NEG_INFINITY; }
    a + (-(b - a).exp2()).ln_1p() / std::f64::consts::LN_2
}

impl Plunge {
    pub(crate) fn new(mode: char, frac: bool, seed: u64) -> Plunge {
        // 種から作る (0 にならないように定数を混ぜる)。ほかの乱数とは別
        let rng = (seed ^ 0x504C_554E_4745_4450).wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1;
        Plunge {
            mode,
            frac,
            rng,
            cur: None,
            arms: [ArmAcc::default(); 2],
            hits: [ArmStats::default(), ArmStats::default()],
            tot: Vec::new(),
            by_depth: [[(0.0, 0.0, 0.0, 0.0); 2]; DB],
            last_lim: f64::INFINITY,
            ends: [0; 6],
            choices: [0; 2],
            forced: 0,
            open_max: 0,
            phi: [[[0.0; 8]; 2]; DB],
            phi_skip: 0,
            phi_udrops: 0,
            gain_sum: 0.0,
            gain_n: 0.0,
            trace: env_str!("ENOMOTO_MIP_PLUNGEDEEP_TRACE").and_then(|f| std::fs::File::create(f).ok()).map(std::io::BufWriter::new),
        }
    }

    /// 動きを変える型か (`'-'` は数えるだけ)
    pub(crate) fn active(&self) -> bool {
        self.mode != '-'
    }

    fn next_u64(&mut self) -> u64 {
        let mut x = self.rng;
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        self.rng = x;
        x
    }

    /// 1 回の潜りが終わった: 成果を記す。`held(id, gen)` は積んだ子がまだ待ち行列にあるか。`inf`・`obj` は実行不能・目的の上限で閉じた葉の数え
    /// `cutoff` は打ち切り値 (暫定解がなければ無限)、`glb` は大域の下界。
    /// 必要の見込み = (打ち切り値 − 始めのノードの下界) ÷ (打ち切り値 − 大域の下界) を [0, 1] に収めたもの。暫定解がない間は 1。
    /// `n` では閉じた重みにこれを掛ける (刈り込みの重みは暫定解の値打ちなので掛けない)
    pub(crate) fn close(&mut self, lbq: impl Fn(usize, u64) -> Option<f64>, inf: u64, obj: u64, cutoff: f64, glb: f64) {
        let held = |id: usize, g: u64| lbq(id, g).is_some();
        let Some(e) = self.cur.take() else { return };
        let w = (crate::ticks::total() - e.t0).max(0.0);
        self.phi_close(&e, &lbq, cutoff, glb, w);
        let (c, raw, d) = match e.depth {
            Some(d) => {
                let rel = |x: usize| super::half_pow(x.saturating_sub(d).min(2000) as i32);
                let gone: f64 = e.pushed.iter().filter(|&&(id, g, _)| !held(id, g)).map(|&(_, _, cd)| rel(cd)).sum();
                let leaf = if e.cut == 0 { rel(e.last) } else { 0.0 };
                let c = (gone + leaf).min(1.0);
                (c, c * super::half_pow(d.min(2000) as i32), d)
            }
            // 始めのノードを LP の前に閉じた (定義域を積み直して矛盾など)。深さが分からないので生の重みは数えない
            None => (1.0, 0.0, 0),
        };
        let need = if cutoff.is_finite() && e.lb.is_finite() {
            let den = cutoff - glb;
            if den > 1e-9 * cutoff.abs().max(1.0) { ((cutoff - e.lb) / den).clamp(0.0, 1.0) } else { 1.0 }
        } else {
            1.0
        };
        let m = if self.mode == 'n' { need } else { 1.0 };
        let (r_raw, r_frac) = (m * raw + e.pruned_raw, m * c + e.pruned_frac);
        let k = match e.cut {
            1 => 0,
            2 => 1,
            3 => 2,
            _ if inf > e.inf0 => 3,
            _ if obj > e.obj0 => 4,
            _ => 5,
        };
        self.ends[k] += 1;
        let a = e.arm as usize;
        let acc = &mut self.arms[a];
        acc.n += 1.0;
        acc.raw += r_raw;
        acc.frac += r_frac;
        acc.w += w;
        acc.depth += d as f64;
        acc.need += need;
        acc.noinc += f64::from(u8::from(!cutoff.is_finite()));
        let b = &mut self.by_depth[(d / DW).min(DB - 1)][a];
        b.0 += 1.0;
        b.1 += r_raw;
        b.2 += r_frac;
        b.3 += w;
        // 当たり: その回の成果 / 手間 が、それまでの同じ始めの深さのもう一方の腕の比を超えた (相手がまだなければ数えない)。
        // 深さが同じなら生の重みと割合は定数倍しか違わないので、生の重みで比べる
        if e.depth.is_some() {
            if self.tot.len() <= d {
                self.tot.resize(d + 1, [(0.0, 0.0); 2]);
            }
            let o = self.tot[d][1 - a];
            if o.1 > 0.0 && w > 0.0 {
                self.hits[a].record(r_raw / w > o.0 / o.1);
            }
            let t = &mut self.tot[d][a];
            t.0 += r_raw;
            t.1 += w;
        }
    }

    /// Φ の段 1 (数えるだけ): 1 回の Φ = Σ_開いたノード 0.5^深さ × max(0, U − 下界) の減りを、回の中の変化の足し引きで出す。
    /// - 閉じた: 始めのノードの重みのうち、積んで残っている子の重みを除いた分 × 始めの隔たり (U は回の終わりの打ち切り値)。
    /// - 下界の伸び: 積んで残っている子の重み × (始めの隔たり − 子の今の隔たり)。
    /// - 打ち切り値の低下: [`Self::on_udrop`] で足した分から、1 回の中で積んだ子の分を引く (回の前からあったノードと始めのノードの分)。
    /// 重み 1 (ノードの数) でも同じ形で出す (部分木の大きさの見積もりがないので、深さで割り引かない対照)。始めに暫定解がない回は数えない
    fn phi_close(&mut self, e: &Ep, lbq: &impl Fn(usize, u64) -> Option<f64>, cutoff: f64, glb: f64, w: f64) {
        let Some(d) = e.depth else { return };
        if !e.lim0.is_finite() || !cutoff.is_finite() {
            self.phi_skip += 1;
            return;
        }
        let gap = |u: f64, lb: f64| (u - lb).max(0.0);
        let g0 = gap(cutoff, e.lb);
        let (mut hw, mut hr, mut corr, mut corr1) = (0.0, 0.0, 0.0, 0.0);
        for (k, &(id, g, cd)) in e.pushed.iter().enumerate() {
            let rel = super::half_pow(cd.saturating_sub(d).min(2000) as i32);
            if let Some(lb) = lbq(id, g) {
                let gi = gap(cutoff, lb);
                hw += rel;
                hr += rel * (g0 - gi);
            }
            let (l0, lb0) = e.pushed_at[k];
            if l0.is_finite() {
                let x = gap(l0, lb0) - gap(cutoff, lb0);
                corr += super::half_pow(cd.min(2000) as i32) * x;
                corr1 += x;
            }
        }
        let w0 = super::half_pow(d.min(2000) as i32);
        let closed = w0 * g0 * (1.0 - hw).max(0.0);
        let rise = w0 * hr;
        let ud = (e.phi_u - corr).max(0.0);
        // 重み 1: 始めのノード 1 つが、残っている子 (それぞれ重み 1) に置き換わった
        let held1: f64 = e.pushed.iter().filter_map(|&(id, g, _)| lbq(id, g)).map(|lb| gap(cutoff, lb)).sum();
        let red1 = g0 - held1 + (e.phi_u1 - corr1).max(0.0);
        let red = closed + rise + ud;
        let a = e.arm as usize;
        let b = &mut self.phi[(d / DW).min(DB - 1)][a];
        b[0] += 1.0;
        b[1] += red;
        b[2] += closed;
        b[3] += rise;
        b[4] += ud;
        b[5] += w;
        b[6] += red1;
        b[7] += f64::from(u8::from(ud > 0.0));
        // 見込みの重み: 減り = 2^((U0 − 始めの下界)/δ) + 低下の分 − Σ_残っている子 2^((U − 子の下界)/δ)。桁が溢れるので log2 の (足す側, 引く側) で書く
        let dl = self.delta();
        let mut lw = [(f64::NEG_INFINITY, f64::NEG_INFINITY); 3];
        if dl > 0.0 {
            for (k, m) in PHI_DM.iter().enumerate() {
                let dm = dl * m;
                let t = |u: f64, lb: f64| if lb < u { (u - lb) / dm } else { f64::NEG_INFINITY };
                let pos = lse2(t(e.lim0, e.lb), e.phi_ul[k]);
                let neg = e.pushed.iter().filter_map(|&(id, g, _)| lbq(id, g)).fold(f64::NEG_INFINITY, |acc, lb| lse2(acc, t(cutoff, lb)));
                lw[k] = (pos, neg);
            }
        }
        if let Some(t) = self.trace.as_mut() {
            use std::io::Write;
            let _ = write!(t, "{:.0} {} {} {:.0} {:.6e} {:.6e} {:.6e} {:.6e} {:.6e} {:.9e} {:.9e} {:.6e}", crate::ticks::total(), a, d, w, red, closed, rise, ud, red1, cutoff, glb, dl);
            for (p, n) in lw {
                let _ = write!(t, " {p:.6} {n:.6}");
            }
            let _ = writeln!(t);
        }
    }

    /// 潜りの終わりの選ぶ場面: 兄弟へ戻るなら真。`sib_ok` は条件を満たす兄弟があるか、`plunge_nodes` は待ち行列から取ってからのノード数、
    /// `hgs_nodes` は `ENOMOTO_T_MIP_HGS_PLUNGE_NODES`
    pub(crate) fn decide(&mut self, sib_ok: bool, plunge_nodes: u64, hgs_nodes: u64) -> bool {
        if !sib_ok {
            return false;
        }
        match self.mode {
            'r' => self.next_u64() >> 63 == 0,
            't' | 'n' => {
                let mut st = self.next_u64();
                super::hybrid::thompson_pick(&self.hits, &mut st) == 0
            }
            _ => plunge_nodes < hgs_nodes,
        }
    }

    /// 次の 1 回を始める (腕と、選んだ回か)
    pub(crate) fn begin(&mut self, arm: u8, chosen: bool, nodes: u64, inf: u64, obj: u64, open: usize) {
        if chosen {
            self.choices[arm as usize] += 1;
        } else if arm == 1 {
            self.forced += 1;
        }
        self.open_max = self.open_max.max(open);
        self.cur = Some(Ep { arm, t0: crate::ticks::total(), nodes0: nodes, depth: None, last: 0, pushed: Vec::new(), pruned_raw: 0.0, pruned_frac: 0.0, cut: 0, inf0: inf, obj0: obj, lb: f64::NEG_INFINITY, lim0: self.last_lim, phi_u: 0.0, phi_u1: 0.0, pushed_at: Vec::new(), phi_ul: [f64::NEG_INFINITY; 3] });
    }

    /// 処理するノードの深さ (1 回の最初のノードなら始めの深さにもする)
    pub(crate) fn on_node(&mut self, depth: usize, lb: f64) {
        if let Some(e) = self.cur.as_mut() {
            if e.depth.is_none() {
                e.depth = Some(depth);
                e.lb = lb;
            }
            e.last = depth;
        }
    }

    /// 見込みの重みの δ (分けたノードの下界の伸びの平均、まだ数がなければ 0)
    fn delta(&self) -> f64 {
        if self.gain_n > 0.0 { self.gain_sum / self.gain_n } else { 0.0 }
    }

    /// 分けたノードの LP 値が受け継いだ下界から伸びた分 (δ の見本)
    pub(crate) fn on_gain(&mut self, g: f64) {
        if g.is_finite() {
            self.gain_sum += g.max(0.0);
            self.gain_n += 1.0;
        }
    }

    /// 1 回の中で子を待ち行列に積んだ
    pub(crate) fn on_push(&mut self, id: usize, gen: u64, depth: usize, lb: f64) {
        let lim = self.last_lim;
        if let Some(e) = self.cur.as_mut() {
            e.pushed.push((id, gen, depth));
            e.pushed_at.push((lim, lb));
        }
    }

    /// Φ の段 1: 打ち切り値が `old` から `new` に下がった。`queue` は刈る前の待ち行列の (深さ, 下界)。
    /// 1 回の中で積んだ子も含めて足し、回の終わりにその分を引く (積んだときの打ち切り値と下界で)。始めのノードの分も足す
    pub(crate) fn on_udrop(&mut self, old: f64, new: f64, queue: impl Iterator<Item = (usize, f64)>) {
        if !old.is_finite() {
            return;
        }
        if self.cur.is_none() {
            return;
        }
        let dl0 = self.delta();
        let Some(e) = self.cur.as_mut() else { return };
        let gap = |u: f64, lb: f64| (u - lb).max(0.0);
        let (mut a, mut a1) = (0.0, 0.0);
        let mut qlbs = Vec::new();
        for (d, lb) in queue {
            if dl0 > 0.0 {
                qlbs.push(lb);
            }
            let x = gap(old, lb) - gap(new, lb);
            if x > 0.0 {
                a += super::half_pow(d.min(2000) as i32) * x;
                a1 += x;
            }
        }
        if let Some(d) = e.depth {
            let x = gap(old, e.lb) - gap(new, e.lb);
            a += super::half_pow(d.min(2000) as i32) * x;
            a1 += x;
        }
        e.phi_u += a;
        e.phi_u1 += a1;
        self.phi_udrops += 1;
        // 見込みの重み: 待ち行列 (刈る前) のうち old 未満の下界のノードの 2^((old−lb)/δ) − 2^((new−lb)/δ)⁺ の和から、1 回の中で積んで残っている子の分を引く
        let dl = dl0;
        if dl > 0.0 {
            for (k, m) in PHI_DM.iter().enumerate() {
                let dm = dl * m;
                let term = |lb: f64| -> f64 {
                    if lb >= old { return f64::NEG_INFINITY; }
                    let a = (old - lb) / dm;
                    if lb < new { a + (-(-(old - new) / dm).exp2()).ln_1p() / std::f64::consts::LN_2 } else { a }
                };
                let (mut all, mut kid) = (f64::NEG_INFINITY, f64::NEG_INFINITY);
                for &lb in &qlbs {
                    all = lse2(all, term(lb));
                }
                for &(_, lb0) in &e.pushed_at {
                    kid = lse2(kid, term(lb0));
                }
                e.phi_ul[k] = lse2(e.phi_ul[k], lsub2(all, kid));
            }
        }
    }

    /// 子に潜らなかった理由 (1 = ノード数、2 = 深さ、3 = 子の下界)
    pub(crate) fn on_cut(&mut self, why: u8) {
        if let Some(e) = self.cur.as_mut() {
            e.cut = why;
        }
    }

    /// 打ち切り値が下がって待ち行列を刈った (刈る前と後の重み)
    pub(crate) fn on_prune(&mut self, before: f64, after: f64) {
        if let Some(e) = self.cur.as_mut() {
            let d = (before - after).max(0.0);
            e.pruned_raw += d;
            if before > 0.0 {
                e.pruned_frac += (d / before).min(1.0);
            }
        }
    }

    /// 1 回の潜りのノード数 (今の回の始めから)
    pub(crate) fn dive_nodes(&self, nodes: u64) -> u64 {
        self.cur.as_ref().map_or(0, |e| nodes.saturating_sub(e.nodes0))
    }

    /// 終わりの診断の行
    pub(crate) fn report(&mut self) {
        if let Some(t) = self.trace.as_mut() {
            use std::io::Write;
            let _ = t.flush();
        }
        let dives: u64 = self.ends.iter().sum();
        let r = |x: f64, w: f64| if w > 0.0 { x / w } else { 0.0 };
        let f = |a: &ArmAcc, h: &ArmStats| {
            format!("n {} raw/ticks {:.3e} frac/ticks {:.3e} mean depth {:.1} hits {}/{} need {:.3} noinc {}", a.n, r(a.raw, a.w), r(a.frac, a.w), r(a.depth, a.n), h.hits, h.n, r(a.need, a.n), a.noinc)
        };
        eprintln!(
            "MIP: PLUNGEDEEP: mode {}, dives {}, ended by nodes {} depth {} bound {} infeasible leaf {} pruned {} other {}; chosen sibling {} queue {}, no sibling {}; open max {}",
            self.mode, dives, self.ends[0], self.ends[1], self.ends[2], self.ends[3], self.ends[4], self.ends[5], self.choices[0], self.choices[1], self.forced, self.open_max
        );
        eprintln!("MIP: PLUNGEDEEP arms ({}): sibling [{}] queue [{}]", if self.frac { "frac" } else { "raw" }, f(&self.arms[0], &self.hits[0]), f(&self.arms[1], &self.hits[1]));
        let mut s = String::new();
        for (i, b) in self.by_depth.iter().enumerate() {
            if b[0].0 + b[1].0 == 0.0 {
                continue;
            }
            let g = |x: &(f64, f64, f64, f64)| if x.3 > 0.0 { format!("{} {:.2e} {:.2e}", x.0, x.1 / x.3, x.2 / x.3) } else { format!("{} - -", x.0) };
            s += &format!(" [{}+: sib {} | q {}]", i * DW, g(&b[0]), g(&b[1]));
        }
        eprintln!("MIP: PLUNGEDEEP by start depth (n, raw/ticks, frac/ticks):{s}");
        // Φ の段 1: 腕ごとの合計と、始めの深さの帯ごと
        let tot = |a: usize| {
            let mut t = [0.0; 8];
            for b in &self.phi {
                for k in 0..8 {
                    t[k] += b[a][k];
                }
            }
            t
        };
        let fa = |t: [f64; 8]| {
            format!(
                "n {} dPhi/ticks {:.3e} (closed {:.3e} rise {:.3e} udrop {:.3e}) dPhi1/ticks {:.3e} udrop dives {} udrop sum {:.3e}",
                t[0], r(t[1], t[5]), r(t[2], t[5]), r(t[3], t[5]), r(t[4], t[5]), r(t[6], t[5]), t[7], t[4]
            )
        };
        eprintln!("MIP: PLUNGEDEEP phi: skipped (no incumbent) {}, cutoff drops {}; sibling [{}] queue [{}]", self.phi_skip, self.phi_udrops, fa(tot(0)), fa(tot(1)));
        let mut s = String::new();
        for (i, b) in self.phi.iter().enumerate() {
            if b[0][0] + b[1][0] == 0.0 {
                continue;
            }
            let g = |x: &[f64; 8]| if x[5] > 0.0 { format!("{} {:.2e} {:.2e}", x[0], x[1] / x[5], x[6] / x[5]) } else { format!("{} - -", x[0]) };
            s += &format!(" [{}+: sib {} | q {}]", i * DW, g(&b[0]), g(&b[1]));
        }
        eprintln!("MIP: PLUNGEDEEP phi by start depth (n, dPhi/ticks, dPhi1/ticks):{s}");
    }
}
