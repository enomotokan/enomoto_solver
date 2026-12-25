//! 診断 `ENOMOTO_MIP_LRNDIAG` (既定は切、LRNCUT の段 1。親の依頼・利用者の承認、analysis/lrncut_20261210): 根のカット生成のループの周の終わりに、
//! 学んだ不等式がカットになりうるかを数える。解き方は変えない (数えて 1 行出すだけ)。
//!
//! 数えるもの (外側の求解の主のスレッドの根だけ):
//! - (i) 木の衝突の溜め `lit_conflicts` の生きている節 (前処理の LCG・LCGTHREAD・ROOTLCG の取り込みも入る)。印 ([`super::knowscope`] と同じ `u`) で
//!   Global (u が無限)・Below(U) (有限)・印なし (NaN、再スタートの持ち越しなど) に分け、文字が 0-1 列だけか、一般の境界の文字を含むかで分ける。
//!   - 0-1 列だけの節は、行 Σ(x = 0 の文字の列) − Σ(x = 1 の文字の列) ≥ 1 − (x = 1 の数) にして、今の LP 解での違反・効き (違反 / ノルム)・
//!     LP の行との平行度の最大 (|cos|)・非零の数を測る。
//!   - 一般の境界の文字を含む節は行にならないので、「LP 解で全部の文字が成り立つ (LP 解が節の禁じる箱の中)」かだけを数える。
//! - (ii) ROOTLPP の w の証明の行 (H7if、`Σ coefs x ≤ scale·U − base`): [`super::solver::Solver::rlpp_rows_since`] で読めるときだけ。
//!   右辺は読んだときの U (刈りの上限 − 定数項) で作る。U が無限 (暫定解なし) なら数えるだけ。
//!
//! 1 周ごとに `LRNDIAG round r: {...}` (JSON) を標準エラーへ出す。
use super::lp_api::MipLp;
use super::solver::Solver;

/// 診断を使うか
pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LRNDIAG").is_some_and(|v| v != "0" && v != "off"))
}

/// 試作 `ENOMOTO_MIP_LRNCUT` (既定は切、LRNCUT の段 2 (a)): 根のカット生成の周ごとに、学んだ節のうち 0-1 の文字だけのもので今の LP 解を切るものを
/// 行 `Σ(x = 1 の文字) x − Σ(x = 0 の文字) x ≤ (x = 1 の数) − 1` にしてカットの候補に足す (選ぶかは既存のカット選択に任せる)。
/// - Global の節はいつも、Below(u) の節は今の刈りの上限が u 以下 (暫定解などで上限が有限) のときだけ使う。印なし (NaN) は使わない。
/// - 木の問題に対称性の扱いがある求解 ([`super::carry::sym_active`]) では使わない (対称性で除いた解に頼る節がありうるので安全側)。
/// - 安全網: Global の節の行が今の暫定解を破るなら捨てて数える (正しい節なら破らない)。
/// - 値に `s` を含めると (切り分け用、正しさは確かめていない): 対称性の扱いがある求解でも使う。
pub(crate) fn cut_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LRNCUT").is_some_and(|v| v != "0" && v != "off"))
}

fn cut_sym() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LRNCUT").is_some_and(|v| v.contains('s')))
}

/// LRNCUT の候補の印 (`Candidate::sub`、`src` は `SRC_POOL`)
pub(crate) const SUB: u8 = 202;

/// LRNCUT の数え: [Global の候補, Below の候補, 選ばれた, 暫定解を破って捨てた Global]
static CUT_STATS: [std::sync::atomic::AtomicU64; 4] = [const { std::sync::atomic::AtomicU64::new(0) }; 4];

pub(crate) fn note_chosen(k: usize) {
    CUT_STATS[2].fetch_add(k as u64, std::sync::atomic::Ordering::Relaxed);
}

pub(crate) fn stats_line() -> String {
    let g = |i: usize| CUT_STATS[i].load(std::sync::atomic::Ordering::Relaxed);
    format!("offered global {} below {}, chosen {}, global dropped by the incumbent {}", g(0), g(1), g(2), g(3))
}

/// 1 つの種類の数え: [本数, LP 解を切る本数, 効きの和, 平行度の最大の和, 非零の和 (切るものだけ)]
#[derive(Default, Clone, Copy)]
struct Acc {
    n: u64,
    cut: u64,
    eff: f64,
    par: f64,
    nnz: u64,
}

impl Acc {
    fn json(&self) -> String {
        let c = self.cut.max(1) as f64;
        format!("[{}, {}, {:.5}, {:.4}, {:.1}]", self.n, self.cut, self.eff / c, self.par / c, self.nnz as f64 / c)
    }
}

/// LP の行の列ごとの索引 (列 → (行, 係数)) と行のノルム。平行度の最大 |cos| を測る
struct ColIdx {
    cols: Vec<Vec<(u32, f64)>>,
    norms: Vec<f64>,
}

impl ColIdx {
    fn new(rows: &[Vec<(usize, f64)>], n: usize) -> Self {
        let mut cols: Vec<Vec<(u32, f64)>> = vec![Vec::new(); n];
        let mut norms = Vec::with_capacity(rows.len());
        for (i, r) in rows.iter().enumerate() {
            let mut s = 0.0;
            for &(j, a) in r {
                if j < n {
                    cols[j].push((i as u32, a));
                    s += a * a;
                }
            }
            norms.push(s.sqrt());
        }
        ColIdx { cols, norms }
    }

    fn maxpar(&self, coefs: &[(usize, f64)]) -> f64 {
        let mut dot: crate::fixhash::HashMap<u32, f64> = crate::fixhash::HashMap::default();
        let mut cn = 0.0;
        for &(j, a) in coefs {
            cn += a * a;
            if let Some(c) = self.cols.get(j) {
                for &(i, b) in c {
                    *dot.entry(i).or_insert(0.0) += a * b;
                }
            }
        }
        let cn = cn.sqrt();
        dot.iter().map(|(&i, &v)| if self.norms[i as usize] > 0.0 && cn > 0.0 { v.abs() / (self.norms[i as usize] * cn) } else { 0.0 }).fold(0.0f64, f64::max)
    }
}

/// 行 a·x ≤ rhs (`le`) を測る: 違反があれば (効き > 1e-6) 切るものとして足す
fn note_row(acc: &mut Acc, idx: &ColIdx, coefs: &[(usize, f64)], rhs: f64, x: &[f64]) {
    acc.n += 1;
    let ax: f64 = coefs.iter().map(|&(j, a)| a * x.get(j).copied().unwrap_or(0.0)).sum();
    let norm = coefs.iter().map(|&(_, a)| a * a).sum::<f64>().sqrt();
    if norm <= 0.0 {
        return;
    }
    let eff = (ax - rhs) / norm;
    if eff > 1e-6 {
        acc.cut += 1;
        acc.eff += eff;
        acc.par += idx.maxpar(coefs);
        acc.nnz += coefs.len() as u64;
    }
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// LRNCUT の候補 (係数, 右辺, 効き)。LP 解 `x` を切るもの (違反 > 1e-6・効き > 1e-4、LINPRE の候補と同じ判定) だけ
    pub(super) fn lrncut_cands(&self, x: &[f64]) -> Vec<(Vec<(usize, f64)>, f64, f64)> {
        let p = self.p;
        let n = p.n;
        if x.len() < n || (super::carry::sym_active() && !cut_sym()) {
            return Vec::new();
        }
        let pl = self.prune_limit();
        let inc = self.incumbent.as_ref().map(|(_, xi)| xi);
        let mut out = Vec::new();
        for (c, u) in self.lit_conflicts.live_tagged() {
            let c = &c.to_vec();
            let global = u == f64::INFINITY;
            if !global && !(u.is_finite() && pl.is_finite() && pl <= u) {
                continue;
            }
            if env_str!("ENOMOTO_MIP_LRNCUT_DBG").is_some() && c.iter().any(|&(j, upper, v)| j < n && p.is_int[j] && self.dom.global_lo[j] >= 0.0 && self.dom.global_up[j] <= 1.0 && if upper { v < 0.0 } else { v > 1.0 }) {
                eprintln!("LRNCUT dbg: clause with a literal that never holds on a 0-1 column: u {u:.6e} limit {pl:.6e} clause {c:?} bounds (j, p lo, p up, global lo, global up) {:?}", c.iter().map(|&(j, _, _)| (j, p.col_lo[j], p.col_up[j], self.dom.global_lo[j], self.dom.global_up[j])).collect::<Vec<_>>());
            }
            if !c.iter().all(|&(j, upper, v)| j < n && p.is_int[j] && self.dom.global_lo[j] >= 0.0 && self.dom.global_up[j] <= 1.0 && ((upper && (0.0..1.0).contains(&v)) || (!upper && v > 0.0 && v <= 1.0))) {
                continue;
            }
            let mut coefs = Vec::with_capacity(c.len());
            let mut n1 = 0.0;
            for &(j, upper, _) in c {
                if upper {
                    coefs.push((j, -1.0));
                } else {
                    coefs.push((j, 1.0));
                    n1 += 1.0;
                }
            }
            let rhs = n1 - 1.0;
            let act: f64 = coefs.iter().map(|&(j, a)| a * x[j]).sum();
            let eff = (act - rhs) / (coefs.len() as f64).sqrt();
            if !(eff > 1e-4 && act - rhs > 1e-6 * (1.0 + rhs.abs())) {
                continue;
            }
            if global {
                if let Some(xi) = inc {
                    if coefs.iter().map(|&(j, a)| a * xi[j]).sum::<f64>() > rhs + 1e-6 {
                        CUT_STATS[3].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                        continue;
                    }
                }
            }
            CUT_STATS[if global { 0 } else { 1 }].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            if env_str!("ENOMOTO_MIP_LRNCUT_DBG").is_some() {
                eprintln!("LRNCUT dbg: u {u:.6e} limit {pl:.6e} clause {c:?} row {coefs:?} <= {rhs} eff {eff:.4} bounds {:?}", c.iter().map(|&(j, _, _)| (j, p.col_lo[j], p.col_up[j], self.dom.global_lo[j], self.dom.global_up[j])).collect::<Vec<_>>());
            }
            out.push((coefs, rhs, eff));
        }
        out
    }

    /// 根のカット生成の周の終わりに呼ぶ ([`on`] のときだけ。外側の求解の主のスレッド)
    pub(super) fn lrndiag_round(&mut self, round: usize) {
        if !on() || self.params.submip || self.pool_tid != 0 {
            return;
        }
        let p = self.p;
        let n = p.n;
        let x: Vec<f64> = self.lp.col_values();
        if x.len() < n {
            return;
        }
        let mr = self.lp.num_rows();
        let rows: Vec<Vec<(usize, f64)>> = (0..mr).map(|i| self.lp.row(i)).collect();
        let idx = ColIdx::new(&rows, n);
        // (i) 節: 0 = Global、1 = Below、2 = 印なし。0-1 だけの節は行で測り、一般の文字を含む節は箱の中かだけを数える
        let mut bin = [Acc::default(); 3];
        let mut gen = [Acc::default(); 3];
        let tol = 1e-6;
        for (c, u) in self.lit_conflicts.live_tagged() {
            let c = &c.to_vec();
            let k = if u == f64::INFINITY { 0 } else if u.is_finite() { 1 } else { 2 };
            let is_bin = c.iter().all(|&(j, upper, v)| j < n && p.is_int[j] && self.dom.global_lo[j] >= 0.0 && self.dom.global_up[j] <= 1.0 && ((upper && (0.0..1.0).contains(&v)) || (!upper && v > 0.0 && v <= 1.0)));
            if is_bin {
                // Σ(x=0 の文字) − Σ(x=1 の文字) ≥ 1 − n1 を ≤ の形に: −Σ(x=0) + Σ(x=1) ≤ n1 − 1
                let mut coefs = Vec::with_capacity(c.len());
                let mut n1 = 0.0;
                for &(j, upper, _) in c {
                    if upper {
                        coefs.push((j, -1.0));
                    } else {
                        coefs.push((j, 1.0));
                        n1 += 1.0;
                    }
                }
                note_row(&mut bin[k], &idx, &coefs, n1 - 1.0, &x);
            } else {
                gen[k].n += 1;
                let inside = c.iter().all(|&(j, upper, v)| j < n && if upper { x[j] <= v + tol } else { x[j] >= v - tol });
                if inside {
                    gen[k].cut += 1;
                    gen[k].nnz += c.len() as u64;
                }
            }
        }
        // (iii) LRNVB 段 1: 長さ 2 で「0-1 の文字 1 つ + 0-1 でない列の境界の文字 1 つ」の組 (変数上下限 y = v ⇒ x ≤ b' / ≥ b' になる)。
        // [本数, p.implied_bounds に無い (か、より締まる) 新しい物, 根の LP 解で張り付く (余裕 ≤ 1e-6、経路の集約の許容誤差と同じ)] を
        // 印 (Global・Below・印なし) × 列の型 (連続・一般の整数) で数える。大域の境界を締めない物 (b' が境界より緩い) は数えない。
        // 比べに VB_IMPL が足す本数 (implied_bounds のうち VB_IMPL の条件を満たす物、列ごとの上限 8 は掛けない) も出す
        let (glo, gup) = (&self.dom.global_lo, &self.dom.global_up);
        let is01 = |j: usize| j < n && p.is_int[j] && glo[j] >= 0.0 && gup[j] <= 1.0;
        let mut impl_best: crate::fixhash::HashMap<(u32, bool, u32, bool), f64> = crate::fixhash::HashMap::default();
        let mut vbimpl = 0u64;
        for &(y, v, k, upper, b) in &p.implied_bounds {
            let e = impl_best.entry((y, v, k, upper)).or_insert(b);
            *e = if upper { e.min(b) } else { e.max(b) };
            let (yy, kk) = (y as usize, k as usize);
            if kk < n && yy < n && !p.is_int[kk] && p.is_int[yy] && glo[yy] == 0.0 && gup[yy] == 1.0 {
                let bound = if upper { gup[kk] } else { glo[kk] };
                if bound.is_finite() && ((upper && b < bound - 1e-9) || (!upper && b > bound + 1e-9)) {
                    vbimpl += 1;
                }
            }
        }
        let mut vbc = [[0u64; 3]; 3];
        let mut vbi = [[0u64; 3]; 3];
        for (c, u) in self.lit_conflicts.live_tagged() {
            let c = &c.to_vec();
            if c.len() != 2 {
                continue;
            }
            let lit01 = |&(j, upper, v): &(usize, bool, f64)| is01(j) && ((upper && (0.0..1.0).contains(&v)) || (!upper && v > 0.0 && v <= 1.0));
            let (ly, lk) = if lit01(&c[0]) && c[1].0 < n && !is01(c[1].0) {
                (c[0], c[1])
            } else if lit01(&c[1]) && c[0].0 < n && !is01(c[0].0) {
                (c[1], c[0])
            } else {
                continue;
            };
            let (y, vy) = (ly.0, !ly.1);
            let (k, lupper, lb) = lk;
            let int = p.is_int[k];
            // 組 {y = vy, x_k ≤ lb} は y = vy ⇒ x_k > lb (≥ lb、整数なら lb + 1)、{y = vy, x_k ≥ lb} は ⇒ x_k < lb (≤ lb、整数なら lb − 1)
            let upper = !lupper;
            let b = if upper { if int { lb - 1.0 } else { lb } } else if int { lb + 1.0 } else { lb };
            let bound = if upper { gup[k] } else { glo[k] };
            if !bound.is_finite() || (upper && b >= bound - 1e-9) || (!upper && b <= bound + 1e-9) {
                continue;
            }
            let cls = if u == f64::INFINITY { 0 } else if u.is_finite() { 1 } else { 2 };
            let acc = if int { &mut vbi[cls] } else { &mut vbc[cls] };
            acc[0] += 1;
            let new = impl_best.get(&(y as u32, vy, k as u32, upper)).is_none_or(|&bi| if upper { b < bi - 1e-9 } else { b > bi + 1e-9 });
            acc[1] += u64::from(new);
            let (d, e) = if vy { (b - bound, bound) } else { (bound - b, b) };
            let slack = if upper { d * x[y] + e - x[k] } else { x[k] - d * x[y] - e };
            acc[2] += u64::from(slack <= 1e-6);
        }
        // (ii) ROOTLPP の w の証明の行
        let mut w = Acc::default();
        let u = self.prune_limit() - p.offset;
        // 写しの溜めを頭から全部読む (周ごとに今の上限で右辺を作り直す)
        let mut pos = 0usize;
        for r in self.rlpp_rows_since(&mut pos) {
            if u.is_finite() {
                let rhs = super::rcrow::rhs_at(r.scale, r.base, r.int_rhs, u);
                note_row(&mut w, &idx, &r.coefs, rhs, &x);
            } else {
                w.n += 1;
            }
        }
        eprintln!(
            "LRNDIAG round {round}: {{\"lp_rows\": {mr}, \"incumbent\": {}, \"bin\": [{}, {}, {}], \"gen\": [{}, {}, {}], \"wrow\": {}, \"vbc\": {:?}, \"vbi\": {:?}, \"vbimpl\": {}}}",
            u.is_finite(),
            bin[0].json(),
            bin[1].json(),
            bin[2].json(),
            gen[0].json(),
            gen[1].json(),
            gen[2].json(),
            w.json(),
            vbc,
            vbi,
            vbimpl
        );
    }
}
