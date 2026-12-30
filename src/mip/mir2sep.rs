//! 診断 `ENOMOTO_MIP_DIAG_MIR2=a|b` (既定では使わない。analysis/cutcount_20261230/mir2): 根の LP の直後 (`a`) か根のカットのループの終わり (`b`) で、
//! 今の生成器の分離を 1 回回して元の式を集め、写しの LP で「今のカット」「今 + 2 段の MIR」「今 + 範囲を使う MIR」の伸びを比べて終える。
//! 結果は `MIR2 {json}` の 1 行。時間の上限は `ENOMOTO_T_MIR2_SECS` (既定 60 秒)、足し直しの回数は `ENOMOTO_T_MIR2_ROUNDS` (既定 5)。
use super::super::cuts::mir2::{self, Kept};
use super::*;
use std::fmt::Write as _;
use std::time::{Duration, Instant};

type Row = (Vec<(usize, f64)>, f64, f64);

struct Cut {
    c: Vec<(usize, f64)>,
    rhs: f64,
    e: f64,
}

/// 1 つの腕: 写しの LP と、そこで成り立つと分かっているカットの置き場
struct Arm<L> {
    lp: L,
    pool: Vec<Cut>,
    seen: crate::fixhash::HashSet<u64>,
    x: Vec<f64>,
    z: Vec<f64>,
    nrows: usize,
    nnz: usize,
    ok: bool,
}

impl<L: MipLp> Arm<L> {
    fn push(&mut self, c: Cut) {
        if self.seen.insert(cut_fingerprint(&c.c, c.rhs)) {
            self.pool.push(c);
        }
    }
    /// 置き場の全部のカットを足した LP の値まで解く (破れたものを深い順に足しては解き直す。残りが全部成り立てば、全部足した値と同じ)
    fn solve(&mut self, end: Instant, m: usize) -> bool {
        loop {
            let mut v: Vec<(f64, usize)> = Vec::new();
            for (i, c) in self.pool.iter().enumerate() {
                let (mut a, mut q) = (0.0, 0.0);
                for &(j, w) in &c.c {
                    a += w * self.x[j];
                    q += w * w;
                }
                if a - c.rhs > 1e-6 * (1.0 + c.rhs.abs()) {
                    v.push(((a - c.rhs) / q.sqrt(), i));
                }
            }
            if v.is_empty() {
                return true;
            }
            v.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
            v.truncate((m / 5).max(200));
            let rows: Vec<Row> = v.iter().map(|&(_, i)| (self.pool[i].c.clone(), f64::NEG_INFINITY, self.pool[i].rhs)).collect();
            self.nrows += rows.len();
            self.nnz += rows.iter().map(|r| r.0.len()).sum::<usize>();
            self.lp.add_rows(&rows);
            // 足した行は置き場から出す (LP に残るので成り立つ)
            let mut ix: Vec<usize> = v.iter().map(|t| t.1).collect();
            ix.sort_unstable();
            for i in ix.into_iter().rev() {
                self.pool.swap_remove(i);
            }
            if self.lp.solve(&SolveLimits { deadline: Some(end), ..Default::default() }) != LpStatus::Optimal || Instant::now() > end {
                self.ok = false;
                return false;
            }
            self.x = self.lp.col_values();
        }
    }
}

/// 出どころ・点ごとの深さの数え
#[derive(Default, Clone)]
struct Depth {
    n: usize,
    one: usize,
    /// 新しい式が切る数・今の c-MIR より深い数・今の全部の種類より深い数・深さの比の和 (今が切る時だけ) とその数
    cut: usize,
    deep_mir: usize,
    deep_all: usize,
}

impl<L: MipLp> Solver<'_, L> {
    pub(crate) fn mir2_run(&mut self, at: &str) {
        let t_root = self.start.elapsed().as_secs_f64();
        let end = Instant::now() + Duration::from_secs_f64(tunable!("ENOMOTO_T_MIR2_SECS", 60.0, f64));
        let (p, n) = (self.p, self.p.n);
        let x = self.lp.col_values();
        if x.len() != n {
            eprintln!("MIR2 {{\"at\":\"{at}\",\"err\":\"no point\"}}");
            std::process::exit(0);
        }
        mir2::start();
        let t0 = Instant::now();
        let cands = self.separate(&x, false);
        let t_sep = t0.elapsed().as_secs_f64();
        let (mut bases, kept) = mir2::stop();
        let Some(k) = kept else {
            eprintln!("MIR2 {{\"at\":\"{at}\",\"err\":\"no table\"}}");
            std::process::exit(0);
        };
        // 同じ元の式は 1 本にする
        let mut seen = crate::fixhash::HashSet::default();
        bases.retain(|b| seen.insert(cut_fingerprint(&b.row, b.rhs)));
        let (sglo, sgup) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        let mr = k.rows.len();
        let (rlo, rup): (Vec<f64>, Vec<f64>) = (0..mr).map(|i| self.lp.row_bounds(i)).unzip();
        let (clo, cup): (Vec<f64>, Vec<f64>) = (0..n).map(|j| self.lp.col_bounds(j)).unzip();
        let basis = self.lp.basis();
        let costs = self.lp.costs();
        let mk = |cuts: Vec<Cut>, from: Option<&Arm<L>>| -> Arm<L> {
            let mut lp = L::new(&clo, &cup, &costs, &k.rows, &rlo, &rup);
            match from {
                None => lp.set_basis(&basis),
                Some(a) => {
                    let rows: Vec<Row> = (mr..a.lp.num_rows()).map(|i| (a.lp.row(i), a.lp.row_bounds(i).0, a.lp.row_bounds(i).1)).collect();
                    lp.add_rows(&rows);
                    lp.set_basis(&a.lp.basis());
                }
            }
            let ok = lp.solve(&SolveLimits { deadline: Some(end), ..Default::default() }) == LpStatus::Optimal;
            let xs = if ok { lp.col_values() } else { x.clone() };
            let mut a = Arm { lp, pool: Vec::new(), seen: Default::default(), x: xs, z: Vec::new(), nrows: 0, nnz: 0, ok };
            if let Some(f) = from {
                (a.seen, a.nrows, a.nnz, a.z) = (f.seen.clone(), f.nrows, f.nnz, f.z.clone());
                a.z.pop();
                a.pool = f.pool.iter().map(|c| Cut { c: c.c.clone(), rhs: c.rhs, e: c.e }).collect();
            }
            cuts.into_iter().for_each(|c| a.push(c));
            a
        };
        // 正しさ: 既知の解 (`ENOMOTO_MIP_DEBUG_SOL`) と暫定解を切る式を数える
        let dbg = super::super::solver::DEBUG_SOL.with(|d| d.borrow().clone()).filter(|v| v.len() == n);
        let inb = |v: &Vec<f64>| (0..n).all(|j| v[j] >= sglo[j] - 1e-6 && v[j] <= sgup[j] + 1e-6);
        let chk: Vec<Vec<f64>> = dbg.iter().cloned().chain(self.incumbent.as_ref().map(|t| t.1.clone())).filter(|v| v.len() == n && inb(v)).collect();
        let dbg_state = dbg.as_ref().map_or("none", |v| if inb(v) { "in" } else { "outside" });
        // [腕][検査した数, 切った数]
        let mut bad = [[0usize; 2]; 3];
        let mut worst = 0.0f64;
        let cut_int = self.smat.cut_int.clone();
        // 1 つの点で元の式を全部回す。`w` = 使う作り方 (0 = 今の生成器、1 = 2 段、2 = 範囲)
        let mut secs = [0.0f64; 3];
        let mut calls = [0usize; 3];
        let mut nz_in = 0usize;
        let mut run = |a: &Arm<L>, w: &[usize], stat: Option<&mut Vec<[Depth; 2]>>| -> Option<Vec<Vec<Cut>>> {
            let mut xv = a.x.clone();
            xv.extend(k.rows.iter().map(|r| r.iter().map(|&(j, v)| v * a.x[j]).sum::<f64>()));
            let Kept { lo, up, is_int, vb, imp, .. } = &k;
            let vars = CutVars { lo, up, is_int, x: &xv, vb: vb.as_ref(), imp: imp.as_deref(), rc: None };
            let mut out: Vec<Vec<Cut>> = (0..3).map(|_| Vec::new()).collect();
            let mut st = stat;
            for (bi, b) in bases.iter().enumerate() {
                if bi % 16 == 0 && Instant::now() > end {
                    return None;
                }
                let mut best = [0.0f64; 3];
                let mut best_mir = 0.0f64;
                for &q in w {
                    let t = Instant::now();
                    let raws = match q {
                        0 => generate_cuts(&vars, &b.row, b.rhs, use_flow_cover(), b.src == sepprof::SRC_ROWS),
                        1 => mir2::two_step(&vars, &b.row, b.rhs),
                        _ => mir2::mingle(&vars, &b.row, b.rhs),
                    };
                    secs[q] += t.elapsed().as_secs_f64();
                    calls[q] += 1;
                    for r in raws {
                        let mir = r.kind & 0x7f == super::super::cuts::gen_kind::CMIR;
                        let Some(c) = finish_cut(r, n, &k.rows, &cut_int, &sglo, &sgup, &a.x, None) else { continue };
                        let c = Cut { c: c.coefs.to_vec(), rhs: c.rhs, e: c.efficacy };
                        for v in &chk {
                            let l = c.c.iter().map(|&(j, w)| w * v[j]).sum::<f64>() - c.rhs;
                            bad[q][0] += 1;
                            if l > 1e-6 * (1.0 + c.rhs.abs()) {
                                bad[q][1] += 1;
                                worst = worst.max(l);
                            }
                        }
                        best[q] = best[q].max(c.e);
                        if q == 0 && mir {
                            best_mir = best_mir.max(c.e);
                        }
                        out[q].push(c);
                    }
                }
                if let Some(s) = st.as_mut() {
                    let s = &mut s[(b.src as usize).min(15)];
                    for q in [1, 2] {
                        let d = &mut s[q - 1];
                        d.n += 1;
                        d.one += (best[0] > 0.0) as usize;
                        d.cut += (best[q] > 0.0) as usize;
                        d.deep_mir += (best[q] > best_mir * (1.0 + 1e-6)) as usize;
                        d.deep_all += (best[q] > best[0] * (1.0 + 1e-6)) as usize;
                    }
                }
            }
            Some(out)
        };
        nz_in += bases.iter().map(|b| b.row.len()).sum::<usize>();
        let off = p.offset;
        let mut arm_a = mk(cands.iter().map(|c| Cut { c: c.coefs.to_vec(), rhs: c.rhs, e: c.efficacy }).collect(), None);
        let z0 = arm_a.lp.objective() + off;
        // z[r]: r 回目までのカットを全部足した値。1 回目は今の点 x から作ったもの、2 回目からは腕ごとの点で同じ元の式から作り直したもの
        let mut dep = [vec![<[Depth; 2]>::default(); 16], vec![<[Depth; 2]>::default(); 16]];
        let mut tl = [0.0f64; 3];
        let mut arms: Vec<Arm<L>> = Vec::new();
        let mut ncut = [cands.len(), 0, 0];
        let first = if arm_a.ok { run(&arm_a, &[0, 1, 2], Some(&mut dep[0])) } else { None };
        let mut stop = "rounds";
        if let Some(mut o) = first {
            let t = Instant::now();
            arm_a.solve(end, mr);
            tl[0] += t.elapsed().as_secs_f64();
            if arm_a.ok {
                let z = arm_a.lp.objective() + off;
                arm_a.z.push(z);
                let mut v = Vec::new();
                for q in [1, 2] {
                    ncut[q] = o[q].len();
                    arm_a.z.push(z);
                    let mut b = mk(std::mem::take(&mut o[q]), Some(&arm_a));
                    arm_a.z.pop();
                    b.z.clear();
                    let t = Instant::now();
                    if b.ok && b.solve(end, mr) {
                        b.z.push(b.lp.objective() + off);
                    }
                    tl[q] += t.elapsed().as_secs_f64();
                    v.push(b);
                }
                arms.push(arm_a);
                arms.extend(v);
            }
            let rounds = tunable!("ENOMOTO_T_MIR2_ROUNDS", 5usize, usize);
            for r in 1..rounds {
                if arms.len() < 3 || arms.iter().any(|a| !a.ok) {
                    stop = "time";
                    break;
                }
                let mut moved = false;
                let mut full = true;
                for q in 0..3 {
                    let w: &[usize] = [&[0usize][..], &[0, 1], &[0, 2]][q];
                    // 2 回目の今の腕の点では、深さの数えのために 3 種類とも作る (LP には今のカットだけ足す)
                    let (w, st) = if q == 0 && r == 1 { (&[0usize, 1, 2][..], Some(&mut dep[1])) } else { (w, None) };
                    let Some(o) = run(&arms[q], w, st) else {
                        full = false;
                        break;
                    };
                    let a = &mut arms[q];
                    for (i, v) in o.into_iter().enumerate() {
                        if i == 0 || i == q {
                            v.into_iter().for_each(|c| a.push(c));
                        }
                    }
                    let t = Instant::now();
                    if !a.solve(end, mr) {
                        full = false;
                        break;
                    }
                    tl[q] += t.elapsed().as_secs_f64();
                    let z = a.lp.objective() + off;
                    moved |= z > a.z[a.z.len() - 1] + 1e-9 * (1.0 + z.abs());
                    a.z.push(z);
                }
                if !full {
                    stop = "time";
                    break;
                }
                if !moved {
                    stop = "stall";
                    break;
                }
            }
        } else {
            stop = "time0";
        }
        let _ = run;
        let mut s = String::new();
        let width = |j: usize| sgup[j] - sglo[j];
        let (nint, nbin) = ((0..n).filter(|&j| p.is_int[j] && width(j) > 0.0).count(), (0..n).filter(|&j| p.is_int[j] && width(j) == 1.0).count());
        let _ = write!(
            s,
            "\"at\":\"{at}\",\"stop\":\"{stop}\",\"n\":{n},\"m\":{},\"lprows\":{mr},\"nint\":{nint},\"nbin\":{nbin},\"ncont\":{},\"sign\":{},\"restarts\":{},\"t_root\":{t_root:.2},\"t_sep\":{t_sep:.3},\"bases\":{},\"bases_nz\":{nz_in},\"z0\":{z0:.12e},\"lp_self\":{:.12e}",
            p.m,
            (0..n).filter(|&j| !p.is_int[j] && width(j) > 0.0).count(),
            p.sense_sign,
            self.params.restarts,
            bases.len(),
            self.lp.objective() + off
        );
        for (q, nm) in ["one", "two", "bnd"].iter().enumerate() {
            let (z, nr, nz) = arms.get(q).map_or((Vec::new(), 0, 0), |a| (a.z.clone(), a.nrows, a.nnz));
            let _ = write!(s, ",\"{nm}\":{{\"z\":{:?},\"cuts1\":{},\"rows\":{nr},\"nnz\":{nz},\"gen_s\":{:.4},\"calls\":{},\"lp_s\":{:.3},\"checked\":{},\"bad\":{}}}", z, ncut[q], secs[q], calls[q], tl[q], bad[q][0], bad[q][1]);
        }
        let _ = write!(s, ",\"dbg\":\"{dbg_state}\",\"nchk\":{},\"worst\":{worst:e},\"depth\":[", chk.len());
        for (pt, d) in dep.iter().enumerate() {
            for (src, v) in d.iter().enumerate().filter(|(_, v)| v[0].n > 0) {
                for q in 0..2 {
                    let e = &v[q];
                    let _ = write!(s, "{}[{pt},{src},{},{},{},{},{},{}]", if s.ends_with('[') { "" } else { "," }, q + 1, e.n, e.one, e.cut, e.deep_mir, e.deep_all);
                }
            }
        }
        eprintln!("MIR2 {{{s}]}}");
        std::process::exit(0);
    }
}
