//! 切除平面の生成 (HiGHS の `HighsCutGeneration` の CMIR 部分を簡略化したもの)。
//!
//! 元になる不等式 `sum_k a_k v_k <= b` (変数 `v_k` は構造変数と行の活動量 = 論理変数) から、
//! 境界の代入 (補変数化) → スケール `delta` の選択 → MIR の丸め、で切除平面を作る (Marchand & Wolsey 2001)。
//!
//! - 整数変数 `v` は LP 値に近い方の境界を基準に `v = l + y` か `v = u - y` (`y >= 0` は整数) に置き換える。
//! - 連続変数も近い方の境界で置き換え、係数が正になった `y` は捨て (`<=` を緩めるだけ)、負なら残す。
//! - MIR: `delta` で割った式 `sum ã_k y_k + sum g_k y_k <= β` (g_k < 0 は連続) に対し、`f0 = frac(β)` として
//!   `sum (floor(ã_k) + max(0, f_k - f0)/(1 - f0)) y_k + sum g_k/(1 - f0) y_k <= floor(β)`。
//! - 最後に `y` を元の変数に戻し、論理変数は行の式 `a_i x` に展開する (呼び出し側)。

/// 診断 `ENOMOTO_MIP_DIAG_MIR2` (既定では使わない)
#[path = "mir2diag.rs"]
pub mod mir2;

/// 切除平面の生成に使う変数の情報。
pub struct CutVars<'a> {
    pub lo: &'a [f64],
    pub up: &'a [f64],
    pub is_int: &'a [bool],
    /// 現在の LP 解での値。
    pub x: &'a [f64],
    /// 連続変数の変数上下限 (なければ空)。
    pub vb: Option<&'a VarBounds>,
    /// 試作 `ENOMOTO_MIP_IMPLINT_TU2` の `a` (src/mip/implint_tu.rs): 連続列 (`is_int` が偽) のうち暗に整数のもの。集約・変数上下限の
    /// 置き換え・flow cover では連続として扱い、[`substitute_with`] で単純な境界で置き換えるときだけ整数の項にする (SCIP の cuts.c と同じ)
    pub imp: Option<&'a [bool]>,
    /// LP の被約費用 (構造の列)。試作 `ENOMOTO_MIP_VBCUT` の表 ([`VarBounds::ext`]) で、余裕が同じ変数上下限の選びにだけ使う
    pub rc: Option<&'a [f64]>,
}

/// 連続変数 `x_k` の変数上下限 `x_k <= d y + e` (VUB) / `x_k >= d y + e` (VLB) (`y` は整数変数)。
/// 2 変数の行から集める。CMIR の置き換えで単純な上下限より近ければこちらを使う (HiGHS の
/// `HighsTransformedLp` と同じ)。
#[derive(Default, Clone)]
pub struct VarBounds {
    pub vub: Vec<Vec<(usize, f64, f64)>>,
    pub vlb: Vec<Vec<(usize, f64, f64)>>,
    /// 試作 `ENOMOTO_MIP_INTVUB`: 一般整数列 `w` の変数上下限 `w <= d z + e` (ivub) / `w >= d z + e` (ivlb) (`z` は 0-1 列)。
    /// `d`・`e` は整数に丸めてある (`w` が整数・`z` が 0/1 なので丸めても妥当) ので、置き換えの余り `s = d z + e - w` も整数。
    /// 既定では空 ([`VarBounds::add_int_vbs`] で入れる)
    pub ivub: Vec<Vec<(usize, f64, f64)>>,
    pub ivlb: Vec<Vec<(usize, f64, f64)>>,
    /// 試作 `ENOMOTO_MIP_VBCUT` (analysis/vubcut_20261230) の材料を足した表 ([`VarBounds::extend_all`])。真なら置き換えで、LP の点が破っている
    /// ものも余裕 0 とみなして使い、余裕が同じなら HiGHS の `getBestVub`・`getBestVlb` の順 ([`vb_better`]) で選び、整数列も HiGHS の条件で置き換える
    pub ext: bool,
    /// 試作 `ENOMOTO_MIP_VBMAT` ([`super::vbmat`]) の表か (既定では偽): LP の点が破っているものも余裕 0 とみなして使い、一般整数列も
    /// HiGHS の条件 ([`intvub_mode`] の 1) で置き換える (余裕が同じものの選びは並びの順で決めてある)
    pub hi: bool,
}

impl VarBounds {
    /// 列を詰めた問題の番号にする ([`super::finaldrop`])。0-1 列を落としたものは外す (列の境界になっている)
    pub(crate) fn renumber(&self, c: &super::finaldrop::Cols) -> Self {
        let f = |v: &[Vec<(usize, f64, f64)>]| -> Vec<Vec<(usize, f64, f64)>> {
            if v.is_empty() {
                return Vec::new();
            }
            c.keep.iter().map(|&j| v[j].iter().filter(|t| c.map[t.0] != usize::MAX).map(|&(z, d, e)| (c.map[z], d, e)).collect()).collect()
        };
        VarBounds { vub: f(&self.vub), vlb: f(&self.vlb), ivub: f(&self.ivub), ivlb: f(&self.ivlb), ext: self.ext, hi: self.hi }
    }
}

thread_local! {
    /// [`intvub_mode`] を決める (単体テストと、試作 `ENOMOTO_MIP_MUSHAGG` の集約行の分離 [`with_intvub_mode`])。既定では `None` (= 0)
    static INTVUB_FORCE: std::cell::Cell<Option<u8>> = const { std::cell::Cell::new(None) };
}

/// `f` の間だけ [`intvub_mode`] を `m` にする (試作 `ENOMOTO_MIP_MUSHAGG`: x0 を消した集約行だけ一般整数列の変数上下限で置き換える)
pub fn with_intvub_mode<R>(m: u8, f: impl FnOnce() -> R) -> R {
    let old = INTVUB_FORCE.with(|c| c.replace(Some(m)));
    let r = f();
    INTVUB_FORCE.with(|c| c.set(old));
    r
}

/// 一般整数列の変数上下限による置き換えの動き方 ([`with_intvub_mode`] で決める。全体で使う試作 `ENOMOTO_MIP_INTVUB` は 2026-11-18 に削除)。
/// 0 = 使わない (既定)、1 = HiGHS と同じ条件 (`HighsTransformedLp`: 一般整数列の LP 値が整数で
/// 単純な上下限の真ん中にあり、変数上下限がちょうど効いているときだけ置き換える)、2 = 緩めた条件 (LP 値が整数でなくてもよく、
/// 変数上下限の余裕が単純な上下限の余裕より小さければ置き換える)、3 = 余りを捨てる向きを優先 (係数が正なら VLB、負なら VUB を、
/// その余裕が単純な上下限の余裕以下なら LP 値が整数でなくても使う。連続列の同点の扱い (`ENOMOTO_MIP_VB_TIE_OLD` でない既定) と同じ考え。
/// 使えなければモード 2 と同じ)
pub fn intvub_mode() -> u8 {
    // 試作 `ENOMOTO_MIP_INTVUB_ALL=<1|2|3>` (既定は切、analysis/highsgap_20261214 の 5 位): 全部の分離で、上の動き方で一般整数列を
    // 変数上下限で置き換える ([`with_intvub_mode`] で決めた所はそちらを使う)。HiGHS は `HighsTransformedLp` でいつも置き換える
    INTVUB_FORCE.with(|c| c.get()).unwrap_or_else(|| env_str!("ENOMOTO_MIP_INTVUB_ALL").and_then(|v| v.parse::<u8>().ok()).filter(|&m| m <= 3).unwrap_or(0))
}

impl VarBounds {
    /// 行 `row_lo <= sum a_j x_j <= row_up` のうち、連続変数 1 つと整数変数 1 つからなるものを集める。
    pub fn from_rows(n: usize, is_int: &[bool], rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64]) -> Self {
        let mut vb = VarBounds { vub: vec![Vec::new(); n], vlb: vec![Vec::new(); n], ..Default::default() };
        for (i, r) in rows.iter().enumerate() {
            if r.len() != 2 {
                continue;
            }
            let ((xk, a), (y, b)) = match (is_int[r[0].0], is_int[r[1].0]) {
                (false, true) => (r[0], r[1]),
                (true, false) => (r[1], r[0]),
                _ => continue,
            };
            if a.abs() < 1e-9 || b.abs() < 1e-9 {
                continue;
            }
            // a x + b y <= up  /  a x + b y >= lo
            for (rhs, le) in [(row_up[i], true), (row_lo[i], false)] {
                if !rhs.is_finite() {
                    continue;
                }
                let (d, e) = (-b / a, rhs / a);
                // a > 0 かつ <= なら上限、a < 0 なら向きが反転
                let upper = le == (a > 0.0);
                let list = if upper { &mut vb.vub[xk] } else { &mut vb.vlb[xk] };
                if list.len() < 4 {
                    list.push((y, d, e));
                }
            }
        }
        vb
    }

    /// 試作 `ENOMOTO_MIP_VB_ROWIMPL` (既定では使わない、analysis/treebound_20261201 §7): 行 1 本ずつから、0-1 列 y を 0・1 に置いたときの
    /// 連続列 k の含意の境界を、変数上下限として足す。HiGHS が前処理で `HighsImplications` に入れるもの (`HPresolve::extractVarBounds`:
    /// 0-1 列が 1 本の行、境界の無限の列は k だけ許す。`HighsCliqueTable::extractCliques`: 0-1 列が何本でもよく、境界の無限の列なし) を
    /// 合わせた式: 行の片側 `sum v_j x_j <= R` で、k と y を除く列の最小の活動量 M が有限なら `v_k x_k <= R - M - v_y y`。
    /// y = 0・1 の境界をそれぞれ列の境界と比べて締まるほうを取り (`b0`・`b1`)、`x_k <= b0 + (b1 - b0) y` (下限も同じ形)。
    /// どちらかの値で列の境界より `FEASTOL` を超えて締まるときだけ足す。同じ (k, y) の組は 1 本だけ持ち、締まるほうに入れ替える
    /// (HiGHS の `addVUB`・`addVLB` と同じ)。数の上限も HiGHS と同じ (`5000000 + 10 n`、`HighsImplications::calcMaxVarBounds`)。
    /// `lo`・`up` は今の大域的な境界 (これで作る変数上下限は、境界が締まっても正しいまま)。足した数を返す
    pub fn add_row_implied(&mut self, is_int: &[bool], lo: &[f64], up: &[f64], rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64]) -> usize {
        const TOL: f64 = 1e-6;
        let n = is_int.len().min(lo.len()).min(self.vub.len());
        let cap = 5_000_000usize + 10 * n;
        let mut total: usize = self.vub.iter().chain(self.vlb.iter()).map(|l| l.len()).sum();
        let is_bin = |j: usize| is_int[j] && lo[j] == 0.0 && up[j] == 1.0;
        let mut added = 0usize;
        let mut minterm: Vec<f64> = Vec::new();
        // (列, 0-1 列, 上側か) → 並びの中の最初の位置 (並びが長いと 1 本ずつ探すのが重い。turia で 10 秒)
        let mut at: crate::fixhash::HashMap<(u32, u32, bool), u32> = Default::default();
        for (l, upper) in [(&self.vub, true), (&self.vlb, false)] {
            for (k, q) in l.iter().enumerate() {
                for (i, t) in q.iter().enumerate() {
                    at.entry((k as u32, t.0 as u32, upper)).or_insert(i as u32);
                }
            }
        }
        for (i, r) in rows.iter().enumerate() {
            if r.len() < 2 || r.iter().any(|&(j, _)| j >= n) || !r.iter().any(|&(j, _)| is_bin(j)) || !r.iter().any(|&(j, _)| !is_int[j] && lo[j] < up[j]) {
                continue;
            }
            for (side, dir) in [(row_up[i], 1.0f64), (row_lo[i], -1.0f64)] {
                if !side.is_finite() {
                    continue;
                }
                let big_r = dir * side;
                // 各項の最小 (v_j > 0 なら v_j l_j、v_j < 0 なら v_j u_j)。無限は数える
                minterm.clear();
                let (mut fin, mut ninf, mut inf_at) = (0.0f64, 0usize, usize::MAX);
                for (q, &(j, a)) in r.iter().enumerate() {
                    let v = dir * a;
                    let t = if v > 0.0 { v * lo[j] } else if v < 0.0 { v * up[j] } else { 0.0 };
                    if t.is_finite() {
                        fin += t;
                    } else {
                        ninf += 1;
                        inf_at = q;
                    }
                    minterm.push(t);
                }
                if ninf >= 2 {
                    continue;
                }
                for (qy, &(y, ay)) in r.iter().enumerate() {
                    if !is_bin(y) {
                        continue;
                    }
                    let vy = dir * ay;
                    for (qk, &(k, ak)) in r.iter().enumerate() {
                        if qk == qy || is_int[k] || lo[k] == up[k] {
                            continue;
                        }
                        if ninf == 1 && inf_at != qk {
                            continue;
                        }
                        let vk = dir * ak;
                        if vk.abs() < 1e-12 {
                            continue;
                        }
                        let mut m = fin - minterm[qy];
                        if minterm[qk].is_finite() {
                            m -= minterm[qk];
                        }
                        let rest = big_r - m;
                        let (b0, b1) = (rest / vk, (rest - vy) / vk);
                        let upper = vk > 0.0;
                        let (b0, b1) = if upper { (b0.min(up[k]), b1.min(up[k])) } else { (b0.max(lo[k]), b1.max(lo[k])) };
                        if !b0.is_finite() || !b1.is_finite() {
                            continue;
                        }
                        let useful = if upper { b0.min(b1) < up[k] - TOL } else { b0.max(b1) > lo[k] + TOL };
                        if !useful || (b1 - b0).abs() <= TOL {
                            continue;
                        }
                        let t = (y, b1 - b0, b0);
                        let list = if upper { &mut self.vub[k] } else { &mut self.vlb[k] };
                        if let Some(&q) = at.get(&(k as u32, y as u32, upper)) {
                            let o = &mut list[q as usize];
                            // 締まるほう: 上限なら y = 0・1 の値の小さいほうの和、下限なら大きいほうの和で比べる
                            let (ov, nv) = (o.2 + o.2 + o.1, b0 + b1);
                            if (upper && nv < ov - TOL) || (!upper && nv > ov + TOL) {
                                *o = t;
                            }
                        } else if total < cap {
                            at.insert((k as u32, y as u32, upper), list.len() as u32);
                            list.push(t);
                            total += 1;
                            added += 1;
                        }
                    }
                }
            }
        }
        added
    }

    /// 試作 `ENOMOTO_MIP_INTVUB`: 一般整数列 `w` (上下限の幅 > 1.5) と 0-1 列 `z` の 2 項の行 `row_lo <= a w + b z <= row_up` から
    /// `w <= d z + e` / `w >= d z + e` を集める (係数の符号・等式は行の両側を見て扱う)。`implied` があれば、プロービングの含意
    /// `z = v ⇒ w <= b` (または `>= b`) も同じ形にして入れる (HiGHS の `HighsImplications::addVUB`/`addVLB` と同じ式)。
    /// `lo`・`up` は今の大域的な境界 (`w` の境界で切り詰め、意味のないものは捨てる)
    #[allow(clippy::too_many_arguments)]
    pub fn add_int_vbs(&mut self, is_int: &[bool], lo: &[f64], up: &[f64], rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], implied: &[(u32, bool, u32, bool, f64)]) {
        let n = is_int.len().min(lo.len());
        self.ivub = vec![Vec::new(); n];
        self.ivlb = vec![Vec::new(); n];
        let is_bin = |j: usize| is_int[j] && lo[j] == 0.0 && up[j] == 1.0;
        let is_gen = |j: usize| is_int[j] && up[j] - lo[j] > 1.5;
        for (i, r) in rows.iter().enumerate() {
            if r.len() != 2 || r[0].0 >= n || r[1].0 >= n {
                continue;
            }
            let ((w, a), (z, b)) = if is_gen(r[0].0) && is_bin(r[1].0) {
                (r[0], r[1])
            } else if is_gen(r[1].0) && is_bin(r[0].0) {
                (r[1], r[0])
            } else {
                continue;
            };
            if a.abs() < 1e-9 || b.abs() < 1e-9 {
                continue;
            }
            for (rhs, le) in [(row_up[i], true), (row_lo[i], false)] {
                if !rhs.is_finite() {
                    continue;
                }
                // a w + b z <= rhs: w <= (rhs - b z) / a (a > 0)。a < 0 なら下限
                let (d, e) = (-b / a, rhs / a);
                self.push_ivb(w, z, le == (a > 0.0), e, d + e, lo[w], up[w]);
            }
        }
        for &(z, v, w, upper, bv) in implied {
            let (z, w) = (z as usize, w as usize);
            if z >= n || w >= n || !is_bin(z) || !is_gen(w) {
                continue;
            }
            // z = v ⇒ w <= bv (upper) / w >= bv。z = 1 - v のときは w の今の境界
            let other = if upper { up[w] } else { lo[w] };
            if !other.is_finite() {
                continue;
            }
            let (v0, v1) = if v { (other, bv) } else { (bv, other) };
            self.push_ivb(w, z, upper, v0, v1, lo[w], up[w]);
        }
        // 1 本もなければ表を空にして、置き換えの判定 (`substitute_finish` の整数列ごとのループ) を通らないようにする
        if self.ivub.iter().all(|v| v.is_empty()) && self.ivlb.iter().all(|v| v.is_empty()) {
            self.ivub.clear();
            self.ivlb.clear();
        }
    }

    /// 試作 `ENOMOTO_MIP_VBCUT` の材料を全部足す: 行 1 本からの含意 ([`Self::add_row_implied`])、プロービングの含意 (連続列)、一般の整数列
    /// ([`Self::add_int_vbs`])。足した後、同じ (列, 0-1 列) の組で 0 と 1 の両端とも他より緩いか同じものを除く。
    /// 返り値は [行から足した数, プロービングから足した数, 整数列の数, 支配で除いた数]
    #[allow(clippy::too_many_arguments)]
    pub fn extend_all(&mut self, is_int: &[bool], cut_int: &[bool], lo: &[f64], up: &[f64], rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], implied: &[(u32, bool, u32, bool, f64)]) -> [usize; 4] {
        let n = is_int.len();
        let is_bin = |j: usize| is_int[j] && lo[j] == 0.0 && up[j] == 1.0;
        let nr = self.add_row_implied(is_int, lo, up, rows, row_lo, row_up);
        let mut np = 0usize;
        for &(y, v, k, upper, b) in implied {
            let (y, k) = (y as usize, k as usize);
            if k >= n || y >= n || is_int[k] || !is_bin(y) {
                continue;
            }
            let bound = if upper { up[k] } else { lo[k] };
            if !bound.is_finite() || (upper && b >= bound - 1e-9) || (!upper && b <= bound + 1e-9) {
                continue;
            }
            let (d, e) = if v { (b - bound, bound) } else { (bound - b, b) };
            (if upper { &mut self.vub[k] } else { &mut self.vlb[k] }).push((y, d, e));
            np += 1;
        }
        self.add_int_vbs(cut_int, lo, up, rows, row_lo, row_up, implied);
        let ni = self.ivub.iter().chain(&self.ivlb).map(|v| v.len()).sum::<usize>();
        let mut nd = 0usize;
        for (l, g) in [(&mut self.vub, 1.0f64), (&mut self.vlb, -1.0)] {
            for q in l.iter_mut().filter(|q| q.len() > 1) {
                let n0 = q.len();
                // 0-1 列の番号の順に集めてから組の中だけを比べる (元の並びは保つ)
                let mut ord: Vec<usize> = (0..n0).collect();
                ord.sort_by_key(|&i| (q[i].0, i));
                let mut keep = vec![true; n0];
                let mut s = 0;
                while s < n0 {
                    let y = q[ord[s]].0;
                    let e = s + ord[s..].iter().take_while(|&&i| q[i].0 == y).count();
                    if is_bin(y) {
                        // a が b を支配する (両端とも同じか締まっている)
                        let dom = |a: &(usize, f64, f64), b: &(usize, f64, f64)| g * a.2 <= g * b.2 + 1e-9 && g * (a.1 + a.2) <= g * (b.1 + b.2) + 1e-9;
                        for i in s..e {
                            let b = ord[i];
                            keep[b] = !(s..e).any(|j| j != i && keep[ord[j]] && dom(&q[ord[j]], &q[b]));
                        }
                    }
                    s = e;
                }
                let mut i = 0;
                q.retain(|_| {
                    i += 1;
                    keep[i - 1]
                });
                nd += n0 - q.len();
            }
        }
        self.ext = true;
        [nr, np, ni, nd]
    }

    /// `w <= (z = 0 で v0、z = 1 で v1)` (`upper`) または `w >=` を整数に丸め、`w` の境界で切り詰めて入れる。同じ `z` の重複は強い方を残す
    #[allow(clippy::too_many_arguments)]
    fn push_ivb(&mut self, w: usize, z: usize, upper: bool, v0: f64, v1: f64, lw: f64, uw: f64) {
        const T: f64 = 1e-6;
        if !v0.is_finite() || !v1.is_finite() {
            return;
        }
        let (v0, v1) = if upper { ((v0 + T).floor().min(uw), (v1 + T).floor().min(uw)) } else { ((v0 - T).ceil().max(lw), (v1 - T).ceil().max(lw)) };
        // 単純な上下限と同じ (z によらない) なら使わない
        if v0 == v1 {
            return;
        }
        let (d, e) = (v1 - v0, v0);
        let list = if upper { &mut self.ivub[w] } else { &mut self.ivlb[w] };
        if let Some(p) = list.iter().position(|&(y, _, _)| y == z) {
            let (_, d0, e0) = list[p];
            // 両方の値で強い方 (上限なら小さい方) をとる (z ごとに 0/1 の値を比べる)
            let (o0, o1) = (e0, d0 + e0);
            let (n0, n1) = if upper { (o0.min(v0), o1.min(v1)) } else { (o0.max(v0), o1.max(v1)) };
            list[p] = (z, n1 - n0, n0);
            return;
        }
        if list.len() < 8 {
            list.push((z, d, e));
        }
    }
}

/// 診断 (`ENOMOTO_MIP_INTVUB_DUMP`): 1 本の行の置き換え後の項と、CMIR の結果 (違反量・効き目) を文字列にする
pub fn intvub_debug_row(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> String {
    let mut o = String::new();
    use std::fmt::Write;
    let _ = write!(o, "row rhs {rhs}:");
    // 構造の列 (変数上下限の表の長さ未満) だけ表示し、行の論理変数は数だけ
    let ncol = vars.vb.map_or(usize::MAX, |v| v.vub.len());
    for &(k, a) in base.iter().filter(|&&(k, _)| k < ncol).take(80) {
        let _ = write!(o, " {a:+.3}*x{k}[{:.3}]", vars.x[k]);
    }
    let _ = write!(o, " (+{} row slacks)", base.iter().filter(|&&(k, _)| k >= ncol).count());
    let Some((terms, beta)) = substitute(vars, base, rhs) else {
        return o + " | substitute None";
    };
    let _ = write!(o, "\n   beta {beta:.4}:");
    for t in terms.iter().filter(|t| t.k < ncol || t.int).take(80) {
        let sub = match t.sub {
            Sub::Simple => String::new(),
            Sub::Vub(z, d, e) => format!(" vub z{z}[{:.3}] {d} {e}", vars.x[z]),
            Sub::Vlb(z, d, e) => format!(" vlb z{z}[{:.3}] {d} {e}", vars.x[z]),
            Sub::Cong(r, g, lz, uz) => format!(" cong {r} {g} {lz} {uz}"),
            Sub::Clq(id) => format!(" clq {id}"),
        };
        let _ = write!(o, " ({}{} {:+.3} y={:.3} u={}{})", if t.int { "i" } else { "c" }, t.k, t.a, t.yv, t.yu, sub);
    }
    match cmir_terms(vars, terms, beta) {
        Some(c) => {
            let act: f64 = c.coefs.iter().map(|&(k, v)| v * vars.x[k]).sum();
            let nrm: f64 = c.coefs.iter().map(|&(_, v)| v * v).sum::<f64>().sqrt();
            let _ = write!(o, "\n   cmir viol {:.4} eff {:.4} nnz {}", act - c.rhs, (act - c.rhs) / nrm.max(1e-12), c.coefs.len());
        }
        None => o.push_str("\n   cmir None"),
    }
    o
}

/// 連続変数の項の置き換え方。
#[derive(Clone, Copy, PartialEq, Debug)]
enum Sub {
    /// 単純な上下限 (`comp` で向き)。
    Simple,
    /// `x = d y + e - s` (VUB)。項の変数は `s`。
    Vub(usize, f64, f64),
    /// `x = d y + e + s` (VLB)。項の変数は `s`。
    Vlb(usize, f64, f64),
    /// 試作 `ENOMOTO_MIP_HNFCUT`: 整数列の合同式 `x = r + g z` (`r`, `g`, `lz`, `uz`)。項の変数は `z - lz` (`comp` なら `uz - z`)
    Cong(f64, f64, f64, f64),
    /// 試作 `ENOMOTO_MIP_CMIRCLQ`: クリーク C (文字の並び、[`CLQ_TAB`] の番号) の余り `s = 1 − Σ_{ℓ∈C} val(ℓ)` (0-1 の整数)。項の変数は `s`
    Clq(u32),
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_CMIRCLQ`: 置き換えに使ったクリークの文字の並び ([`Sub::Clq`] の番号で引く)。カットを元の変数に戻すまで要るので、
    /// 置き換えの始めに長さが大きくなっていたら空にする (1 回の置き換えとカット作りは同じスレッドで続けて終わる)
    static CLQ_TAB: std::cell::RefCell<Vec<Vec<u32>>> = const { std::cell::RefCell::new(Vec::new()) };
    /// 試験用: [`cmirclq_on`] を環境変数なしで真にする
    static CMIRCLQ_FORCE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `ENOMOTO_MIP_CMIRCLQ` (試作、既定は切。analysis/cutclq_20261209 の 7 節): c-MIR の境界の置き換えで、0-1 列 x_k を境界で補変数化する前に、
/// クリークの表 ([`super::cutclq::current`]、CUTCLQ と同じ表・同じ条件) から、x_k の文字 ℓ を含むクリーク C を LP 値の大きい順に貪欲に作り、
/// その余り s = 1 − Σ_C val(ℓ) が境界までの距離 (min(x_k, 1 − x_k)) より小さければ val(ℓ) = 1 − Σ_{C∖ℓ} val − s で置き換える
/// (連続列の変数上下限の置き換えを、0-1 列のクリークに広げたもの。どちらを使うかは LP 解での余りの小ささで決める。新しい閾値なし)
pub(crate) fn cmirclq_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_CMIRCLQ").is_some_and(|v| v != "0" && v != "off") && !super::learn2('t') && !super::learn2('r'))
}

/// `ENOMOTO_MIP_CMIRCLQ` の数え (全スレッド): [0] 見た 0-1 の項、[1] クリークで置き換えた項、[2] 置き換えたクリークの文字の数の合計、[3] 隣を引いた数
pub static CMIRCLQ_STATS: [std::sync::atomic::AtomicU64; 4] = [const { std::sync::atomic::AtomicU64::new(0) }; 4];

/// 生成した切除平面 `sum coef_k v_k <= rhs` と、その効き目 (違反量 / 係数のノルム)。
#[derive(Clone)]
pub struct RawCut {
    pub coefs: Vec<(usize, f64)>,
    pub rhs: f64,
    /// カットの種類 ([`gen_kind`]、[`generate_cuts`] が付ける。ほかは 0)。試作 `ENOMOTO_MIP_GEN_TYPE` の種類ごとの残し方に使う
    pub kind: u8,
}

/// 連続変数の置き換えで、単純な上下限と変数上下限の余裕を同点とみなす幅 (HiGHS の feastol)。
const VB_TIE_TOL: f64 = 1e-6;

/// 診断 `ENOMOTO_MIP_PATHCMP` の腕 124・125 の間だけ真 (普段は偽): 持ち上げつきの被覆 ([`lifted_cover_terms`]) をどの呼び出しでも試す
/// (HiGHS の `HighsCutGeneration::tryGenerateCut` と同じ)
pub static LCOVER_ALL: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// 診断 `ENOMOTO_MIP_PATHCMP` の腕の間だけ真 (普段は偽): [`substitute_with`] で、LP の点が破っている変数上下限も余裕 0 とみなして使う
/// (HiGHS の `HighsImplications::getBestVub`・`getBestVlb` の `max(0, ...)` と同じ)。偽なら捨てる
pub static VB_VIOL: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

/// 余裕が同じ変数上下限 `a`・`b` (列, d, e) のうち `a` が良いか (試作 `ENOMOTO_MIP_VBCUT`)。HiGHS (MIT) の `HighsImplications::getBestVub`・
/// `getBestVlb` の比べの一部: 最小値 (下限なら最大値) が締まっている方、それも同じなら 0-1 列の被約費用 ÷ d の大きい方 (下限なら小さい方)
fn vb_better(rc: Option<&[f64]>, upper: bool, a: (usize, f64, f64), b: (usize, f64, f64)) -> bool {
    const FT: f64 = 1e-6;
    let g = if upper { 1.0 } else { -1.0 };
    let m = |t: (usize, f64, f64)| (g * t.2).min(g * (t.1 + t.2));
    let (ma, mb) = (m(a), m(b));
    if (ma - mb).abs() > FT {
        return ma < mb;
    }
    let r = |t: (usize, f64, f64)| g * rc.and_then(|v| v.get(t.0)).copied().unwrap_or(0.0) / t.1;
    r(a) > r(b) + FT
}

/// 同点のとき項が消える方の変数上下限を選ぶのをやめる (`ENOMOTO_MIP_VB_TIE_OLD`、比較用)。
fn vb_tie_old() -> bool {
    env_str!("ENOMOTO_MIP_VB_TIE_OLD").is_some()
}

/// `ENOMOTO_MIP_VB_RELAX` (2026-12-03 から既定 `1`、`0`・`off` で前の形。analysis/treebound_20261201 §7・candabl_20261202): 連続列を単純な境界で置き換えると項が捨てられる向きなら、
/// その側の変数上下限で置き換える (HiGHS と同じ)。[`substitute_with`] で使う
fn vb_relax() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| env_def!("ENOMOTO_MIP_VB_RELAX", "1").is_some())
}

const MIN_FRAC: f64 = 0.005;

/// `ENOMOTO_MIP_CMIRGEN` (analysis/cmirgen_20261122): CMIR の δ の選び方を SCIP 10.0 の `SCIPcutGenerationHeuristicCMIR` (cuts.c) と
/// 並べて見つけた違いを切り替える。値の文字で選ぶ。**未設定なら `u` (2026-11-22 から既定、利用者の判断)、`=0` で以前の既定 (上限 0.995)**。
/// - `u` (既定): f0 (右辺 / δ の小数部) の決め打ちの上限 (0.995) を外す ([`max_frac`])。9 問・種 1〜3 で 0.985 倍 (95% [0.903, 1.074])、
///   `f` との比 1.002 (`f` は P 58 問 × 種 1〜3 で 1.004 [0.973, 1.035]、解けた 138 / 138)。上限を外して作るカットで `finish_cut` の係数の幅 (1e6)
///   で外れたものは 9 問で 0
/// - `f` (試作): 上限を SCIP の maxfrac 0.999 にする (下限は今の 0.005 のまま)。係数 212・右辺 −1 の行 (mc11) は δ = 212 で f0 = 0.9953 になり、
///   以前は捨てていたが、δ = 106 のカット (効き目 0.240) より強い (0.445)
/// - `d` (試作): δ の候補を SCIP と同じにする: 境界の内側にある整数の項の係数をすべて (境界からの距離の大きい順)、係数を全部整数にする倍率 s
///   からの 1/s と 1/(s ⌊maxfrac / f⌋)、係数の最大 + 1、1。1/2・1/4・1/8 は最良の δ だけ (9 問で 1.084、nw04 が 1.69 倍遅く閉じた)
///
/// 明示した値 (`f`・`d` など) は書いた文字だけが効く (`u` を含めなければ上限は 0.995 か `f` の 0.999)
fn cmirgen(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_CMIRGEN") {
        None => "u".to_string(),
        Some("0") => String::new(),
        Some(v) => v.to_string(),
    })
    .contains(c)
}

/// 試作 `ENOMOTO_MIP_INTBIN` (既定は切、analysis/reform_20261229/5_intbin): 範囲の狭い整数列 y を値ごとの 0-1 列に書いて (y = Σ k z_k、Σ z_k <= 1)
/// c-MIR を作り、z を消して元の列に戻す。`1` = 元の空間の c-MIR と効き目の良い方、`b` = 両方を候補にする
pub(crate) fn intbin_on(c: char) -> bool {
    env_str!("ENOMOTO_MIP_INTBIN").is_some_and(|v| v.contains(c) || (c == '1' && v.contains('b')))
}

/// [`intbin_on`] の診断 (`ENOMOTO_MIP_LOG` で最後に出す): 当てはまる項のある行, カットができた行, 元の c-MIR より良かった行, 元の c-MIR がなかった行, 値を評価した数
pub static INTBIN_STATS: [std::sync::atomic::AtomicU64; 5] = [const { std::sync::atomic::AtomicU64::new(0) }; 5];

/// MIR の関数 φ(t) = ⌊t⌋ + max(0, frac(t) − f0) / (1 − f0) (連続で、傾きは 0 か 1 / (1 − f0))
fn mir_phi(t: f64, f0: f64) -> f64 {
    let fl = t.floor();
    fl + (t - fl - f0).max(0.0) / (1.0 - f0)
}

/// 値ごとの係数 G(k) = φ(at k) (k = 0..=w) を下から支える直線 α y + β のうち、`y` での値がいちばん大きいもの (下側の凸包の、`y` を含む辺)。
/// β は全部の k で G(k) >= α k + β になるように計り直す
fn intbin_line(at: f64, f0: f64, w: usize, y: f64, hull: &mut Vec<(f64, f64)>) -> (f64, f64) {
    hull.clear();
    for k in 0..=w {
        let p = (k as f64, mir_phi(at * k as f64, f0));
        while let [.., a, b] = hull[..] {
            if (b.1 - a.1) * (p.0 - a.0) >= (p.1 - a.1) * (b.0 - a.0) {
                hull.pop();
            } else {
                break;
            }
        }
        hull.push(p);
    }
    let i = hull.partition_point(|p| p.0 <= y).clamp(1, hull.len() - 1);
    let (a, b) = (hull[i - 1], hull[i]);
    let al = (b.1 - a.1) / (b.0 - a.0);
    (al, (0..=w).map(|k| mir_phi(at * k as f64, f0) - al * k as f64).fold(f64::INFINITY, f64::min))
}

/// 値ごとに分ける項か (単純な境界で置き換えた、有限の幅 2 以上の整数列)
fn intbin_term(t: &Term) -> bool {
    t.int && t.sub == Sub::Simple && t.yu >= 1.5 && t.yu <= MAX_SCALE
}

/// δ での z の空間の MIR を元の列に戻した係数 (`c` に項ごとの係数) と右辺・効き目。`all` でなければ LP 値が 0 の項は φ(a) のまま
/// (効き目の比べ用)、`all` なら LP 値が 0 の項も傾きを上げる (切る量は変わらず、カットは強くなる)。切らなければ `None`
fn intbin_eval(terms: &[Term], beta: f64, delta: f64, all: bool, c: &mut Vec<f64>, hull: &mut Vec<(f64, f64)>, work: &mut u64) -> Option<(f64, f64)> {
    let b = beta / delta;
    let f0 = b - b.floor();
    if !f0_ok(f0, delta) || b.abs() > MAX_SCALE {
        return None;
    }
    c.clear();
    let (mut r, mut act, mut norm) = (b.floor(), 0.0, 0.0);
    *work += terms.len() as u64;
    for t in terms {
        let at = t.a / delta;
        let cj = if !t.int {
            at / (1.0 - f0)
        } else if intbin_term(t) && (all || t.yv > 1e-9) {
            let w = t.yu.round() as usize;
            *work += 2 * w as u64;
            let (al, be) = intbin_line(at, f0, w, t.yv, hull);
            r -= be;
            al
        } else {
            mir_phi(at, f0)
        };
        act += cj * t.yv;
        norm += cj * cj;
        c.push(cj);
    }
    let viol = act - r;
    (viol > 1e-6 && norm > 0.0).then(|| (r, viol / norm.sqrt()))
}

/// 値ごとの 0-1 列の空間の c-MIR ([`intbin_on`])。δ の候補は z の係数 |a| k (k は LP 値をはさむ 2 つの値) と、既存の c-MIR と同じ |a|、
/// 最良のものの 1/2・1/4・1/8。項の向きの反転も既存と同じ手順で試す
///
/// 正しさ: y = k は z_k = 1 と同じなので、行 Σ a_j y_j <= b は z で Σ_j Σ_k (a_j k) z_jk <= b。その MIR は Σ_j Σ_k φ(a_j k / δ) z_jk <= ⌊b / δ⌋。
/// 整数の点では左辺の項 j は G_j(y_j) = φ(a_j y_j / δ) で、α_j k + β_j <= G_j(k) が全部の k で成り立つので、Σ α_j y_j <= ⌊b / δ⌋ − Σ β_j
fn intbin_cmir(vars: &CutVars, mut terms: Vec<Term>, mut beta: f64) -> Option<RawCut> {
    use std::sync::atomic::Ordering::Relaxed;
    if !terms.iter().any(|t| intbin_term(t) && t.yv > 1e-6) {
        return None;
    }
    INTBIN_STATS[0].fetch_add(1, Relaxed);
    let (mut c, mut hull, mut work) = (Vec::new(), Vec::new(), 0u64);
    let mut deltas: Vec<f64> = Vec::new();
    let push = |d: f64, ds: &mut Vec<f64>| {
        if d > 1e-6 && !ds.iter().any(|&e| (e - d).abs() <= 1e-9 * d) {
            ds.push(d);
        }
    };
    for t in terms.iter().filter(|t| t.int && t.yv > 1e-6 && t.yv < t.yu - 1e-6) {
        let a = t.a.abs();
        push(a, &mut deltas);
        if intbin_term(t) {
            push(a * t.yv.floor(), &mut deltas);
            push(a * t.yv.ceil(), &mut deltas);
        }
        if deltas.len() >= 12 {
            break;
        }
    }
    let mut best: Option<(f64, f64)> = None;
    for &d in &deltas {
        if let Some((_, e)) = intbin_eval(&terms, beta, d, false, &mut c, &mut hull, &mut work) {
            if best.is_none_or(|x| e > x.1) {
                best = Some((d, e));
            }
        }
    }
    if let Some((d0, _)) = best {
        for q in [2.0, 4.0, 8.0] {
            if let Some((_, e)) = intbin_eval(&terms, beta, d0 / q, false, &mut c, &mut hull, &mut work) {
                if best.is_none_or(|x| e > x.1) {
                    best = Some((d0 / q, e));
                }
            }
        }
    }
    let mut out = None;
    if let Some((delta, mut eff)) = best {
        let mut tried = 0;
        for i in 0..terms.len() {
            let t = terms[i];
            if !t.int || !t.yu.is_finite() || t.yv <= 1e-6 {
                continue;
            }
            tried += 1;
            if tried > 50 {
                break;
            }
            terms[i] = Term { a: -t.a, comp: !t.comp, yv: t.yu - t.yv, ..t };
            let b2 = beta - t.a * t.yu;
            match intbin_eval(&terms, b2, delta, false, &mut c, &mut hull, &mut work) {
                Some((_, e)) if e > eff + 1e-9 => {
                    eff = e;
                    beta = b2;
                }
                _ => terms[i] = t,
            }
        }
        if let Some((mut r, _)) = intbin_eval(&terms, beta, delta, true, &mut c, &mut hull, &mut work) {
            let mut coefs = Vec::with_capacity(terms.len());
            for (t, &cj) in terms.iter().zip(&c) {
                if cj != 0.0 {
                    r += unsubstitute(vars, t, cj, &mut coefs);
                }
            }
            if !coefs.is_empty() {
                INTBIN_STATS[1].fetch_add(1, Relaxed);
                out = Some(RawCut { coefs, rhs: r, kind: 0 });
            }
        }
    }
    crate::ticks::add(crate::ticks::SEP, work);
    INTBIN_STATS[4].fetch_add(work, Relaxed);
    terms_put(terms);
    out
}

/// 既存の c-MIR の結果 `v` に [`intbin_cmir`] を合わせる
fn intbin_merge(vars: &CutVars, v: &mut Vec<RawCut>, terms: Vec<Term>, beta: f64) {
    use std::sync::atomic::Ordering::Relaxed;
    let Some(c) = intbin_cmir(vars, terms, beta) else { return };
    let Some(o) = v.first() else {
        INTBIN_STATS[3].fetch_add(1, Relaxed);
        v.push(c);
        return;
    };
    // 同点 (相対 1e-3 以内) なら元の方 (`cmir_terms_hnfcut` と同じ)
    if raw_efficacy(vars, &c) > raw_efficacy(vars, o) * (1.0 + 1e-3) + 1e-9 {
        INTBIN_STATS[2].fetch_add(1, Relaxed);
        if !intbin_on('b') {
            v.clear();
        }
        v.push(c);
    }
}

/// f0 の上限。`u` (既定): 決め打ちの上限を外し、1 − f0 が既存の可能性の許容誤差 ([`super::domain::FEASTOL`]、1e-6) 以下のもの
/// (右辺 / δ がほぼ整数で、丸めの意味がない) だけを除く。数値的に不安定なカットは既存の [`super::separation`] の `finish_cut` の検査
/// (係数の幅 1e6・小さい係数の吸収・打ち消しの確かめ) に任せる (f0 が 1 に近い δ は連続列の係数とノルムが大きくなって効き目が下がるので、
/// δ の選びでも自然に抑えられる)。`f` (試作) で 0.999、`ENOMOTO_MIP_CMIRGEN=0` で以前の 1 − 0.005
fn max_frac() -> f64 {
    if cmirgen('u') {
        1.0 - super::domain::FEASTOL
    } else if cmirgen('f') {
        0.999
    } else {
        1.0 - MIN_FRAC
    }
}

/// `ENOMOTO_MIP_CMIRABS` (既定は入、`=0` で切。analysis/prelcgn_20261209 の 8 節、beavma の誤答): f0 の幅に加えて、
/// 丸めで捨てる右辺の端 `δ (1 − f0)` (元の行の単位) が許容誤差 ([`super::domain::FEASTOL`]) 以上であることを求める。
/// 元の行を許容誤差の内で破る点 (前処理の丸めでずれた行の最適解など) も、右辺が `δ (1 − f0)` 未満のずれなら切らない。
/// [`max_frac`] の `u` の上限は `1 − f0` (δ 倍した行の単位) で見ていたので、変数上下限の置き換えで係数と右辺が桁落ちして δ が
/// 小さくなる (beavma: δ ≈ 8e-8) と、1.5e-13 のずれが f0 の差 2e-6 になって最適解を切った (`x330 <= 0`)
fn f0_ok(f0: f64, delta: f64) -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    (MIN_FRAC..=max_frac()).contains(&f0) && (!*ON.get_or_init(|| env_def!("ENOMOTO_MIP_CMIRABS", "1").is_some()) || (1.0 - f0) * delta.abs() >= super::domain::FEASTOL)
}

/// `ENOMOTO_MIP_CMIRGEN` の診断 (`ENOMOTO_MIP_LOG` で全体の最後に出す): 今の上限 (0.995) を超える f0 で作った CMIR の数と f0 の分布、
/// その `finish_cut` での行方。[0] 作った数、[1] f0 ∈ (0.995, 0.999]、[2] (0.999, 0.9999]、[3] (0.9999, 1)、[4] finish_cut に来た数、
/// [5] 通った数、[6] 係数の幅 (1e6) で外れた数、[7] ほかの理由で外れた数、[8]〜[10] 通ったカットの係数の幅 (≤ 1e2、≤ 1e4、≤ 1e6)。カットの `kind` の上位ビット ([`HIGH_F0`]) で印をつける
pub static HF0_STATS: [std::sync::atomic::AtomicU64; 11] = [const { std::sync::atomic::AtomicU64::new(0) }; 11];
/// [`HF0_STATS`] の印 (`RawCut::kind` の上位ビット。`finish_cut` で外す)
pub const HIGH_F0: u8 = 0x80;

/// 小さい分母 (`maxden` まで) の有理数で `v` を近似したときの分母 (連分数)。近似が `tol` に届かなければ `None`
fn small_denom(v: f64, maxden: u64, tol: f64) -> Option<u64> {
    let (mut h0, mut h1, mut k0, mut k1) = (0f64, 1f64, 1f64, 0f64);
    let mut x = v.abs();
    for _ in 0..64 {
        let a = x.floor();
        let (h2, k2) = (a * h1 + h0, a * k1 + k0);
        if k2 > maxden as f64 {
            return None;
        }
        (h0, h1, k0, k1) = (h1, h2, k1, k2);
        if (h1 / k1 - v.abs()).abs() <= tol * v.abs().max(1.0) {
            return Some(k1 as u64);
        }
        let f = x - a;
        if f < 1e-15 {
            return None;
        }
        x = 1.0 / f;
    }
    None
}

/// SCIP の `SCIPcalcIntegralScalar` (分母 10000・倍率 10000 まで) の近似: `vals` を全部整数にする最小の正の倍率
pub(crate) fn int_scalar(vals: &[f64]) -> Option<f64> {
    fn gcd(a: u64, b: u64) -> u64 {
        if b == 0 { a } else { gcd(b, a % b) }
    }
    let mut den = 1u64;
    for &v in vals {
        let d = small_denom(v, 10000, 1e-9)?;
        den = den / gcd(den, d) * d;
        if den > 10000 {
            return None;
        }
    }
    let mut g = 0u64;
    for &v in vals {
        g = gcd(g, (v.abs() * den as f64).round() as u64);
    }
    (g > 0).then(|| den as f64 / g as f64)
}

/// 試作 `ENOMOTO_MIP_CMIRGEN` の `d`: SCIP と同じ δ の候補 (§ [`cmirgen`])
fn scip_deltas(terms: &[Term], beta: f64) -> Vec<f64> {
    let (fmin, fmax) = (MIN_FRAC, max_frac());
    let mut ins: Vec<(f64, f64)> = terms.iter().filter(|t| t.int && t.yv > 1e-9 && t.yv < t.yu - 1e-9 && t.a != 0.0).map(|t| (t.yv.min(t.yu - t.yv), t.a)).collect();
    if ins.is_empty() {
        return Vec::new();
    }
    ins.sort_by(|a, b| b.0.total_cmp(&a.0));
    let mut ds: Vec<f64> = ins.iter().map(|&(_, a)| a).collect();
    if let Some(mut s) = int_scalar(&ds) {
        let mut r = beta * s;
        let mut f = r - r.floor();
        if (f - f.round()).abs() > 1e-6 {
            if f < fmin || f > fmax {
                s *= (fmin.max(1.0 - fmax) / f.min(1.0 - f)).ceil();
                r = beta * s;
                f = r - r.floor();
            }
            if (fmin..=fmax).contains(&f) {
                let d = 1.0 / s;
                if (d - 1.0).abs() > 1e-9 {
                    ds.push(d);
                }
                if f < fmax {
                    let d2 = 1.0 / (s * (fmax / f).floor());
                    if (d - d2).abs() > 1e-9 && (d2 - 1.0).abs() > 1e-9 {
                        ds.push(d2);
                    }
                }
            }
        }
    }
    let mx = ins.iter().fold(0.0f64, |m, &(_, a)| m.max(a.abs()));
    let mut out: Vec<f64> = Vec::with_capacity(ds.len() + 2);
    for d in ds.into_iter().map(f64::abs).chain([mx + 1.0, 1.0]) {
        if d > 0.0 && !out.iter().any(|&e| (e - d).abs() <= 1e-9 * d.max(1.0)) {
            out.push(d);
        }
    }
    out
}
const MAX_SCALE: f64 = 1e6;

/// 置き換え後の項 (変数, 係数 (y について), 補変数化したか (v = u - y))。
#[derive(Clone, Copy)]
struct Term {
    k: usize,
    a: f64,
    comp: bool,
    int: bool,
    /// y の LP 値。
    yv: f64,
    /// y の上限 (u - l)。
    yu: f64,
    /// 連続変数を変数上下限で置き換えたか。
    sub: Sub,
}

/// 境界の代入 (補変数化) をした項と右辺。連続変数の正の係数の項は捨ててある。
/// 連続変数は単純な上下限と変数上下限のうち LP 値に近いものを使う (変数上下限なら整数変数の係数が増える)。
fn substitute(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Option<(Vec<Term>, f64)> {
    substitute_noised(vars, base, rhs + base_rhs_noise(vars, base))
}

/// [`substitute`] の本体。`beta` は右辺に [`base_rhs_noise`] を足したもの
fn substitute_noised(vars: &CutVars, base: &[(usize, f64)], mut beta: f64) -> Option<(Vec<Term>, f64)> {
    let mut terms: Vec<Term> = terms_take();
    // 整数変数の係数 (変数上下限の置き換えで増える分を含む)。base の順を保つ。
    // 作業用の Vec はスレッドごとに使い回す (置き換えのたびに作り直していた。analysis/copyaudit_20261213)。入れ子で呼ばれても空の Vec になるだけ
    let mut int_coef: Vec<(usize, f64)> = SUBST_INT.with(|c| c.take());
    int_coef.clear();
    // 列 → int_coef の位置 + 1 (同じ列が何度現れても線形時間で足し込む)。スレッドごとの密な配列を使い回し、最後に 0 に戻す
    // (以前は HashMap で、根の分離で generate_cuts の時間の 3 割がここだった)
    let r = SUBST_POS.with(|cell| {
        let mut pos = cell.borrow_mut();
        if pos.len() < vars.lo.len() {
            pos.resize(vars.lo.len(), 0);
        }
        let r = substitute_with(vars, base, &mut terms, &mut beta, &mut int_coef, &mut pos);
        for &(k, _) in &int_coef {
            pos[k] = 0;
        }
        r
    });
    let out = match r {
        Some(()) => substitute_finish(vars, terms, beta, &mut int_coef),
        None => {
            terms_put(terms);
            None
        }
    };
    SUBST_INT.with(|c| c.set(int_coef));
    out
}

thread_local! {
    /// 使い終わった項の列 ([`terms_put`]。1 項 72 バイトで、長い行では 1 本数十 KB になる)
    static TERM_POOL: std::cell::RefCell<Vec<Vec<Term>>> = const { std::cell::RefCell::new(Vec::new()) };
    static CMIR_WS: std::cell::Cell<CmirWs> = std::cell::Cell::new(CmirWs::default());
}

/// 右辺を緩めずに小さい項を落とす所を直したか (analysis/widecoef_20261224 29 節)。`ENOMOTO_T_SMALL_TERM_RELAX` のビット (既定は全部入り、0 で以前の動き):
/// 1 = 経路・網の集約、2 = tableau、4 = mushagg、8 = 境界の置き換え (CMIR など) と変数上下限の被覆、16 = 仕上げの打ち消しの残り、32 = 双対証明の閾値
pub(crate) fn small_term_relax(bit: usize) -> bool {
    tunable!("ENOMOTO_T_SMALL_TERM_RELAX", 63usize, usize) & bit != 0
}

/// 集約した行の小さい項を落としてよいかを、1e-6 以下の係数と行の余裕も含めた「残す係数」の最小と比べるか (既定 1、0 で以前の動き: 1e-6 より大きい構造列の
/// 係数とだけ比べる)。big-M の行 (1e7) を 1e-7 倍した集約で、7.28e-12 x を落とした後に整数列の係数が打ち消し合い、残った 1e-7 を 1 に広げて
/// カットが最適解を 7.3e-5 切っていた (fuzz_switch の種 79987。analysis/widecoef_20261224 の 73 節)
pub(crate) fn small_term_all() -> bool {
    tunable!("ENOMOTO_T_SMALL_TERM_ALL", 1usize, usize) != 0
}

/// 列の打ち消しの残りを丸めの誤差とみなす幅 (打ち消す前の大きさに対する相対)
pub(crate) const NOISE_REL: f64 = 64.0 * f64::EPSILON;

/// 行 `Σ a x <= rhs` から小さい項 `a x` (`l <= x <= u`) を消すとき、右辺から引く量 (項の最小値)。その側の境界が無限なら消せないので
/// `None`。ただし `|a|` が丸めの誤差の幅 `noise` 以下なら係数 0 とみなして 0 を返す (ずれは、残した項の係数の丸めの誤差と同じ大きさ)。
/// 境界が有限で項の最小値が 1e-9 を越えるなら、係数が `noise` 以下でもそれを返す: 大きさが違いすぎる行を足した行の余裕は、係数が 4e-15 でも境界が 5.8e13 なら値は 0.24 あり、
/// 誤差ではない (fuzz_smallcoef 種 5365: 等式の行の余裕を落として右辺が 0.24 ずれ、解のある問題を実行不能と返していた。`ENOMOTO_T_CUT_RHS_NOISE` の 4)
pub(crate) fn small_term_min(a: f64, l: f64, u: f64, noise: f64) -> Option<f64> {
    let m = if a > 0.0 { a * l } else { a * u };
    if a.abs() <= noise && !(m.is_finite() && m.abs() > 1e-9 && rhs_noise_on(4)) {
        return Some(0.0);
    }
    m.is_finite().then_some(m)
}

/// `ENOMOTO_T_CUT_RHS_NOISE` (既定 7、0 で以前の動き。analysis/widecoef_20261224 の 33 節) のビット: 1 = 1 行の緩和を作る所、2 = カットの仕上げで、
/// 右辺を足し合わせた値の丸めの分だけ緩める、4 = [`small_term_min`] で、有限の境界を持つ項を係数が小さいだけで落とさない
pub(crate) fn rhs_noise_on(bit: usize) -> bool {
    tunable!("ENOMOTO_T_CUT_RHS_NOISE", 7usize, usize) & bit != 0
}

/// 足し合わせた項の絶対値の和が `mag` の値の丸めの誤差の幅。残す係数 (最小の大きさ `amin`) の 1e-7 倍 (行の許容 1e-6 より小さい) 以下なら
/// 効かないので 0。1e-9 倍では、桁の広くないふつうの問題でも緩めてしまい、P58 の道筋が大きく動いた (1e-7〜1e-4 倍なら、直したい 2 問は直ったまま)
pub(crate) fn sum_noise(mag: f64, amin: impl FnOnce() -> f64) -> f64 {
    let e = 4.0 * f64::EPSILON * mag;
    if e > 1e-15 && e.is_finite() && e > 1e-7 * amin() {
        e
    } else {
        0.0
    }
}

/// 集約した行 `Σ a_k v_k <= rhs` から 1 行の緩和を作るときに右辺を緩める幅 ([`sum_noise`])。右辺は `a × 境界` の足し合わせで作るので、1e13 級の等式の行
/// どうしを足し引きすると、打ち消した後の小さい右辺に 1e-3 級の丸めが残る。CMIR は右辺の小数部を使うので、そのずれが整数 1 つ分のカットの誤りになる
/// (fuzz_smallcoef 種 2606・5365: 解のある問題を実行不能と返していた)
fn base_rhs_noise(vars: &CutVars, base: &[(usize, f64)]) -> f64 {
    if !rhs_noise_on(1) {
        return 0.0;
    }
    let mag: f64 = base.iter().map(|&(k, a)| (a * vars.x[k]).abs()).sum();
    // [`sum_noise`] に最小の |係数| を渡すのと同じ判定。`e > 1e-7 * 最小` は「`e > 1e-7 * |a|` の項が 1 つでもある」と同じ (掛け算の丸めは単調)
    // なので、列の境界はそれが成り立つ項でだけ読む (ふつうは 1 つもない。supportcase7 1T の根のカット 40 秒のうち約 3.5 秒が、1 本の行に 2 回、
    // 全部の項の境界を読むこの判定だった。analysis/rootgap_20261226)
    let e = 4.0 * f64::EPSILON * mag;
    if e > 1e-15 && e.is_finite() && base.iter().any(|&(k, a)| e > 1e-7 * a.abs() && a.abs() > 1e-6 && vars.lo[k] != vars.up[k]) {
        e
    } else {
        0.0
    }
}

/// [`small_term_min`] の `noise`: 行の最大の |係数| (1 以上とみる) の [`NOISE_REL`] 倍
fn row_noise(base: &[(usize, f64)]) -> f64 {
    NOISE_REL * base.iter().fold(1.0f64, |m, &(_, a)| m.max(a.abs()))
}

/// 1 つの行について、[`RowScan::negligible`] と [`RowScan::noise`] が行全体をなめて求める値を、初めて要るときに 1 度だけ計って持つ。
/// 小さい項のたびに行をなめると、長い行に小さい項が多いとき行の長さの 2 乗の手間になり、しかも手間の時計に数えられない
/// (neos-873061 の 1T で根のカットの 1 ラウンドの分離が 36〜46 秒、手間の時計では 1〜2 秒。analysis/rootwaste_20261226)。
/// 値は毎回なめるのと同じ (同じ順に畳む)
struct RowScan<'a> {
    row: &'a [(usize, f64)],
    amin: Option<f64>,
    noise: Option<f64>,
}

impl<'a> RowScan<'a> {
    fn new(row: &'a [(usize, f64)]) -> Self {
        RowScan { row, amin: None, noise: None }
    }

    /// 項 `a x` (`l <= x <= u`) の値が、行に残る係数 (1e-6 より大きいもの。カットの δ はここから選ぶ) の最小の 1e-9 倍以下で、右辺を緩めずに
    /// 落としてもカットに効かないか
    fn negligible(&mut self, a: f64, l: f64, u: f64) -> bool {
        let row = self.row;
        let amin = *self.amin.get_or_insert_with(|| {
            let lim = if small_term_all() { 1e-12 } else { 1e-6 };
            row.iter().filter(|t| t.1.abs() > lim).fold(f64::INFINITY, |m, t| m.min(t.1.abs()))
        });
        amin < f64::INFINITY && a.abs() * l.abs().max(u.abs()) <= 1e-9 * amin
    }

    /// [`row_noise`] の値
    fn noise(&mut self) -> f64 {
        let row = self.row;
        *self.noise.get_or_insert_with(|| row_noise(row))
    }
}

/// 空の項の列を取り出す ([`terms_put`] で戻したものを使い回す)
fn terms_take() -> Vec<Term> {
    TERM_POOL.with(|p| p.borrow_mut().pop()).unwrap_or_default()
}

/// 使い終わった項の列を戻す
fn terms_put(mut t: Vec<Term>) {
    t.clear();
    TERM_POOL.with(|p| {
        let mut p = p.borrow_mut();
        if p.len() < 4 {
            p.push(t);
        }
    });
}

/// 項の列の写し ([`terms_take`] の領域に写す)
fn terms_copy(t: &[Term]) -> Vec<Term> {
    let mut v = terms_take();
    v.extend_from_slice(t);
    v
}

/// [`cmir_terms_fast`] の作業域 (スレッドごとに使い回す)
#[derive(Default)]
struct CmirWs {
    ev: MirEval,
    deltas: Vec<f64>,
    pre: Vec<(f64, f64)>,
    ycoef: Vec<f64>,
}

thread_local! {
    static SUBST_POS: std::cell::RefCell<Vec<u32>> = const { std::cell::RefCell::new(Vec::new()) };
    /// [`substitute`] の整数列の係数の作業用の Vec (使い回す)
    static SUBST_INT: std::cell::Cell<Vec<(usize, f64)>> = const { std::cell::Cell::new(Vec::new()) };
}

fn substitute_with(vars: &CutVars, base: &[(usize, f64)], terms: &mut Vec<Term>, beta: &mut f64, int_coef: &mut Vec<(usize, f64)>, int_pos: &mut [u32]) -> Option<()> {
    let add_int = |k: usize, a: f64, int_coef: &mut Vec<(usize, f64)>, int_pos: &mut [u32]| {
        let p = int_pos[k];
        if p > 0 {
            int_coef[p as usize - 1].1 += a;
        } else {
            int_coef.push((k, a));
            int_pos[k] = int_coef.len() as u32;
        }
    };
    let beta_ref = beta;
    let mut beta = *beta_ref;
    let mut scan = RowScan::new(base);
    let ext = vars.vb.is_some_and(|v| v.ext);
    // 試作 `ENOMOTO_MIP_VBCUT`: 見た変数上下限の数 (手間に数える。今までの表では数えない)
    let mut seen = 0u64;
    let viol = ext || vars.vb.is_some_and(|v| v.hi) || VB_VIOL.load(std::sync::atomic::Ordering::Relaxed);
    // 試作 `ENOMOTO_MIP_VBCUT`: 余裕が今の最良と同じ変数上下限を、同点の決まり ([`vb_better`]) で選ぶか
    let tie = |cur: &Sub, upper: bool, s: f64, best: f64, t: (usize, f64, f64)| -> bool {
        ext && (s - best).abs() <= 1e-9
            && match *cur {
                Sub::Vub(y, d, e) if upper => vb_better(vars.rc, true, t, (y, d, e)),
                Sub::Vlb(y, d, e) if !upper => vb_better(vars.rc, false, t, (y, d, e)),
                _ => false,
            }
    };
    let sl0 = |s: f64| if viol { s.max(0.0) } else { s };
    for &(k, a) in base {
        let (l, u, x) = (vars.lo[k], vars.up[k], vars.x[k]);
        if a.abs() < 1e-12 {
            if a == 0.0 || !small_term_relax(8) || scan.negligible(a, l, u) {
                continue;
            }
            // 小さい項は境界で右辺に移す。境界が無限なら普通の項として扱う
            if let Some(m) = small_term_min(a, l, u, scan.noise()) {
                beta -= m;
                continue;
            }
        }
        if l == u {
            beta -= a * l;
            continue;
        }
        if vars.is_int[k] {
            add_int(k, a, int_coef, int_pos);
            continue;
        }
        // 連続変数: 近い方の有限の境界 (単純な上下限) と、変数上下限の余裕を比べる
        let mut best: (f64, Sub, bool) = (f64::INFINITY, Sub::Simple, false); // (余裕, 置き換え, 上側か)
        if l.is_finite() {
            best = (x - l, Sub::Simple, false);
        }
        if u.is_finite() && u - x < best.0 {
            best = (u - x, Sub::Simple, true);
        }
        if let Some(vb) = vars.vb {
            if k < vb.vub.len() {
                seen += (vb.vub[k].len() + vb.vlb[k].len()) as u64;
                for &(y, d, e) in &vb.vub[k] {
                    let slack = sl0(d * vars.x[y] + e - x);
                    if slack >= -1e-9 && (slack < best.0 - 1e-9 || tie(&best.1, true, slack, best.0, (y, d, e))) {
                        best = (slack, Sub::Vub(y, d, e), true);
                    }
                }
                for &(y, d, e) in &vb.vlb[k] {
                    let slack = sl0(x - d * vars.x[y] - e);
                    if slack >= -1e-9 && (slack < best.0 - 1e-9 || tie(&best.1, false, slack, best.0, (y, d, e))) {
                        best = (slack, Sub::Vlb(y, d, e), false);
                    }
                }
                // 同点 (余裕の差が許容誤差以内) なら、項が消える方の変数上下限を選ぶ (HiGHS の `HighsTransformedLp::transform`:
                // 係数が負なら VUB、正なら VLB)。使われていない弧 (x = y = 0) は単純な下限と VUB の両方に乗っていて、
                // 単純な下限で置き換えると x の項が残り、VUB なら消えて `sum y >= 1` のような強いカットになる
                // (p200x1188c の根の下界 5825 -> 11420 (HiGHS 11640)、h80x6320d が解けるようになった。40 問の SGM 32.08 -> 31.74)
                if !vb_tie_old() && best.1 == Sub::Simple && (a < 0.0) != best.2 {
                    let list = if a < 0.0 { &vb.vub[k] } else { &vb.vlb[k] };
                    let simple = best.0;
                    for &(y, d, e) in list {
                        let slack = sl0(if a < 0.0 { d * vars.x[y] + e - x } else { x - d * vars.x[y] - e });
                        if slack >= -1e-9 && slack <= simple + VB_TIE_TOL && (best.1 == Sub::Simple || tie(&best.1, a < 0.0, slack, best.0, (y, d, e))) {
                            best = (slack.max(0.0), if a < 0.0 { Sub::Vub(y, d, e) } else { Sub::Vlb(y, d, e) }, a < 0.0);
                            if !ext {
                                break;
                            }
                        }
                    }
                }
            }
        }
        // `ENOMOTO_MIP_VB_RELAX` ([`vb_relax`]、2026-12-03 から既定。analysis/treebound_20261201 §7): 単純な境界で置き換えると項が捨てられる
        // 向き (下限で係数が正、上限で係数が負) なら、その側の変数上下限があれば余裕によらずそれで置き換える (HiGHS の
        // `HighsTransformedLp::transform` の連続列: 近い側が下なら `vals > 0` で VLB、上なら `vals < 0` で VUB)。連続列の項は同じく
        // 捨てられるが、0-1 列の項 `a d y` が残るので、単純な境界で捨てるより強い (変数上下限は単純な境界以上 / 以下)。
        // 同じ側に複数あれば余裕の最も小さいもの
        if best.1 == Sub::Simple && best.0.is_finite() && ((!best.2 && a > 0.0) || (best.2 && a < 0.0)) && vb_relax() {
            if let Some(vb) = vars.vb.filter(|vb| k < vb.vub.len()) {
                let list = if best.2 { &vb.vub[k] } else { &vb.vlb[k] };
                let mut pick: Option<(f64, Sub)> = None;
                for &(y, d, e) in list {
                    let slack = sl0(if best.2 { d * vars.x[y] + e - x } else { x - d * vars.x[y] - e });
                    if slack >= -1e-9 && pick.as_ref().is_none_or(|p| slack < p.0 || tie(&p.1, best.2, slack, p.0, (y, d, e))) {
                        pick = Some((slack, if best.2 { Sub::Vub(y, d, e) } else { Sub::Vlb(y, d, e) }));
                    }
                }
                if let Some((sl, sub)) = pick {
                    best = (sl.max(0.0), sub, best.2);
                }
            }
        }
        // 試作 `ENOMOTO_MIP_IMPLINT_TU2` の `a`: 暗に整数の列は、単純な境界で置き換えるなら整数の項にする (境界は丸め済み)
        if best.1 == Sub::Simple && vars.imp.is_some_and(|m| k < m.len() && m[k]) && l.is_finite() && u.is_finite() {
            add_int(k, a, int_coef, int_pos);
            continue;
        }
        if !best.0.is_finite() {
            *beta_ref = beta;
            return None;
        }
        match best.1 {
            Sub::Simple => {
                if !best.2 {
                    // v = l + y
                    beta -= a * l;
                    if a > 0.0 {
                        continue; // 正の係数の連続変数は捨てる
                    }
                    terms.push(Term { k, a, comp: false, int: false, yv: (x - l).max(0.0), yu: u - l, sub: Sub::Simple });
                } else {
                    // v = u - y
                    beta -= a * u;
                    if a < 0.0 {
                        continue;
                    }
                    terms.push(Term { k, a: -a, comp: true, int: false, yv: (u - x).max(0.0), yu: u - l, sub: Sub::Simple });
                }
            }
            Sub::Vub(y, d, e) => {
                // x = d y + e - s: a x = a d y + a e - a s
                beta -= a * e;
                add_int(y, a * d, int_coef, int_pos);
                if a < 0.0 {
                    continue; // s の係数 -a > 0: 捨てる
                }
                terms.push(Term { k, a: -a, comp: false, int: false, yv: best.0.max(0.0), yu: f64::INFINITY, sub: best.1 });
            }
            Sub::Vlb(y, d, e) => {
                // x = d y + e + s: a x = a d y + a e + a s
                beta -= a * e;
                add_int(y, a * d, int_coef, int_pos);
                if a > 0.0 {
                    continue;
                }
                terms.push(Term { k, a, comp: false, int: false, yv: best.0.max(0.0), yu: f64::INFINITY, sub: best.1 });
            }
            Sub::Cong(..) | Sub::Clq(..) => unreachable!(),
        }
    }
    if ext {
        crate::ticks::add(crate::ticks::SEP, seen);
    }
    *beta_ref = beta;
    Some(())
}

/// 試作 `ENOMOTO_MIP_INTVUB`: 一般整数列 `k` (係数 `a`) を変数上下限で置き換えるかを決める (HiGHS の `HighsTransformedLp` の
/// 整数列の扱い)。置き換えるなら (置き換え方, 余りの LP 値, 余りの上限)。
/// - VUB `w = d z + e - s`、VLB `w = d z + e + s` (`s >= 0` は整数、`d`・`e` は整数に丸めてある)。
/// - 条件 (モード 1、HiGHS と同じ): 上下限の幅 > 1.5、LP 値が単純な上下限の真ん中 (両側に feastol より離れる) で整数、
///   変数上下限の余裕が 0 (ちょうど効いている)。VUB と VLB のどちらも効いていれば係数が正なら VUB、負なら VLB (余りの項が残る向き)。
/// - モード 2: LP 値が整数でなくてもよく、変数上下限の余裕が単純な上下限の余裕より feastol 以上小さければ置き換える。
/// 診断 (`ENOMOTO_MIP_INTVUB_LOG`): [`int_vb_choice`] の結果の数 (変数上下限のある列で: 呼び出し, 幅が狭い, 境界に乗っている,
/// LP 値が整数でない, 変数上下限が効いていない, 置き換えた)
pub static INTVUB_STATS: [std::sync::atomic::AtomicU64; 6] = [const { std::sync::atomic::AtomicU64::new(0) }; 6];

fn ivstat(i: usize) {
    INTVUB_STATS[i].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
}

fn int_vb_choice(vars: &CutVars, k: usize, a: f64) -> Option<(Sub, f64, f64)> {
    let r = int_vb_choice_impl(vars, k, a);
    if r.is_some() {
        ivstat(5);
    }
    r
}

fn int_vb_choice_impl(vars: &CutVars, k: usize, a: f64) -> Option<(Sub, f64, f64)> {
    const FT: f64 = 1e-6;
    let vb = vars.vb?;
    // 試作 `ENOMOTO_MIP_VBCUT` の表なら HiGHS と同じ条件 (1)
    let mode = intvub_mode().max((vb.ext || vb.hi) as u8);
    if mode == 0 || k >= vb.ivub.len() || (vb.ivub[k].is_empty() && vb.ivlb[k].is_empty()) {
        return None;
    }
    ivstat(0);
    let (l, u, x) = (vars.lo[k], vars.up[k], vars.x[k]);
    if !(u - l > 1.5) {
        ivstat(1);
        return None;
    }
    let (sl, su) = (x - l, u - x);
    if sl <= FT || su <= FT {
        ivstat(2);
        return None;
    }
    if mode == 1 && (x - x.round()).abs() >= FT {
        ivstat(3);
        return None;
    }
    let simple = sl.min(su);
    // モード 3: 余りを捨てる向き (a > 0 なら VLB、a < 0 なら VUB) で、余裕が単純な上下限以下の最良のもの
    if mode == 3 {
        let mut best: Option<(f64, usize, f64, f64)> = None;
        let list = if a > 0.0 { &vb.ivlb[k] } else { &vb.ivub[k] };
        for &(z, d, e) in list {
            if z >= vars.lo.len() || vars.lo[z] == vars.up[z] || !vars.is_int[z] {
                continue;
            }
            let dist = if a > 0.0 { x - d * vars.x[z] - e } else { d * vars.x[z] + e - x }.max(0.0);
            if dist <= simple + FT && best.is_none_or(|b| dist < b.0) {
                best = Some((dist, z, d, e));
            }
        }
        if let Some((dist, z, d, e)) = best {
            return Some(if a > 0.0 { (Sub::Vlb(z, d, e), dist, u - e.min(d + e)) } else { (Sub::Vub(z, d, e), dist, e.max(d + e) - l) });
        }
    }
    let fixed = |z: usize| z >= vars.lo.len() || vars.lo[z] == vars.up[z] || !vars.is_int[z];
    // 最も余裕の小さい VUB / VLB (余裕, z, d, e)
    let mut bu: Option<(f64, usize, f64, f64)> = None;
    for &(z, d, e) in &vb.ivub[k] {
        if fixed(z) {
            continue;
        }
        let dist = (d * vars.x[z] + e - x).max(0.0);
        if bu.is_none_or(|b| dist < b.0 || (vb.ext && dist == b.0 && vb_better(vars.rc, true, (z, d, e), (b.1, b.2, b.3)))) {
            bu = Some((dist, z, d, e));
        }
    }
    let mut bl: Option<(f64, usize, f64, f64)> = None;
    for &(z, d, e) in &vb.ivlb[k] {
        if fixed(z) {
            continue;
        }
        let dist = (x - d * vars.x[z] - e).max(0.0);
        if bl.is_none_or(|b| dist < b.0 || (vb.ext && dist == b.0 && vb_better(vars.rc, false, (z, d, e), (b.1, b.2, b.3)))) {
            bl = Some((dist, z, d, e));
        }
    }
    let ud = bu.map_or(su, |b| if b.0 <= FT { 0.0 } else { b.0 });
    let ld = bl.map_or(sl, |b| if b.0 <= FT { 0.0 } else { b.0 });
    let bd = ud.min(ld);
    let ok = if mode == 1 { bd == 0.0 } else { bd < simple - FT };
    // (モード 3 で余りを捨てる向きが使えなかったときはモード 2 と同じ)
    if !ok {
        ivstat(4);
        return None;
    }
    let use_vub = match (bu, bl) {
        (Some(_), None) => true,
        (None, Some(_)) => false,
        (Some(_), Some(_)) => {
            if ud < ld - FT {
                true
            } else if ld < ud - FT {
                false
            } else {
                a > 0.0
            }
        }
        (None, None) => return None,
    };
    if use_vub {
        let (dist, z, d, e) = bu?;
        // s = d z + e - w <= max(e, d + e) - l
        Some((Sub::Vub(z, d, e), dist, e.max(d + e) - l))
    } else {
        let (dist, z, d, e) = bl?;
        // s = w - d z - e <= u - min(e, d + e)
        Some((Sub::Vlb(z, d, e), dist, u - e.min(d + e)))
    }
}

fn substitute_finish(vars: &CutVars, mut terms: Vec<Term>, mut beta: f64, int_coef: &mut Vec<(usize, f64)>) -> Option<(Vec<Term>, f64)> {
    // 試作 `ENOMOTO_MIP_INTVUB`: 一般整数列を変数上下限で置き換える (z の係数を足し込むので、先に全部決めてから単純な上下限の処理をする)
    if vars.vb.is_some_and(|vb| !vb.ivub.is_empty() && (vb.ext || vb.hi || intvub_mode() > 0)) {
        let mut extra: Vec<(usize, f64)> = Vec::new();
        for idx in 0..int_coef.len() {
            let (k, a) = int_coef[idx];
            if a.abs() < 1e-12 {
                continue;
            }
            let Some((sub, yv, yu)) = int_vb_choice(vars, k, a) else { continue };
            int_coef[idx].1 = 0.0;
            match sub {
                Sub::Vub(z, d, e) => {
                    // a w = a d z + a e - a s
                    beta -= a * e;
                    extra.push((z, a * d));
                    // s の係数 -a が正なら捨てる (HiGHS と同じ。s >= 0 なので <= を緩めるだけ)
                    if a > 0.0 {
                        terms.push(Term { k, a: -a, comp: false, int: true, yv, yu, sub });
                    }
                }
                Sub::Vlb(z, d, e) => {
                    // a w = a d z + a e + a s
                    beta -= a * e;
                    extra.push((z, a * d));
                    if a < 0.0 {
                        terms.push(Term { k, a, comp: false, int: true, yv, yu, sub });
                    }
                }
                Sub::Simple | Sub::Cong(..) | Sub::Clq(..) => unreachable!(),
            }
        }
        if !extra.is_empty() {
            let mut pos: crate::fixhash::HashMap<usize, usize> = int_coef.iter().enumerate().map(|(i, &(k, _))| (k, i)).collect();
            for (z, c) in extra {
                match pos.get(&z) {
                    Some(&i) => int_coef[i].1 += c,
                    None => {
                        pos.insert(z, int_coef.len());
                        int_coef.push((z, c));
                    }
                }
            }
        }
    }
    // 試作 `ENOMOTO_MIP_CMIRCLQ` ([`cmirclq_on`]): 0-1 列をクリークの余りで置き換える (置き換えた列の係数は 0 にし、クリークのほかの列の係数を足す)
    if cmirclq_on() || CMIRCLQ_FORCE.with(|f| f.get()) {
        if let Some((g, bin)) = super::cutclq::current() {
            cmirclq_subst(vars, &g, &bin, &mut terms, &mut beta, int_coef);
        }
    }
    let mut scan = RowScan::new(int_coef);
    for &(k, a) in int_coef.iter() {
        let (l, u, x) = (vars.lo[k], vars.up[k], vars.x[k]);
        if a.abs() < 1e-12 {
            if a == 0.0 || !small_term_relax(8) || scan.negligible(a, l, u) {
                continue;
            }
            if let Some(m) = small_term_min(a, l, u, scan.noise()) {
                beta -= m;
                continue;
            }
        }
        if l == u {
            beta -= a * l;
            continue;
        }
        // 近い方の有限の境界を選ぶ
        let use_lower = match (l.is_finite(), u.is_finite()) {
            (true, true) => (x - l) <= (u - x),
            (true, false) => true,
            (false, true) => false,
            (false, false) => return None,
        };
        if use_lower {
            // v = l + y
            beta -= a * l;
            terms.push(Term { k, a, comp: false, int: true, yv: (x - l).max(0.0), yu: u - l, sub: Sub::Simple });
        } else {
            // v = u - y
            beta -= a * u;
            terms.push(Term { k, a: -a, comp: true, int: true, yv: (u - x).max(0.0), yu: u - l, sub: Sub::Simple });
        }
    }
    Some((terms, beta))
}

/// [`cmirclq_on`] の置き換え: `int_coef` の 0-1 列ごとに、文字 x_k = 1 (val = x_k) と x_k = 0 (val = 1 − x_k) のそれぞれから、隣の文字のうち
/// LP 値が正のものを LP 値の大きい順に、それまでの全員と隣なら加えて (クリークの分離 [`super::clique::CliqueGraph::separate`] と同じ貪欲)
/// クリーク C を作り、余り s* = 1 − Σ_C val が min(x_k, 1 − x_k) より小さい方で置き換える。
/// 文字 ℓ が x_k = 1 なら a x_k = a − a Σ_{C∖ℓ} val − a s、x_k = 0 なら a x_k = a Σ_{C∖ℓ} val + a s (val(m) = x_j か 1 − x_j)
fn cmirclq_subst(vars: &CutVars, g: &super::clique::CliqueGraph, bin: &[bool], terms: &mut Vec<Term>, beta: &mut f64, int_coef: &mut Vec<(usize, f64)>) {
    use std::sync::atomic::Ordering::Relaxed;
    const FEAS: f64 = 1e-6;
    let st = &CMIRCLQ_STATS;
    let is_bin = |j: usize| j < bin.len() && bin[j] && j < vars.lo.len() && vars.lo[j] == 0.0 && vars.up[j] == 1.0 && 2 * j + 1 < g.num_lits();
    let val = |l: u32| -> f64 {
        let j = (l / 2) as usize;
        if l % 2 == 0 { vars.x[j] } else { 1.0 - vars.x[j] }
    };
    CLQ_TAB.with(|t| {
        let mut t = t.borrow_mut();
        if t.len() > 100_000 {
            t.clear();
        }
    });
    let mut extra: Vec<(usize, f64)> = Vec::new();
    let mut work = 0u64;
    for idx in 0..int_coef.len() {
        let (k, a) = int_coef[idx];
        if a.abs() < 1e-12 || !is_bin(k) {
            continue;
        }
        st[0].fetch_add(1, Relaxed);
        let x = vars.x[k];
        let simple = x.min(1.0 - x);
        if simple <= FEAS {
            continue; // 境界に乗っている: 単純な補変数化で余り 0
        }
        let mut best: Option<(f64, Vec<u32>)> = None;
        for l in [2 * k as u32, 2 * k as u32 + 1] {
            let nb = g.neighbors(l);
            work += nb.len() as u64;
            let mut cand: Vec<u32> = nb.iter().copied().filter(|&m| is_bin((m / 2) as usize) && val(m) > 1e-9).collect();
            cand.sort_by(|&p, &q| val(q).total_cmp(&val(p)).then(p.cmp(&q)));
            let mut c = vec![l];
            let mut w = val(l);
            for m in cand {
                work += c.len() as u64;
                if c.iter().skip(1).all(|&q| g.adjacent(q, m)) {
                    c.push(m);
                    w += val(m);
                }
            }
            let sres = (1.0 - w).max(0.0);
            if c.len() >= 2 && sres < simple - FEAS && best.as_ref().is_none_or(|b| sres < b.0) {
                best = Some((sres, c));
            }
        }
        let Some((sres, c)) = best else { continue };
        st[1].fetch_add(1, Relaxed);
        st[2].fetch_add(c.len() as u64, Relaxed);
        let id = CLQ_TAB.with(|t| {
            let mut t = t.borrow_mut();
            t.push(c.clone());
            (t.len() - 1) as u32
        });
        int_coef[idx].1 = 0.0;
        let l = c[0];
        // 符号: ℓ が x_k = 1 なら x_k = 1 − Σ − s (sg = −1)、x_k = 0 なら x_k = Σ + s (sg = +1)
        let sg = if l % 2 == 0 { -1.0 } else { 1.0 };
        if l % 2 == 0 {
            *beta -= a;
        }
        for &m in &c[1..] {
            let j = (m / 2) as usize;
            // sg a val(m): val = x_j なら係数 sg a、val = 1 − x_j なら定数 sg a (右辺から引く) と係数 −sg a
            if m % 2 == 0 {
                extra.push((j, sg * a));
            } else {
                *beta -= sg * a;
                extra.push((j, -sg * a));
            }
        }
        // s の項 (係数 sg a)。負なら残し、正なら捨てる (s ≥ 0 なので <= を緩めるだけ。INTVUB の整数の余りと同じ)
        if sg * a < 0.0 {
            terms.push(Term { k, a: sg * a, comp: false, int: true, yv: sres, yu: 1.0, sub: Sub::Clq(id) });
        }
    }
    crate::ticks::add(crate::ticks::SEP, work);
    st[3].fetch_add(work, Relaxed);
    if !extra.is_empty() {
        let mut pos: crate::fixhash::HashMap<usize, usize> = int_coef.iter().enumerate().map(|(i, &(k, _))| (k, i)).collect();
        for (z, cz) in extra {
            match pos.get(&z) {
                Some(&i) => int_coef[i].1 += cz,
                None => {
                    pos.insert(z, int_coef.len());
                    int_coef.push((z, cz));
                }
            }
        }
    }
}

/// 置き換えた項 `c * (項の変数)` を元の変数の式に戻して `coefs` に足し、右辺の変化を返す
/// (戻り値を右辺に足す)。
fn unsubstitute(vars: &CutVars, t: &Term, c: f64, coefs: &mut Vec<(usize, f64)>) -> f64 {
    // 変数上下限の余り s を補変数 s' = yu - s にしたもの (試作 `ENOMOTO_MIP_INTVUB` の整数の余りだけ。連続の余りは補変数にしない):
    // c s' = c yu - c s なので、右辺から c yu を引き、-c s を戻す
    // 試作 `ENOMOTO_MIP_HNFCUT`: z - lz = (x - r)/g - lz、uz - z = uz - (x - r)/g (片側が無限でも戻せるよう、下の補変数の分岐より先に)
    if let Sub::Cong(r, g, lz, uz) = t.sub {
        if t.comp {
            coefs.push((t.k, -c / g));
            return -c * (uz + r / g);
        }
        coefs.push((t.k, c / g));
        return c * (r / g + lz);
    }
    // 試作 `ENOMOTO_MIP_CMIRCLQ`: s = 1 − Σ_C val(m)。c s = c − c Σ val(m): val = x_j なら係数 −c、val = 1 − x_j なら定数 −c と係数 +c
    if let Sub::Clq(id) = t.sub {
        if t.comp {
            // s' = 1 − s
            let t2 = Term { comp: false, ..*t };
            return -c * t.yu + unsubstitute(vars, &t2, -c, coefs);
        }
        let c_lits = CLQ_TAB.with(|tb| tb.borrow()[id as usize].clone());
        let mut konst = c;
        for m in c_lits {
            let j = (m / 2) as usize;
            if m % 2 == 0 {
                coefs.push((j, -c));
            } else {
                konst -= c;
                coefs.push((j, c));
            }
        }
        return -konst;
    }
    if t.comp && t.sub != Sub::Simple {
        let t2 = Term { comp: false, ..*t };
        return -c * t.yu + unsubstitute(vars, &t2, -c, coefs);
    }
    match t.sub {
        Sub::Simple => {
            let (l, u) = (vars.lo[t.k], vars.up[t.k]);
            if t.comp {
                // y = u - v
                coefs.push((t.k, -c));
                -c * u
            } else {
                // y = v - l
                coefs.push((t.k, c));
                c * l
            }
        }
        Sub::Vub(y, d, e) => {
            // s = d y + e - x
            coefs.push((t.k, -c));
            coefs.push((y, c * d));
            -c * e
        }
        Sub::Vlb(y, d, e) => {
            // s = x - d y - e
            coefs.push((t.k, c));
            coefs.push((y, -c * d));
            c * e
        }
        Sub::Cong(..) | Sub::Clq(..) => unreachable!(),
    }
}

/// 試作 `ENOMOTO_MIP_PATHMIX` (既定は切、analysis/pathcut_20261225): 経路の混合カット (path mixing cut、HiGHS 1.16.1 の `HighsPathSeparator` の後半)。
/// `path` は経路の段ごとの集約行 `Σ a_kj v_j <= 0` (符号は HiGHS と同じく反転した向き)。全部の段を同じ境界の置き換えで `Σ a_kj y_j <= b_k` (y >= 0) に
/// 直し、`b_k` が 0 以下で段ごとに減っていく間を使う。δ をどの整数の列の係数・右辺よりも大きい 2 の冪に取り、`g = -a/δ`・`f_k = -b_k/δ` (0 <= f_0 < f_1 < … < 1)
/// とすると、整数の部分 `z_k = Σ floor(g_kj) y_j` と残り `s >= 0` で `s + z_k >= f_k` になり、混合の不等式
/// `s + Σ (f_k - f_{k-1}) z_k >= f_K` が成り立つ。連続の列の係数は段の最大 (正の分)、整数の列の残りは小数部の最大と切り上げの小さい方。
/// 破られた最初の長さ K のカットを返す
pub fn path_mixing(vars: &CutVars, path: &[Vec<(usize, f64)>]) -> Option<RawCut> {
    const FEAS: f64 = 1e-6;
    const EPS: f64 = 1e-9;
    /// 列ごとの置き換え (全部の段で同じ)
    #[derive(Clone, Copy)]
    struct Col {
        t: Term,
        cont_max: f64,
        max_frac: f64,
        down: f64,
        fsum: f64,
        val: f64,
    }
    let mut pos: crate::fixhash::HashMap<usize, usize> = Default::default();
    let mut cols: Vec<Col> = Vec::new();
    let mut rows: Vec<(Vec<(usize, f64)>, f64)> = Vec::new();
    let mut dmax = 1.0f64;
    'rows: for base in path {
        let mut rhs = 0.0f64;
        let mut ints: Vec<(usize, f64)> = Vec::new();
        let mut ipos: crate::fixhash::HashMap<usize, usize> = Default::default();
        let mut row: Vec<(usize, f64)> = Vec::new();
        // 加える列は、その段が使えると決まるまで `cols` に残さない
        let ncols0 = cols.len();
        let mut ok = true;
        let mut add_int = |k: usize, a: f64| match ipos.get(&k) {
            Some(&i) => ints[i].1 += a,
            None => {
                ipos.insert(k, ints.len());
                ints.push((k, a));
            }
        };
        for &(k, a) in base {
            if a == 0.0 {
                continue;
            }
            let (l, u, x) = (vars.lo[k], vars.up[k], vars.x[k]);
            if u - l < EPS {
                rhs -= a * l.min(u);
                continue;
            }
            if vars.is_int[k] {
                add_int(k, a);
                continue;
            }
            if !l.is_finite() && !u.is_finite() {
                ok = false;
                break;
            }
            // 近い側 (変数上下限を含む) を選ぶ (HiGHS の `HighsTransformedLp::transform` の連続列)
            let (sl, su) = ((x - l).max(0.0), (u - x).max(0.0));
            let (mut vl, mut vu): (Option<(f64, Sub)>, Option<(f64, Sub)>) = (None, None);
            if let Some(vb) = vars.vb.filter(|vb| k < vb.vub.len()) {
                for &(y, d, e) in &vb.vub[k] {
                    let s = d * vars.x[y] + e - x;
                    if s >= -EPS && s < vu.map_or(su + FEAS, |v| v.0) {
                        vu = Some((s.max(0.0), Sub::Vub(y, d, e)));
                    }
                }
                for &(y, d, e) in &vb.vlb[k] {
                    let s = x - d * vars.x[y] - e;
                    if s >= -EPS && s < vl.map_or(sl + FEAS, |v| v.0) {
                        vl = Some((s.max(0.0), Sub::Vlb(y, d, e)));
                    }
                }
            }
            let (dl, du) = (vl.map_or(sl, |v| v.0.min(sl)), vu.map_or(su, |v| v.0.min(su)));
            let (mut upper, mut sub, mut yv);
            if let Some(&i) = pos.get(&k) {
                // 前の段で残した列は同じ置き換え。ただし単純な境界で項が消える向きなら消す (HiGHS と同じ)
                let t = cols[i].t;
                upper = t.comp || matches!(t.sub, Sub::Vub(..));
                sub = t.sub;
                yv = t.yv;
                if t.sub == Sub::Simple {
                    if dl < du && a > 0.0 && l.is_finite() {
                        upper = false;
                    } else if du < dl && a < 0.0 && u.is_finite() {
                        upper = true;
                    }
                }
            } else {
                upper = if dl < du - FEAS {
                    false
                } else if du < dl - FEAS {
                    true
                } else {
                    a < 0.0
                };
                let (sd, best, relax) = if upper { (su, vu, a < 0.0) } else { (sl, vl, a > 0.0) };
                (yv, sub) = match best {
                    Some((d, s)) if relax || sd > d + FEAS => (d, s),
                    _ => (sd, Sub::Simple),
                };
                if !yv.is_finite() {
                    ok = false;
                    break;
                }
            }
            // a v = a (定数) ± a y (上側なら符号が反転)
            let ya = if upper { -a } else { a };
            match sub {
                Sub::Simple => rhs -= a * if upper { u } else { l },
                Sub::Vub(y, d, e) | Sub::Vlb(y, d, e) => {
                    rhs -= a * e;
                    add_int(y, a * d);
                }
                Sub::Cong(..) | Sub::Clq(..) => unreachable!(),
            }
            if ya > 0.0 {
                continue; // y >= 0 の正の項は捨てる (<= を緩める)
            }
            let i = *pos.entry(k).or_insert_with(|| {
                let t = Term { k, a: 0.0, comp: upper && sub == Sub::Simple, int: false, yv, yu: u - l, sub };
                cols.push(Col { t, cont_max: 0.0, max_frac: 0.0, down: 0.0, fsum: 0.0, val: 0.0 });
                cols.len() - 1
            });
            row.push((i, ya));
        }
        if ok {
            for &(k, a) in &ints {
                if a.abs() < 1e-12 {
                    continue;
                }
                let (l, u, x) = (vars.lo[k], vars.up[k], vars.x[k]);
                if l == u {
                    rhs -= a * l;
                    continue;
                }
                if !l.is_finite() && !u.is_finite() {
                    ok = false;
                    break;
                }
                let upper = x - l > u - x || !l.is_finite();
                rhs -= a * if upper { u } else { l };
                let i = *pos.entry(k).or_insert_with(|| {
                    let t = Term { k, a: 0.0, comp: upper, int: true, yv: (if upper { u - x } else { x - l }).max(0.0), yu: u - l, sub: Sub::Simple };
                    cols.push(Col { t, cont_max: 0.0, max_frac: 0.0, down: 0.0, fsum: 0.0, val: 0.0 });
                    cols.len() - 1
                });
                row.push((i, if upper { -a } else { a }));
            }
        }
        match rows.last() {
            _ if !ok || !rhs.is_finite() => ok = false,
            None if rhs > EPS => ok = false,
            None if rhs >= -FEAS => rhs = 0.0,
            Some(p) if rhs >= p.1 - FEAS => ok = false,
            _ => {}
        }
        if !ok {
            cols.truncate(ncols0);
            break 'rows;
        }
        dmax = dmax.max(rhs.abs());
        for &(i, a) in &row {
            if cols[i].t.int {
                dmax = dmax.max(a.abs());
            }
        }
        rows.push((row, rhs));
    }
    if rows.len() < 2 {
        return None;
    }
    let delta = (dmax + 1.0).log2().ceil().exp2();
    let mut flast = 0.0f64;
    for (k, (row, rhs)) in rows.iter().enumerate() {
        let f = -rhs / delta;
        let df = f - flast;
        for &(i, a) in row {
            let g = -a / delta;
            let c = &mut cols[i];
            if c.t.int {
                let gd = g.floor();
                c.max_frac = c.max_frac.max(g - gd);
                c.down += df * gd;
                c.fsum += df;
                c.val = c.down + c.fsum.min(c.max_frac);
            } else {
                c.cont_max = c.cont_max.max(g);
                c.val = c.cont_max;
            }
        }
        flast = f;
        if k > 0 {
            let viol = (f - cols.iter().map(|c| c.val * c.t.yv).sum::<f64>()) * delta;
            if viol > 10.0 * FEAS {
                // Σ val y >= f を δ 倍して <= の向きに直し、元の変数へ戻す
                let mut coefs: Vec<(usize, f64)> = Vec::new();
                let mut r = -f * delta;
                for c in cols.iter().filter(|c| c.val.abs() > EPS) {
                    r += unsubstitute(vars, &c.t, -c.val * delta, &mut coefs);
                }
                return (!coefs.is_empty()).then_some(RawCut { coefs, rhs: r, kind: 0 });
            }
        }
    }
    None
}

/// CMIR で切除平面を作る。作れなければ `None`。
pub fn cmir(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Option<RawCut> {
    let (terms, beta) = substitute(vars, base, rhs)?;
    cmir_terms(vars, terms, beta)
}

/// 伝播専用の行 (試作 `ENOMOTO_MIP_PROPAGG`、[`super::propagg`]) 用の CMIR の丸め: [`cmir`] と同じ置き換え・δ の候補・MIR の丸めで、
/// LP 解を切るかどうかによらず丸めた行を作る。LP 解を切る δ があれば [`cmir`] と同じもの (効き目の最大)、なければ [`cmir_terms`] と同じ
/// δ の候補 (LP 値が境界の内側の整数の項の係数、なければ整数の項の係数の最大) のうち丸めが作れる最初のもの。作れなければ `None`
pub fn cmir_any(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Option<RawCut> {
    let (terms, beta) = substitute(vars, base, rhs)?;
    if !terms.iter().any(|t| t.int) {
        return None;
    }
    if let Some(c) = cmir_terms(vars, terms.clone(), beta) {
        return Some(c);
    }
    let mut deltas: Vec<f64> = Vec::new();
    for t in &terms {
        if t.int && t.yv > 1e-6 && t.yv < t.yu - 1e-6 && t.a.abs() > 1e-6 {
            let d = t.a.abs();
            if !deltas.iter().any(|&e| (e - d).abs() <= 1e-9 * d) {
                deltas.push(d);
            }
        }
        if deltas.len() >= 8 {
            break;
        }
    }
    let m = terms.iter().filter(|t| t.int).map(|t| t.a.abs()).fold(0.0, f64::max);
    if m > 0.0 {
        deltas.push(m);
    }
    for delta in deltas {
        let Some((ycoef, ybeta)) = mir_coefs(&terms, beta, delta) else { continue };
        let mut coefs: Vec<(usize, f64)> = Vec::with_capacity(terms.len());
        let mut r = ybeta;
        for (t, &c) in terms.iter().zip(&ycoef) {
            if c == 0.0 {
                continue;
            }
            r += unsubstitute(vars, t, c, &mut coefs);
        }
        if !coefs.is_empty() {
            return Some(RawCut { coefs, rhs: r, kind: 0 });
        }
    }
    None
}

/// `ENOMOTO_MIP_SEP_FAST` (既定で入れる、`=0` で切る): CMIR の効き目の評価を前計算で速くする (作るカットは同じ)。
/// analysis/gate2_20261117/sepfast (P 58 問 × 種 1〜3: −0.7% [−2.8, +1.4]、解けた 135→135、食い違い 0) で既定にした。
fn sep_fast() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| env_def!("ENOMOTO_MIP_SEP_FAST", "1").is_some())
}

/// MIR の効き目を何度も測るための前計算 (`ENOMOTO_MIP_SEP_FAST`、HiGHS の `cmirCutGenerationHeuristic` と同じ形): 連続の項は
/// δ によらず係数が一律に `1 / (δ (1 - f0))` 倍なので、活動量と 2 乗ノルムの和を先に取り、δ ごとには整数の項だけを回す。
/// [`mir_efficacy`] と数式は同じ (足す順が違うので丸め誤差の範囲で値が違うことはある)
///
/// LP 値が 0 の項は活動量に効かない (0 を足すだけ) ので、活動量は LP 値が 0 でない項 (`sup`) だけで計り、切らない δ・今の最良に
/// 届かない δ では残りの項 (ノルムにだけ効く) を読まない (analysis/memtree_20261224。返す値はビットで同じ)
#[derive(Default)]
struct MirEval {
    /// 整数の項の係数
    int_a: Vec<f64>,
    /// LP 値が 0 でない整数の項の (`int_a` の位置, 係数, LP 値)
    sup: Vec<(u32, f64, f64)>,
    cont_act: f64,
    cont_sq: f64,
}

impl MirEval {
    fn build(&mut self, terms: &[Term]) {
        self.int_a.clear();
        self.sup.clear();
        (self.cont_act, self.cont_sq) = (0.0, 0.0);
        for t in terms {
            if t.int {
                if t.yv != 0.0 {
                    self.sup.push((self.int_a.len() as u32, t.a, t.yv));
                }
                self.int_a.push(t.a);
            } else {
                self.cont_act += t.a * t.yv;
                self.cont_sq += t.a * t.a;
            }
        }
    }

    /// δ の効き目。`min` を超えなければ `None` (`min` が負なら切るものは全部返す)
    fn efficacy(&self, beta: f64, delta: f64, min: f64) -> Option<f64> {
        self.eval(beta, delta, min, |_, a| mir_pre(a, delta), || self.int_a.iter().map(|&a| mir_pre(a, delta)))
    }

    /// `ENOMOTO_MIP_EFFFIX` の `m`: [`Self::efficacy`] と同じ値を、整数の項ごとの `a / δ` の切り捨てと端数 (`pre`、同じ δ で先に計ったもの) から計る
    /// (除算と切り捨てを省く。足す順と式は同じなので値はビットで同じ)
    fn efficacy_pre(&self, pre: &[(f64, f64)], beta: f64, delta: f64, min: f64) -> Option<f64> {
        self.eval(beta, delta, min, |p, _| pre[p as usize], || pre.iter().copied())
    }

    #[inline(always)]
    fn eval<I: Iterator<Item = (f64, f64)>>(&self, beta: f64, delta: f64, min: f64, at: impl Fn(u32, f64) -> (f64, f64), all: impl Fn() -> I) -> Option<f64> {
        let b = beta / delta;
        let f0 = b - b.floor();
        if !f0_ok(f0, delta) || b.abs() > MAX_SCALE {
            return None;
        }
        let rb = b.floor();
        let cs = 1.0 / (delta * (1.0 - f0));
        let mut act = cs * self.cont_act;
        let norm0 = cs * cs * self.cont_sq;
        let mut lb = norm0;
        for &(p, a, yv) in &self.sup {
            let (fl, fj) = at(p, a);
            let cj = fl + (fj - f0).max(0.0) / (1.0 - f0);
            act += cj * yv;
            lb += cj * cj;
        }
        let viol = act - rb;
        // ノルムは `lb` (足す項が一部) 以上なので、これで `min` に届かなければ全部を足しても届かない (1e-9 は足す順の違いの丸めの余裕)
        if viol <= 1e-6 || (min > 0.0 && viol <= min * lb.sqrt() * (1.0 - 1e-9)) {
            return None;
        }
        let mut norm = norm0;
        for (fl, fj) in all() {
            let cj = fl + (fj - f0).max(0.0) / (1.0 - f0);
            norm += cj * cj;
        }
        if norm <= 0.0 {
            return None;
        }
        Some(viol / norm.sqrt()).filter(|&e| e > min)
    }
}

/// `a / δ` の切り捨てと端数 ([`MirEval::efficacy_pre`] の `pre` の 1 項)
fn mir_pre(a: f64, delta: f64) -> (f64, f64) {
    let at = a / delta;
    (at.floor(), at - at.floor())
}

/// [`cmir_terms`] の速い版 (`ENOMOTO_MIP_SEP_FAST`): 効き目の評価に [`MirEval`] を使う
fn cmir_terms_fast(vars: &CutVars, mut terms: Vec<Term>, beta: f64) -> Option<RawCut> {
    // 入れ子で呼ばれても、内側は空の作業域になるだけ
    let mut ws = CMIR_WS.with(|c| c.take());
    let r = cmir_terms_fast_ws(vars, &mut terms, beta, &mut ws);
    CMIR_WS.with(|c| c.set(ws));
    terms_put(terms);
    r
}

fn cmir_terms_fast_ws(vars: &CutVars, terms: &mut [Term], beta: f64, ws: &mut CmirWs) -> Option<RawCut> {
    let CmirWs { ev, deltas, pre, ycoef } = ws;
    // 手間の単位 ([`crate::ticks`]): 項の数
    crate::ticks::add(crate::ticks::SEP, terms.len() as u64);
    let scipd = cmirgen('d');
    deltas.clear();
    if scipd {
        deltas.extend(scip_deltas(terms, beta));
    }
    if !scipd {
        let max_deltas = super::dyncount_cuts::val(super::dyncount_cuts::CMIR_NDELTA, tunable!("ENOMOTO_T_MIP_CMIR_NDELTA", 8usize, usize));
        for t in terms.iter() {
            if t.int && t.yv > 1e-6 && t.yv < t.yu - 1e-6 && t.a.abs() > 1e-6 {
                let d = t.a.abs();
                if !deltas.iter().any(|&e| (e - d).abs() <= 1e-9 * d) {
                    deltas.push(d);
                }
            }
            if deltas.len() >= max_deltas {
                break;
            }
        }
        if deltas.is_empty() {
            let m = terms.iter().filter(|t| t.int).map(|t| t.a.abs()).fold(0.0, f64::max);
            if m > 0.0 {
                deltas.push(m);
            }
        }
        super::dyncount_cuts::mark(super::dyncount_cuts::CMIR_NDELTA, deltas.len() > max_deltas / 2, deltas.len() >= max_deltas);
        super::dyncount_cuts::mark(super::dyncount_cuts::CMIR_NDIV, true, true);
        for i in 0..deltas.len() {
            let d = deltas[i];
            // 1/2・1/4・1/8
            for e in 1..=super::dyncount_cuts::val(super::dyncount_cuts::CMIR_NDIV, 3usize) {
                deltas.push(d / (1u64 << e) as f64);
            }
        }
    }
    let n_old = deltas.len();
    ev.build(terms);
    let mut best: Option<(f64, f64)> = None;
    let mut best_i = 0;
    let mut best_old: Option<f64> = None;
    let mut kinds: Vec<usize> = Vec::new();
    let mut i = 0;
    while i < deltas.len() {
        let delta = deltas[i];
        if let Some(eff) = ev.efficacy(beta, delta, best.map_or(-1.0, |b| b.1)) {
            if best.is_none_or(|(_, e)| eff > e) {
                best = Some((delta, eff));
                best_i = i;
            }
            if i < n_old && best_old.is_none_or(|e| eff > e) {
                best_old = Some(eff);
            }
        }
        i += 1;
        if i == n_old {
            kinds = cmirdelta_extend(terms, deltas, best.map(|b| b.0));
        }
    }
    // `CMIRGEN` の `d`: 最良の δ だけ 1/2・1/4・1/8 を試す (SCIP と同じ)
    if scipd {
        if let Some((d0, _)) = best {
            for q in [2.0, 4.0, 8.0] {
                if let Some(e) = ev.efficacy(beta, d0 / q, -1.0) {
                    if best.is_none_or(|(_, b)| e > b) {
                        best = Some((d0 / q, e));
                    }
                }
            }
        }
    }
    let (delta, mut eff) = best?;
    let eff0 = best.map_or(0.0, |b| b.1);
    // 補変数化の向きの反転 (cmir_build と同じ手順)
    let mut beta = beta;
    let mut flips_tried = 0;
    // `ENOMOTO_MIP_EFFFIX` の `m`: δ は反転の間変わらないので、整数の項の a / δ の切り捨てと端数を先に計り、反転した項だけ計り直す
    let mfast = super::efffix('m');
    let mcheck = mfast && super::efffix_check();
    pre.clear();
    if mfast {
        pre.extend(ev.int_a.iter().map(|&a| mir_pre(a, delta)));
    }
    // 反転を試すのは LP 値が正の整数の項だけなので、`ev.sup` を同じ順に進めて位置を知る
    let mut q = 0usize;
    for idx in 0..terms.len() {
        let t = terms[idx];
        if !t.int || t.yv == 0.0 {
            continue;
        }
        q += 1;
        if !t.yu.is_finite() || t.yv <= 1e-6 {
            continue;
        }
        flips_tried += 1;
        if flips_tried > 50 {
            break;
        }
        let mut t2 = t;
        t2.a = -t.a;
        t2.comp = !t.comp;
        t2.yv = t.yu - t.yv;
        let beta2 = beta - t.a * t.yu;
        let old = ev.sup[q - 1];
        let p = old.0 as usize;
        ev.sup[q - 1] = (old.0, t2.a, t2.yv);
        ev.int_a[p] = t2.a;
        let (e2, old_pre) = if mfast {
            let op = pre[p];
            pre[p] = mir_pre(t2.a, delta);
            let e = ev.efficacy_pre(pre, beta2, delta, eff + 1e-9);
            if mcheck {
                let o = ev.efficacy(beta2, delta, eff + 1e-9);
                super::efffix_report('m', o.map(f64::to_bits) == e.map(f64::to_bits), &|| format!("cmir flip efficacy {o:?} vs {e:?}"));
            }
            (e, Some(op))
        } else {
            (ev.efficacy(beta2, delta, eff + 1e-9), None)
        };
        match e2 {
            Some(e) => {
                eff = e;
                beta = beta2;
                terms[idx] = t2;
            }
            None => {
                ev.sup[q - 1] = old;
                ev.int_a[p] = old.1;
                if let Some(op) = old_pre {
                    pre[p] = op;
                }
            }
        }
    }
    let ybeta = mir_coefs_into(terms, beta, delta, ycoef)?;
    let mut coefs: Vec<(usize, f64)> = Vec::with_capacity(terms.len());
    let mut r = ybeta;
    for (t, &c) in terms.iter().zip(ycoef.iter()) {
        if c == 0.0 {
            continue;
        }
        r += unsubstitute(vars, t, c, &mut coefs);
    }
    if coefs.is_empty() {
        return None;
    }
    let mut cut = RawCut { coefs, rhs: r, kind: 0 };
    // `ENOMOTO_MIP_CMIRGEN` の診断: 今の上限 (0.995) を超える f0 のカットに印をつけて数える
    if max_frac() > 1.0 - MIN_FRAC {
        let b = beta / delta;
        let f0 = b - b.floor();
        if f0 > 1.0 - MIN_FRAC {
            use std::sync::atomic::Ordering::Relaxed;
            HF0_STATS[0].fetch_add(1, Relaxed);
            HF0_STATS[if f0 <= 0.999 { 1 } else if f0 <= 0.9999 { 2 } else { 3 }].fetch_add(1, Relaxed);
            cut.kind |= HIGH_F0;
        }
    }
    // 最良の δ の 1/2・1/4・1/8 (HIGHS) が勝ったときは新しい δ とみなさない
    if (delta - deltas[best_i]).abs() <= 1e-12 * delta {
        cmirdelta_note(&kinds, n_old, best_i, eff0, best_old, Some(&cut));
    }
    Some(cut)
}

/// 試作 `ENOMOTO_MIP_HNFCUT` ([`super::hnfcut`]): 置き換えた項のうち、単純な上下限で置き換えた整数列で合同式 `x = r + g z` の
/// あるものを `z` の項にする (係数 `a g`、右辺から定数を引く)。変えた項がなければ `None`。
/// `v = l + y` (`y = x - l`) なら `y = g (z - lz) + (r + g lz - l)`、`v = u - y` (`y = u - x`) なら `y = g (uz - z) + (u - r - g uz)`。
fn cong_terms(vars: &CutVars, tbl: &super::hnf::CongTable, terms: &[Term], beta: f64) -> Option<(Vec<Term>, f64)> {
    let mut out: Vec<Term> = terms.to_vec();
    let mut beta = beta;
    let mut changed = false;
    for t in out.iter_mut() {
        if !t.int || t.sub != Sub::Simple || !super::hnfcut::is_cong(tbl, t.k, vars.is_int, vars.lo, vars.up) {
            continue;
        }
        let (l, u, x) = (vars.lo[t.k], vars.up[t.k], vars.x[t.k]);
        let Some((lz, uz)) = super::hnfcut::z_range(tbl, t.k, l, u) else { continue };
        let (r, g) = (tbl.r[t.k] as f64, tbl.m[t.k] as f64);
        let zx = (x - r) / g;
        if !t.comp {
            if !lz.is_finite() {
                continue;
            }
            beta -= t.a * (r + g * lz - l);
            *t = Term { k: t.k, a: t.a * g, comp: false, int: true, yv: (zx - lz).max(0.0), yu: uz - lz, sub: Sub::Cong(r, g, lz, uz) };
        } else {
            if !uz.is_finite() {
                continue;
            }
            beta -= t.a * (u - r - g * uz);
            *t = Term { k: t.k, a: t.a * g, comp: true, int: true, yv: (uz - zx).max(0.0), yu: uz - lz, sub: Sub::Cong(r, g, lz, uz) };
        }
        changed = true;
    }
    changed.then_some((out, beta))
}

/// 生のカットの効き目 (`x` での違反量 / 係数のノルム。同じ変数の係数はまとめる)。違反しなければ 0
fn raw_efficacy(vars: &CutVars, c: &RawCut) -> f64 {
    let mut v = c.coefs.clone();
    v.sort_by_key(|e| e.0);
    let (mut act, mut nrm) = (0.0, 0.0);
    let mut i = 0;
    while i < v.len() {
        let k = v[i].0;
        let mut a = 0.0;
        while i < v.len() && v[i].0 == k {
            a += v[i].1;
            i += 1;
        }
        act += a * vars.x[k];
        nrm += a * a;
    }
    if nrm <= 0.0 {
        return 0.0;
    }
    ((act - c.rhs) / nrm.sqrt()).max(0.0)
}

/// [`cmir_terms`] に試作 `ENOMOTO_MIP_HNFCUT` の置き換えを足したもの: 合同式の表があり、項に合同式の列があれば、置き換えた空間と
/// 元の空間の両方で CMIR を作り、効き目の大きい方を返す (表がなければ [`cmir_terms`] と同じ)
/// 試作 `ENOMOTO_MIP_HNFCUT` の `p`: 置き換えた方を選ばず、両方 (違反するもの) を候補として返す (選びは呼び出し側の既定の仕組みに任せる)
fn cmir_terms_hnfcut(vars: &CutVars, terms: Vec<Term>, beta: f64) -> Vec<RawCut> {
    // 手間の単位 ([`crate::ticks`]): 項の数
    crate::ticks::add(crate::ticks::SEP, terms.len() as u64);
    let ct = super::hnfcut::with_cmir_table(|t| t.and_then(|t| cong_terms(vars, t, &terms, beta)));
    let Some((cterms, cbeta)) = ct else {
        return cmir_terms(vars, terms, beta).into_iter().collect();
    };
    let both = super::hnfcut::add_both();
    use super::hnfcut::{stat, EFF};
    stat(0);
    if super::hnfcut::in_tab() {
        stat(8);
    }
    let orig = cmir_terms(vars, terms, beta);
    let cong = cmir_terms(vars, cterms, cbeta);
    match (orig, cong) {
        (None, None) => Vec::new(),
        (Some(o), None) => {
            stat(2);
            vec![o]
        }
        (None, Some(c)) => {
            stat(3);
            vec![c]
        }
        (Some(o), Some(c)) => {
            let (eo, ec) = (raw_efficacy(vars, &o), raw_efficacy(vars, &c));
            // 同点 (相対 1e-3 以内) なら元の方 (置き換えた方は係数が 1/g の分数になり、数値の上で不利なことがある)
            if ec > eo * (1.0 + 1e-3) + 1e-9 {
                stat(1);
                EFF[0].fetch_add((ec * 1e6) as u64, std::sync::atomic::Ordering::Relaxed);
                EFF[1].fetch_add((eo * 1e6) as u64, std::sync::atomic::Ordering::Relaxed);
                if both {
                    vec![o, c]
                } else {
                    vec![c]
                }
            } else {
                vec![o]
            }
        }
    }
}

/// [`cmir`] の本体 (置き換え済みの項と右辺から)。
fn cmir_terms(vars: &CutVars, terms: Vec<Term>, beta: f64) -> Option<RawCut> {
    // 手間の単位 ([`crate::ticks`]): 項の数
    crate::ticks::add(crate::ticks::SEP, terms.len() as u64);
    if !terms.iter().any(|t| t.int) {
        return None;
    }
    // 診断 `ENOMOTO_MIP_CMIRDUMP=N` (analysis/cmirgen_20261122): 置き換えた後の項 (係数, LP 値, 上限, 整数か) と右辺を最初の N 回だけ
    // `CMIRDUMP {..}` と出す (同じ項で当方と SCIP の δ の選び方・補数の反転・f0 の範囲を Python で比べるため)
    if let Some(nmax) = env_str!("ENOMOTO_MIP_CMIRDUMP").and_then(|v| v.parse::<u64>().ok()) {
        static CNT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
        if CNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed) < nmax {
            let ts: Vec<String> = terms.iter().map(|t| format!("[{:e},{:e},{:e},{}]", t.a, t.yv, if t.yu.is_finite() { t.yu } else { 1e300 }, t.int as u8)).collect();
            eprintln!("CMIRDUMP {{\"beta\":{:e},\"t\":[{}]}}", beta, ts.join(","));
        }
    }
    if sep_fast() {
        return cmir_terms_fast(vars, terms, beta);
    }
    // 2. delta の候補: LP 値が境界の内側にある整数変数の係数
    // (試作 `ENOMOTO_MIP_CMIRGEN` の `d` は速い版 [`cmir_terms_fast`] でだけ使う)
    let mut deltas: Vec<f64> = Vec::new();
    for t in &terms {
        if t.int && t.yv > 1e-6 && t.yv < t.yu - 1e-6 && t.a.abs() > 1e-6 {
            let d = t.a.abs();
            if !deltas.iter().any(|&e| (e - d).abs() <= 1e-9 * d) {
                deltas.push(d);
            }
        }
        if deltas.len() >= 8 {
            break;
        }
    }
    if deltas.is_empty() {
        // 整数変数の係数の最大値で試す
        let m = terms.iter().filter(|t| t.int).map(|t| t.a.abs()).fold(0.0, f64::max);
        if m > 0.0 {
            deltas.push(m);
        }
    }
    let base_deltas = deltas.clone();
    for d in base_deltas {
        for div in [2.0, 4.0, 8.0] {
            deltas.push(d / div);
        }
    }
    // 試作 `ENOMOTO_MIP_CMIRDELTA`: 同時ディオファントス近似で作った δ を足す (既定では足さない)
    // (既存の候補を先に評価し、その最良の δ を渡してから新しい候補を足して評価する)
    let n_old = deltas.len();
    // 3. 各 delta で MIR を作り、違反量 / ノルムの最大のものを選ぶ
    let mut best: Option<(f64, f64)> = None; // (delta, efficacy)
    let mut best_i = 0;
    let mut best_old: Option<f64> = None;
    let mut kinds: Vec<usize> = Vec::new();
    let mut i = 0;
    while i < deltas.len() {
        let delta = deltas[i];
        if let Some(eff) = mir_efficacy(&terms, beta, delta) {
            if best.is_none_or(|(_, e)| eff > e) {
                best = Some((delta, eff));
                best_i = i;
            }
            if i < n_old && best_old.is_none_or(|e| eff > e) {
                best_old = Some(eff);
            }
        }
        i += 1;
        if i == n_old {
            kinds = cmirdelta_extend(&terms, &mut deltas, best.map(|b| b.0));
        }
    }
    let (delta, eff) = best?;
    let cut = cmir_build(vars, terms, beta, delta, eff);
    cmirdelta_note(&kinds, n_old, best_i, eff, best_old, cut.as_ref());
    cut
}

/// 試作 `ENOMOTO_MIP_CMIRDELTA` の δ の候補を `deltas` の後ろに足し、足したものの作り方を返す (使わなければ空)
/// (`best_old` は既存の候補の最良の δ)
fn cmirdelta_extend(terms: &[Term], deltas: &mut Vec<f64>, best_old: Option<f64>) -> Vec<usize> {
    // 候補を作らないと先に分かるとき (切・既定の `n` で既存の最良がない・時間の枠を使い切った) は、整数の項を集めずに戻る
    // (毎回集めてから捨てていた。analysis/copyaudit_20261213。戻り値は集めた場合と同じ空)
    if super::cmirdelta::extra_is_empty(best_old) {
        return Vec::new();
    }
    let extra = super::cmirdelta::extra_deltas(terms.iter().filter(|t| t.int).map(|t| (t.a, t.yv, t.yu)), deltas, best_old);
    deltas.extend(extra.iter().map(|e| e.0));
    extra.into_iter().map(|e| e.1).collect()
}

/// 試作 `ENOMOTO_MIP_CMIRDELTA`: 選んだ δ が新しい候補 (`n_old` 番目以降) なら数え、そのカットを覚える
fn cmirdelta_note(kinds: &[usize], n_old: usize, best_i: usize, eff: f64, best_old: Option<f64>, cut: Option<&RawCut>) {
    if kinds.is_empty() || best_i < n_old {
        return;
    }
    super::cmirdelta::note_win(kinds[best_i - n_old], eff, best_old);
    if let Some(c) = cut {
        super::cmirdelta::note_new_raw(&c.coefs, c.rhs);
    }
}

/// δ を決めた後の CMIR: 補変数化の向きを 1 つずつ反転して効き目が上がるか試し、切除平面を作って元の変数に戻す。
fn cmir_build(vars: &CutVars, terms: Vec<Term>, beta: f64, delta: f64, eff: f64) -> Option<RawCut> {
    let mut eff = eff;
    // 4. 補変数化の向きを 1 つずつ反転して改善するか試す (両側有限の整数変数のみ)
    let mut terms = terms;
    let mut beta = beta;
    let mut flips_tried = 0;
    for idx in 0..terms.len() {
        let t = terms[idx];
        if !t.int || !t.yu.is_finite() || t.yv <= 1e-6 {
            continue;
        }
        // 長い行で手間が 2 乗にならないよう、試す数を制限する
        flips_tried += 1;
        if flips_tried > 50 {
            break;
        }
        // y' = yu - y: a y = a yu - a y'
        let mut t2 = t;
        t2.a = -t.a;
        t2.comp = !t.comp;
        t2.yv = t.yu - t.yv;
        let beta2 = beta - t.a * t.yu;
        let old = terms[idx];
        terms[idx] = t2;
        match mir_efficacy(&terms, beta2, delta) {
            Some(e) if e > eff + 1e-9 => {
                eff = e;
                beta = beta2;
            }
            _ => terms[idx] = old,
        }
    }
    // 5. 切除平面を作って元の変数に戻す
    let (ycoef, ybeta) = mir_coefs(&terms, beta, delta)?;
    let mut coefs: Vec<(usize, f64)> = Vec::with_capacity(terms.len());
    let mut r = ybeta;
    for (t, &c) in terms.iter().zip(&ycoef) {
        if c == 0.0 {
            continue;
        }
        r += unsubstitute(vars, t, c, &mut coefs);
    }
    if coefs.is_empty() {
        return None;
    }
    Some(RawCut { coefs, rhs: r, kind: 0 })
}

/// MIR の係数 (y について) と右辺。`f0` が極端なら `None`。
fn mir_coefs(terms: &[Term], beta: f64, delta: f64) -> Option<(Vec<f64>, f64)> {
    let mut c = Vec::new();
    mir_coefs_into(terms, beta, delta, &mut c).map(|b| (c, b))
}

/// [`mir_coefs`] の係数を `c` に書く
fn mir_coefs_into(terms: &[Term], beta: f64, delta: f64, c: &mut Vec<f64>) -> Option<f64> {
    let b = beta / delta;
    let f0 = b - b.floor();
    if !f0_ok(f0, delta) || b.abs() > MAX_SCALE {
        return None;
    }
    c.clear();
    c.reserve(terms.len());
    for t in terms {
        let at = t.a / delta;
        if t.int {
            let fj = at - at.floor();
            c.push(at.floor() + (fj - f0).max(0.0) / (1.0 - f0));
        } else {
            // 残っている連続変数は係数が負
            c.push(at / (1.0 - f0));
        }
    }
    Some(b.floor())
}

/// MIR の効き目 (y 空間での違反量 / 係数のノルム)。違反しなければ `None`。
fn mir_efficacy(terms: &[Term], beta: f64, delta: f64) -> Option<f64> {
    // mir_coefs と同じ計算を、係数の配列を作らずに行う (呼び出しが多いので。結果は同じ)
    let b = beta / delta;
    let f0 = b - b.floor();
    if !f0_ok(f0, delta) || b.abs() > MAX_SCALE {
        return None;
    }
    let rb = b.floor();
    let mut act = 0.0;
    let mut norm = 0.0;
    for t in terms {
        let at = t.a / delta;
        let cj = if t.int {
            let fj = at - at.floor();
            at.floor() + (fj - f0).max(0.0) / (1.0 - f0)
        } else {
            at / (1.0 - f0)
        };
        act += cj * t.yv;
        norm += cj * cj;
    }
    let viol = act - rb;
    if viol <= 1e-6 || norm <= 0.0 {
        return None;
    }
    Some(viol / norm.sqrt())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// [`intbin_cmir`]: 乱数の 1 行 (幅 1〜6 の整数列 3 本と、ときどき連続列 1 本) で、カットが行の整数解を 1 つも切らず、LP の点を切ること
    #[test]
    fn intbin_cut_keeps_all_integer_points() {
        let mut s = 0x1234_5678_9abc_def1u64;
        let mut rnd = |n: u64| {
            s ^= s << 13;
            s ^= s >> 7;
            s ^= s << 17;
            s % n
        };
        let (mut made, mut better) = (0, 0);
        for _ in 0..60000 {
            let lo: Vec<f64> = (0..4).map(|_| rnd(5) as f64 - 2.0).collect();
            let up: Vec<f64> = lo.iter().map(|l| l + 1.0 + rnd(6) as f64).collect();
            let is_int = [true, true, true, false];
            let cont = rnd(3) == 0;
            let mut base: Vec<(usize, f64)> = (0..3).map(|k| (k, (rnd(41) as f64 - 20.0) / [1.0, 2.0, 7.0][rnd(3) as usize])).filter(|t| t.1 != 0.0).collect();
            if cont {
                base.push((3, -1.0 - rnd(4) as f64));
            }
            if base.is_empty() {
                continue;
            }
            // LP の点: 1 本だけ小数にして、行をちょうど等号で満たす
            let mut x: Vec<f64> = (0..4).map(|k| lo[k] + rnd((up[k] - lo[k]) as u64 + 1) as f64).collect();
            let k = base[rnd(base.len() as u64) as usize].0;
            x[k] = lo[k] + (up[k] - lo[k]) * (1 + rnd(98)) as f64 / 99.0;
            x[3] = lo[3];
            let rhs: f64 = base.iter().map(|&(j, a)| a * x[j]).sum();
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: None, imp: None, rc: None };
            let Some((terms, beta)) = substitute(&vars, &base, rhs) else { continue };
            let old = cmir_terms(&vars, terms.clone(), beta);
            let Some(c) = intbin_cmir(&vars, terms, beta) else { continue };
            made += 1;
            assert!(raw_efficacy(&vars, &c) > 0.0);
            better += (raw_efficacy(&vars, &c) > 1.01 * old.map_or(0.0, |o| raw_efficacy(&vars, &o))) as usize;
            let val = |v: &[(usize, f64)], p: &[f64]| v.iter().map(|&(j, a)| a * p[j]).sum::<f64>();
            let r = |k: usize| (0..=(up[k] - lo[k]) as usize).map(move |i| i as f64);
            for a in r(0) {
                for b in r(1) {
                    for d in r(2) {
                        // 連続列は両端と、行を等号にする値
                        let mut p = [lo[0] + a, lo[1] + b, lo[2] + d, lo[3]];
                        let mut ends = vec![lo[3], up[3]];
                        if let Some(&(_, q)) = base.iter().find(|t| t.0 == 3) {
                            p[3] = 0.0;
                            ends.push(((rhs - val(&base, &p)) / q).clamp(lo[3], up[3]));
                        }
                        for e in ends {
                            p[3] = e;
                            if val(&base, &p) <= rhs + 1e-9 {
                                assert!(val(&c.coefs, &p) <= c.rhs + 1e-6, "{base:?} <= {rhs}, cut {:?} <= {}, point {p:?}", c.coefs, c.rhs);
                            }
                        }
                    }
                }
            }
        }
        assert!(made > 10000 && better > 1000, "{made} {better}");
    }

    /// [`trunc_cut`]: 乱数の 1 行 (整数列 3 本と連続列 1 本、係数は両方の符号) で、行を満たす点を 1 つも切らず、LP の点を切ること
    #[test]
    fn trunc_cut_keeps_all_feasible_points() {
        let mut s = 0x0f1e_2d3c_4b5a_6978u64;
        let mut rnd = |n: u64| {
            s ^= s << 13;
            s ^= s >> 7;
            s ^= s << 17;
            s % n
        };
        let mut made = 0;
        for _ in 0..60000 {
            let lo: Vec<f64> = (0..4).map(|_| rnd(3) as f64 - 1.0).collect();
            let up: Vec<f64> = lo.iter().map(|l| l + 1.0 + rnd(3) as f64).collect();
            let is_int = [true, true, true, false];
            let mut base: Vec<(usize, f64)> = (0..3).map(|k| (k, (rnd(41) as f64 - 20.0) / [1.0, 2.0, 7.0][rnd(3) as usize])).filter(|t| t.1 != 0.0).collect();
            if rnd(2) == 0 {
                base.push((3, rnd(9) as f64 - 4.5));
            }
            if base.is_empty() {
                continue;
            }
            let mut x: Vec<f64> = (0..4).map(|k| lo[k] + rnd((up[k] - lo[k]) as u64 + 1) as f64).collect();
            let k = base[rnd(base.len() as u64) as usize].0;
            x[k] = lo[k] + (up[k] - lo[k]) * (1 + rnd(98)) as f64 / 99.0;
            let val = |v: &[(usize, f64)], p: &[f64]| v.iter().map(|&(j, a)| a * p[j]).sum::<f64>();
            let rhs = val(&base, &x);
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: None, imp: None, rc: None };
            let Some(c) = trunc_cut(&vars, &base, rhs) else { continue };
            made += 1;
            assert!(val(&c.coefs, &x) > c.rhs);
            for q in 0..64 {
                let mut p: Vec<f64> = (0..3).map(|k| lo[k] + ((q >> (2 * k)) & 3) as f64).collect();
                if (0..3).any(|k| p[k] > up[k]) {
                    continue;
                }
                // 連続列は両端と、行を等号にする値
                p.push(0.0);
                let mut ends = vec![lo[3], up[3]];
                if let Some(&(_, a)) = base.iter().find(|t| t.0 == 3) {
                    ends.push(((rhs - val(&base, &p)) / a).clamp(lo[3], up[3]));
                }
                for e in ends {
                    p[3] = e;
                    if val(&base, &p) <= rhs + 1e-9 {
                        assert!(val(&c.coefs, &p) <= c.rhs + 1e-6, "{base:?} <= {rhs}, cut {:?} <= {}, point {p:?}", c.coefs, c.rhs);
                    }
                }
            }
        }
        assert!(made > 1000, "{made}");
    }

    /// 係数 -9e-13 でも上限 1e12 なら値は -0.9。境界で右辺に移すので、CMIR は実行可能な整数点を切らない
    /// [`base_rhs_noise`] が、最小の |係数| を畳んで [`sum_noise`] に渡す元の形と、ビットまで同じ値を返すこと (乱数の行、係数と点の桁は広く取る)
    #[test]
    fn base_rhs_noise_same_as_min_fold() {
        let mut s = 0x9e37_79b9_7f4a_7c15u64;
        let mut rnd = || {
            s ^= s << 13;
            s ^= s >> 7;
            s ^= s << 17;
            (s >> 11) as f64 / (1u64 << 53) as f64
        };
        let mut hit = 0;
        for _ in 0..20000 {
            let n = 1 + (rnd() * 12.0) as usize;
            let wide = rnd() * 14.0;
            let lo = vec![0.0; n];
            let up: Vec<f64> = (0..n).map(|_| if rnd() < 0.3 { 0.0 } else { 1.0 }).collect();
            let x: Vec<f64> = (0..n).map(|_| rnd() * 10f64.powf(rnd() * wide)).collect();
            let base: Vec<(usize, f64)> = (0..n).map(|k| (k, (rnd() - 0.5) * 10f64.powf(rnd() * 12.0 - 8.0))).collect();
            let is_int = vec![false; n];
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: None, imp: None, rc: None };
            let mag: f64 = base.iter().map(|&(k, a)| (a * x[k]).abs()).sum();
            let old = sum_noise(mag, || base.iter().filter(|&&(k, a)| a.abs() > 1e-6 && lo[k] != up[k]).fold(f64::INFINITY, |m, t| m.min(t.1.abs())));
            let new = base_rhs_noise(&vars, &base);
            assert_eq!(old.to_bits(), new.to_bits());
            hit += (new > 0.0) as usize;
        }
        assert!(hit > 100 && hit < 19900, "両方の側が出ていない: {hit}");
    }

    #[test]
    fn tiny_coefficient_of_a_wide_column_is_moved_to_the_rhs() {
        let (lo, up, x) = ([0.0, 0.0], [10.0, 1.0e12], [0.5, 0.0]);
        for wide_int in [false, true] {
            let is_int = [true, wide_int];
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: None, imp: None, rc: None };
            let base = [(0, 1.0), (1, -9.0e-13)];
            let (_, beta) = substitute(&vars, &base, 0.5).unwrap();
            assert!((beta - 1.4).abs() < 1e-9, "beta {beta}");
            // x0 = 1、x1 = 1e12 は 1 - 0.9 <= 0.5 を満たす
            if let Some(c) = cmir(&vars, &base, 0.5) {
                let a: f64 = c.coefs.iter().map(|&(j, v)| v * [1.0, 1.0e12][j]).sum();
                assert!(a <= c.rhs + 1e-6, "{:?} {}", c.coefs, c.rhs);
            }
        }
        assert_eq!(small_term_min(1e-14, f64::NEG_INFINITY, 0.0, NOISE_REL), Some(0.0));
        assert_eq!(small_term_min(1e-12, f64::NEG_INFINITY, 0.0, NOISE_REL), None);
        assert_eq!(small_term_min(-4e-15, 0.0, 5.8e13, 6e-14), Some(-4e-15 * 5.8e13));
    }

    #[test]
    fn cover_on_knapsack() {
        // 3x0 + 4x1 + 5x2 <= 7 (0-1)、LP 点 (1, 1, 0) は違反しない; (0.8, 0.8, 0.2) なら cover {0,1}: x0 + x1 <= 1 ... 拡張で x2 も
        let lo = [0.0; 3];
        let up = [1.0; 3];
        let is_int = [true; 3];
        let x = [0.9, 0.9, 0.2];
        let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: None, imp: None, rc: None };
        let cut = extended_cover(&vars, &[(0, 3.0), (1, 4.0), (2, 5.0)], 6.0).expect("cover");
        let act: f64 = cut.coefs.iter().map(|&(k, c)| c * x[k]).sum();
        assert!(act > cut.rhs + 1e-6);
        for pt in [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [0.0, 0.0, 0.0]] {
            let a: f64 = cut.coefs.iter().map(|&(k, c)| c * pt[k]).sum();
            assert!(a <= cut.rhs + 1e-9);
        }
    }

    #[test]
    fn mir_with_variable_upper_bound() {
        // x continuous in [0, 100], y binary, x <= 10 y (VUB), base row x >= 3. LP point (3, 0.3)
        // → with the VUB substitution the cut is y >= 1
        let lo = [0.0, 0.0];
        let up = [100.0, 1.0];
        let is_int = [false, true];
        let x = [3.0, 0.3];
        let vb = VarBounds::from_rows(2, &is_int, &[vec![(0, 1.0), (1, -10.0)]], &[f64::NEG_INFINITY], &[0.0]);
        assert_eq!(vb.vub[0], vec![(1, 10.0, 0.0)]);
        let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: Some(&vb), imp: None, rc: None };
        let cut = cmir(&vars, &[(0, -1.0)], -3.0).expect("cut");
        let act: f64 = cut.coefs.iter().map(|&(k, c)| c * x[k]).sum();
        assert!(act > cut.rhs + 1e-6, "LP point must be cut off");
        for pt in [[3.0, 1.0], [10.0, 1.0], [5.0, 1.0]] {
            let a: f64 = cut.coefs.iter().map(|&(k, c)| c * pt[k]).sum();
            assert!(a <= cut.rhs + 1e-9, "valid point {pt:?} cut off: {a} > {}", cut.rhs);
        }
        // without the VUB no cut exists (the row has no integer variable)
        let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: None, imp: None, rc: None };
        assert!(cmir(&vars, &[(0, -1.0)], -3.0).is_none());
    }

    #[test]
    fn flow_cover_textbook_example() {
        // x1 <= 3 y1, x2 <= 5 y2, x1 + x2 <= 6、LP 点 (3, 3, 1, 0.6) → x1 + x2 - y1 - 3 y2 <= 2 相当
        let lo = [0.0, 0.0, 0.0, 0.0];
        let up = [3.0, 5.0, 1.0, 1.0];
        let is_int = [false, false, true, true];
        let x = [3.0, 3.0, 1.0, 0.6];
        let vb = VarBounds::from_rows(4, &is_int, &[vec![(0, 1.0), (2, -3.0)], vec![(1, 1.0), (3, -5.0)]], &[f64::NEG_INFINITY; 2], &[0.0; 2]);
        let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: Some(&vb), imp: None, rc: None };
        let cut = lifted_flow_cover(&vars, &[(0, 1.0), (1, 1.0)], 6.0).expect("flow cover");
        let act: f64 = cut.coefs.iter().map(|&(k, c)| c * x[k]).sum();
        assert!(act > cut.rhs + 0.5, "violation {} too small", act - cut.rhs);
        for pt in [[3.0, 3.0, 1.0, 1.0], [1.0, 5.0, 1.0, 1.0], [3.0, 0.0, 1.0, 0.0], [0.0, 5.0, 0.0, 1.0], [0.0, 0.0, 0.0, 0.0]] {
            let a: f64 = cut.coefs.iter().map(|&(k, c)| c * pt[k]).sum();
            assert!(a <= cut.rhs + 1e-9, "valid point {pt:?} cut off");
        }
    }

    /// `cmir_terms_fast` (`ENOMOTO_MIP_SEP_FAST`) が従来の `cmir_terms` と同じカットを作ることを乱数の行で確かめる
    #[test]
    fn cmir_fast_matches_old() {
        let mut seed = 987654321u64;
        let mut rnd = || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed >> 11) as f64 / (1u64 << 53) as f64
        };
        let (mut same, mut both_none) = (0, 0);
        for _case in 0..5000 {
            let n = 2 + (rnd() * 12.0) as usize;
            let mut lo = vec![0.0; n];
            let mut up = vec![0.0; n];
            let mut is_int = vec![false; n];
            let mut x = vec![0.0; n];
            let mut base = Vec::new();
            for k in 0..n {
                is_int[k] = rnd() < 0.7;
                up[k] = if is_int[k] { (1.0 + (rnd() * 5.0).floor()).max(1.0) } else { 1.0 + rnd() * 10.0 };
                lo[k] = if rnd() < 0.3 { -(rnd() * 3.0).floor() } else { 0.0 };
                x[k] = lo[k] + rnd() * (up[k] - lo[k]);
                if rnd() < 0.2 {
                    x[k] = if rnd() < 0.5 { lo[k] } else { up[k] };
                }
                let a = (rnd() * 20.0 - 10.0) * if rnd() < 0.5 { 1.0 } else { 0.37 };
                base.push((k, a));
            }
            let act: f64 = base.iter().map(|&(k, a)| a * x[k]).sum();
            let rhs = act - rnd() * 0.5;
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: None, imp: None, rc: None };
            let Some((terms, beta)) = substitute(&vars, &base, rhs) else { continue };
            let old = cmir_terms(&vars, terms.clone(), beta);
            let fast = if terms.iter().any(|t| t.int) { cmir_terms_fast(&vars, terms, beta) } else { None };
            match (old, fast) {
                (None, None) => both_none += 1,
                (Some(o), Some(f)) => {
                    // 効き目の同じ δ が複数あると丸め誤差でどちらを選ぶかが変わり、同じカットの定数倍になることがあるので、
                    // 最大係数で割ってから比べる
                    assert_eq!(o.coefs.len(), f.coefs.len());
                    let so = o.coefs.iter().fold(0.0f64, |m, &(_, v)| m.max(v.abs()));
                    let sf = f.coefs.iter().fold(0.0f64, |m, &(_, v)| m.max(v.abs()));
                    for (p, q) in o.coefs.iter().zip(&f.coefs) {
                        assert_eq!(p.0, q.0);
                        assert!((p.1 / so - q.1 / sf).abs() <= 1e-9, "{:?} {:?}", o.coefs, f.coefs);
                    }
                    assert!((o.rhs / so - f.rhs / sf).abs() <= 1e-9 * (1.0 + (o.rhs / so).abs()));
                    same += 1;
                }
                (o, f) => panic!("old {:?} fast {:?}", o.map(|c| c.coefs), f.map(|c| c.coefs)),
            }
        }
        assert!(same > 500, "same {same} none {both_none}");
    }

    /// 乱数の単一行 (変数上限つきフロー・0-1 変数・有界な連続変数) で、lifted flow cover が全ての混合整数
    /// 実行可能点で成り立つことを総当たりで確かめる。
    #[test]
    fn flow_cover_random_validity() {
        let mut seed = 12345u64;
        let mut rnd = || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed >> 11) as f64 / (1u64 << 53) as f64
        };
        let mut cuts_found = 0;
        for _case in 0..3000 {
            // 変数: 0-1 変数 nb 個、連続変数 nc 個 (うち一部は 0-1 変数の変数上限つき)
            let nb = 1 + (rnd() * 4.0) as usize;
            let nc = (rnd() * 4.0) as usize;
            let n = nb + nc;
            let mut lo = vec![0.0; n];
            let mut up = vec![1.0; n];
            let mut is_int = vec![true; n];
            let mut vub_rows: Vec<Vec<(usize, f64)>> = Vec::new();
            let mut vub_of: Vec<Option<(usize, f64)>> = vec![None; n];
            let mut used = vec![false; nb];
            for k in nb..n {
                is_int[k] = false;
                let cap = (1.0 + (rnd() * 8.0).floor()).max(1.0);
                // 変数上限に使う 0-1 変数 (行には入れない)
                let y = (rnd() * nb as f64) as usize % nb;
                if rnd() < 0.7 && !used[y] {
                    used[y] = true;
                    lo[k] = 0.0;
                    up[k] = cap;
                    vub_rows.push(vec![(k, 1.0), (y, -cap)]);
                    vub_of[k] = Some((y, cap));
                } else {
                    lo[k] = -(rnd() * 3.0).floor();
                    up[k] = lo[k] + cap;
                }
            }
            // 行: 変数上限に使われない 0-1 変数と、全ての連続変数
            let mut base: Vec<(usize, f64)> = Vec::new();
            for k in 0..n {
                if k < nb && used[k] {
                    continue;
                }
                if rnd() < 0.85 {
                    let a = ((rnd() - 0.35) * 10.0).round();
                    if a != 0.0 {
                        base.push((k, a));
                    }
                }
            }
            if base.is_empty() {
                continue;
            }
            let rhs = ((rnd() - 0.2) * 12.0).round();
            // LP 点: 範囲内の乱数 (変数上限も満たす)
            let mut x = vec![0.0; n];
            for k in 0..n {
                x[k] = lo[k] + rnd() * (up[k] - lo[k]);
            }
            for k in nb..n {
                if let Some((y, d)) = vub_of[k] {
                    x[k] = x[k].min(d * x[y]);
                }
            }
            let vb = VarBounds::from_rows(n, &is_int, &vub_rows, &vec![f64::NEG_INFINITY; vub_rows.len()], &vec![0.0; vub_rows.len()]);
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: Some(&vb), imp: None, rc: None };
            let Some(cut) = lifted_flow_cover(&vars, &base, rhs) else { continue };
            cuts_found += 1;
            let ccoef = |k: usize| cut.coefs.iter().filter(|&&(j, _)| j == k).map(|&(_, c)| c).sum::<f64>();
            // 0-1 変数を全て列挙し、連続変数は箱 ∩ 行 の頂点 (高々 1 つが境界の内側) を列挙して最大違反を調べる
            let conts: Vec<usize> = (nb..n).collect();
            for mask in 0..(1u32 << nb) {
                let yv: Vec<f64> = (0..nb).map(|i| ((mask >> i) & 1) as f64).collect();
                let box_of = |k: usize| -> (f64, f64) {
                    match vub_of[k] {
                        Some((y, d)) => (0.0, d * yv[y]),
                        None => (lo[k], up[k]),
                    }
                };
                let a_of = |k: usize| base.iter().filter(|&&(j, _)| j == k).map(|&(_, a)| a).sum::<f64>();
                let row_bin: f64 = (0..nb).map(|k| a_of(k) * yv[k]).sum();
                let cut_bin: f64 = (0..nb).map(|k| ccoef(k) * yv[k]).sum();
                let nc = conts.len();
                for free in 0..=nc {
                    for bmask in 0..(1u32 << nc) {
                        let mut xc = vec![0.0; nc];
                        for (t, &k) in conts.iter().enumerate() {
                            let (l, u) = box_of(k);
                            xc[t] = if (bmask >> t) & 1 == 1 { u } else { l };
                        }
                        if free < nc {
                            // 自由な 1 変数で行を等号にする
                            let k = conts[free];
                            let a = a_of(k);
                            if a == 0.0 {
                                continue;
                            }
                            let rest: f64 = conts.iter().enumerate().filter(|&(t, _)| t != free).map(|(t, &j)| a_of(j) * xc[t]).sum();
                            let v = (rhs - row_bin - rest) / a;
                            let (l, u) = box_of(k);
                            if v < l - 1e-9 || v > u + 1e-9 {
                                continue;
                            }
                            xc[free] = v;
                        }
                        let row: f64 = row_bin + conts.iter().enumerate().map(|(t, &k)| a_of(k) * xc[t]).sum::<f64>();
                        if row > rhs + 1e-9 {
                            continue;
                        }
                        let lhs = cut_bin + conts.iter().enumerate().map(|(t, &k)| ccoef(k) * xc[t]).sum::<f64>();
                        assert!(
                            lhs <= cut.rhs + 1e-6,
                            "invalid flow cover: base {base:?} <= {rhs}, vubs {vub_of:?}, bounds {lo:?} {up:?}, x* {x:?}\n cut {:?} <= {}\n point y {yv:?} x {xc:?}: {lhs}",
                            cut.coefs,
                            cut.rhs
                        );
                    }
                }
            }
        }
        assert!(cuts_found > 100, "only {cuts_found} cuts generated");
    }

    #[test]
    fn mir_on_simple_row() {
        // x integer in [0, 10], y continuous >= 0: x - y <= 2.5, LP point (2.5, 0) → cut x - 2y <= 2
        let lo = [0.0, 0.0];
        let up = [10.0, f64::INFINITY];
        let is_int = [true, false];
        let x = [2.5, 0.0];
        let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: None, imp: None, rc: None };
        let cut = cmir(&vars, &[(0, 1.0), (1, -1.0)], 2.5).expect("cut");
        let act: f64 = cut.coefs.iter().map(|&(k, c)| c * x[k]).sum();
        assert!(act > cut.rhs + 1e-6, "LP point must be cut off");
        // 整数点 (2, 0), (3, 0.5) は満たす
        for pt in [[2.0, 0.0], [3.0, 0.5], [5.0, 2.5]] {
            let a: f64 = cut.coefs.iter().map(|&(k, c)| c * pt[k]).sum();
            assert!(a <= cut.rhs + 1e-9, "valid point {pt:?} cut off: {a} > {}", cut.rhs);
        }
    }
}

/// 拡張カバー不等式 (lifted cover の簡略版): 置き換え後の式が 0-1 変数だけのナップサック
/// `sum a_k y_k <= beta` なら、LP 値の大きい順にカバー C (`sum_C a_k > beta`) を作り、
/// `sum_{E(C)} y_k <= |C| - 1` (`E(C)` は C と、C の最大係数以上の係数の変数) を作る。
pub fn extended_cover(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Option<RawCut> {
    let (terms, beta) = substitute(vars, base, rhs)?;
    extended_cover_terms(vars, &terms, beta)
}

/// [`extended_cover`] を、置き換えた項 (`substitute(vars, base, rhs)` の結果) から作る (`ENOMOTO_MIP_EFFFIX` の `e`: [`generate_cuts`] が
/// CMIR のために置き換えた項を使い回し、置き換えをやり直さない)
fn extended_cover_terms(vars: &CutVars, terms: &[Term], beta: f64) -> Option<RawCut> {
    // 0-1 変数だけ (連続変数の項が残っていればナップサックではない)
    if terms.is_empty() || terms.iter().any(|t| !t.int || t.yu != 1.0) {
        return None;
    }
    // 係数を正にそろえる (負の係数の y は 1 - y に置き換える)
    let mut items: Vec<(usize, f64, bool, f64)> = Vec::with_capacity(terms.len()); // (項の番号, 係数, 反転, y の LP 値)
    let mut b = beta;
    for (idx, t) in terms.iter().enumerate() {
        if t.a > 0.0 {
            items.push((idx, t.a, false, t.yv));
        } else if t.a < 0.0 {
            b -= t.a;
            items.push((idx, -t.a, true, 1.0 - t.yv));
        }
    }
    if b < 0.0 {
        return None;
    }
    // カバー: LP 値の大きい順 (同点は係数の大きい順)
    let mut order: Vec<usize> = (0..items.len()).collect();
    order.sort_by(|&x, &y| items[y].3.total_cmp(&items[x].3).then(items[y].1.total_cmp(&items[x].1)));
    let mut sum = 0.0;
    let mut cover: Vec<usize> = Vec::new();
    for &k in &order {
        cover.push(k);
        sum += items[k].1;
        if sum > b + 1e-9 * (1.0 + b.abs()) {
            break;
        }
    }
    if sum <= b + 1e-9 * (1.0 + b.abs()) {
        return None;
    }
    let amax = cover.iter().map(|&k| items[k].1).fold(0.0, f64::max);
    let mut in_cover = vec![false; items.len()];
    for &k in &cover {
        in_cover[k] = true;
    }
    let ext: Vec<usize> = (0..items.len()).filter(|&k| in_cover[k] || items[k].1 >= amax).collect();
    let rhs_y = cover.len() as f64 - 1.0;
    let act: f64 = ext.iter().map(|&k| items[k].3).sum();
    if act <= rhs_y + 1e-6 {
        return None;
    }
    // 元の変数に戻す: z (反転後の 0-1) = y または 1 - y、y = v - l または u - v
    let mut coefs: Vec<(usize, f64)> = Vec::with_capacity(ext.len());
    let mut r = rhs_y;
    for &k in &ext {
        let (idx, _, flip, _) = items[k];
        let t = terms[idx];
        // z = y (flip なし) または 1 - y
        let (cy, c0) = if flip { (-1.0, 1.0) } else { (1.0, 0.0) };
        r -= c0;
        r += unsubstitute(vars, &t, cy, &mut coefs);
    }
    Some(RawCut { coefs, rhs: r, kind: 0 })
}

/// 0-1 単一節点フロー集合の 1 項 (lifted flow cover 用)。`sign` が +1 なら N1、-1 なら N2。
/// フロー `f = sum flow + flow_const` (元の変数の式) は `0 <= f <= u * x` を満たす (`x` は 0-1 変数 `bin`、
/// `None` なら定数 1)。
struct SnfItem {
    sign: f64,
    u: f64,
    bin: Option<usize>,
    /// x の LP 値 (`bin` が `None` なら 1)。
    xv: f64,
    /// 項は常に 1 つ (項ごとに `Vec` を確保しない。analysis/memtree_20261224)
    flow: (usize, f64),
    flow_const: f64,
}

/// 2 値 (大域的な境界が [0, 1] の整数) か。
fn is_binary(vars: &CutVars, k: usize) -> bool {
    vars.is_int[k] && vars.lo[k] == 0.0 && vars.up[k] == 1.0
}

thread_local! {
    /// [`snf_relaxation`] の作業用の印 (列ごと。1: 行に現れる、2: 変数上限に使った 0-1 変数)。使った後は 0 に戻す
    static SNF_MARK: std::cell::RefCell<Vec<u8>> = const { std::cell::RefCell::new(Vec::new()) };
}

/// 不等式 `sum a_k v_k <= rhs` を 0-1 単一節点フロー緩和 `sum_{N1} f - sum_{N2} f <= b`、`0 <= f_i <= u_i x_i` に
/// 直す (SCIP `cuts.c` の `constructSNFRelaxation` の簡略版)。
/// - 連続変数 x (係数 a) は、0-1 変数 y の変数上限 `x <= d y` (y がこの行に現れないもの) があり下限が 0 で、
///   LP 値で単純な上限より近ければ `|a| x <= |a| d y` の項にする。
/// - それ以外の連続変数と一般整数・行の活動量は、下限 l (有限) で `x = l + x'` として `|a| x' <= |a| (u - l) * 1`
///   (0-1 変数は定数 1) の項にする。係数が正で上限が無限なら (外しても成り立つので) 下限に固定して外す。
/// - 0-1 変数 y (変数上限に使われないもの) は `|a| y <= |a| y` の項にする。
fn snf_relaxation(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Option<(Vec<SnfItem>, f64)> {
    // 以前は呼び出しごとに HashSet を 2 つ作っていた (根の分離で flow cover の時間の多くを占めた)。密な印に替えた (結果は同じ)
    SNF_MARK.with(|cell| {
        let mut mark = cell.borrow_mut();
        if mark.len() < vars.lo.len() {
            mark.resize(vars.lo.len(), 0);
        }
        for &(j, a) in base {
            if a != 0.0 {
                mark[j] |= 1;
            }
        }
        let mut used: Vec<usize> = Vec::new();
        let r = snf_relaxation_with(vars, base, rhs, &mut mark, &mut used);
        for &(j, _) in base {
            mark[j] = 0;
        }
        for &y in &used {
            mark[y] = 0;
        }
        r
    })
}

fn snf_relaxation_with(vars: &CutVars, base: &[(usize, f64)], rhs: f64, mark: &mut [u8], used: &mut Vec<usize>) -> Option<(Vec<SnfItem>, f64)> {
    crate::ticks::add(crate::ticks::SEP, base.len() as u64);
    let mut b = rhs;
    let mut items: Vec<SnfItem> = Vec::with_capacity(base.len());
    // 先に連続変数 (変数上限で 0-1 変数を使うかを決める)
    let mut pending_bin: Vec<(usize, f64)> = Vec::new();
    for &(k, a) in base {
        if a == 0.0 {
            continue;
        }
        let (l, u, x) = (vars.lo[k], vars.up[k], vars.x[k]);
        if l == u {
            b -= a * l;
            continue;
        }
        if is_binary(vars, k) {
            pending_bin.push((k, a));
            continue;
        }
        let sign = if a > 0.0 { 1.0 } else { -1.0 };
        // 変数上限 x <= d y (e = 0、下限 0、y は行に現れない 0-1 変数)
        let mut vub: Option<(usize, f64)> = None;
        if !vars.is_int[k] && l == 0.0 {
            if let Some(vb) = vars.vb {
                if k < vb.vub.len() {
                    let simple_slack = if u.is_finite() { u - x } else { f64::INFINITY };
                    for &(y, d, e) in &vb.vub[k] {
                        if e == 0.0 && d > 0.0 && is_binary(vars, y) && mark[y] & 1 == 0 && mark[y] & 2 == 0 {
                            let slack = d * vars.x[y] - x;
                            if slack <= simple_slack && vub.is_none_or(|(y0, d0)| slack < d0 * vars.x[y0] - x) {
                                vub = Some((y, d));
                            }
                        }
                    }
                }
            }
        }
        if let Some((y, d)) = vub {
            mark[y] |= 2;
            used.push(y);
            items.push(SnfItem { sign, u: a.abs() * d, bin: Some(y), xv: vars.x[y], flow: (k, a.abs()), flow_const: 0.0 });
            continue;
        }
        // 単純な上下限 (LP 値に近い有限の側) で置き換える
        let use_lower = l.is_finite() && (!u.is_finite() || x - l <= u - x);
        if !use_lower && !u.is_finite() {
            return None;
        }
        let cap = a.abs() * (u - l);
        if use_lower {
            // x = l + x': a x = a l + a x'
            b -= a * l;
            if a > 0.0 && !cap.is_finite() {
                continue; // a x' >= 0 を外す (緩和)
            }
            if !cap.is_finite() {
                return None; // N2 の容量が無限だと被覆を作れない
            }
            items.push(SnfItem { sign, u: cap, bin: None, xv: 1.0, flow: (k, a.abs()), flow_const: -a.abs() * l });
        } else {
            // x = u - x': a x = a u - a x' (向きが反転する)
            b -= a * u;
            if a < 0.0 && !cap.is_finite() {
                continue; // -a x' >= 0 を外す (緩和)
            }
            if !cap.is_finite() {
                return None;
            }
            items.push(SnfItem { sign: -sign, u: cap, bin: None, xv: 1.0, flow: (k, -a.abs()), flow_const: a.abs() * u });
        }
    }
    for (k, a) in pending_bin {
        if mark[k] & 2 != 0 {
            return None; // 行に現れる 0-1 変数は変数上限に使わないので来ないはず
        }
        let sign = if a > 0.0 { 1.0 } else { -1.0 };
        items.push(SnfItem { sign, u: a.abs(), bin: Some(k), xv: vars.x[k], flow: (k, a.abs()), flow_const: 0.0 });
    }
    if !items.iter().any(|it| it.bin.is_some()) {
        return None;
    }
    Some((items, b))
}

/// lifted simple generalized flow cover 不等式 (Gu, Nemhauser & Savelsbergh 1999) を作る。SCIP `cuts.c` の
/// `getFlowCover` (被覆はナップサックの貪欲解) と `generateLiftedFlowCoverCut` (順序に依らない持ち上げ) の移植。
pub fn lifted_flow_cover(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Option<RawCut> {
    lifted_flow_cover_noised(vars, base, rhs + base_rhs_noise(vars, base))
}

/// [`lifted_flow_cover`] の本体。`rhs` は [`base_rhs_noise`] を足したもの
fn lifted_flow_cover_noised(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Option<RawCut> {
    let r = lifted_flow_cover_impl(vars, base, rhs);
    if env_str!("ENOMOTO_MIP_DEBUG_FC").is_some() {
        FC_STATS.with(|s| {
            let mut s = s.borrow_mut();
            s.0 += 1;
            if r.is_some() {
                s.1 += 1;
            }
        });
    }
    r
}

thread_local! {
    /// 診断用: lifted flow cover の (呼び出し, 生成) 回数。
    pub(crate) static FC_STATS: std::cell::RefCell<(u64, u64, u64)> = const { std::cell::RefCell::new((0, 0, 0)) };
}

fn lifted_flow_cover_impl(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Option<RawCut> {
    const FEAS: f64 = 1e-6;
    let Some((items, b)) = snf_relaxation(vars, base, rhs) else {
        if env_str!("ENOMOTO_MIP_DEBUG_FC").is_some() {
            FC_STATS.with(|s| s.borrow_mut().2 += 1);
        }
        return None;
    };
    let n = items.len();
    // 1. 被覆 (C1 ⊆ N1, C2 ⊆ N2): x* が整数の項は先に決め、残りをナップサックの貪欲解で決める
    let mut in_cover = vec![false; n];
    let mut cover_w = 0.0; // sum_{C1} u - sum_{C2} u
    let mut free: Vec<usize> = Vec::new();
    let mut n1_free_w = 0.0;
    for (i, it) in items.iter().enumerate() {
        if it.u <= FEAS {
            continue;
        }
        let frac = it.xv > FEAS && it.xv < 1.0 - FEAS;
        if frac {
            free.push(i);
            if it.sign > 0.0 {
                n1_free_w += it.u;
            }
        } else if it.xv > 0.5 {
            in_cover[i] = true;
            cover_w += it.sign * it.u;
        }
    }
    let cap = -b + cover_w + n1_free_w;
    if cap / 10.0 <= FEAS {
        return None;
    }
    if !free.is_empty() {
        // KP: N1 は補変数 z° (利益 1 - x*)、N2 は z (利益 x*)、重み u、容量 cap 未満
        let profit = |i: usize| if items[i].sign > 0.0 { 1.0 - items[i].xv } else { items[i].xv };
        free.sort_by(|&p, &q| (profit(q) / items[q].u).total_cmp(&(profit(p) / items[p].u)));
        let mut w = 0.0;
        for &i in &free {
            // 貪欲に詰める (入らない項は飛ばして続ける)
            let take = w + items[i].u < cap - FEAS * cap.abs().max(1.0);
            // 解に入った N1 の項は被覆の外、入らなかった N1 の項は被覆、N2 はその逆
            if take {
                w += items[i].u;
                if items[i].sign < 0.0 {
                    in_cover[i] = true;
                    cover_w -= items[i].u;
                }
            } else if items[i].sign > 0.0 {
                in_cover[i] = true;
                cover_w += items[i].u;
            }
        }
    }
    let lambda = cover_w - b;
    if lambda <= FEAS {
        return None;
    }
    // 2. 持ち上げ関数のデータ (computeLiftingData)
    let mut m: Vec<f64> = Vec::new();
    let (mut sum_n2mc2_le, mut sum_n2mc2_gt, mut sum_c1_le, mut sum_c2) = (0.0, 0.0, 0.0, 0.0);
    let mut mp = f64::INFINITY;
    for (i, it) in items.iter().enumerate() {
        match (it.sign > 0.0, in_cover[i]) {
            (false, false) => {
                if it.u > lambda + FEAS {
                    sum_n2mc2_gt += it.u;
                    m.push(it.u);
                } else {
                    sum_n2mc2_le += it.u;
                }
            }
            (false, true) => sum_c2 += it.u,
            (true, true) => {
                if it.u > lambda + FEAS {
                    m.push(it.u);
                    mp = mp.min(it.u);
                } else {
                    sum_c1_le += it.u;
                }
            }
            (true, false) => {}
        }
    }
    if !mp.is_finite() {
        return None;
    }
    let _ = sum_n2mc2_gt;
    let ml = lambda.min(sum_c1_le + sum_n2mc2_le);
    let d1 = sum_c2 + b;
    m.sort_by(|a, b| b.total_cmp(a));
    let r = m.len();
    let mut mm = vec![0.0; r + 1];
    for i in 0..r {
        mm[i + 1] = mm[i] + m[i];
    }
    // t: m[t-1] == mp となる最大の t (1 始まり)
    let mut t = m.iter().position(|&v| v == mp).map_or(r, |p| p + 1);
    while t < r && m[t] == mp {
        t += 1;
    }
    let eps = 1e-9;
    let lift = |x: f64| -> f64 {
        let xl = x + lambda;
        let mut i = 0;
        while i < r && xl > mm[i + 1] + eps {
            i += 1;
        }
        if i < t {
            if mm[i] <= x + eps {
                return i as f64 * lambda;
            }
            return i as f64 * lambda + x - mm[i];
        }
        if i < r {
            let p = (m[i] - mp - ml + lambda).max(0.0);
            if mm[i] + ml + p < xl - eps {
                return i as f64 * lambda;
            }
            return i as f64 * lambda + x - mm[i];
        }
        r as f64 * lambda + x - mm[r]
    };
    let alpha_beta = |u: f64| -> (bool, f64) {
        let ul = u + lambda;
        let mut i = 0;
        while i < r && ul > mm[i + 1] + eps {
            i += 1;
        }
        if u < mm[i] - eps {
            (true, mm[i] - i as f64 * lambda)
        } else {
            (false, 0.0)
        }
    };
    // 3. 切除平面 (generateLiftedFlowCoverCut)
    let mut coefs: Vec<(usize, f64)> = Vec::new();
    let mut r_hs = d1;
    for (i, it) in items.iter().enumerate() {
        match (it.sign > 0.0, in_cover[i]) {
            (false, false) => {
                if it.u > lambda + FEAS {
                    // L-: -λ x
                    match it.bin {
                        Some(y) => coefs.push((y, -lambda)),
                        None => r_hs += lambda,
                    }
                } else {
                    // L--: -f
                    coefs.push((it.flow.0, -it.flow.1));
                    r_hs += it.flow_const;
                }
            }
            (false, true) => {
                // C2: -g(u) x と右辺 -g(u)
                if let Some(y) = it.bin {
                    let g = lift(it.u);
                    if g != 0.0 {
                        coefs.push((y, -g));
                        r_hs -= g;
                    }
                }
            }
            (true, false) => {
                // N1 \ C1: α = 1 なら f - β x
                let (alpha, beta) = alpha_beta(it.u);
                if alpha {
                    coefs.push(it.flow);
                    match it.bin {
                        Some(y) => coefs.push((y, -beta)),
                        None => r_hs += beta,
                    }
                    r_hs -= it.flow_const;
                }
            }
            (true, true) => {
                // C1: f + (u - λ)^+ (1 - x)
                coefs.push(it.flow);
                let mut constant = it.flow_const;
                if let Some(y) = it.bin {
                    if it.u > lambda + FEAS {
                        constant += it.u - lambda;
                        coefs.push((y, -(it.u - lambda)));
                    }
                }
                r_hs -= constant;
            }
        }
    }
    if coefs.is_empty() {
        return None;
    }
    // 違反しているか (finish_cut でも確かめるが、ここで早めに捨てる)
    let act: f64 = coefs.iter().map(|&(k, c)| c * vars.x[k]).sum();
    if act <= r_hs + 1e-6 {
        return None;
    }
    Some(RawCut { coefs, rhs: r_hs, kind: 0 })
}

/// 診断用: HiGHS の経路集約が `generateCut` に渡した集約行 (HiGHS をソースから計測して書き出したもの) を、こちらの
/// CMIR・lifted flow cover に通し、できたカットの効き目を HiGHS のカットと比べる
/// (`HIGHS_CUT_DUMP=ファイル cargo test --release highs_cut_dump -- --ignored --nocapture`)。
#[cfg(test)]
mod highs_dump {
    use super::*;

    /// 試作 (診断用): 1 本の行の活動量の境界から変数上下限を作る。行の連続変数 x (係数 a) と 0-1 変数 y (係数 b) の組ごとに、
    /// y = 0, 1 のときの x の境界 (他の項は大域的な境界で最小・最大の活動量) を求め、y = 1 の方が厳しければ
    /// `x >= l0 + (l1 - l0) y` (VLB) / `x <= u0 + (u1 - u0) y` (VUB) とする (l0, u0 は x の境界との max/min。HiGHS が probing の
    /// 含意から作る `addVLB`/`addVUB` と同じ形)。2 非零の行でもこれと同じものになる
    fn vb_from_row_activity(n: usize, lo: &[f64], up: &[f64], isint: &[bool], rows: &[Vec<(usize, f64)>], rlo: &[f64], rup: &[f64]) -> VarBounds {
        let mut vb = VarBounds { vub: vec![Vec::new(); n], vlb: vec![Vec::new(); n], ..Default::default() };
        let is_bin = |j: usize| isint[j] && lo[j] == 0.0 && up[j] == 1.0;
        for (i, r) in rows.iter().enumerate() {
            // 他の項の最小・最大の活動量 (無限大の項の数も数える)
            let (mut mn, mut mx, mut n_mn_inf, mut n_mx_inf) = (0.0f64, 0.0f64, 0usize, 0usize);
            for &(j, a) in r {
                let (l, u) = (lo[j], up[j]);
                let (cmin, cmax) = if a > 0.0 { (a * l, a * u) } else { (a * u, a * l) };
                if cmin.is_finite() { mn += cmin } else { n_mn_inf += 1 }
                if cmax.is_finite() { mx += cmax } else { n_mx_inf += 1 }
            }
            let term_min = |j: usize, a: f64| if a > 0.0 { a * lo[j] } else { a * up[j] };
            let term_max = |j: usize, a: f64| if a > 0.0 { a * up[j] } else { a * lo[j] };
            for &(xk, a) in r {
                if isint[xk] || a.abs() < 1e-9 {
                    continue;
                }
                for &(y, b) in r {
                    if !is_bin(y) || b.abs() < 1e-9 {
                        continue;
                    }
                    // 行 <= rup: a x <= rup - b y - (他の項の最小)
                    if rup[i].is_finite() {
                        let (tx, ty) = (term_min(xk, a), term_min(y, b));
                        let n_inf = n_mn_inf - (!tx.is_finite()) as usize - (!ty.is_finite()) as usize;
                        if n_inf == 0 {
                            let rest = mn - if tx.is_finite() { tx } else { 0.0 } - if ty.is_finite() { ty } else { 0.0 };
                            let (v0, v1) = ((rup[i] - rest) / a, (rup[i] - b - rest) / a);
                            push_vb(&mut vb, xk, y, a > 0.0, v0, v1, lo[xk], up[xk]);
                        }
                    }
                    // 行 >= rlo: a x >= rlo - b y - (他の項の最大)
                    if rlo[i].is_finite() {
                        let (tx, ty) = (term_max(xk, a), term_max(y, b));
                        let n_inf = n_mx_inf - (!tx.is_finite()) as usize - (!ty.is_finite()) as usize;
                        if n_inf == 0 {
                            let rest = mx - if tx.is_finite() { tx } else { 0.0 } - if ty.is_finite() { ty } else { 0.0 };
                            let (v0, v1) = ((rlo[i] - rest) / a, (rlo[i] - b - rest) / a);
                            push_vb(&mut vb, xk, y, a < 0.0, v0, v1, lo[xk], up[xk]);
                        }
                    }
                }
            }
        }
        vb
    }

    /// `upper` なら x <= v0 (y = 0) / v1 (y = 1)、そうでなければ x >= v0 / v1。y = 1 の方だけが x の境界より厳しいときに加える
    fn push_vb(vb: &mut VarBounds, xk: usize, y: usize, upper: bool, v0: f64, v1: f64, l: f64, u: f64) {
        const TOL: f64 = 1e-9;
        if upper {
            if !u.is_finite() {
                return;
            }
            let (u0, u1) = (v0.min(u), v1.min(u));
            if u1 < u0 - TOL && u0 >= u - TOL {
                vb.vub[xk].push((y, u1 - u0, u0));
            }
        } else {
            if !l.is_finite() {
                return;
            }
            let (l0, l1) = (v0.max(l), v1.max(l));
            if l1 > l0 + TOL && l0 <= l + TOL {
                vb.vlb[xk].push((y, l1 - l0, l0));
            }
        }
    }

    /// 試作 (診断用): HiGHS の `cmirCutGenerationHeuristic` と同じ δ の候補を加えた CMIR。整数変数の係数 (こちらの既定) に加えて、
    /// P = min(1, 2^e) (2^e は集約行の係数の絶対値の最大より大きい最小の 2 のべき) と max|a_int| + P を試し、最良の δ の
    /// 2・4・8 倍も試してから、補変数化の反転 (`cmir_build`) に進む
    fn cmir_highs_deltas(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Option<RawCut> {
        let (terms, beta) = substitute(vars, base, rhs)?;
        if !terms.iter().any(|t| t.int) {
            return None;
        }
        let maxabs = base.iter().fold(0.0f64, |m, &(_, a)| m.max(a.abs()));
        let p = if maxabs > 0.0 { (2.0f64).powi(maxabs.log2().floor() as i32 + 1).min(1.0) } else { 1.0 };
        let mut deltas: Vec<f64> = Vec::new();
        let mut maxint = 0.0f64;
        for t in &terms {
            if t.int && t.yv > 1e-6 && t.a.abs() > 1e-6 {
                deltas.push(t.a.abs());
                maxint = maxint.max(t.a.abs());
            }
        }
        for d in deltas.clone() {
            for div in [2.0, 4.0, 8.0] {
                deltas.push(d / div);
            }
        }
        deltas.push(p);
        deltas.push(maxint + p);
        let mut best: Option<(f64, f64)> = None;
        for &d in &deltas {
            if let Some(e) = mir_efficacy(&terms, beta, d) {
                if best.is_none_or(|(_, b)| e > b) {
                    best = Some((d, e));
                }
            }
        }
        let (mut d0, mut e0) = best?;
        let base_d = d0;
        for k in [2.0, 4.0, 8.0] {
            if let Some(e) = mir_efficacy(&terms, beta, base_d * k) {
                if e > e0 {
                    d0 = base_d * k;
                    e0 = e;
                }
            }
        }
        cmir_build(vars, terms, beta, d0, e0)
    }

    #[test]
    #[ignore]
    fn highs_cut_dump() {
        let Ok(path) = std::env::var("HIGHS_CUT_DUMP") else { return };
        let text = std::fs::read_to_string(path).unwrap();
        let (mut n, mut m) = (0usize, 0usize);
        let (mut lo, mut up, mut isint, mut x) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
        let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
        let (mut rlo, mut rup) = (Vec::new(), Vec::new());
        let mut row_int: Vec<bool> = Vec::new();
        let mut slack_b: Vec<(usize, f64, f64)> = Vec::new();
        let mut hvb: Vec<(bool, usize, usize, f64, f64)> = Vec::new();
        let mut bases: Vec<Vec<(usize, f64)>> = Vec::new();
        let mut res: Vec<Option<(Vec<(usize, f64)>, f64)>> = Vec::new();
        let num = |s: &str| -> f64 {
            match s {
                "inf" => f64::INFINITY,
                "-inf" => f64::NEG_INFINITY,
                _ => s.parse().unwrap(),
            }
        };
        for line in text.lines() {
            let w: Vec<&str> = line.split_whitespace().collect();
            match w[0] {
                "N" => {
                    n = w[1].parse().unwrap();
                    m = w[2].parse().unwrap();
                }
                "C" => {
                    lo.push(num(w[1]));
                    up.push(num(w[2]));
                    isint.push(w[3] == "1");
                    x.push(num(w[4]));
                }
                "R" => {
                    rlo.push(num(w[1]));
                    rup.push(num(w[2]));
                    let act = num(w[3]);
                    let len: usize = w[4].parse().unwrap();
                    rows.push((0..len).map(|k| (w[5 + 2 * k].parse().unwrap(), num(w[6 + 2 * k]))).collect());
                    // tableau の書き出し (`HIGHS_TAB_DUMP`) は行の後ろに整数の行かどうか (`I 0|1`) を付ける
                    row_int.push(w.get(5 + 2 * len) == Some(&"I") && w.get(6 + 2 * len) == Some(&"1"));
                    let _ = act;
                }
                "B" => {
                    let len: usize = w[1].parse().unwrap();
                    bases.push((0..len).map(|k| (w[2 + 2 * k].parse().unwrap(), num(w[3 + 2 * k]))).collect());
                }
                // HiGHS の計装 (`HighsPathSeparator`) が書く、分離の開始時の行の活動量の境界 (大域的な境界から) と最良の変数上下限
                "S" => slack_b.push((w[1].parse::<usize>().unwrap(), num(w[2]), num(w[3]))),
                "VUB" | "VLB" => hvb.push((w[0] == "VUB", w[1].parse().unwrap(), w[2].parse().unwrap(), num(w[3]), num(w[4]))),
                "X" => {
                    if w[1] == "1" {
                        let rhs = num(w[2]);
                        let len: usize = w[3].parse().unwrap();
                        res.push(Some(((0..len).map(|k| (w[4 + 2 * k].parse().unwrap(), num(w[5 + 2 * k]))).collect(), rhs)));
                    } else {
                        res.push(None);
                    }
                }
                _ => {}
            }
        }
        assert_eq!(bases.len(), res.len());
        // 行の活動量 (論理変数) も変数として並べる
        let mut vlo = lo.clone();
        let mut vup = up.clone();
        let mut vx = x.clone();
        let mut vint = isint.clone();
        for i in 0..m {
            // 整数の行の活動量は整数 (こちらの分離と同じく境界を整数に丸める)
            let (l, u) = if row_int[i] { ((rlo[i] - 1e-6).ceil(), (rup[i] + 1e-6).floor()) } else { (rlo[i], rup[i]) };
            vlo.push(l);
            vup.push(u);
            vx.push(rows[i].iter().map(|&(j, a)| a * x[j]).sum());
            vint.push(row_int[i]);
        }
        // 試作の切り替え (診断用): `HIGHS_CUT_DUMP_SLACK` 行の活動量の境界に HiGHS の値 (`S`) を使う、
        // `HIGHS_CUT_DUMP_VB` HiGHS の変数上下限 (`VUB`/`VLB`) を加える、
        // `HIGHS_CUT_DUMP_BOUNDS=ファイル` 集約行ごとに列の境界を置き換える (行 `集約行の番号 列 下限 上限`、HiGHS がそのカットを
        // 作ったときの大域的な境界)
        if std::env::var("HIGHS_CUT_DUMP_SLACK").is_ok() {
            for &(i, l, u) in &slack_b {
                let (l, u) = if row_int[i] { ((l - 1e-6).ceil(), (u + 1e-6).floor()) } else { (l, u) };
                vlo[n + i] = l;
                vup[n + i] = u;
            }
        }
        let mut vb = VarBounds::from_rows(n, &isint, &rows, &rlo, &rup);
        if std::env::var("HIGHS_CUT_DUMP_VBROW").is_ok() {
            let extra = vb_from_row_activity(n, &lo, &up, &isint, &rows, &rlo, &rup);
            let (nl, nu) = (extra.vlb.iter().map(|v| v.len()).sum::<usize>(), extra.vub.iter().map(|v| v.len()).sum::<usize>());
            println!("VBROW: {nl} VLBs, {nu} VUBs from row activity (columns with a VLB: {})", extra.vlb.iter().filter(|v| !v.is_empty()).count());
            if let Ok(f) = std::env::var("HIGHS_CUT_DUMP_VBROW_OUT") {
                use std::io::Write;
                let mut o = std::fs::File::create(f).unwrap();
                for (c, v) in extra.vlb.iter().enumerate() {
                    for &(y, d, e) in v {
                        writeln!(o, "VLB {c} {y} {d} {e}").unwrap();
                    }
                }
                for (c, v) in extra.vub.iter().enumerate() {
                    for &(y, d, e) in v {
                        writeln!(o, "VUB {c} {y} {d} {e}").unwrap();
                    }
                }
            }
            for c in 0..n {
                vb.vlb[c].extend(extra.vlb[c].iter().copied());
                vb.vub[c].extend(extra.vub[c].iter().copied());
            }
        }
        if std::env::var("HIGHS_CUT_DUMP_VB").is_ok() {
            for &(is_ub, c, y, d, e) in &hvb {
                if c < n {
                    if is_ub { vb.vub[c].push((y, d, e)) } else { vb.vlb[c].push((y, d, e)) }
                }
            }
        }
        let mut per_base_bounds: crate::fixhash::HashMap<usize, Vec<(usize, f64, f64)>> = crate::fixhash::HashMap::default();
        if let Ok(f) = std::env::var("HIGHS_CUT_DUMP_BOUNDS") {
            for l in std::fs::read_to_string(f).unwrap().lines() {
                let w: Vec<&str> = l.split_whitespace().collect();
                per_base_bounds.entry(w[0].parse().unwrap()).or_default().push((w[1].parse().unwrap(), num(w[2]), num(w[3])));
            }
        }
        let mut per_base_out = std::env::var("HIGHS_CUT_DUMP_PERBASE").ok().map(|f| std::fs::File::create(f).unwrap());
        let vars = CutVars { lo: &vlo, up: &vup, is_int: &vint, x: &vx, vb: Some(&vb), imp: None, rc: None };
        // 論理変数を行の式に展開して、効き目 (違反量 / ノルム) を測る
        let eff = |coefs: &[(usize, f64)], rhs: f64| -> f64 {
            let mut d: std::collections::BTreeMap<usize, f64> = std::collections::BTreeMap::new();
            for &(k, a) in coefs {
                if k < n {
                    *d.entry(k).or_default() += a;
                } else {
                    for &(j, b) in &rows[k - n] {
                        *d.entry(j).or_default() += a * b;
                    }
                }
            }
            let act: f64 = d.iter().map(|(&j, &a)| a * x[j]).sum();
            let norm = d.values().map(|a| a * a).sum::<f64>().sqrt();
            if norm < 1e-12 { 0.0 } else { (act - rhs) / norm }
        };
        let (mut both, mut only_h, mut only_o, mut none) = (0, 0, 0, 0);
        let (mut sum_h, mut sum_o) = (0.0, 0.0);
        let mut shown = 0;
        for (bi, (b, r)) in bases.iter().zip(&res).enumerate() {
            let mut best_o: Option<f64> = None;
            let (mut lo2, mut up2) = (Vec::new(), Vec::new());
            let vars_b = match per_base_bounds.get(&bi) {
                Some(list) => {
                    lo2 = vlo.clone();
                    up2 = vup.clone();
                    for &(c, l, u) in list {
                        lo2[c] = l;
                        up2[c] = u;
                    }
                    CutVars { lo: &lo2, up: &up2, is_int: &vint, x: &vx, vb: Some(&vb), imp: None, rc: None }
                }
                None => CutVars { lo: &vlo, up: &vup, is_int: &vint, x: &vx, vb: Some(&vb), imp: None, rc: None },
            };
            let mut which = "";
            let proto = std::env::var("HIGHS_CUT_DUMP_DELTAS").is_ok().then(|| cmir_highs_deltas(&vars_b, b, 0.0)).flatten();
            for (nm, c) in [("cmir", cmir(&vars_b, b, 0.0)), ("lfc", lifted_flow_cover(&vars_b, b, 0.0)), ("lc", lifted_cover(&vars_b, b, 0.0)), ("cmirH", proto)] {
                let Some(c) = c else { continue };
                let e = eff(&c.coefs, c.rhs);
                if e > 1e-6 && best_o.is_none_or(|v| e > v) {
                    best_o = Some(e);
                    which = nm;
                }
            }
            let _ = (&lo2, &up2);
            // `HIGHS_CUT_DUMP_SHOW=番号,...`: その集約行でのこちらの置き換えの結果と、δ ごとの MIR の効き目を表示する
            if std::env::var("HIGHS_CUT_DUMP_SHOW").is_ok_and(|v| v.split(',').any(|t| t.parse() == Ok(bi))) {
                println!("SHOW base {bi}: {:?}", b);
                match substitute(&vars_b, b, 0.0) {
                    None => println!("   substitute: None"),
                    Some((terms, beta)) => {
                        let tt: Vec<String> = terms.iter().map(|t| format!("{}{}:{:.6}{}(y={:.4},u={:.4}{})", t.k, if t.int { "i" } else { "c" }, t.a, if t.comp { "C" } else { "" }, t.yv, t.yu, match t.sub { Sub::Simple => String::new(), Sub::Vub(y, d, e) => format!(",vub {y} {d:.4} {e:.4}"), Sub::Vlb(y, d, e) => format!(",vlb {y} {d:.4} {e:.4}"), Sub::Cong(r, g, lz, uz) => format!(",cong {r} {g} {lz} {uz}"), Sub::Clq(id) => format!(",clq {id}") })).collect();
                        println!("   substitute: beta {beta:.6} terms {}", tt.join(" "));
                        for t in terms.iter().filter(|t| t.int) {
                            let d = t.a.abs();
                            for div in [1.0, 2.0, 4.0, 8.0] {
                                println!("     delta {:.6}: eff {:?} coefs {:?}", d / div, mir_efficacy(&terms, beta, d / div), mir_coefs(&terms, beta, d / div));
                            }
                        }
                        for d in [1.0, 2.0, 4.0, 8.0] {
                            println!("     delta {d}: eff {:?} coefs {:?}", mir_efficacy(&terms, beta, d), mir_coefs(&terms, beta, d));
                        }
                        println!("     cmir -> {:?}", cmir_terms(&vars_b, terms.clone(), beta).map(|c| (c.coefs, c.rhs)));
                        println!("     cmirH -> {:?}", cmir_highs_deltas(&vars_b, b, 0.0).map(|c| (c.coefs, c.rhs)));
                    }
                }
            }
            let h = r.as_ref().map(|(c, rhs)| eff(c, *rhs));
            if let Some(f) = per_base_out.as_mut() {
                use std::io::Write;
                writeln!(f, "{bi} {} {} {which}", h.map_or("-".to_string(), |v| format!("{v:.6}")), best_o.map_or("-".to_string(), |v| format!("{v:.6}"))).unwrap();
            }
            match (h, best_o) {
                (Some(eh), Some(eo)) => {
                    both += 1;
                    sum_h += eh;
                    sum_o += eo;
                    if eo < 0.9 * eh && std::env::var("HIGHS_CUT_DUMP_WEAK").is_ok() {
                        let ni = b.iter().filter(|&&(k, _)| k < n && isint[k] && !(lo[k] == 0.0 && up[k] == 1.0)).count();
                        let nb = b.iter().filter(|&&(k, _)| k < n && isint[k] && lo[k] == 0.0 && up[k] == 1.0).count();
                        let nc = b.iter().filter(|&&(k, _)| k < n && !isint[k]).count();
                        let ns = b.iter().filter(|&&(k, _)| k >= n).count();
                        println!("weak: highs {eh:.4} ours {eo:.4} base len {} (bin {nb} genint {ni} cont {nc} slack {ns})", b.len());
                        if let Some((c, r)) = r {
                            let c2: Vec<String> = c.iter().map(|&(k, a)| format!("{k}:{a:.4}{}{}", if isint[k] { "i" } else { "c" }, if lo[k] == 0.0 && up[k] == 1.0 { "b" } else { "" })).collect();
                            println!("   highs cut rhs {r:.4}: {}", c2.join(" "));
                        }
                        for (nm, cc) in [("cmir", cmir(&vars, b, 0.0)), ("lfc", lifted_flow_cover(&vars, b, 0.0))] {
                            if let Some(cc) = cc {
                                let c2: Vec<String> = cc.coefs.iter().map(|&(k, a)| format!("{k}:{a:.4}")).collect();
                                println!("   ours {nm} rhs {:.4} eff {:.4}: {}", cc.rhs, eff(&cc.coefs, cc.rhs), c2.join(" "));
                            }
                        }
                        let bb: Vec<String> = b.iter().map(|&(k, a)| format!("{k}:{a}[{},{}]x={:.3}", vlo[k], vup[k], vx[k])).collect();
                        println!("   base: {}", bb.join(" "));
                    }
                    if shown < 15 {
                        shown += 1;
                        println!("both: highs {eh:.4} ours {eo:.4} base len {}", b.len());
                    }
                }
                (Some(eh), None) => {
                    only_h += 1;
                    // `HIGHS_CUT_DUMP_ONLYH=k`: HiGHS だけがカットを作れた集約行のうち効き目の大きいもの (> 0.1) を k 本まで詳しく表示
                    if eh > 0.1 && std::env::var("HIGHS_CUT_DUMP_ONLYH").ok().and_then(|v| v.parse::<usize>().ok()).is_some_and(|k| only_h <= k * 20) {
                        let bb: Vec<String> = b.iter().map(|&(k, a)| format!("{k}{}:{a:.4}[{},{}]x={:.4}", if vint[k] { "i" } else { "c" }, vlo[k], vup[k], vx[k])).collect();
                        println!("onlyh detail: highs eff {eh:.4}\n   base: {}", bb.join(" "));
                        if let Some((c, r)) = r {
                            let c2: Vec<String> = c.iter().map(|&(k, a)| format!("{k}:{a:.4}")).collect();
                            println!("   highs cut <= {r:.4}: {}", c2.join(" "));
                        }
                    }
                    if shown < 15 {
                        shown += 1;
                        println!("only highs: {eh:.4} base len {}: {:?}", b.len(), &b[..b.len().min(12)]);
                    }
                }
                (None, Some(_)) => only_o += 1,
                (None, None) => none += 1,
            }
        }
        println!("bases {} both {both} only_highs {only_h} only_ours {only_o} none {none}; mean eff on both: highs {:.4} ours {:.4}", bases.len(), sum_h / both.max(1) as f64, sum_o / both.max(1) as f64);
        let mut eh: Vec<f64> = res.iter().flatten().map(|(c, r)| eff(c, *r)).collect();
        eh.sort_by(|a, b| b.total_cmp(a));
        println!(
            "HiGHS path cuts {} mean eff {:.4} max {:.4} top10 {:?} >0.1: {} >0.01: {}",
            eh.len(),
            eh.iter().sum::<f64>() / eh.len().max(1) as f64,
            eh.first().copied().unwrap_or(0.0),
            eh.iter().take(10).map(|v| (v * 1e4).round() / 1e4).collect::<Vec<_>>(),
            eh.iter().filter(|&&v| v > 0.1).count(),
            eh.iter().filter(|&&v| v > 0.01).count()
        );
    }
}

/// HiGHS の lifted cover (`HighsCutGeneration::tryGenerateCut` の前半) の移植: 置き換え後の式
/// `sum a_k y_k + sum g_k s_k <= beta` (整数変数 y の係数は正にそろえる、連続変数 s は負の係数だけ) から
/// カバーを作り (`determineCover`、LP 解を使う版)、0-1 変数だけなら lifted knapsack cover、一般整数を含めば
/// lifted mixed integer cover、連続変数を含めば lifted mixed binary cover を作る。
pub fn lifted_cover(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Option<RawCut> {
    let (terms, beta) = substitute(vars, base, rhs)?;
    lifted_cover_terms(vars, terms, beta)
}

/// [`lifted_cover`] の本体 (置き換え済みの項と右辺から)。
fn lifted_cover_terms(vars: &CutVars, terms: Vec<Term>, beta: f64) -> Option<RawCut> {
    const FEAS: f64 = 1e-6;
    const EPS: f64 = 1e-9;
    let (mut terms, mut beta) = (terms, beta);
    // 整数変数の係数を正にそろえる (負なら補変数 y' = yu - y)。上限のない整数変数があれば使わない (HiGHS も CMIR だけ)
    for t in terms.iter_mut() {
        if !t.int {
            continue;
        }
        if !t.yu.is_finite() {
            return None;
        }
        if t.a < 0.0 {
            beta -= t.a * t.yu;
            t.a = -t.a;
            t.comp = !t.comp;
            t.yv = t.yu - t.yv;
        }
    }
    let n = terms.len();
    let isint: Vec<bool> = terms.iter().map(|t| t.int && t.a.abs() > 10.0 * FEAS).collect();
    // 係数の小さい整数変数は連続変数として扱う: 正の係数なら捨てる (緩める)
    let mut vals: Vec<f64> = terms.iter().map(|t| t.a).collect();
    for k in 0..n {
        if !isint[k] && vals[k] > 0.0 {
            vals[k] = 0.0;
        }
    }
    let upper: Vec<f64> = terms.iter().map(|t| t.yu).collect();
    let solval: Vec<f64> = terms.iter().map(|t| t.yv).collect();
    let has_cont = (0..n).any(|k| !isint[k] && vals[k] < 0.0);
    let has_gen = (0..n).any(|k| isint[k] && upper[k] != 1.0);
    // determineCover
    if beta <= 10.0 * FEAS {
        return None;
    }
    let mut cover: Vec<usize> = (0..n).filter(|&k| isint[k] && vals[k] > 0.0 && solval[k] > FEAS).collect();
    let (mut at_up, mut rest): (Vec<usize>, Vec<usize>) = cover.drain(..).partition(|&k| solval[k] >= upper[k] - FEAS);
    let mut weight: f64 = at_up.iter().map(|&k| vals[k] * upper[k]).sum();
    rest.sort_by(|&i, &j| {
        let (bi, bj) = (upper[i] < 1.5, upper[j] < 1.5);
        if bi != bj {
            return bj.cmp(&bi);
        }
        // LP 値 × 係数の大きい順、同じなら係数の大きい順。HiGHS の determineCover は差 FEAS 以内を同じとみなすが、
        // その比較は推移的でなく (a ≈ b, b ≈ c でも a ≠ c)、Rust の sort は全順序でない比較で panic しうるので、厳密に比べる
        let (ca, cb) = (solval[i] * vals[i], solval[j] * vals[j]);
        cb.total_cmp(&ca).then(vals[j].total_cmp(&vals[i]))
    });
    let minlambda = (10.0 * FEAS).max(FEAS * beta.abs());
    let mut it = rest.into_iter();
    while weight - beta <= minlambda {
        match it.next() {
            Some(k) => {
                weight += vals[k] * upper[k];
                at_up.push(k);
            }
            None => break,
        }
    }
    let mut cover = at_up;
    let lambda = weight - beta;
    if cover.is_empty() || lambda <= minlambda {
        return None;
    }
    let mut in_cover = vec![false; n];
    for &k in &cover {
        in_cover[k] = true;
    }
    let mut cvals = vals.clone();
    let mut crhs;
    if !has_cont && !has_gen {
        // lifted knapsack cover
        cover.sort_by(|&a, &b| vals[b].total_cmp(&vals[a]));
        let cs = cover.len();
        let mut abar = vals[cover[0]];
        let mut sigma = lambda;
        for i in 1..cs {
            let delta = abar - vals[cover[i]];
            let kdelta = i as f64 * delta;
            if kdelta < sigma {
                abar = vals[cover[i]];
                sigma -= kdelta;
            } else {
                abar -= sigma / i as f64;
                sigma = 0.0;
                break;
            }
        }
        if sigma > 0.0 {
            abar = beta / cs as f64;
        }
        let mut s = vec![0.0; cs];
        let mut sum = 0.0;
        let mut cplus = 0usize;
        let mut flag = vec![0i8; n];
        for i in 0..cs {
            sum += abar.min(vals[cover[i]]);
            s[i] = sum;
            if vals[cover[i]] > abar + FEAS {
                cplus += 1;
                flag[cover[i]] = 1;
            } else {
                flag[cover[i]] = -1;
            }
        }
        let mut halfint = false;
        let mut g = |z: f64| -> f64 {
            let hfrac = z / abar;
            let mut coef = 0.0;
            let h0 = (hfrac + 0.5).floor() as i64;
            if h0 != 0 && (hfrac - h0 as f64).abs() * abar.max(1.0) <= EPS && h0 <= cplus as i64 - 1 {
                halfint = true;
                coef = 0.5;
            }
            let mut h = (h0 - 1).max(0) as usize;
            while h < cs {
                if z <= s[h] + FEAS {
                    break;
                }
                h += 1;
            }
            coef + h as f64
        };
        crhs = cs as f64 - 1.0;
        for k in 0..n {
            if cvals[k] == 0.0 {
                continue;
            }
            cvals[k] = if flag[k] == -1 { 1.0 } else { g(cvals[k]) };
        }
        if halfint {
            crhs *= 2.0;
            for v in cvals.iter_mut() {
                *v *= 2.0;
            }
        }
    } else if has_gen {
        // lifted mixed integer cover
        cover.sort_by(|&a, &b| vals[b].total_cmp(&vals[a]));
        let cs = cover.len();
        let mut coverflag = vec![false; n];
        for &k in &cover {
            coverflag[k] = true;
        }
        let mut a: Vec<f64> = Vec::with_capacity(cs);
        let mut u = vec![0.0; cs + 1];
        let mut m = vec![0.0; cs + 1];
        let (mut usum, mut msum) = (0.0, 0.0);
        for c in 0..cs {
            let i = cover[c];
            u[c] = usum;
            m[c] = msum;
            a.push(vals[i]);
            usum += upper[i];
            msum += upper[i] * vals[i];
        }
        u[cs] = usum;
        m[cs] = msum;
        let mut lpos: Option<usize> = None;
        let mut best_cplusend = 0usize;
        let mut best_val = 0.0;
        let mut best_at_upper = true;
        for i in 0..cs {
            let j = cover[i];
            let ub = upper[j];
            let at_upper = solval[j] >= ub - FEAS;
            if at_upper && !best_at_upper {
                continue;
            }
            let mju = ub * vals[j];
            let mu = mju - lambda;
            if mu <= 10.0 * FEAS || vals[j].abs() < 1000.0 * FEAS {
                continue;
            }
            let mudival = mu / vals[j];
            if (mudival - mudival.round()).abs() <= FEAS {
                continue;
            }
            let eta = mudival.ceil();
            let thr = (ub - eta + 1.0) * vals[j];
            let cplusend = cover.partition_point(|&k| vals[k] >= thr);
            let mut mcplus = m[cplusend];
            if i < cplusend {
                mcplus -= mju;
            }
            let jl = mcplus + eta * vals[j];
            if jl > best_val || (!at_upper && best_at_upper) {
                lpos = Some(i);
                best_cplusend = cplusend;
                best_val = jl;
                best_at_upper = at_upper;
            }
        }
        let lpos = lpos?;
        let l = cover[lpos];
        let al = vals[l];
        let upperl = upper[l];
        let mlu = upperl * al;
        let mu = mlu - lambda;
        a.truncate(best_cplusend);
        let mut cov2: Vec<usize> = cover[..best_cplusend].to_vec();
        u.truncate(best_cplusend + 1);
        m.truncate(best_cplusend + 1);
        if lpos < best_cplusend {
            a.remove(lpos);
            cov2.remove(lpos);
            u.remove(lpos + 1);
            m.remove(lpos + 1);
            for i in (lpos + 1)..best_cplusend {
                u[i] -= upperl;
                m[i] -= mlu;
            }
        }
        let cplussize = a.len();
        let mudival = mu / al;
        let eta = mudival.ceil();
        let r = (mu - mudival.floor() * al).max(0.0);
        let ulme1 = upperl - eta + 1.0;
        let cthr = ulme1 * al;
        let kmin = (eta - upperl - 0.5).floor() as i64;
        let phi_l = |av: f64| -> f64 {
            let mut k = ((av / al) as i64).min(-1);
            while k >= kmin {
                let kf = k as f64;
                if av >= kf * al + r {
                    return av - (kf + 1.0) * r;
                }
                if av >= kf * al {
                    return kf * (al - r);
                }
                k -= 1;
            }
            kmin as f64 * (al - r)
        };
        let kmax = (upperl - eta + 0.5).floor() as i64;
        let gamma_l = |z: f64| -> Option<f64> {
            for i in 0..cplussize {
                let upperi = upper[cov2[i]] as i64;
                for h in 0..=upperi {
                    let hf = h as f64;
                    let mih = m[i] + hf * a[i];
                    let uih = u[i] + hf;
                    let md = mih + a[i] - cthr;
                    if z <= md {
                        return Some(uih * ulme1 * (al - r));
                    }
                    let mut k = ((z - md) / al) as i64 - 1;
                    while k <= kmax {
                        let kf = k as f64;
                        if z <= md + kf * al + r {
                            return Some((uih * ulme1 + kf) * (al - r));
                        }
                        if z <= md + (kf + 1.0) * al {
                            return Some(uih * ulme1 * (al - r) + z - mih - a[i] + cthr - (kf + 1.0) * r);
                        }
                        k += 1;
                    }
                }
            }
            let mut p = ((z - m[cplussize]) / al) as i64 - 1;
            for _ in 0..1_000_000 {
                let pf = p as f64;
                if z <= m[cplussize] + pf * al + r {
                    return Some((u[cplussize] * ulme1 + pf) * (al - r));
                }
                if z <= m[cplussize] + (pf + 1.0) * al {
                    return Some(u[cplussize] * ulme1 * (al - r) + z - m[cplussize] - (pf + 1.0) * r);
                }
                p += 1;
            }
            None
        };
        crhs = (upperl - eta) * r - lambda;
        for k in 0..n {
            if cvals[k] == 0.0 {
                continue;
            }
            if !isint[k] {
                if cvals[k] > 0.0 {
                    cvals[k] = 0.0;
                }
                continue;
            }
            if coverflag[k] {
                cvals[k] = -phi_l(-cvals[k]);
                crhs += cvals[k] * upper[k];
            } else {
                cvals[k] = gamma_l(cvals[k])?;
            }
        }
    } else {
        // lifted mixed binary cover
        cover.sort_by(|&a, &b| vals[b].total_cmp(&vals[a]));
        let cs = cover.len();
        let mut coverflag = vec![false; n];
        for &k in &cover {
            coverflag[k] = true;
        }
        let mut s = vec![0.0; cs];
        let mut sum = 0.0;
        let mut p = cs;
        for i in 0..cs {
            if vals[cover[i]] - lambda <= EPS {
                p = i;
                break;
            }
            sum += vals[cover[i]];
            s[i] = sum;
        }
        if p == 0 {
            return None;
        }
        let phi = |av: f64| -> f64 {
            for i in 0..p {
                if av <= s[i] - lambda {
                    return i as f64 * lambda;
                }
                if av <= s[i] {
                    return (i as f64 + 1.0) * lambda + (av - s[i]);
                }
            }
            p as f64 * lambda + (av - s[p - 1])
        };
        crhs = -lambda;
        for k in 0..n {
            if !isint[k] {
                if cvals[k] > 0.0 {
                    cvals[k] = 0.0;
                }
                continue;
            }
            if coverflag[k] {
                cvals[k] = cvals[k].min(lambda);
                crhs += cvals[k];
            } else {
                cvals[k] = phi(cvals[k]);
            }
        }
    }
    // 持ち上げた係数のうち小さいものを落とす (y >= 0 なので、`<=` の左辺の正の係数を 0 にしても妥当なまま。疎になる):
    // `ENOMOTO_T_MIP_LIFT_KEEP_FRAC` = f (> 0): カバーの外の変数の正の係数で、最大の係数の f 倍未満のものを落とす。
    // `ENOMOTO_MIP_LIFT_DROP_ZERO`: カバーの外で LP 値が 0 の変数の正の係数を落とす (今の LP 解での違反量は変わらない)。
    // 13 問 x 3 通り (既定 29/39 28.82): 元の行だけ (`ENOMOTO_MIP_ROW_LIFTED_COVER`) は落とさない 26/39 31.21、f = 0.2 で
    // 23/39 33.14、LP 値 0 を落とす 24/39 31.10。全ての集約行 (`ENOMOTO_MIP_LIFTED_COVER`) は 19/39 33.89、f = 0.2 で
    // 24/39 32.11、LP 値 0 を落とす 19/39 40.77。どれも既定より悪いので使わない
    let keep_frac = tunable!("ENOMOTO_T_MIP_LIFT_KEEP_FRAC", 0.0, f64);
    let drop_zero = env_str!("ENOMOTO_MIP_LIFT_DROP_ZERO").is_some();
    if keep_frac > 0.0 || drop_zero {
        let cmax = cvals.iter().fold(0.0f64, |m, &c| m.max(c));
        for k in 0..n {
            let c = cvals[k];
            if c > 0.0 && !in_cover[k] && ((keep_frac > 0.0 && c < keep_frac * cmax) || (drop_zero && solval[k] <= FEAS)) {
                cvals[k] = 0.0;
            }
        }
    }
    // y の式から元の変数に戻す
    let mut coefs: Vec<(usize, f64)> = Vec::with_capacity(n);
    let mut r = crhs;
    for (t, &c) in terms.iter().zip(&cvals) {
        if c == 0.0 || !c.is_finite() {
            continue;
        }
        r += unsubstitute(vars, t, c, &mut coefs);
    }
    if coefs.is_empty() || !r.is_finite() {
        return None;
    }
    Some(RawCut { coefs, rhs: r, kind: 0 })
}

/// 試作 `ENOMOTO_MIP_GUBCOVER`: 置き換え後の 0-1 のナップサック `sum a_k y_k <= beta` (整数の項は 0-1 だけ、係数は補変数化で正に。
/// 連続の項と一般整数の項があれば作らない) の 0-1 の項を、クリークの表 (分離の間だけ置く [`super::cutclq::current`]) で、
/// 同時に 1 になれない組 G_1, ... に分ける (文字は補変数化を反映: y = x なら x = 1、y = 1 - x なら x = 0)。
/// 組 g ごとに代表の係数 r_g を「LP 値が正の項の係数の最小」(LP 値が正の項がなければ係数の最大) にし、組を LP の量の多い順に
/// Σ r_g > beta となるまで選ぶ (被覆)。カットは Σ_{g ∈ 被覆} Σ_{k ∈ G_g, a_k ≥ r_g} y_k ≤ |被覆| − 1。
/// 妥当: どの組でも 1 になるのは高々 1 つなので、被覆の全部の組で a_k ≥ r_g の項が 1 になれば Σ a_k y_k ≥ Σ r_g > beta (係数は全部非負)。
/// 2 つ以上の項をまとめた組がなければ作らない (ふつうの被覆は既存の持ち上げつきの被覆の受け持ち)。LP 解を切らなければ作らない
fn gub_cover_terms(vars: &CutVars, terms: &[Term], beta: f64) -> Option<RawCut> {
    use std::sync::atomic::Ordering::Relaxed;
    const FEAS: f64 = 1e-6;
    let (g, bin) = super::cutclq::current()?;
    let st = &super::cutclq::GUB_STATS;
    let mut beta = beta;
    // (項の位置, 係数, LP 値, 文字)
    let mut el: Vec<(usize, f64, f64, u32)> = Vec::new();
    for (i, t) in terms.iter().enumerate() {
        if t.a == 0.0 {
            continue;
        }
        if !t.int {
            if t.a < 0.0 {
                return None; // 連続の項 (負の係数) があれば作らない
            }
            continue; // 正の係数の連続の項は捨ててある
        }
        if t.sub != Sub::Simple || t.yu != 1.0 || !bin.get(t.k).copied().unwrap_or(false) || vars.lo[t.k] != 0.0 || vars.up[t.k] != 1.0 || 2 * t.k + 1 >= g.num_lits() {
            return None;
        }
        // 係数を正に (y' = 1 - y)
        let (a, yv, comp) = if t.a < 0.0 {
            beta -= t.a;
            (-t.a, 1.0 - t.yv, !t.comp)
        } else {
            (t.a, t.yv, t.comp)
        };
        // y = x (comp でない、下限 0) なら x = 1、y = 1 - x (comp) なら x = 0
        let lit = if comp { 2 * t.k as u32 + 1 } else { 2 * t.k as u32 };
        el.push((i, a, yv, lit));
    }
    if el.len() < 3 || beta <= 10.0 * FEAS {
        return None;
    }
    st[0].fetch_add(1, Relaxed);
    // LP 値の大きい順 (同じなら係数の大きい順) にクリークへ分ける
    el.sort_by(|x, y| y.2.total_cmp(&x.2).then(y.1.total_cmp(&x.1)));
    let mut groups: Vec<Vec<usize>> = Vec::new();
    let mut work = 0u64;
    for e in 0..el.len() {
        let mut placed = false;
        for q in groups.iter_mut() {
            work += q.len() as u64;
            if q.iter().all(|&f| g.adjacent(el[e].3, el[f].3)) {
                q.push(e);
                placed = true;
                break;
            }
        }
        if !placed {
            groups.push(vec![e]);
        }
    }
    crate::ticks::add(crate::ticks::SEP, work);
    st[3].fetch_add(work, Relaxed);
    if groups.iter().all(|q| q.len() < 2) {
        return None;
    }
    // 組ごとの代表の係数と LP の量
    let mut gs: Vec<(f64, f64, usize)> = Vec::with_capacity(groups.len()); // (LP の量, 代表の係数, 組)
    for (qi, q) in groups.iter().enumerate() {
        let pos: Vec<usize> = q.iter().copied().filter(|&e| el[e].2 > FEAS).collect();
        let r = if pos.is_empty() { q.iter().fold(0.0f64, |m, &e| m.max(el[e].1)) } else { pos.iter().fold(f64::INFINITY, |m, &e| m.min(el[e].1)) };
        let mass: f64 = q.iter().filter(|&&e| el[e].1 >= r - FEAS * r.max(1.0)).map(|&e| el[e].2).sum();
        gs.push((mass, r, qi));
    }
    gs.sort_by(|x, y| y.0.total_cmp(&x.0).then(y.1.total_cmp(&x.1)));
    let minlambda = (10.0 * FEAS).max(FEAS * beta.abs());
    let mut sum = 0.0;
    let mut cover: Vec<usize> = Vec::new();
    for &(_, r, qi) in &gs {
        if sum > beta + minlambda {
            break;
        }
        sum += r;
        cover.push(qi);
    }
    if sum <= beta + minlambda || cover.len() < 2 {
        return None;
    }
    let mut cvals = vec![0.0; terms.len()];
    let mut lhs = 0.0;
    let mut merged = 0u64;
    for &qi in &cover {
        let r = gs.iter().find(|x| x.2 == qi).unwrap().1;
        let mut cnt = 0;
        for &e in &groups[qi] {
            let (i, a, yv, _) = el[e];
            if a >= r - FEAS * r.max(1.0) {
                // 係数を正にした項 y' = 1 - y なら、元の項 y の係数は −1 (右辺は下で直す)
                cvals[i] = if terms[i].a < 0.0 { -1.0 } else { 1.0 };
                lhs += yv;
                cnt += 1;
            }
        }
        if cnt >= 2 {
            merged += 1;
        }
    }
    let mut crhs = cover.len() as f64 - 1.0;
    if merged == 0 || lhs <= crhs + FEAS {
        return None;
    }
    // y' = 1 - y の項: y' の係数 1 → y の係数 −1、右辺から 1 を引く
    for (i, c) in cvals.iter().enumerate() {
        if *c < 0.0 {
            crhs -= 1.0;
        }
        let _ = i;
    }
    let mut coefs: Vec<(usize, f64)> = Vec::new();
    let mut rr = crhs;
    for (t, &c) in terms.iter().zip(&cvals) {
        if c == 0.0 {
            continue;
        }
        rr += unsubstitute(vars, t, c, &mut coefs);
    }
    if coefs.is_empty() || !rr.is_finite() {
        return None;
    }
    st[1].fetch_add(1, Relaxed);
    st[2].fetch_add(merged, Relaxed);
    Some(RawCut { coefs, rhs: rr, kind: 0 })
}

#[cfg(test)]
mod lifted_cover_tests {
    use super::*;

    /// c-MIR のクリークの置き換え ([`cmirclq_subst`]): 乱数の 0-1 の行とクリークの行で、置き換えを使って作った c-MIR と
    /// 持ち上げつきの被覆が、行とクリークを満たす全ての 0-1 の点を満たし、置き換えが 1 回以上起きる
    #[test]
    fn cmirclq_cuts_are_valid() {
        let mut seed: u64 = 4242;
        let mut rnd = |m: u64| {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (seed >> 33) % m
        };
        let n = 7usize;
        CMIRCLQ_FORCE.with(|f| f.set(true));
        let before = CMIRCLQ_STATS[1].load(std::sync::atomic::Ordering::Relaxed);
        let mut cuts = 0;
        for _ in 0..4000 {
            let mut crow: Vec<(Vec<(usize, f64)>, f64)> = Vec::new();
            for _ in 0..2 {
                let mut r = Vec::new();
                for j in 0..n {
                    if rnd(3) == 0 {
                        r.push((j, if rnd(5) == 0 { -1.0 } else { 1.0 }));
                    }
                }
                if r.len() >= 2 {
                    let neg = r.iter().filter(|&&(_, a)| a < 0.0).count() as f64;
                    crow.push((r, 1.0 - neg));
                }
            }
            let rows: Vec<Vec<(usize, f64)>> = crow.iter().map(|(r, _)| r.clone()).collect();
            let rup: Vec<f64> = crow.iter().map(|&(_, u)| u).collect();
            let g = super::super::clique::CliqueGraph::build(n, &rows, &vec![f64::NEG_INFINITY; rows.len()], &rup, &[true; 7], &[0.0; 7], &[1.0; 7]);
            super::super::cutclq::set_current_for_test(Some((std::sync::Arc::new(g), std::sync::Arc::new(vec![true; n]))));
            let base: Vec<(usize, f64)> = (0..n).map(|j| (j, rnd(13) as f64 / 2.0 - 3.0)).filter(|&(_, a)| a != 0.0).collect();
            let rhs = rnd(9) as f64 / 2.0 + 0.5;
            let x: Vec<f64> = (0..n).map(|_| rnd(101) as f64 / 100.0).collect();
            let (lo, up, is_int) = (vec![0.0; n], vec![1.0; n], vec![true; n]);
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: None, imp: None, rc: None };
            for cut in [cmir(&vars, &base, rhs), lifted_cover(&vars, &base, rhs)].into_iter().flatten() {
                cuts += 1;
                for m in 0..(1u32 << n) {
                    let p: Vec<f64> = (0..n).map(|j| ((m >> j) & 1) as f64).collect();
                    if base.iter().map(|&(j, a)| a * p[j]).sum::<f64>() > rhs + 1e-9 {
                        continue;
                    }
                    if crow.iter().any(|(r, u)| r.iter().map(|&(j, a)| a * p[j]).sum::<f64>() > u + 1e-9) {
                        continue;
                    }
                    let lhs: f64 = cut.coefs.iter().map(|&(j, c)| c * p[j]).sum();
                    assert!(lhs <= cut.rhs + 1e-6, "妥当な点を切った: {p:?} 行 {base:?} <= {rhs} x {x:?} カット {:?} <= {}", cut.coefs, cut.rhs);
                }
            }
        }
        CMIRCLQ_FORCE.with(|f| f.set(false));
        super::super::cutclq::set_current_for_test(None);
        let used = CMIRCLQ_STATS[1].load(std::sync::atomic::Ordering::Relaxed) - before;
        assert!(cuts > 0 && used > 0, "カット {cuts}、置き換え {used}");
    }

    /// GUB 被覆 ([`gub_cover_terms`]): 乱数の 0-1 のナップサック (負の係数も) とクリークの行で、ナップサックとクリークを満たす
    /// 全ての 0-1 の点がカットを満たす
    #[test]
    fn gub_cover_is_valid() {
        let mut seed: u64 = 777;
        let mut rnd = |m: u64| {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (seed >> 33) % m
        };
        let n = 7usize;
        let mut made = 0;
        for _ in 0..4000 {
            // クリークの行 (x_i + x_j + ... <= 1、補った文字も)
            let mut crow: Vec<(Vec<(usize, f64)>, f64)> = Vec::new();
            for _ in 0..2 {
                let mut r = Vec::new();
                for j in 0..n {
                    if rnd(3) == 0 {
                        r.push((j, if rnd(5) == 0 { -1.0 } else { 1.0 }));
                    }
                }
                if r.len() >= 2 {
                    let neg = r.iter().filter(|&&(_, a)| a < 0.0).count() as f64;
                    crow.push((r, 1.0 - neg));
                }
            }
            let rows: Vec<Vec<(usize, f64)>> = crow.iter().map(|(r, _)| r.clone()).collect();
            let rup: Vec<f64> = crow.iter().map(|&(_, u)| u).collect();
            let g = super::super::clique::CliqueGraph::build(n, &rows, &vec![f64::NEG_INFINITY; rows.len()], &rup, &[true; 7], &[0.0; 7], &[1.0; 7]);
            super::super::cutclq::set_current_for_test(Some((std::sync::Arc::new(g), std::sync::Arc::new(vec![true; n]))));
            let base: Vec<(usize, f64)> = (0..n).map(|j| (j, rnd(9) as f64 - 2.0)).filter(|&(_, a)| a != 0.0).collect();
            let rhs = rnd(8) as f64 + 1.0;
            let x: Vec<f64> = (0..n).map(|_| rnd(101) as f64 / 100.0).collect();
            let (lo, up, is_int) = (vec![0.0; n], vec![1.0; n], vec![true; n]);
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: None, imp: None, rc: None };
            let Some((terms, beta)) = substitute(&vars, &base, rhs) else { continue };
            let Some(cut) = gub_cover_terms(&vars, &terms, beta) else { continue };
            made += 1;
            for m in 0..(1u32 << n) {
                let p: Vec<f64> = (0..n).map(|j| ((m >> j) & 1) as f64).collect();
                if base.iter().map(|&(j, a)| a * p[j]).sum::<f64>() > rhs + 1e-9 {
                    continue;
                }
                if crow.iter().any(|(r, u)| r.iter().map(|&(j, a)| a * p[j]).sum::<f64>() > u + 1e-9) {
                    continue;
                }
                let lhs: f64 = cut.coefs.iter().map(|&(j, c)| c * p[j]).sum();
                assert!(lhs <= cut.rhs + 1e-9, "妥当な点を切った: {p:?} 行 {base:?} <= {rhs} カット {:?} <= {}", cut.coefs, cut.rhs);
            }
        }
        super::super::cutclq::set_current_for_test(None);
        assert!(made > 0, "GUB 被覆が 1 本も作られなかった");
    }

    /// 小さな乱数の行 `sum a_j x_j + g s <= b` (x は 0-1 / 一般整数、s >= 0 は連続) に対し、lifted cover が
    /// 全ての整数点 (s は最小の実行可能な値) を満たすことを確かめる。
    #[test]
    fn lifted_cover_is_valid() {
        let mut seed: u64 = 12345;
        let mut rnd = |m: u64| {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (seed >> 33) % m
        };
        let mut found = 0;
        for _ in 0..4000 {
            let nint = 2 + rnd(4) as usize;
            let cont = rnd(3) == 0;
            let n = nint + cont as usize;
            let mut lo = vec![0.0; n];
            let mut up = vec![1.0; n];
            let mut is_int = vec![true; n];
            let mut base: Vec<(usize, f64)> = Vec::new();
            for j in 0..nint {
                up[j] = if rnd(3) == 0 { (1 + rnd(4)) as f64 } else { 1.0 };
                let a = (1 + rnd(20)) as f64 * if rnd(5) == 0 { -1.0 } else { 1.0 };
                base.push((j, a));
                lo[j] = 0.0;
            }
            if cont {
                is_int[nint] = false;
                up[nint] = f64::INFINITY;
                base.push((nint, -((1 + rnd(5)) as f64)));
            }
            let b = (1 + rnd(30)) as f64;
            // LP 点: 乱数 (実行可能でなくてもよい。カットの妥当性だけを調べる)
            let x: Vec<f64> = (0..n).map(|j| if is_int[j] { rnd(100) as f64 / 100.0 * up[j] } else { rnd(100) as f64 / 50.0 }).collect();
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: None, imp: None, rc: None };
            let Some(cut) = lifted_cover(&vars, &base, b) else { continue };
            found += 1;
            // 整数点の列挙
            let mut pt = vec![0i64; nint];
            loop {
                let lhs: f64 = (0..nint).map(|j| base[j].1 * pt[j] as f64).sum();
                let mut xs: Vec<f64> = pt.iter().map(|&v| v as f64).collect();
                let feasible = if cont {
                    let g = base[nint].1;
                    let s = ((lhs - b) / -g).max(0.0);
                    xs.push(s);
                    true
                } else {
                    lhs <= b + 1e-9
                };
                if feasible {
                    let act: f64 = cut.coefs.iter().map(|&(k, c)| c * xs[k]).sum();
                    assert!(act <= cut.rhs + 1e-6, "invalid lifted cover: base {base:?} <= {b}, ub {up:?}, cut {:?} <= {}, point {xs:?} act {act}", cut.coefs, cut.rhs);
                }
                let mut j = 0;
                while j < nint {
                    pt[j] += 1;
                    if pt[j] as f64 <= up[j] {
                        break;
                    }
                    pt[j] = 0;
                    j += 1;
                }
                if j == nint {
                    break;
                }
            }
        }
        assert!(found > 100, "only {found} cuts");
    }
}


/// HiGHS の `HighsCutGeneration::generateCut` と同じ流れのカット生成の入口: 集約行 `sum a_k v_k <= rhs` を
/// 1 回だけ境界の置き換え・補変数化し、行の種類 (0-1 だけ・一般整数・連続変数の有無) に合ったカットを作る:
/// lifted cover (0-1 だけなら knapsack、一般整数なら mixed integer、連続を含めば mixed binary)、CMIR、
/// (`ext_cover` なら) extended cover、(連続変数を含み `flow_cover` なら) lifted flow cover。
/// 候補を全て返す (どれが一番強いかは呼び出し側が構造変数の式に直してから効き目で比べ、1 本だけ残す)。
/// lifted cover は `ENOMOTO_MIP_LIFTED_COVER` のときだけ試す (40 問で入れると 18 -> 16 問 (sgeomean 28.34 -> 29.15)
/// と悪化した: neos-860300・neos5・neos-911970 が遅くなる)。
fn gen_fracskip() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| env_str!("ENOMOTO_MIP_GEN_FRACSKIP").is_some())
}

thread_local! {
    /// 診断 (`ENOMOTO_MIP_DEBUG_SEPPROF`): generate_cuts の呼び出し数・入力の非零の合計・置き換えに通った数・生のカットの数と、
    /// 段階ごとの時間 (置き換え, CMIR, extended cover, flow cover)
    pub static GEN_PROF: std::cell::RefCell<([usize; 4], [f64; 4])> = const { std::cell::RefCell::new(([0; 4], [0.0; 4])) };
}

/// 試作 `ENOMOTO_MIP_CAPAGG` の切り詰めの行: 置き換えた項が全部 `Σ w y + Σ c s ≥ b` (w, c ≥ 0、y は 0 以上の整数、b > 0) の形なら `Σ min(w, b) y + Σ c s ≥ b`。
/// y のどれかで `w ≥ b` なら 1 以上で右辺を満たし、全部 0 なら元のままなので正しい。除数を最大の係数より大きく取った MIR と同じだが、そちらは
/// f0 = 1 − b / δ が 1 に近くて捨てられる (容量 120960 の段に需要 12800 など)。切り詰めが起きない行は LP の行の和なので返さない
pub fn trunc_cut(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Option<RawCut> {
    let (mut terms, mut beta) = substitute(vars, base, rhs)?;
    crate::ticks::add(crate::ticks::SEP, terms.len() as u64);
    for t in terms.iter_mut().filter(|t| t.a > 0.0) {
        // 整数の項は向きを返す (y' = yu − y)
        if !t.int || !t.yu.is_finite() {
            return None;
        }
        beta -= t.a * t.yu;
        *t = Term { a: -t.a, comp: !t.comp, yv: (t.yu - t.yv).max(0.0), ..*t };
    }
    if beta >= -1e-6 || !terms.iter().any(|t| t.int && t.a < beta * (1.0 + 1e-9)) {
        return None;
    }
    // b で割って大きさをそろえる
    let (mut coefs, mut r, mut act) = (Vec::with_capacity(terms.len()), -1.0, 0.0);
    for t in &terms {
        let c = if t.int { (t.a / -beta).max(-1.0) } else { t.a / -beta };
        act += c * t.yv;
        r += unsubstitute(vars, t, c, &mut coefs);
    }
    terms_put(terms);
    (act > -1.0 + 1e-6 && !coefs.is_empty()).then_some(RawCut { coefs, rhs: r, kind: 0 })
}

/// 試作 `ENOMOTO_MIP_MUSHAGG`: 変数上下限による「0-1 列の cover」。元になる不等式 `sum a_k v_k <= rhs` (`v_k` は構造変数と論理変数) の各項に
/// 「状態を縛る 0-1 の条件 (リテラル)」を選ぶ:
/// - 一般整数列 `w` で `a > 0` なら VLB `w >= d z + e` (`z = 0` で `w >= e`)、`a < 0` なら VUB `w <= d z + e` (`z = 0` で `w <= e`)。
///   リテラルは `z` (`z = 0` のとき縛られる)。`e` が単純な上下限より内側のものだけ。
/// - 0-1 列 `x` で `a < 0` ならリテラル `x` (`x = 0` で項が 0)、`a > 0` ならリテラル `1 - x` (`x = 1` で項が `a`)。
/// どのリテラルも 0 (全部縛られる) のときの最小の活動量が `rhs` を超えるなら、`sum リテラル >= 1` が全ての整数解で成り立つ
/// (縛られた状態では元の不等式が満たせない)。最小の活動量は、縛られた項は縛った値、ほかの項は大域的な上下限で計る。
/// 縛っても最小の活動量の上がりが小さいリテラルから外して (外しても `rhs` を超える間) 短くする。LP 解で違反しなければ `None`。
/// 返すカットは `<=` の形 (`-sum z - sum x + sum x' <= -1 + |{x'}|`、`x'` は `1 - x` のリテラルの列)。
pub fn vb_cover_cut(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Option<RawCut> {
    const FT: f64 = 1e-6;
    let vb = vars.vb?;
    // (最小の活動量の上がり, リテラルの列, 1 - x の形か)
    let mut lits: Vec<(f64, usize, bool)> = Vec::new();
    let mut minact = 0.0f64;
    let mut scan = RowScan::new(base);
    for &(k, a) in base {
        let (l, u) = (vars.lo[k], vars.up[k]);
        if a.abs() < 1e-12 {
            if a != 0.0 && small_term_relax(8) {
                minact += small_term_min(a, l, u, scan.noise())?;
            }
            continue;
        }
        let m0 = if a > 0.0 { a * l } else { a * u };
        if !m0.is_finite() {
            return None;
        }
        minact += m0;
        if !vars.is_int[k] || l == u {
            continue;
        }
        if l == 0.0 && u == 1.0 {
            lits.push((a.abs(), k, a > 0.0));
            continue;
        }
        if k >= vb.ivub.len() {
            continue;
        }
        // z = 0 で縛る値 (a > 0: 下限 e、a < 0: 上限 e) の最良 (同じ列で複数あれば上がりの大きいもの)
        let list = if a > 0.0 { &vb.ivlb[k] } else { &vb.ivub[k] };
        let mut best: Option<(f64, usize)> = None;
        for &(z, _d, e) in list {
            if z >= vars.lo.len() || !vars.is_int[z] || vars.lo[z] != 0.0 || vars.up[z] != 1.0 {
                continue;
            }
            let gain = if a > 0.0 { a * (e - l) } else { a * (e - u) };
            if gain > FT && best.is_none_or(|b| gain > b.0) {
                best = Some((gain, z));
            }
        }
        if let Some((g, z)) = best {
            lits.push((g, z, false));
        }
    }
    let mut total: f64 = minact + lits.iter().map(|t| t.0).sum::<f64>();
    let tol = FT * (1.0 + rhs.abs());
    if total <= rhs + tol {
        return None;
    }
    // 上がりの小さいリテラルから外す
    lits.sort_by(|a, b| a.0.total_cmp(&b.0));
    let mut keep: Vec<(f64, usize, bool)> = Vec::new();
    for t in lits {
        if total - t.0 > rhs + tol {
            total -= t.0;
        } else {
            keep.push(t);
        }
    }
    // 同じ列のリテラルをまとめる (z が 2 つの w の変数上下限に出るとき、z が元の式に 0-1 列としても出るとき)。
    // 同じ列が `z` と `1 - z` の両方で出たら (縛った状態が z = 0 と z = 1 で両立しない) カットは自明なので作らない
    let mut coef: std::collections::BTreeMap<usize, (f64, bool)> = std::collections::BTreeMap::new();
    for &(_, k, neg) in &keep {
        let e = coef.entry(k).or_insert((0.0, neg));
        if e.1 != neg {
            return None;
        }
    }
    // sum_{z} z + sum_{x} x + sum_{x'} (1 - x') >= 1  <=>  -sum z - sum x + sum x' <= |x'| - 1
    let mut lhs_x = 0.0;
    let mut coefs = Vec::with_capacity(coef.len());
    let mut nneg = 0.0;
    for (&k, &(_, neg)) in &coef {
        if neg {
            coefs.push((k, 1.0));
            nneg += 1.0;
            lhs_x += vars.x[k];
        } else {
            coefs.push((k, -1.0));
            lhs_x -= vars.x[k];
        }
    }
    let cut_rhs = nneg - 1.0;
    if coefs.is_empty() || lhs_x <= cut_rhs + 1e-4 {
        return None;
    }
    Some(RawCut { coefs, rhs: cut_rhs, kind: 0 })
}

pub fn generate_cuts(vars: &CutVars, base: &[(usize, f64)], rhs: f64, flow_cover: bool, ext_cover: bool) -> Vec<RawCut> {
    if env_str!("ENOMOTO_MIP_DEBUG_SEPPROF").is_some() {
        return generate_cuts_prof(vars, base, rhs, flow_cover, ext_cover);
    }
    generate_cuts_impl(vars, base, rhs, flow_cover, ext_cover, None)
}

fn generate_cuts_prof(vars: &CutVars, base: &[(usize, f64)], rhs: f64, flow_cover: bool, ext_cover: bool) -> Vec<RawCut> {
    let mut t = [0.0f64; 4];
    let mut ok = false;
    let out = generate_cuts_impl(vars, base, rhs, flow_cover, ext_cover, Some((&mut t, &mut ok)));
    GEN_PROF.with(|g| {
        let mut g = g.borrow_mut();
        g.0[0] += 1;
        g.0[1] += base.len();
        g.0[2] += ok as usize;
        g.0[3] += out.len();
        for k in 0..4 {
            g.1[k] += t[k];
        }
    });
    out
}

/// 診断 `ENOMOTO_MIP_SEPSTAT` (analysis/sepeff_20261120/): 元の行 1 本ずつの分離の中のカットの種類。
/// [`GenRec`] を持っている間、[`generate_cuts`] が出したカットの種類を順に覚え、種類ごとの手間 ([`crate::ticks::total`] の差) を足す
/// 診断 `ENOMOTO_MIP_LC_DEBUG` の置き場: デバッグ解 (構造変数の値 + LP の行の活動量)。分離の始めに主のスレッドが置く
pub static LC_DEBUG_X: std::sync::Mutex<Option<Vec<f64>>> = std::sync::Mutex::new(None);

pub mod gen_kind {
    pub const CMIR: u8 = 0;
    pub const LCOVER: u8 = 1;
    pub const ECOVER: u8 = 2;
    pub const FLOWC: u8 = 3;
    pub const N: usize = 4;
    pub const NAMES: [&str; N] = ["cmir", "lcover", "ecover", "flowcover"];
}
thread_local! {
    /// (記録中か、出したカットの種類の並び、種類ごとの手間)
    static GEN_REC: std::cell::RefCell<(bool, Vec<u8>, [f64; gen_kind::N])> = const { std::cell::RefCell::new((false, Vec::new(), [0.0; gen_kind::N])) };
}
/// 記録の見張り ([`GenRec::start`] で始め、捨てるときに止める)
pub struct GenRec;
impl GenRec {
    pub fn start() -> GenRec {
        GEN_REC.with(|g| {
            let mut g = g.borrow_mut();
            g.0 = true;
            g.1.clear();
        });
        GenRec
    }
    /// 覚えた種類の並びを取り出す (取り出した後は空)
    pub fn take_kinds(&self) -> Vec<u8> {
        GEN_REC.with(|g| std::mem::take(&mut g.borrow_mut().1))
    }
    /// 種類ごとの手間の累計 (このスレッド)
    pub fn ticks() -> [f64; gen_kind::N] {
        GEN_REC.with(|g| g.borrow().2)
    }
}
impl Drop for GenRec {
    fn drop(&mut self) {
        GEN_REC.with(|g| g.borrow_mut().0 = false);
    }
}
fn gen_rec_on() -> bool {
    GEN_REC.with(|g| g.borrow().0)
}
/// `out` のうちまだ覚えていないカット (`noted` から後) を種類 `k` として覚え、手間 `t0` からの差を種類 `k` に足す
/// (`noted`・`t0` を今に進める)
fn gen_rec_note(out: &[RawCut], noted: &mut usize, k: u8, t0: &mut f64) {
    let t = crate::ticks::total();
    GEN_REC.with(|g| {
        let mut g = g.borrow_mut();
        for _ in *noted..out.len() {
            g.1.push(k);
        }
        g.2[k as usize] += t - *t0;
    });
    *noted = out.len();
    *t0 = t;
}

fn generate_cuts_impl(vars: &CutVars, base: &[(usize, f64)], rhs: f64, flow_cover: bool, ext_cover: bool, mut prof: Option<(&mut [f64; 4], &mut bool)>) -> Vec<RawCut> {
    // 診断 `ENOMOTO_MIP_SEPSTAT` ([`GenRec`]): 置き換えの手間は CMIR に数える
    if mir2::recording() {
        mir2::record(base, rhs);
    }
    let rec = gen_rec_on();
    let mut rt0 = if rec { crate::ticks::total() } else { 0.0 };
    let mut noted = 0usize;
    crate::ticks::add(crate::ticks::SEP, base.len() as u64);
    let mut out = Vec::new();
    // 時刻は診断の内訳 (`prof`) があるときだけ読む (なければ毎回の `Instant::now` を省く。analysis/wasteaudit_20261213 の 3 節)
    let mut lap = prof.is_some().then(std::time::Instant::now);
    let mut mark = |k: usize, prof: &mut Option<(&mut [f64; 4], &mut bool)>| {
        if let (Some((t, _)), Some(l)) = (prof.as_mut(), lap.as_mut()) {
            let now = std::time::Instant::now();
            t[k] += (now - *l).as_secs_f64();
            *l = now;
        }
    };
    // 丸めの見積もりは置き換えと flow cover で同じもの
    let rhs_noised = rhs + base_rhs_noise(vars, base);
    let sub = substitute_noised(vars, base, rhs_noised);
    mark(0, &mut prof);
    let Some((terms, beta)) = sub else {
        return out;
    };
    // 診断 `ENOMOTO_MIP_CLQDIAG`: クリークの余りに置き換えた行 (`ENOMOTO_MIP_CMIRCLQ`) から作ったカットに印をつける (flow cover は元の行から作るので除く)
    let clq_used = super::cutclq::diag_on() && terms.iter().any(|t| matches!(t.sub, Sub::Clq(_)));
    if let Some((_, ok)) = prof.as_mut() {
        **ok = true;
    }
    // `ENOMOTO_MIP_GEN_FRACSKIP` (試作): 置き換えた行の整数の項の LP 値がすべて整数なら、LP の点は (置き換えた) 1 行の混合整数集合に
    // 入っているので、その集合で妥当な CMIR・cover は LP の点を切らない。作らずに飛ばす (flow cover は変数上下限の相手の 0-1 変数も
    // 見る: base の整数列と、連続列の変数上下限の相手がすべて整数値なら飛ばす)
    if gen_fracskip() {
        let isfrac = |v: f64| (v - v.round()).abs() > 1e-9;
        let frac_int = terms.iter().any(|t| t.int && isfrac(t.yv));
        // 置き換えた行が箱 (0 <= y <= yu) の上で常に成り立つ (最大活動量 <= 右辺、HiGHS の `preprocessBaseInequality` と同じ判定) なら、
        // 1 行の集合の凸包は箱そのものなので、CMIR・cover は LP の点を切らない (残った連続の項は係数が負で最大は 0)
        let maxact: f64 = terms.iter().filter(|t| t.int && t.a > 0.0).map(|t| t.a * t.yu).sum();
        let redundant = maxact <= beta + 1e-9 * (1.0 + beta.abs());
        if !frac_int || redundant {
            let has_cont = base.iter().any(|&(k, a)| a != 0.0 && !vars.is_int[k] && vars.lo[k] < vars.up[k]);
            if !(has_cont && flow_cover) {
                return out;
            }
            let fc_frac = base.iter().any(|&(k, a)| {
                a != 0.0
                    && if vars.is_int[k] {
                        isfrac(vars.x[k])
                    } else {
                        vars.vb.is_some_and(|vb| k < vb.vub.len() && (vb.vub[k].iter().chain(vb.vlb[k].iter()).any(|&(y, _, _)| isfrac(vars.x[y]))))
                    }
            });
            if !fc_frac {
                return out;
            }
            mark(1, &mut prof);
            if rec {
                gen_rec_note(&out, &mut noted, gen_kind::CMIR, &mut rt0);
            }
            out.extend(lifted_flow_cover_noised(vars, base, rhs_noised).map(|c| RawCut { kind: gen_kind::FLOWC, ..c }));
            mark(3, &mut prof);
            if rec {
                gen_rec_note(&out, &mut noted, gen_kind::FLOWC, &mut rt0);
            }
            return out;
        }
    }
    let has_cont = base.iter().any(|&(k, a)| a != 0.0 && !vars.is_int[k] && vars.lo[k] < vars.up[k]);
    // `ENOMOTO_MIP_ROW_LIFTED_COVER`: 元の行 1 本ずつ (`ext_cover` の呼び出し) でだけ lifted cover も試す
    // (集約行・tableau 行では試さない。どれを残すかは呼び出し側がカットの質で決める)
    // 40 問: 使わない 20 問 28.04、使う 19 問 27.66 (mik-250 53.3 -> 20.7 秒、binkar10_1 28.1 -> 24.5 秒、rout 31.9 秒 -> 時間切れ)。
    // 差はばらつきの範囲なので既定では使わない
    if rec {
        gen_rec_note(&out, &mut noted, gen_kind::CMIR, &mut rt0);
    }
    // 試作 `ENOMOTO_MIP_GUBCOVER` ([`super::cutclq::gub_on`]): クリークで同時に 1 になれない組をまとめた GUB 被覆を候補に足す
    // (どれを残すかは呼び出し側の選び (`keep_best`) に任せる)
    if super::cutclq::gub_on() {
        let mk = if super::cutclq::diag_on() { super::cutclq::CLQ_MARK } else { 0 };
        out.extend(gub_cover_terms(vars, &terms, beta).map(|c| RawCut { kind: gen_kind::LCOVER | mk, ..c }));
    }
    if env_str!("ENOMOTO_MIP_LIFTED_COVER").is_some() || LCOVER_ALL.load(std::sync::atomic::Ordering::Relaxed) || (ext_cover && (env_str!("ENOMOTO_MIP_ROW_LIFTED_COVER").is_some() || super::cutmix::lifted_cover_on())) {
        let a = out.len();
        out.extend(lifted_cover_terms(vars, terms.clone(), beta));
        out[a..].iter_mut().for_each(|c| c.kind = gen_kind::LCOVER);
        // 診断 `ENOMOTO_MIP_LC_DEBUG` (rocI-4-11 の誤答の切り分け、analysis/rootgap_20261121/wrong_roci): デバッグ解
        // (`ENOMOTO_MIP_DEBUG_SOL`、このスレッドに置いてあるとき) を切る持ち上げつきの被覆を作ったら、元の行・置き換えた項・カットを表示する
        if a < out.len() && env_str!("ENOMOTO_MIP_LC_DEBUG").is_some() {
            // 分離はほかのスレッドでも回るので、デバッグ解は大域の置き場 [`LC_DEBUG_X`] から読む (分離の始めに主のスレッドが、
            // 構造変数の値と LP の行の活動量を並べて置く)
            let xd = LC_DEBUG_X.lock().ok().and_then(|g| g.clone());
            static ONCE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
            if !ONCE.swap(true, std::sync::atomic::Ordering::Relaxed) {
                eprintln!("LC_DEBUG: first lifted cover: debug vector {:?}, vars {}", xd.as_ref().map(|x| x.len()), vars.is_int.len());
            }
            if let Some(xd) = xd.as_ref().filter(|x| x.len() >= vars.is_int.len()) {
                for c in &out[a..] {
                    let act: f64 = c.coefs.iter().map(|&(j, v)| v * xd[j]).sum();
                    if act > c.rhs + 1e-6 * (1.0 + c.rhs.abs()) {
                        let bact: f64 = base.iter().map(|&(j, v)| v * xd[j]).sum();
                        eprintln!("LC_DEBUG: cut violated by the debug solution: {act:.6e} > {:.6e} (len {}); base row {bact:.6e} <= {rhs:.6e} ({}), len {}", c.rhs, c.coefs.len(), if bact <= rhs + 1e-6 * (1.0 + rhs.abs()) { "base holds" } else { "BASE VIOLATED" }, base.len());
                        eprintln!("LC_DEBUG:   cut {:?}", c.coefs.iter().map(|&(j, v)| (j, v, xd[j])).collect::<Vec<_>>());
                        eprintln!("LC_DEBUG:   base {:?}", base.iter().map(|&(j, v)| (j, v, xd[j], vars.is_int[j], vars.lo[j], vars.up[j])).collect::<Vec<_>>());
                        eprintln!("LC_DEBUG:   beta {beta:.6e} terms {:?}", terms.iter().map(|t| (t.k, t.a, t.comp, t.int, t.yv, t.yu, format!("{:?}", t.sub))).collect::<Vec<_>>());
                    }
                }
            }
        }
    }
    if rec {
        gen_rec_note(&out, &mut noted, gen_kind::LCOVER, &mut rt0);
    }
    // δ の探索 (`cmir_terms_multi`) は `ENOMOTO_MIP_CMIR_SEARCH` のときだけ。40 問で、従来 18 問 (sgeomean 28.12) に対し
    // 探索 + 上位 3 本は 16 問 (29.95)、割る数 1..8 だけ (局所探索なし・1 本) は 18 問 (28.86) と悪化した
    // (分離が遅くなり、カットが密になり、根の下界も下がった)。
    // `ENOMOTO_MIP_EFFFIX` の `e`: 拡張被覆に置き換えた項を渡す (CMIR が項を使い切る前に写す)
    let ec_terms = (super::efffix('e') && ext_cover && !has_cont).then(|| terms_copy(&terms));
    if env_str!("ENOMOTO_MIP_CMIR_SEARCH").is_none() {
        let ib = intbin_on('1').then(|| terms_copy(&terms));
        let mut v = cmir_terms_hnfcut(vars, terms, beta);
        if let Some(t) = ib {
            intbin_merge(vars, &mut v, t, beta);
        }
        out.extend(v);
    } else {
        out.extend(cmir_terms_multi(vars, terms, beta, tunable!("ENOMOTO_T_CMIR_K", 3usize, usize)));
    }
    mark(1, &mut prof);
    if rec {
        gen_rec_note(&out, &mut noted, gen_kind::CMIR, &mut rt0);
    }
    if ext_cover && !has_cont {
        let ec = match ec_terms {
            Some(t) => {
                let c = extended_cover_terms(vars, &t, beta);
                terms_put(t);
                if super::efffix_check() {
                    let o = extended_cover(vars, base, rhs);
                    let same = match (&o, &c) {
                        (None, None) => true,
                        (Some(a), Some(b)) => a.rhs.to_bits() == b.rhs.to_bits() && a.coefs.len() == b.coefs.len() && a.coefs.iter().zip(&b.coefs).all(|(x, y)| x.0 == y.0 && x.1.to_bits() == y.1.to_bits()),
                        _ => false,
                    };
                    super::efffix_report('e', same, &|| format!("extended cover {:?} vs {:?}", o.as_ref().map(|c| c.coefs.len()), c.as_ref().map(|c| c.coefs.len())));
                }
                c
            }
            None => extended_cover(vars, base, rhs),
        };
        out.extend(ec.map(|c| RawCut { kind: gen_kind::ECOVER, ..c }));
    }
    mark(2, &mut prof);
    if rec {
        gen_rec_note(&out, &mut noted, gen_kind::ECOVER, &mut rt0);
    }
    if has_cont && flow_cover {
        out.extend(lifted_flow_cover_noised(vars, base, rhs_noised).map(|c| RawCut { kind: gen_kind::FLOWC, ..c }));
    }
    mark(3, &mut prof);
    if rec {
        gen_rec_note(&out, &mut noted, gen_kind::FLOWC, &mut rt0);
    }
    if clq_used {
        out.iter_mut().filter(|c| c.kind != gen_kind::FLOWC).for_each(|c| c.kind |= super::cutclq::CLQ_MARK);
    }
    out
}

/// δ を探索して効き目の上位 `k` 本の CMIR を返す (`generate_cuts` から。どれを残すかは呼び出し側がカットの質で決める)。
///
/// δ を変数とみた 1 次元の探索: 初期点は LP 値が境界の内側にある整数変数の係数 a を 1..=`ENOMOTO_T_CMIR_MAXDIV` (既定 8)
/// で割ったもの (従来は 1, 2, 4, 8 だけ)。効き目 (置き換え後の空間の違反量 / ノルム) の上位から、log δ 上の
/// パターン探索 (歩幅 0.1 から、改善しなければ半分、`ENOMOTO_T_CMIR_LOCAL_ITERS` 回まで) で局所的に改善する。
/// 床関数で効き目は区分的だが、区分の中では δ について連続なので局所探索が効く。
/// 上位 `k` 個の δ (互いに 1e-6 以上離れたもの) それぞれで補変数化の向きの反転を試してカットを作る。
fn cmir_terms_multi(vars: &CutVars, terms: Vec<Term>, beta: f64, k: usize) -> Vec<RawCut> {
    // 手間の単位 ([`crate::ticks`]): 項の数
    crate::ticks::add(crate::ticks::SEP, terms.len() as u64);
    let mut out = Vec::new();
    if !terms.iter().any(|t| t.int) {
        return out;
    }
    let maxdiv = tunable!("ENOMOTO_T_CMIR_MAXDIV", 8usize, usize).max(1);
    let iters = tunable!("ENOMOTO_T_CMIR_LOCAL_ITERS", 12usize, usize);
    let mut base: Vec<f64> = Vec::new();
    for t in &terms {
        if t.int && t.yv > 1e-6 && t.yv < t.yu - 1e-6 && t.a.abs() > 1e-6 {
            let d = t.a.abs();
            if !base.iter().any(|&e| (e - d).abs() <= 1e-9 * d) {
                base.push(d);
            }
        }
        if base.len() >= 8 {
            break;
        }
    }
    if base.is_empty() {
        let m = terms.iter().filter(|t| t.int).map(|t| t.a.abs()).fold(0.0, f64::max);
        if m > 0.0 {
            base.push(m);
        }
    }
    let mut cands: Vec<(f64, f64)> = Vec::new(); // (delta, efficacy)
    for &d in &base {
        for div in 1..=maxdiv {
            let delta = d / div as f64;
            if let Some(e) = mir_efficacy(&terms, beta, delta) {
                cands.push((delta, e));
            }
        }
    }
    cands.sort_by(|a, b| b.1.total_cmp(&a.1));
    // 局所探索 (上位 2k 個の初期点から)
    let mut found: Vec<(f64, f64)> = Vec::new();
    for &(d0, e0) in cands.iter().take(2 * k.max(1)) {
        let (mut ld, mut e) = (d0.ln(), e0);
        let mut step = 0.1;
        for _ in 0..iters {
            let mut moved = false;
            for s in [step, -step] {
                if let Some(e2) = mir_efficacy(&terms, beta, (ld + s).exp()) {
                    if e2 > e + 1e-12 {
                        ld += s;
                        e = e2;
                        moved = true;
                        break;
                    }
                }
            }
            if !moved {
                step *= 0.5;
            }
        }
        found.push((ld.exp(), e));
        found.push((d0, e0));
    }
    found.sort_by(|a, b| b.1.total_cmp(&a.1));
    let mut chosen: Vec<(f64, f64)> = Vec::new();
    for (d, e) in found {
        if chosen.len() >= k {
            break;
        }
        if chosen.iter().all(|&(c, _)| (c - d).abs() > 1e-6 * c) {
            chosen.push((d, e));
        }
    }
    for (d, e) in chosen {
        out.extend(cmir_build(vars, terms.clone(), beta, d, e));
    }
    out
}

/// 試作 `ENOMOTO_MIP_INTVUB` (一般整数列の変数上下限による置き換え) の有効性の確かめ
#[cfg(test)]
mod intvub_tests {
    use super::*;

    #[test]
    fn collect_int_vbs() {
        // w0 in [0, 10], z1 0-1: w0 - 10 z1 <= 0 → w0 <= 10 z1。2 w0 - 7 z1 <= 1 → w0 <= 0.5 + 3.5 z1 → 丸めて w0 <= 0 + 4 z1 (同じ z なので強い方)
        // -w0 + 3 z1 <= 0 → w0 >= 3 z1。w2 in [0, 5]: w2 + 2 z1 = 5 → w2 <= 5 - 2 z1, w2 >= 5 - 2 z1
        let is_int = [true, true, true];
        let lo = [0.0, 0.0, 0.0];
        let up = [10.0, 1.0, 5.0];
        let rows = vec![vec![(0, 1.0), (1, -10.0)], vec![(0, 2.0), (1, -7.0)], vec![(0, -1.0), (1, 3.0)], vec![(2, 1.0), (1, 2.0)]];
        let rlo = [f64::NEG_INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY, 5.0];
        let rup = [0.0, 1.0, 0.0, 5.0];
        let mut vb = VarBounds::default();
        vb.add_int_vbs(&is_int, &lo, &up, &rows, &rlo, &rup, &[]);
        assert_eq!(vb.ivub[0], vec![(1, 4.0, 0.0)]);
        assert_eq!(vb.ivlb[0], vec![(1, 3.0, 0.0)]);
        assert_eq!(vb.ivub[2], vec![(1, -2.0, 5.0)]);
        assert_eq!(vb.ivlb[2], vec![(1, -2.0, 5.0)]);
        assert!(vb.ivub[1].is_empty());
        // プロービングの含意: z1 = 0 ⇒ w0 <= 0 (w0 <= 10 z1)、z1 = 1 ⇒ w2 >= 4 (w2 >= 4 z1)
        let mut vb = VarBounds::default();
        vb.add_int_vbs(&is_int, &lo, &up, &[], &[], &[], &[(1, false, 0, true, 0.0), (1, true, 2, false, 4.0)]);
        assert_eq!(vb.ivub[0], vec![(1, 10.0, 0.0)]);
        assert_eq!(vb.ivlb[2], vec![(1, 4.0, 0.0)]);
    }

    /// 乱数の小さい問題 (一般整数列 w と 0-1 列 z、変数上下限の 2 項の行、w と z の 1 本の行) で、変数上下限の置き換えを使った
    /// CMIR (と同じ置き換えを使う cover) のカットが全ての整数解で成り立つことを総当たりで確かめる
    fn random_validity(mode: u8, seed0: u64) -> (usize, usize) {
        INTVUB_FORCE.with(|c| c.set(Some(mode)));
        let mut seed = seed0;
        let mut rnd = || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed >> 11) as f64 / (1u64 << 53) as f64
        };
        let (mut cuts, mut subst_cuts) = (0, 0);
        for _case in 0..4000 {
            let nw = 1 + (rnd() * 3.0) as usize;
            let nz = 1 + (rnd() * 3.0) as usize;
            let n = nw + nz;
            let mut lo = vec![0.0; n];
            let mut up = vec![1.0; n];
            let is_int = vec![true; n];
            for k in 0..nw {
                lo[k] = if rnd() < 0.2 { 1.0 } else { 0.0 };
                up[k] = lo[k] + 2.0 + (rnd() * 5.0).floor();
            }
            // 変数上下限の行 (係数の倍率・符号・等式・小数の係数を混ぜる)
            let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
            let (mut rlo, mut rup) = (Vec::new(), Vec::new());
            for k in 0..nw {
                let z = nw + (rnd() * nz as f64) as usize % nz;
                let s = [1.0, 2.0, -1.0, 0.5][(rnd() * 4.0) as usize % 4];
                let kind = (rnd() * 4.0) as usize;
                let u = lo[k] + 1.0 + rnd() * (up[k] - lo[k]);
                match kind {
                    // w <= u z
                    0 | 1 => {
                        rows.push(vec![(k, s), (z, -s * u)]);
                        if s > 0.0 {
                            rlo.push(f64::NEG_INFINITY);
                            rup.push(0.0);
                        } else {
                            rlo.push(0.0);
                            rup.push(f64::INFINITY);
                        }
                    }
                    // w >= l + c z
                    2 => {
                        let c = (rnd() * 3.0).floor() + rnd() * 0.5;
                        rows.push(vec![(k, s), (z, -s * c)]);
                        if s > 0.0 {
                            rlo.push(s * lo[k]);
                            rup.push(f64::INFINITY);
                        } else {
                            rlo.push(f64::NEG_INFINITY);
                            rup.push(s * lo[k]);
                        }
                    }
                    // 等式 w + c z = r
                    _ => {
                        let c = (rnd() * 3.0).floor() + 1.0;
                        let r = (lo[k] + c).min(up[k]);
                        rows.push(vec![(k, s), (z, s * c)]);
                        rlo.push(s * r);
                        rup.push(s * r);
                    }
                }
            }
            let mut base: Vec<(usize, f64)> = Vec::new();
            for k in 0..n {
                if rnd() < 0.85 {
                    let a = (rnd() * 12.0 - 6.0) * if rnd() < 0.5 { 1.0 } else { 0.73 };
                    base.push((k, a));
                }
            }
            // 整数解を全部並べる
            let mut pts: Vec<Vec<f64>> = vec![vec![]];
            for k in 0..n {
                let mut nx = Vec::new();
                for p in &pts {
                    let mut v = lo[k];
                    while v <= up[k] {
                        let mut q = p.clone();
                        q.push(v);
                        nx.push(q);
                        v += 1.0;
                    }
                }
                pts = nx;
            }
            let row_ok = |q: &[f64]| rows.iter().enumerate().all(|(i, r)| {
                let a: f64 = r.iter().map(|&(k, c)| c * q[k]).sum();
                a >= rlo[i] - 1e-9 && a <= rup[i] + 1e-9
            });
            let feas: Vec<Vec<f64>> = pts.into_iter().filter(|q| row_ok(q)).collect();
            if feas.is_empty() {
                continue;
            }
            let bact = |q: &[f64]| base.iter().map(|&(k, a)| a * q[k]).sum::<f64>();
            let bmin = feas.iter().map(|q| bact(q)).fold(f64::INFINITY, f64::min);
            let bmax = feas.iter().map(|q| bact(q)).fold(f64::NEG_INFINITY, f64::max);
            let rhs = bmin + rnd() * (bmax - bmin);
            let feas: Vec<Vec<f64>> = feas.into_iter().filter(|q| bact(q) <= rhs + 1e-9).collect();
            // LP 点: 実行可能な整数解 2 つの凸結合 (行を満たす点。変数上下限がちょうど効く点になりやすい) を少しずらす
            let pa = &feas[(rnd() * feas.len() as f64) as usize % feas.len()];
            let pb = &feas[(rnd() * feas.len() as f64) as usize % feas.len()];
            let t = rnd();
            let mut x: Vec<f64> = (0..n).map(|k| t * pa[k] + (1.0 - t) * pb[k]).collect();
            if rnd() < 0.5 {
                // z を動かし、w を変数上下限に寄せる (w を整数に保つ)
                for k in nw..n {
                    x[k] = (x[k] + rnd() * 0.3 - 0.15).clamp(0.0, 1.0);
                }
            }
            let mut vb = VarBounds::from_rows(n, &is_int, &rows, &rlo, &rup);
            vb.add_int_vbs(&is_int, &lo, &up, &rows, &rlo, &rup, &[]);
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: Some(&vb), imp: None, rc: None };
            let mut out = generate_cuts(&vars, &base, rhs, true, true);
            out.extend(lifted_cover(&vars, &base, rhs));
            for cut in out {
                cuts += 1;
                if cut.coefs.iter().any(|&(k, c)| k >= nw && c != 0.0 && !base.iter().any(|&(j, _)| j == k)) {
                    subst_cuts += 1;
                }
                for q in &feas {
                    let a: f64 = cut.coefs.iter().map(|&(k, c)| c * q[k]).sum();
                    assert!(a <= cut.rhs + 1e-7 * (1.0 + cut.rhs.abs()), "mode {mode}: integer point {q:?} cut off by {:?} <= {} (base {base:?} <= {rhs}, rows {rows:?} [{rlo:?}, {rup:?}], x {x:?}, lo {lo:?} up {up:?})", cut.coefs, cut.rhs);
                }
            }
        }
        INTVUB_FORCE.with(|c| c.set(None));
        (cuts, subst_cuts)
    }

    #[test]
    fn intvub_cuts_valid_mode1() {
        let (c, s) = random_validity(1, 424242);
        assert!(s > 20, "cuts {c}, cuts using the substitution {s}");
    }

    #[test]
    fn intvub_cuts_valid_mode2() {
        let (c, s) = random_validity(2, 777);
        assert!(s > 50, "cuts {c}, cuts using the substitution {s}");
    }
}

/// 試作 `ENOMOTO_MIP_PATHMIX` ([`path_mixing`]) の有効性の確かめ
#[cfg(test)]
mod path_mixing_tests {
    use super::*;

    /// 連続列 2 本・0-1 列 2 本・一般整数列 1 本と、2〜4 本の集約行 (右辺は値 1 に固定した列で持つ)・変数上下限で、混合カットが
    /// 全ての点で成り立つことを確かめる。整数の列は総当たり、連続列 1 は格子、連続列 0 はほかを決めた時に許される区間の両端
    #[test]
    fn path_mixing_random_validity() {
        let mut seed = 20261225u64;
        let mut rnd = || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed >> 11) as f64 / (1u64 << 53) as f64
        };
        let (mut cuts, mut with_vb, mut checked) = (0, 0, 0u64);
        for _case in 0..60000 {
            // 列: 0・1 連続、2・3 が 0-1、4 が一般整数、5 が値 1 の固定
            let up = [2.0 + 6.0 * rnd(), 2.0 + 6.0 * rnd(), 1.0, 1.0, 3.0, 1.0];
            let lo = [0.0, if rnd() < 0.3 { 1.0 } else { 0.0 }, 0.0, 0.0, 0.0, 1.0];
            let is_int = [false, false, true, true, true, true];
            let big = if rnd() < 0.5 { 10.0 } else { 3.0 };
            let mut vb = VarBounds { vub: vec![Vec::new(); 6], vlb: vec![Vec::new(); 6], ..Default::default() };
            for k in 0..2 {
                if rnd() < 0.4 {
                    let e = lo[k] + rnd();
                    vb.vub[k].push((2, up[k] - e, e));
                }
                if rnd() < 0.4 {
                    vb.vlb[k].push((3, rnd() * 0.5 * (up[k] - lo[k]), lo[k]));
                }
            }
            let x: Vec<f64> = (0..6).map(|k| if rnd() < 0.3 { lo[k] } else { lo[k] + rnd() * (up[k] - lo[k]) }).collect();
            let nr = 2 + (rnd() * 3.0) as usize;
            let path: Vec<Vec<(usize, f64)>> = (0..nr)
                .map(|r| {
                    let mut b: Vec<(usize, f64)> = Vec::new();
                    for k in 0..5 {
                        if rnd() < 0.7 {
                            let a = if k < 2 { if rnd() < 0.5 { 1.0 } else { -1.0 } } else { (2.0 * rnd() - 1.0) * big };
                            b.push((k, a));
                        }
                    }
                    b.push((5, (r + 1) as f64 * rnd() * 3.0));
                    b
                })
                .collect();
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: Some(&vb), imp: None, rc: None };
            let Some(cut) = path_mixing(&vars, &path) else { continue };
            cuts += 1;
            with_vb += u32::from(vb.vub.iter().chain(&vb.vlb).any(|v| !v.is_empty()));
            let act: f64 = cut.coefs.iter().map(|&(k, c)| c * x[k]).sum();
            assert!(act > cut.rhs + 1e-6, "the cut must be violated at x");
            for z in 0..16 {
                for t in 0..=8 {
                    let mut q = [0.0, lo[1] + (up[1] - lo[1]) * t as f64 / 8.0, (z & 1) as f64, (z >> 1 & 1) as f64, (z >> 2) as f64, 1.0];
                    let vbr = |k: usize, q: &[f64; 6]| {
                        let l = vb.vlb[k].iter().map(|&(y, d, e)| d * q[y] + e).fold(lo[k], f64::max);
                        let u = vb.vub[k].iter().map(|&(y, d, e)| d * q[y] + e).fold(up[k], f64::min);
                        (l, u)
                    };
                    let (l1, u1) = vbr(1, &q);
                    if q[1] < l1 || q[1] > u1 {
                        continue;
                    }
                    let (mut l0, mut u0) = vbr(0, &q);
                    for b in &path {
                        let a0: f64 = b.iter().filter(|e| e.0 == 0).map(|e| e.1).sum();
                        let r: f64 = b.iter().filter(|e| e.0 != 0).map(|&(k, a)| a * q[k]).sum();
                        if a0 > 0.0 {
                            u0 = u0.min(-r / a0);
                        } else if a0 < 0.0 {
                            l0 = l0.max(-r / a0);
                        } else if r > 0.0 {
                            u0 = f64::NEG_INFINITY;
                        }
                    }
                    if l0 > u0 {
                        continue;
                    }
                    for v in [l0, u0] {
                        q[0] = v;
                        checked += 1;
                        let a: f64 = cut.coefs.iter().map(|&(k, c)| c * q[k]).sum();
                        assert!(a <= cut.rhs + 1e-7 * (1.0 + cut.rhs.abs()), "point {q:?} cut off by {:?} <= {} (path {path:?}, x {x:?}, lo {lo:?}, up {up:?}, vub {:?}, vlb {:?})", cut.coefs, cut.rhs, vb.vub, vb.vlb);
                    }
                }
            }
        }
        assert!(cuts > 300 && with_vb > 100 && checked > 10000, "cuts {cuts}, with variable bounds {with_vb}, points {checked}");
    }
}
