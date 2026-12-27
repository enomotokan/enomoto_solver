//! `ENOMOTO_MIP_LIFTSPP` (既定 `m` = min-max の形の行だけ、2026-12-18 に利用者の判断で既定化 (analysis/typegap_20261214 の 3.2.8 節)。
//! `=0`・`off` で前の形 (切)、`=1` で全部の行、`=lp`・`=c` は試作。analysis/worse_dual3_20261212): 集合詰めの行 (Σ_{k∈S} x_k ≤ 1、0-1 列・係数が同じ) を使った
//! 行の持ち上げ。HiGHS 1.16.1 の前処理のプロービング・列挙が行に列を足す持ち上げ (neos-4763324-toguru・nursesched-medium-hint03 の型 E) に当たる。
//!
//! 片側の行 r (≤ の形に直して Σ a_i y_i ≤ b) と、r の正の係数の 0-1 列を含む集合詰めの行 S について、S の列で r に無い x_k ごとに、
//! x_k = 1 のときの r の活動の最大 (S の他の列は 0、プロービングの含意 `implied_bounds`、x_k を含む短い行の伝播で締めた境界で数える) を求め、
//! α_k = b − 最大 が正なら α_k x_k を r に足す。足す列はどれも S に入るので高々 1 本しか 1 にならず、1 になった x_k では α_k の定義で、
//! どれも 0 なら元の行で成り立つ (同時に足してよい)。toguru では z ≥ a_ij x_ij が i ごとに z ≥ Σ_j a_ij x_ij になり、同じ i の行がそろって
//! 平行な行の併合で 1 本になる (根の LP 1121.0 → 1483.7)。
//!
//! 列・境界は変えない (整数の解の集合は同じ、LP の緩和だけが締まる) ので、後処理の手順は要らない。

use super::problem::MipProblem;

/// `ENOMOTO_MIP_LIFTSPP` が入か (既定 `m`。`=0`・`off` で切)。
pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_LIFTSPP", "m").is_some())
}

/// `ENOMOTO_MIP_LIFTSPP=lp`: 持ち上げの前後の LP の値を比べ、上がったときだけ持ち上げを残す (neos8・net12 のように LP が上がらず行が太るだけの害を除く)
pub(crate) fn lp_gate() -> bool {
    env_def!("ENOMOTO_MIP_LIFTSPP", "m") == Some("lp")
}

/// `ENOMOTO_MIP_LIFTSPP=m` (既定、analysis/typegap_20261214 の候補 A、P58 + lcgproof 1T・4T 種 1・2 で 1.000 / 1.000): 持ち上げる行を min-max の形に絞る。≤ の形で、連続列がちょうど 1 本で
/// 係数が負 (z ≥ … の z)、残りの列が全部 0-1 で係数が正の行 (z ≥ Σ a x)。x が集合詰め・分割の行に入ることは選びの方 (`spp_of`) が見る。
/// 型の判定は行の形の一致だけで、数の閾値は使わない。toguru (z ≥ a_ij x_ij) は全部の持ち上げの行がこの形。P58 の損の元
/// (neos8 などの、0-1 だけの行が太るだけの持ち上げ) はこの形に当たらない
pub(crate) fn minmax_only() -> bool {
    env_def!("ENOMOTO_MIP_LIFTSPP", "m") == Some("m")
}

/// 行 i (≤ の形の向き s) が min-max の形か ([`minmax_only`])
fn is_minmax_row(p: &MipProblem, i: usize, s: f64) -> bool {
    let mut ncont = 0usize;
    for &(j, a) in &p.rows[i] {
        if p.is_int[j] {
            if !(bin01(p, j) && s * a > 0.0) {
                return false;
            }
        } else {
            ncont += 1;
            if s * a >= 0.0 {
                return false;
            }
        }
    }
    ncont == 1
}

/// LP の緩和の値 (最適で終わらなければ `None`)
pub(crate) fn lp_value(col_lo: &[f64], col_up: &[f64], cost: &[f64], rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64]) -> Option<f64> {
    let mut lp = crate::simplex::mip_lp::TwoStageLp::new(col_lo, col_up, cost, rows, row_lo, row_up);
    let st = lp.solve(&super::lp::SolveLimits::default());
    (st == super::lp::LpStatus::Optimal).then(|| lp.objective())
}

fn bin01(p: &MipProblem, j: usize) -> bool {
    p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0
}

/// 行の向き: ≤ の形での係数の符号 (`Some(1.0)` = 上限側 `a x ≤ row_up`、`Some(-1.0)` = 下限側を反転、`None` = 両側・等式・自由)
fn side(p: &MipProblem, i: usize) -> Option<f64> {
    let (lo, up) = (p.row_lo[i], p.row_up[i]);
    match (lo.is_finite(), up.is_finite()) {
        (false, true) => Some(1.0),
        (true, false) => Some(-1.0),
        _ => None,
    }
}

/// 列の境界で、係数 a の項の最大 (無限なら `None`)
fn term_max(a: f64, lo: f64, up: f64) -> Option<f64> {
    let v = if a > 0.0 { a * up } else { a * lo };
    v.is_finite().then_some(v)
}

/// x_k = 1 で、x_k を含む行の伝播から出る列の境界 (列, 下限, 上限)。列の今の境界より締まるものだけ
fn implied_by_one(p: &MipProblem, k: usize) -> Vec<(usize, f64, f64)> {
    let mut out: Vec<(usize, f64, f64)> = Vec::new();
    for &(i, _) in &p.cols[k] {
        let r = &p.rows[i];
        if r.len() < 2 {
            continue;
        }
        // 下限側 (row_lo ≤ a x) と上限側 (a x ≤ row_up) の両方を見る。桁落ちした行は誤差の分だけ緩めて読む
        let err = crate::presolve::rowerr::logic(r);
        for (s, rhs) in [(1.0, p.row_up[i] + err), (-1.0, err - p.row_lo[i])] {
            if !rhs.is_finite() {
                continue;
            }
            // s·a x ≤ rhs、x_k = 1 で、他の列の項の最小の和
            let mut minact = 0.0;
            let mut ninf = 0usize;
            let mut inf_col = usize::MAX;
            for &(j, a) in r {
                let a = s * a;
                let (lo, up) = if j == k { (1.0, 1.0) } else { (p.col_lo[j], p.col_up[j]) };
                let v = if a > 0.0 { a * lo } else { a * up };
                if v.is_finite() {
                    minact += v;
                } else {
                    ninf += 1;
                    inf_col = j;
                }
            }
            if ninf > 1 {
                continue;
            }
            for &(j, a) in r {
                if j == k || (ninf == 1 && j != inf_col) {
                    continue;
                }
                let a = s * a;
                let (lo, up) = (p.col_lo[j], p.col_up[j]);
                let own = if a > 0.0 { a * lo } else { a * up };
                let rest = if ninf == 1 { minact } else { minact - own };
                // a x_j ≤ rhs − rest
                let lim = rhs - rest;
                let (mut nl, mut nu) = (lo, up);
                if a > 0.0 {
                    nu = nu.min(lim / a);
                } else {
                    nl = nl.max(lim / a);
                }
                if p.is_int[j] {
                    nu = (nu + 1e-6).floor();
                    nl = (nl - 1e-6).ceil();
                }
                let tol = |x: f64| 1e-9 * (1.0 + x.abs());
                if nl > lo + tol(lo) || nu < up - tol(up) {
                    out.push((j, nl, nu));
                }
            }
        }
    }
    out
}

/// x_k = 1 の境界 (行の伝播と含意 `imp` を合わせた、列の昇順)
fn bounds_by_one(p: &MipProblem, k: usize, imp: &[(u32, bool, f64)]) -> Vec<(usize, f64, f64)> {
    let mut v = implied_by_one(p, k);
    for &(c, upper, val) in imp {
        let c = c as usize;
        if upper {
            v.push((c, p.col_lo[c], val));
        } else {
            v.push((c, val, p.col_up[c]));
        }
    }
    // 同じ列は締まる方にまとめる
    v.sort_by_key(|e| e.0);
    let mut w: Vec<(usize, f64, f64)> = Vec::with_capacity(v.len());
    for e in v {
        match w.last_mut() {
            Some(l) if l.0 == e.0 => {
                l.1 = l.1.max(e.1);
                l.2 = l.2.min(e.2);
            }
            _ => w.push(e),
        }
    }
    w
}

/// 集合詰めの行 S の列の含意 (x_k = 1 の境界) を、締まる列 c から引く表 (`ENOMOTO_T_MIP_LIFTSPP_IDX`、analysis/locality_20261227 の 6 節)。
/// 持ち上げる行に入っている列の分だけを見るので、行ごとに S の全部の列の含意を読み通さずに済む。S の列への含意は入れない
struct SppIndex {
    /// 締まる列 (昇順) と、その含意の `ent` での始まり (長さは 1 つ多い)
    cs: Vec<u32>,
    beg: Vec<usize>,
    /// (S の中の位置, 下限, 上限)。同じ列の中は位置の昇順
    ent: Vec<(u32, f64, f64)>,
}

impl SppIndex {
    fn new(sset: &[(usize, f64)], cache: &[Option<Vec<(usize, f64, f64)>>]) -> Self {
        let mut all: Vec<(u32, u32, f64, f64)> = Vec::new();
        for (q, &(k, _)) in sset.iter().enumerate() {
            for &(c, nl, nu) in cache[k].iter().flatten() {
                if sset.binary_search_by_key(&c, |&(j, _)| j).is_err() {
                    all.push((c as u32, q as u32, nl, nu));
                }
            }
        }
        all.sort_by_key(|e| (e.0, e.1));
        let (mut cs, mut beg) = (Vec::new(), Vec::new());
        for (t, e) in all.iter().enumerate() {
            if cs.last() != Some(&e.0) {
                cs.push(e.0);
                beg.push(t);
            }
        }
        beg.push(all.len());
        SppIndex { cs, beg, ent: all.into_iter().map(|e| (e.1, e.2, e.3)).collect() }
    }

    fn of(&self, c: usize) -> &[(u32, f64, f64)] {
        match self.cs.binary_search(&(c as u32)) {
            Ok(t) => &self.ent[self.beg[t]..self.beg[t + 1]],
            Err(_) => &[],
        }
    }
}

/// 持ち上げた行を求める (問題は変えない)。返り値は (書き換える行の番号と新しい行 (元の向きの係数), 消す行の印, 持ち上げた行の数, 足した非零)
#[allow(clippy::type_complexity)]
fn compute(p: &MipProblem, verbose: bool) -> (Vec<(usize, Vec<(usize, f64)>)>, Vec<bool>, usize, usize) {
    let t0 = std::time::Instant::now();
    let n = p.n;
    let m = p.rows.len();
    let grow = tunable!("ENOMOTO_T_MIP_LIFTSPP_GROW", 1.0, f64);
    let nnz0: usize = p.rows.iter().map(|r| r.len()).sum();
    let budget = (grow * nnz0 as f64) as usize;
    // 外側の求解の時間の上限 ([`crate::mip::overrun::past_limit`]) を過ぎていれば持ち上げない。行ごとにも見て、途中で過ぎたら
    // それまでの持ち上げも捨てる (持ち上げた後の平行な行の併合と列の作り直しも重い)。uc720-7-4-4-8 (355 万行) でこの段が期限の後に
    // 7.6 秒回り、時間の上限を 13 秒越えていた (analysis/infeas_20261224/README.md 9 節)。期限の内側では何も変えない
    let stopped = |what: &str| {
        crate::mip::overrun::guard();
        if verbose {
            eprintln!("MIP: LIFTSPP: stopped {what} (past the time limit or the stop signal, {:.2}s); nothing lifted", t0.elapsed().as_secs_f64());
        }
        (Vec::new(), vec![false; m], 0, 0)
    };
    if crate::mip::overrun::past_limit_or_halted() {
        return stopped("before the start");
    }
    // 集合詰めの行: 全部 0-1 列で係数が同じ正の c、row_up = c (Σ x ≤ 1)。係数が同じ負なら row_lo = c (−Σ x ≥ −1) も同じ
    let mut spp_of: Vec<Vec<u32>> = vec![Vec::new(); n];
    let mut is_spp = vec![false; m];
    for i in 0..m {
        let r = &p.rows[i];
        if r.len() < 2 || !r.iter().all(|&(j, _)| bin01(p, j)) {
            continue;
        }
        let c = r[0].1;
        if !r.iter().all(|&(_, a)| a == c) {
            continue;
        }
        let ok = if c > 0.0 { (p.row_up[i] - c).abs() <= 1e-9 * c } else { (p.row_lo[i] - c).abs() <= 1e-9 * c.abs() };
        if ok {
            is_spp[i] = true;
            for &(j, _) in r {
                spp_of[j].push(i as u32);
            }
        }
    }
    // プロービングの含意 x_k = 1 ⇒ (列, 上限か, 値)
    let mut imp: Vec<Vec<(u32, bool, f64)>> = vec![Vec::new(); n];
    for &(j, v, k, upper, val) in &p.implied_bounds {
        if v {
            imp[j as usize].push((k, upper, val));
        }
    }
    // x_k = 1 の境界 (行の伝播と含意を合わせた、列の昇順) の写し
    let mut cache: Vec<Option<Vec<(usize, f64, f64)>>> = vec![None; n];
    // S の含意を締まる列から引く表 `SppIndex` を使うか (`ENOMOTO_T_MIP_LIFTSPP_IDX`、既定 1 = 入、0 = 切、2 = 入で前の計算ともビットごとに比べる)。答えは 0 と同じ
    let idx_mode = tunable!("ENOMOTO_T_MIP_LIFTSPP_IDX", 1u8, u8);
    let mut index: crate::fixhash::HashMap<usize, SppIndex> = crate::fixhash::HashMap::default();
    // 表の要素の数の合計。元の非零の 4 倍 (小さい問題では 2^20) を超えたら全部捨てて作り直す (メモリの歯止め)
    let mut index_len = 0usize;
    let index_cap = (4 * nnz0).max(1 << 20);
    // S ごとの、表を使わずに含意を読み通した列の数。S の長さに届いたら表を作る (届かないうちは、使わない列の含意まで作る手間の方が大きい。
    // toguru では S の列がほとんど r に入っている)
    let mut scanned: crate::fixhash::HashMap<usize, usize> = crate::fixhash::HashMap::default();
    // 下の二分探索は行が列の昇順であることを使う。昇順でない行は表を使わず、前と同じ計算にする
    let sorted = |r: &[(usize, f64)]| r.windows(2).all(|w| w[0].0 < w[1].0);
    // S の中の位置ごとの (最大の和, 残りの無限の項の数, 実行不能か) と、この行で触った位置
    let mut acc: Vec<(f64, usize, bool)> = Vec::new();
    let mut state: Vec<u8> = Vec::new();
    let mut touched: Vec<u32> = Vec::new();
    let mut lifted_rows = 0usize;
    let mut added = 0usize;
    // 消した行の分を引いた正味の足した非零と、消した行の数
    let mut added_net = 0usize;
    let mut dropped = 0usize;
    let mut new_rows: Vec<(usize, Vec<(usize, f64)>)> = Vec::new();
    // 持ち上げてそろった行 (同じ列・係数・右辺・向き) は最初の 1 本だけ残し、他は消す (非零の枠は消した後の正味で数える。
    // toguru では i ごとの 231 本がそろい、そのまま足すと非零が 1200 万になる)
    let mut seen: crate::fixhash::HashMap<(Vec<(usize, u64)>, u64), usize> = crate::fixhash::HashMap::default();
    let mut drop_row = vec![false; m];
    for i in 0..m {
        if !is_spp[i] {
            crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::LIFTSPP_GROW, added_net as f64, (budget as f64).max(1.0));
        }
        if is_spp[i] || added_net >= budget {
            continue;
        }
        let Some(s) = side(p, i) else { continue };
        if crate::mip::overrun::past_limit_or_halted() {
            return stopped(&format!("at row {i} of {m}"));
        }
        if minmax_only() && !is_minmax_row(p, i, s) {
            continue;
        }
        let b = if s > 0.0 { p.row_up[i] } else { -p.row_lo[i] };
        let r = &p.rows[i];
        // 桁落ちした行の誤差: 右辺がその分小さいかもしれないとみて持ち上げる (書き換えた行へは [`lift`] が引き継ぐ)
        let err = crate::presolve::rowerr::logic(r);
        // r の正の係数 (≤ の形) の 0-1 列のうち係数の大きい順に、集合詰めの行を持つ最初の列の、いちばん長い集合詰めの行
        let mut pos: Vec<(usize, f64)> = r.iter().map(|&(j, a)| (j, s * a)).filter(|&(j, a)| a > 0.0 && bin01(p, j) && !spp_of[j].is_empty()).collect();
        if pos.is_empty() {
            continue;
        }
        pos.sort_by(|x, y| y.1.total_cmp(&x.1));
        let srow = *spp_of[pos[0].0].iter().max_by_key(|&&q| p.rows[q as usize].len()).unwrap() as usize;
        let sset = &p.rows[srow];
        // r の項の最大の和 (無限の項の数も)
        let mut base = 0.0;
        let mut ninf = 0usize;
        for &(j, a) in r {
            match term_max(s * a, p.col_lo[j], p.col_up[j]) {
                Some(v) => base += v,
                None => ninf += 1,
            }
        }
        // S の列で r にあるもの (x_k = 1 で 0 になる) の最大の和
        let in_r = |j: usize| r.binary_search_by_key(&j, |&(c, _)| c).ok().map(|q| s * r[q].1);
        let mut s_in_r_max = 0.0;
        for &(j, _) in sset {
            if let Some(a) = in_r(j) {
                if let Some(v) = term_max(a, p.col_lo[j], p.col_up[j]) {
                    // 0-1 列 (下限 0) は 0 にすると項が 0 になる
                    s_in_r_max += v;
                }
            }
        }
        let mut add: Vec<(usize, f64)> = Vec::new();
        let use_index = idx_mode != 0 && scanned.get(&srow).is_some_and(|&c| c >= sset.len()) && sorted(r) && sorted(sset);
        if use_index {
            if !index.contains_key(&srow) {
                for &(k, _) in sset {
                    if cache[k].is_none() {
                        if crate::mip::overrun::past_limit_or_halted() {
                            return stopped(&format!("in row {i} of {m}"));
                        }
                        cache[k] = Some(bounds_by_one(p, k, &imp[k]));
                    }
                }
                let t = SppIndex::new(sset, &cache);
                if index_len + t.ent.len() > index_cap {
                    index.clear();
                    index_len = 0;
                }
                index_len += t.ent.len();
                index.insert(srow, t);
            }
            let ix = &index[&srow];
            let mx0 = base - s_in_r_max;
            if acc.len() < sset.len() {
                acc.resize(sset.len(), (0.0, 0, false));
                state.resize(sset.len(), 0);
            }
            // state: 0 = 触っていない、1 = 触った、2 = r の列 (足さない)
            touched.clear();
            for &(c, a) in r {
                if let Ok(q) = sset.binary_search_by_key(&c, |&(j, _)| j) {
                    state[q] = 2;
                    touched.push(q as u32);
                }
                let a = s * a;
                let old = term_max(a, p.col_lo[c], p.col_up[c]);
                for &(q, nl, nu) in ix.of(c) {
                    let q = q as usize;
                    if state[q] == 0 {
                        state[q] = 1;
                        acc[q] = (mx0, ninf, false);
                        touched.push(q as u32);
                    }
                    let t = &mut acc[q];
                    if nl > nu + 1e-9 {
                        t.2 = true;
                    }
                    match (old, term_max(a, nl, nu)) {
                        (Some(o), Some(nw)) => t.0 += nw - o,
                        (None, Some(nw)) => {
                            t.1 -= 1;
                            t.0 += nw;
                        }
                        _ => {}
                    }
                }
            }
            let alpha_of = |mx: f64| {
                let alpha = b - err - mx;
                (alpha > 1e-7 * (1.0 + b.abs()) && alpha.is_finite()).then_some(alpha)
            };
            let mut push = |q: usize| {
                let (mx, inf_left, bad) = if state[q] == 1 { acc[q] } else { (mx0, ninf, false) };
                if state[q] != 2 && !bad && inf_left == 0 {
                    if let Some(alpha) = alpha_of(mx) {
                        add.push((sset[q].0, alpha));
                    }
                }
            };
            if ninf == 0 && alpha_of(mx0).is_some() {
                (0..sset.len()).for_each(&mut push);
            } else {
                // 触っていない列は足せないので、触った列だけを S の順に見る
                touched.sort_unstable();
                touched.iter().for_each(|&q| push(q as usize));
            }
            for &q in &touched {
                state[q as usize] = 0;
            }
        }
        let add_new = (use_index && idx_mode == 2).then(|| std::mem::take(&mut add));
        let mut nscan = 0usize;
        for &(k, _) in if use_index && idx_mode == 1 { &[][..] } else { &sset[..] } {
            if in_r(k).is_some() {
                continue;
            }
            nscan += 1;
            if cache[k].is_none() {
                // 密な列では 1 列に時間がかかるので、行の途中でも見る
                if crate::mip::overrun::past_limit_or_halted() {
                    return stopped(&format!("in row {i} of {m}"));
                }
                cache[k] = Some(bounds_by_one(p, k, &imp[k]));
            }
            // x_k = 1 のときの最大: S の r の列は 0 (0-1 の下限 0 の項)、含意で締まる列は締めた境界の項
            let mut mx = base - s_in_r_max;
            let mut inf_left = ninf;
            let mut bad = false;
            for &(c, nl, nu) in cache[k].as_ref().unwrap() {
                if sset.binary_search_by_key(&c, |&(q, _)| q).is_ok() {
                    continue;
                }
                let Some(a) = in_r(c) else { continue };
                if nl > nu + 1e-9 {
                    // x_k = 1 は実行不能 (プロービングが固定し損ねたもの): 足さない
                    bad = true;
                    break;
                }
                let old = term_max(a, p.col_lo[c], p.col_up[c]);
                let new = term_max(a, nl, nu);
                match (old, new) {
                    (Some(o), Some(nw)) => mx += nw - o,
                    (None, Some(nw)) => {
                        inf_left -= 1;
                        mx += nw;
                    }
                    _ => {}
                }
            }
            if bad || inf_left > 0 {
                continue;
            }
            let alpha = b - err - mx;
            if alpha > 1e-7 * (1.0 + b.abs()) && alpha.is_finite() {
                add.push((k, alpha));
            }
        }
        if idx_mode != 0 && !use_index {
            *scanned.entry(srow).or_insert(0) += nscan;
        }
        if let Some(v) = add_new {
            let bits = |v: &[(usize, f64)]| v.iter().map(|e| (e.0, e.1.to_bits())).collect::<Vec<_>>();
            assert!(bits(&v) == bits(&add), "LIFTSPP_IDX: row {i} differs: {v:?} / {add:?}; r {r:?} S {:?}", &sset[..sset.len().min(12)]);
        }
        if add.is_empty() {
            continue;
        }
        let mut nr: Vec<(usize, f64)> = r.clone();
        for &(k, a) in &add {
            nr.push((k, s * a));
        }
        nr.sort_by_key(|e| e.0);
        lifted_rows += 1;
        let key = (nr.iter().map(|&(j, a)| (j, (s * a).to_bits())).collect::<Vec<_>>(), b.to_bits());
        if seen.contains_key(&key) {
            drop_row[i] = true;
            dropped += 1;
            added_net = added_net.saturating_sub(r.len());
            continue;
        }
        seen.insert(key, i);
        added += add.len();
        added_net += add.len();
        new_rows.push((i, nr));
    }
    if verbose {
        eprintln!(
            "MIP: LIFTSPP: lifted {lifted_rows} rows with {added} new nonzeros in the kept rows, {dropped} lifted rows equal to a kept one dropped (set packing rows {}, nonzeros {nnz0}, net added {added_net}, budget {budget}, {:.2}s)",
            is_spp.iter().filter(|&&x| x).count(),
            t0.elapsed().as_secs_f64()
        );
    }
    (new_rows, drop_row, lifted_rows, added)
}

/// 持ち上げをかける。返り値は (持ち上げた行の数, 足した非零)。行を書き換えたら `cols`・`nnz` も作り直す
pub(crate) fn lift(p: &mut MipProblem, verbose: bool) -> (usize, usize) {
    let (new_rows, drop_row, lifted_rows, added) = compute(p, verbose);
    let (n, m) = (p.n, p.rows.len());
    let dropped = drop_row.iter().filter(|&&d| d).count();
    for (i, nr) in new_rows {
        // 持ち上げた行は 2 列以上なので、辺を緩める分は返らない
        let _ = crate::presolve::rowerr::rewritten(&nr, crate::presolve::rowerr::logic(&p.rows[i]));
        p.rows[i] = nr;
    }
    if dropped > 0 {
        let mut k = 0;
        for i in 0..m {
            if !drop_row[i] {
                p.rows.swap(k, i);
                p.row_lo.swap(k, i);
                p.row_up.swap(k, i);
                k += 1;
            }
        }
        p.rows.truncate(k);
        p.row_lo.truncate(k);
        p.row_up.truncate(k);
        p.m = k;
    }
    if lifted_rows > 0 {
        p.cols = Default::default();
        p.cols = MipProblem::columns_of(n, &p.rows).into();
        p.nnz = p.rows.iter().map(|r| r.len()).sum();
    }
    (lifted_rows, added)
}

/// `ENOMOTO_MIP_LIFTSPP=c`: 持ち上げた行を問題の行にせず、大域的に正しいカットとしてカットの溜めに入れる (元の行はそのまま残す)。
/// 前処理の中 (プロービングの後) で [`lift_cuts`] が `sum c x <= r` の形で [`RAW`] に溜め、前処理の後に後処理の手順の代入で前処理の後の列へ
/// 写して [`POOL`] に置き ([`super::map_restart_cut_subst`] と同じ写し)、求解の始めにカットプールへ入れる。根の切除のループは毎ラウンド、
/// LP 解が破るものだけを候補に足し、木の中ではプールの分離 (既定の経路) で戻す。LP を余分に解かないので、`lp` の判定の代わりに
/// 「LP 解を切るときだけ入る」になる
pub(crate) fn cut_mode() -> bool {
    env_def!("ENOMOTO_MIP_LIFTSPP", "m") == Some("c")
}

thread_local! {
    /// 前処理の中で作った持ち上げた行 (`sum c x <= r`、前処理の途中の列の番号)
    pub(crate) static RAW: std::cell::RefCell<Vec<(Vec<(usize, f64)>, f64)>> = const { std::cell::RefCell::new(Vec::new()) };
    /// 前処理の後の列に写した持ち上げた行 (求解の始めに取り出す)
    pub(crate) static POOL: std::cell::RefCell<Option<Vec<(Vec<(usize, f64)>, f64)>>> = const { std::cell::RefCell::new(None) };
}

/// [`RAW`] を空にして中身を返す
pub(crate) fn take_raw() -> Vec<(Vec<(usize, f64)>, f64)> {
    RAW.with(|s| std::mem::take(&mut *s.borrow_mut()))
}

/// 持ち上げた行を `sum c x <= r` の形で [`RAW`] に足す (問題は変えない)。返り値は足した本数
pub(crate) fn lift_cuts(p: &MipProblem, verbose: bool) -> usize {
    let (new_rows, _, _, _) = compute(p, verbose);
    let k = new_rows.len();
    RAW.with(|st| {
        let mut st = st.borrow_mut();
        for (i, nr) in new_rows {
            let s = side(p, i).unwrap();
            let b = if s > 0.0 { p.row_up[i] } else { -p.row_lo[i] };
            st.push((nr.into_iter().map(|(j, a)| (j, s * a)).collect(), b));
        }
    });
    k
}
