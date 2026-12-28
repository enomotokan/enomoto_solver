//! 内点法の解から整数解を作るヒューリスティクス (HiGHS の central rounding に、クロスオーバーの頂点の丸めを加えたもの)。
//!
//! 根の LP (カット込み) を内点法で解いた点 `x_c` は、最適面 (費用 0 なら実行可能領域) の中心付近にある。
//! 単体法の頂点 `x_lp` は境界に張り付いていて丸めると実行不能になりやすいが、中心に寄せた点は行に余裕があるので
//! 丸めが通りやすい。次の点を丸め、整数列を (整数に近い順に) 固定・伝播し、連続部分を LP で解いて試す
//! ([`Solver::propagate_rounding_from`]):
//!
//! 1. 直線 `x(α) = x_lp + α (x_c - x_lp)` 上の点 (`α = 1, 0.8, …, 0.2`。丸めた整数列が同じ点は 1 回だけ)。
//! 2. `x_c` からクロスオーバーの押し出し (主の押し出し・基底の選択・Megiddo 式の押し出し) だけで作った頂点。
//!    この頂点の連続部分の LP は、押し出しで得た基底から始める。この基底は主実行可能な頂点を与えるが
//!    **双対実行可能とは限らない** (仕上げの単体法を走らせていない) ので、LP の最適基底としては扱わない
//!    (下界・被約費用に使わない)。warm start にだけ使い、二段解法の warm start が双対実行不能な列を
//!    被約費用の符号の側 (無限なら記号的な M) に置き直すか費用をずらして始め、真の費用で仕上げる。

use super::lp_api::MipLp;
use super::solver::Solver;
use std::time::{Duration, Instant};

impl<'a, L: MipLp> Solver<'a, L> {
    /// 試作 `ENOMOTO_MIP_HO4_ACFIX=d` (analysis/highsonly_20261123、既定では使わない): 費用 0 の根の LP (カット込み) を内点法で解き
    /// (費用つきの内点法より先に、同じ予算で)、その双対 `y` で境界に張り付く整数列を固定する。どの `y` でも、LP の実行可能な点は
    /// `Σ_j d_j (x_j - 境界) = -L(y)` (`d = -A^T y`、各項は 0 以上) を満たすので、`d_j > 0` の整数列は `x_j - 下限 <= -L / d_j`
    /// (上限側も同じ) で、これが 1 未満なら固定してよい。費用 0・上界 0 の被約費用の固定で、LP を解かずに正しい
    /// (中心の点の値で固定する `HO4_ACFIX` は確かめなしでは誤り、LP で確かめると satellites2 では間に合わない)
    pub(super) fn acfix_dual(&mut self, deadline: Instant) {
        let p = self.p;
        let t0 = Instant::now();
        // 内点法の手間 (KKT の分解の演算数、[`crate::ticks::ipm_add`]) を、スレッドの手間の合計にも足す。丸めの内点法は合計に足さない
        // (既定の道が変わるため) が、こちらは札があるときだけの余分な手間なので、足さないと後の見積もり・予算の割合が狂う
        // 試作 `ENOMOTO_MIP_HO4_ACFIX` の `w` (既定では使わない、analysis/acfix_20261226): 内点法の手間 (KKT の分解の演算数) を
        // zrc × 根の LP の手間 (`ENOMOTO_T_MIP_HO4_ACFIX_WMULT` (既定 1) 倍、zrc は [`Solver::acfix_zrc`]) までにし、越えたら止める。
        // 手間の時計で数えるので道筋は壁時計によらない (壁時計の期限は安全網のまま)。働かない問題 (固定 0) の中心の時間を削るため
        let wcap = if acfix_w() { self.acfix_zrc.map(|z| tunable!("ENOMOTO_T_MIP_HO4_ACFIX_WMULT", 1.0, f64) * z * self.root_lp_ticks) } else { None };
        // 試作 `ENOMOTO_MIP_HO4_ACFIX` の `k` (記録だけ)・`p` (既定では使わない、analysis/acfix_20261226): 内点法の反復ごとに、その時点の双対で示せる
        // 固定 + 締めの本数 F を数える ([`crate::interior_point::boxed::with_iter_observer`]、どの反復の双対でも証明は正しい)。`k` は
        // 道筋を変えず F の推移を記録に出すだけ。`p` は、F の最大が `ENOMOTO_T_MIP_HO4_ACFIX_PLAT` (既定 5) 反復のあいだ増えなければ止め、
        // F の最大の反復の双対で固定する (止めた点は受け取りの許容に届かず `None` になりうるので、最大の双対を手元に持つ)
        let acf = env_str!("ENOMOTO_MIP_HO4_ACFIX").unwrap_or_default();
        let (obs_k, obs_p, obs_e) = (acf.contains('k'), acf.contains('p'), acf.contains('e'));
        // 試作 `ENOMOTO_MIP_HO4_ACFIX` の `f` (既定では使わない、analysis/acfix_20261226): 証明の下界 L(y) は、構造列の被約費用 d_j が
        // 境界の無限の側を向くと (d_j > 0 で下限が無限、d_j < 0 で上限が無限) -∞ になる。片側だけ無限の列は d_j の符号が良ければ有限なので、
        // 無限の側に導いた有限の境界 ([`acfix_derived_bounds`]: 大域の境界と、行の活動度から 1 回で導く境界) を入れても両側とも無限のままの
        // 自由な構造列があるときだけ、内点法を回さない (その列は d_j がちょうど 0 でないと必ず -∞ で、内点法の双対ではまずちょうど 0 にならない)
        let derived = (obs_k || acf.contains('f')).then(|| acfix_derived_bounds(p, &self.dom));
        if let Some((alo, aup)) = derived.as_ref() {
            let (mut two, mut one, mut two_alt) = (0usize, 0usize, 0usize);
            for j in 0..p.n {
                let (l, u) = self.lp.col_bounds(j);
                if l >= u {
                    continue;
                }
                match (l.is_finite(), u.is_finite()) {
                    (false, false) => two += 1,
                    (true, true) => {}
                    _ => one += 1,
                }
                two_alt += (!(l.is_finite() || alo[j].is_finite()) && !(u.is_finite() || aup[j].is_finite())) as usize;
            }
            if self.params.verbose {
                eprintln!("MIP:   interior rounding: ENOMOTO_MIP_HO4_ACFIX=f: free structural columns with infinite bounds: both sides {two}, one side {one}; both sides even with the derived bounds {two_alt}");
            }
            if two_alt > 0 && acf.contains('f') {
                return;
            }
        }
        // 試作 `ENOMOTO_MIP_HO4_ACFIX` の `e` (既定では使わない、analysis/acfix_20261226 §10): 中心の内点法を、固定の成果 ÷ 手間が根の残りの効率を
        // 下回ったら止める ([`super::solver::StageEff`] と同じ取り分の規則)。成果は固定 F 本 (それまでの最大) による W の減り
        // p_S = ln(free / (free - F)) (W = gap × 自由な整数列の割合、[`Solver::stage_w`]。F は gap を変えない)、根の効率は
        // e_T = p_before / t_before (段の前の成果 ÷ 秒)。F = 0 のまま k 反復なら、次の反復が固定を出す見込みを Jeffreys の事前の事後平均
        // ½ / (k + 1) とし (`ENOMOTO_MIP_ROOTLPP_EARLY` と同じ)、その成果を今の双対の固定の見込み E = Σ_j min(1, 1 / q_j) ([`acfix_count_qc`]) 本の
        // W の減り p_E = ln(free / (free - E)) として e_S = p_E · ½ / (k + 1) ÷ (t_S / k)。固定 1 本分 (p₁) にすると、証明の固定はまとめて
        // 出るのに見込みが小さすぎ、働く問題でも反復 1 で止まった (satellites2-40 の 12355 本を失う)。
        // t_S > e_S / (e_S + e_T) × (t_S + t_before) で止め、最大の F の反復の双対で固定する。秒は 1 スレッドでは手間 (内点法の分を含む)、
        // それ以外は壁時計。回数・割合の値は置かない
        let stage_e = if obs_e { self.stage_begin("a", self.root_lb_now()) } else { None };
        let free_e = (0..p.n).filter(|&j| p.is_int[j] && self.dom.global_up[j] > self.dom.global_lo[j]).count() as f64;
        let mut stop_e: Option<(usize, f64, f64)> = None;
        let mut traj: Vec<(usize, usize, f64, f64, f64, f64)> = Vec::new();
        let mut best: (usize, usize, Option<(f64, Vec<f64>)>) = (0, 0, None);
        let mut last_y: Vec<f64> = Vec::new();
        // k3: 下界が有限だった (無限の側を向く被約費用の列がない) いちばん後の反復の双対
        let (mut mid_y, mut mid_it): (Vec<f64>, usize) = (Vec::new(), 0);
        let (ip, wk) = {
            let _g = crate::ticks::ipm_work_guard();
            let w0 = crate::ticks::total_with_ipm() - crate::ticks::total();
            // [`crate::ticks::ipm_over`] は (手間の合計 + 内点法の手間) を期限と比べるので、今の内点法の手間 `w0` の分を足しておく
            let _b = wcap.map(|c| crate::ticks::budget_guard(w0 + c.max(0.0)));
            let ip = if obs_k || obs_p || stage_e.is_some() {
                let (lp, dom, p) = (&self.lp, &self.dom, self.p);
                let plat = tunable!("ENOMOTO_T_MIP_HO4_ACFIX_PLAT", 5usize, usize);
                let mut obs = |it: usize, y: &[f64]| -> bool {
                    // 見張りの手間 (双対から L と d を 2 つの符号で作る行列とベクトルの積): `p` のときだけ内点法の手間に足す
                    if obs_p || stage_e.is_some() {
                        crate::ticks::ipm_add(8.0 * p.nnz as f64);
                    }
                    if obs_k {
                        last_y.clear();
                        last_y.extend_from_slice(y);
                    }
                    let ad = lp.acdual_of(y);
                    let (f, q, cand) = ad.as_ref().map_or((0, f64::INFINITY, 0.0), |(l, d)| acfix_count_qc(p, dom, lp, -l, d));
                    let g = ad.as_ref().map_or(f64::NAN, |(l, _)| -l);
                    if obs_k && g.is_finite() {
                        mid_y.clear();
                        mid_y.extend_from_slice(y);
                        mid_it = it;
                    }
                    let wk_now = crate::ticks::total_with_ipm() - crate::ticks::total() - w0;
                    traj.push((it, f, wk_now, q, g, cand));
                    if f > best.0 {
                        best = (f, it, lp.acdual_of(y));
                    }
                    if let (Some(st), None, true) = (stage_e.as_ref(), stop_e, it > 0) {
                        let t_s = match st.tk0 {
                            Some(k0) => (crate::ticks::total_with_ipm() - k0 - w0) * 1e-9,
                            None => st.t0.elapsed().as_secs_f64(),
                        };
                        if st.t_before > 0.0 && st.p_before > 0.0 && st.p_before.is_finite() && t_s > 0.0 {
                            let k = it as f64;
                            let e_s = if best.0 > 0 {
                                (free_e / (free_e - best.0 as f64)).ln() / t_s
                            } else {
                                (free_e / (free_e - cand)).ln() * 0.5 / (k + 1.0) / (t_s / k)
                            };
                            let e_t = st.p_before / st.t_before;
                            let share = if e_s.is_finite() { e_s / (e_s + e_t) } else { 1.0 };
                            if t_s > share * (t_s + st.t_before) {
                                stop_e = Some((it, t_s, share));
                            }
                        }
                    }
                    (obs_p && it >= best.1 + plat) || stop_e.is_some()
                };
                crate::interior_point::boxed::with_iter_observer(&mut obs, || self.lp.interior_point(true, false, deadline))
            } else {
                self.lp.interior_point(true, false, deadline)
            };
            (ip, (crate::ticks::total_with_ipm() - crate::ticks::total() - w0).max(0.0))
        };
        crate::ticks::add(crate::ticks::HEUR, (wk / crate::ticks::weight(crate::ticks::HEUR)) as u64);
        if self.params.verbose && (obs_k || obs_p) {
            let fin = ip.as_ref().and_then(|ip| ip.acdual.as_ref()).map(|(l, d)| acfix_count(p, &self.dom, &self.lp, -l, d));
            let tr: Vec<String> = traj.iter().map(|(it, f, w, q, g, e)| format!("{it}:{f}:{:.3}:{q:.3e}:{g:.3e}:{e:.3e}", w * 1e-9)).collect();
            eprintln!("MIP:   interior rounding: ENOMOTO_MIP_HO4_ACFIX=k: best F {} at it {}, final {fin:?}, iters {}; trajectory it:F:work:q:g:E {}", best.0, best.1, traj.len(), tr.join(" "));
            // 最後の反復の双対で、無限の境界を持つ構造列の内訳と、無限の側に導いた境界を入れた下界・固定の本数 (机上の確かめ、道筋は変えない)
            if let (Some((alo, aup)), false) = (derived.as_ref(), last_y.is_empty()) {
                let inf = (vec![f64::NEG_INFINITY; p.n], vec![f64::INFINITY; p.n]);
                let base = self.lp.acdual_diag(&last_y, &inf.0, &inf.1);
                let alt = self.lp.acdual_diag(&last_y, alo, aup);
                let show = |r: &Option<(f64, Vec<f64>, [usize; 4], f64, f64)>| {
                    r.as_ref().map_or("none".to_string(), |(l, d, c, m, sm)| {
                        let (f, q) = acfix_count_q(p, &self.dom, &self.lp, -l, d);
                        format!("L {l:.3e} F {f} q {q:.3e}; two {} one {} bad {} bad_left {} |d|max {m:.3e} sum {sm:.3e}", c[0], c[1], c[2], c[3])
                    })
                };
                eprintln!("MIP:   interior rounding: ENOMOTO_MIP_HO4_ACFIX=k2: last iterate: LP bounds: {}; with the derived bounds: {}", show(&base), show(&alt));
                // k3: 終わりの下界が -∞ なら、下界が有限だったいちばん後の反復の双対と混ぜて、逆に出た列を正しい向きに戻す
                if base.as_ref().is_some_and(|b| !b.0.is_finite()) {
                    let msg = if mid_y.is_empty() {
                        "no iterate with a finite bound".to_string()
                    } else {
                        let at_mid = self.lp.acdual_of(&mid_y).map(|(l, d)| (l, acfix_count(p, &self.dom, &self.lp, -l, &d)));
                        let mix = self.lp.acdual_mix(&last_y, &mid_y).map(|(t, l, d)| {
                            let (f, q) = acfix_count_q(p, &self.dom, &self.lp, -l, &d);
                            format!("t {t:.3e} L {l:.3e} F {f} q {q:.3e}")
                        });
                        format!("mid it {mid_it} (L, F) {at_mid:?}; mix {}", mix.unwrap_or_else(|| "none".to_string()))
                    };
                    eprintln!("MIP:   interior rounding: ENOMOTO_MIP_HO4_ACFIX=k3: {msg}");
                }
            }
        }
        // `p`: 終わりの双対が最大の F より少なく示す (か点がない) なら、最大の反復の双対に置き換える
        if let (true, Some(st)) = (self.params.verbose, stage_e.as_ref()) {
            eprintln!(
                "MIP:   interior rounding: ENOMOTO_MIP_HO4_ACFIX=e: free {free_e}, p_before {:.4e}, t_before {:.3}, best F {} at it {}, stopped {stop_e:?}",
                st.p_before, st.t_before, best.0, best.1
            );
        }
        let ip = if (obs_p || stop_e.is_some()) && best.2.is_some() {
            let fin = ip.as_ref().and_then(|ip| ip.acdual.as_ref()).map_or(0, |(l, d)| acfix_count(p, &self.dom, &self.lp, -l, d));
            if fin < best.0 {
                let ac = best.2.take();
                match ip {
                    Some(mut ip) => {
                        ip.acdual = ac;
                        Some(ip)
                    }
                    None => Some(crate::simplex::mip_lp::InteriorPoint { x: Vec::new(), vertex: None, lag: None, acdual: ac, y: None }),
                }
            } else {
                ip
            }
        } else {
            ip
        };
        if let (true, Some(c)) = (self.params.verbose, wcap) {
            eprintln!("MIP:   interior rounding: ENOMOTO_MIP_HO4_ACFIX=w: zrc {:.4}, root LP work {:.2}, cap {:.2}, IPM work {:.2} (stopped by the cap {})", self.acfix_zrc.unwrap_or(f64::NAN), self.root_lp_ticks * 1e-9, c * 1e-9, wk * 1e-9, wk >= c);
        }
        let Some(ip) = ip else {
            if self.params.verbose {
                eprintln!("MIP:   interior rounding: ENOMOTO_MIP_HO4_ACFIX=d: the zero-cost IPM failed (work {:.2}, cap {:.2}, {:.2}s)", wk * 1e-9, wcap.unwrap_or(f64::INFINITY) * 1e-9, t0.elapsed().as_secs_f64());
            }
            return;
        };
        let (mut nlo, mut nup, mut nlt, mut nut) = (0usize, 0usize, 0usize, 0usize);
        // LP の境界が大域の境界を含むときだけ (LP の境界が狭い列があれば、示せるのは今の LP の領域の中での固定)。証明は LP の境界で
        // 書かれる (`x_j - LP の下限 <= -L / d_j`) ので、固定・締めも LP の境界から測る (大域の境界より広くても正しい)
        let same = if super::dualstack::on('c') { self.lp_covers_dom() } else { (0..p.n).all(|j| {
            let (l, u) = self.lp.col_bounds(j);
            l <= self.dom.global_lo[j] && u >= self.dom.global_up[j]
        }) };
        let mut gap = f64::NAN;
        // 固定の前から範囲の外にある暫定解の列 (被約費用の固定は暫定解そのものを切ることがある)
        let inc_out0 = if self.params.verbose { self.incumbent.as_ref().map_or(0, |(_, x)| (0..p.n).filter(|&j| p.is_int[j] && (x[j] < self.dom.global_lo[j] - 1e-5 || x[j] > self.dom.global_up[j] + 1e-5)).count() as i64) } else { 0 };
        if let (true, Some((l, d))) = (same, ip.acdual.as_ref()) {
            let g = -l;
            gap = g;
            if g.is_finite() && g >= 0.0 {
                for j in 0..p.n {
                    let (lo, up) = (self.dom.global_lo[j], self.dom.global_up[j]);
                    if !p.is_int[j] || lo >= up {
                        continue;
                    }
                    let (llo, lup) = self.lp.col_bounds(j);
                    if d[j] > 0.0 && llo.is_finite() {
                        // 整数の幅: x_j - llo <= g / d_j。丸めの余裕 1e-9 (相対) を足す
                        let v = llo + (g / d[j] * (1.0 + 1e-9) + 1e-9).floor();
                        if v < up {
                            self.tighten_global_here(j, true, v.max(lo));
                            if self.dom.global_up[j] <= lo { nlo += 1 } else { nlt += 1 }
                        }
                    } else if d[j] < 0.0 && lup.is_finite() {
                        let v = lup - (g / -d[j] * (1.0 + 1e-9) + 1e-9).floor();
                        if v > lo {
                            self.tighten_global_here(j, false, v.min(up));
                            if self.dom.global_lo[j] >= up { nup += 1 } else { nut += 1 }
                        }
                    }
                }
            }
        }
        // `t` (確かめ用): 詳しいログなしでも 1 行出す (fuzz で働いた回数を数える)
        if !self.params.verbose && env_str!("ENOMOTO_MIP_HO4_ACFIX").is_some_and(|v| v.contains('t')) {
            let (dmax, dpos) = ip.acdual.as_ref().map_or((0.0, 0), |(_, d)| {
                let ints = (0..p.n).filter(|&j| p.is_int[j]);
                (ints.clone().map(|j| d[j].abs()).fold(0.0f64, f64::max), ints.filter(|&j| d[j].abs() > 1e-6).count())
            });
            eprintln!("ACFIXD_TRACE same {same} gap {gap:.3e} fixed {} tightened {} int |d|max {dmax:.3e} |d|>1e-6 {dpos}", nlo + nup, nlt + nut);
        }
        if self.params.verbose {
            // 確かめ: 固定は実行可能な点を切らないので、固定の前からある暫定解は範囲の中に残るはず
            let cut_inc = self.incumbent.as_ref().map(|(_, x)| (0..p.n).filter(|&j| p.is_int[j] && (x[j] < self.dom.global_lo[j] - 1e-5 || x[j] > self.dom.global_up[j] + 1e-5)).count() as i64 - inc_out0);
            eprintln!(
                "MIP:   interior rounding: ENOMOTO_MIP_HO4_ACFIX=d: LP bounds global {same}, dual {}, -L {gap:.3e}; fixed {nlo} integer columns at the lower bound and {nup} at the upper bound, tightened {nlt}+{nut} (newly fixed {}, incumbent columns cut off {cut_inc:?}, work {:.2}, {:.2}s)",
                ip.acdual.is_some(),
                self.newly_fixed_ints(),
                wk * 1e-9,
                t0.elapsed().as_secs_f64()
            );
        }
    }

    /// 内点法の解からの丸め。`xlp` は根の LP の (単体法の) 解。
    pub(super) fn interior_rounding(&mut self, xlp: &[f64]) -> bool {
        let p = self.p;
        if self.params.submip || !p.is_int.iter().any(|&b| b) {
            return false;
        }
        // 時間の上限: 全体の 5% (時間制限がなければ 10 秒)、残り時間の半分まで
        let frac = tunable!("ENOMOTO_T_MIP_IPM_TIME_FRAC", 0.05, f64);
        let mut budget = if self.params.frac_tl().is_finite() { frac * self.params.frac_tl() } else { 10.0 };
        if let Some(d) = self.deadline {
            let left = d.saturating_duration_since(Instant::now()).as_secs_f64();
            // `ENOMOTO_MIP_DET1T` の `R` ([`super::solver::det1t_rootcap`]): 残り時間も手間の側で数える (壁時計の残りは番人)
            let det = if super::solver::det1t_rootcap() { super::solver::det1t_left() } else { None };
            budget = budget.min(det.map_or(0.5 * left, |l| (0.5 * l).min(left)));
        }
        // 試作 `ENOMOTO_MIP_ROOTCAP` の `h`: 根のヒューリスティクスの 1 本の上限と全体の期限まで
        if let Some(l) = self.rootcap_left() {
            budget = budget.min(l);
        }
        if budget <= 0.01 {
            return false;
        }
        // `ENOMOTO_MIP_IPM_HEUR_LPGATE` (試作、既定では使わない): 根の LP (単体法) に `ENOMOTO_T_MIP_IPM_HEUR_LPGATE_MULT` (既定 1) × 予算
        // より長くかかった問題では内点法を始めない。内点法の準備 (KKT の AMD・METIS の順序付け、多前線法の記号分解・最初の分解) は
        // 止めの合図を見ないので、大きい問題では予算を大きく超える: ns1116954 (13 万行) の 1 スレッドで予算 0.85 秒に対し 11〜16 秒かかり、
        // 時間の上限を 10〜11 秒超えた (AMD と METIS は `rayon::join` で並ぶので 1 スレッドで最も長い。
        // analysis/mittelmann_ready_20261103/threads.md)
        // 試作 `ENOMOTO_MIP_ROOTCAP` の `k` ([`super::solver::rootcap`]) も同じ判定 (係数は 1)
        // 根の LP の秒: 1 スレッドの手間の時計 (`ENOMOTO_MIP_DET1T` の `k`、[`super::solver::rr2_det`]) では手間の秒で数える。壁時計の秒だと、
        // 根の LP の秒が予算の際にある問題で走りごとに丸めを回すかどうかが変わった (physiciansched6-2 1T、PROPROW s の既定化の決定性の確かめ:
        // 根の LP 2.37 秒 / 予算 2.16 秒で、最初の解が 49424 / 49324 にずれた。analysis/proprow_20261212)
        let root_lp_secs_g = if super::solver::rr2_det() { self.root_lp_ticks * 1e-9 } else { self.root_lp_secs };
        // 試作 `ENOMOTO_MIP_CENTRALRND` の `g` ([`centralrnd`]): この門を使わない (HiGHS の central rounding は根の LP の重さで止めない)
        crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::IPM_LPGATE, root_lp_secs_g, tunable!("ENOMOTO_T_MIP_IPM_HEUR_LPGATE_MULT", 1.0, f64) * budget);
        if !centralrnd('g') && (env_str!("ENOMOTO_MIP_IPM_HEUR_LPGATE").is_some() || (super::solver::rootcap('k') && self.snap.is_none() && self.rootcap_until.is_some())) && root_lp_secs_g > tunable!("ENOMOTO_T_MIP_IPM_HEUR_LPGATE_MULT", 1.0, f64) * budget {
            if self.params.verbose {
                eprintln!("MIP:   interior rounding: skipped (root LP {root_lp_secs_g:.2}s > budget {budget:.2}s)");
            }
            return false;
        }
        // `ENOMOTO_MIP_DET1T` (既定 `onil`) の `i` (analysis/det1t_20261120): 予算を手間 (ticks × 1e-9 秒) で数え、内点法の反復も KKT の分解の
        // 演算数を数えて手間の期限で止める (スレッドの手間の合計には足さない: [`crate::ticks::ipm_add`])。壁時計の期限は 10 倍の安全網にする
        // 試作 `ENOMOTO_MIP_HO4_ACFIX=d` ([`Self::acfix_dual`]): 費用 0 の内点法を、丸めの内点法とは別に同じ予算 (壁時計) で先に回す
        // (丸めの手間の予算 (`DET1T` の `i`) の中で回すと、satellites2-40 では 14 反復で手間の上限に当たり、双対が固定を示せなかった)
        if !self.params.submip && self.snap.is_none() && acfix_d() {
            self.acfix_dual(Instant::now() + Duration::from_secs_f64(budget));
        }
        // `ENOMOTO_MIP_MEMGUARD` ([`crate::memguard`]): 内点法の KKT 系を持てなければ回さない (持った分はこの関数の終わりに返す)
        let Some(_mg_tok) = crate::memguard::acquire(crate::memguard::Kind::Ipm, crate::memguard::est_ipm(p.m, p.n, p.nnz)) else {
            return false;
        };
        let det_i = super::solver::det1t('i');
        let deadline = Instant::now() + Duration::from_secs_f64(if det_i { 10.0 * budget } else { budget });
        // `ENOMOTO_MIP_IPM_HEUR_GDL` (既定オン、2026-11-29、`0` か `off` で前の形): 壁時計の安全網 (`DET1T` の `i` では予算の 10 倍) を全体の期限までにする
        // (neos-3402454-bohle の 1 スレッド 600 秒では、403 秒に始まった内点法の期限が 10 倍の 278 秒後で、全体の期限を越えていた。analysis/hang_20261129)
        let deadline = match self.deadline {
            Some(g) if env_def!("ENOMOTO_MIP_IPM_HEUR_GDL", "1").is_some() => deadline.min(g),
            _ => deadline,
        };
        let _det_budget = det_i.then(|| crate::ticks::budget_guard(budget * 1e9));
        let _det_ipm = det_i.then(crate::ticks::ipm_work_guard);
        let past0 = || Instant::now() >= deadline || (det_i && crate::ticks::ipm_over());
        // 試作 `ENOMOTO_MIP_IPMRND_GRACE=f` (既定では使わない、analysis/worse_primal_20261211): 内点法が期限まで使い切って点を返したとき、
        // 丸めを今から予算の f 倍 (壁時計、全体の期限まで) だけ続ける。splice1k1 の 1 スレッドでは内点法が予算 (30 秒) を使い切り、
        // 内点を 1 つ得たのに丸めた点を 1 つも試さなかった (HiGHS は central rounding、C で -337 を出す。当方は -121)
        let grace = env_str!("ENOMOTO_MIP_IPMRND_GRACE").and_then(|v| v.parse::<f64>().ok());
        let round_until: std::cell::Cell<Option<Instant>> = std::cell::Cell::new(None);
        let past = || match round_until.get() {
            Some(u) => Instant::now() >= u,
            None => past0(),
        };
        // 0: 費用つき (最適面の中心付近) + クロスオーバーの頂点、1: 費用 0 (実行可能領域の中心付近、頂点なし)、2: 両方
        let mode = tunable!("ENOMOTO_T_MIP_IPM_MODE", 0u8, u8);
        let mut centers: Vec<(&str, Vec<f64>)> = Vec::new();
        let mut vertex: Option<(Vec<usize>, Vec<f64>)> = None;
        let t0 = Instant::now();
        if mode != 1 {
            match self.lp.interior_point(false, env_str!("ENOMOTO_MIP_IPM_NO_VERTEX").is_none(), deadline) {
                Some(mut ip) => {
                    // 試作 `ENOMOTO_MIP_FIXMORE` の `u` (src/mip/fixmore.rs): この点の双対のラグランジュ下界と被約費用で固定する
                    if let Some((l, d)) = ip.lag.take() {
                        self.fixmore_ipm_rc(l, d);
                    }
                    centers.push(("optimal face", ip.x));
                    if let Some((b, Some(xv))) = ip.vertex {
                        vertex = Some((b, xv));
                    }
                }
                None => {
                    if self.params.verbose {
                        eprintln!("MIP:   interior rounding: IPM (cost) failed ({:.2}s)", t0.elapsed().as_secs_f64());
                    }
                }
            }
        }
        // 試作 `ENOMOTO_MIP_HO4_ACFIX` (analysis/highs_only_20261105/G4.md、既定では使わない): HiGHS の
        // `finishAnalyticCenterComputation` と同じく、費用 0 の根の LP (カット込み) の解析的中心で境界から
        // `ENOMOTO_T_MIP_HO4_ACFIX_TOL` (既定 1e-6) 以内にある整数列を、その境界に大域的に固定する (解析的中心は実行可能領域の
        // 相対的な内部の点なので、そこで境界にある列は LP の実行可能領域全体でその値。カットは整数解を切らないので整数解でも同じ)。
        // satellites2-60-fs では HiGHS が根で 11955 列をこれで固定し (40.3%)、再スタートで 12852 x 31721 -> 6047 x 12408 になる
        let acfix = !self.params.submip && self.snap.is_none() && env_str!("ENOMOTO_MIP_HO4_ACFIX").is_some();
        if (mode != 0 || (acfix && !acfix_d())) && !past() {
            if let Some(ip) = self.lp.interior_point(true, false, deadline) {
                if acfix && acfix_d() {
                    // 前で済ませた ([`Self::acfix_dual`])
                } else if acfix {
                    let tol = tunable!("ENOMOTO_T_MIP_HO4_ACFIX_TOL", 1e-6, f64);
                    // 候補: 中心で大域の境界から tol 以内の整数列 (true = 下限側)
                    let mut cands: Vec<(usize, bool)> = Vec::new();
                    for j in 0..p.n {
                        if !p.is_int[j] || self.dom.global_lo[j] >= self.dom.global_up[j] {
                            continue;
                        }
                        let (lo, up) = (self.dom.global_lo[j], self.dom.global_up[j]);
                        if lo.is_finite() && ip.x[j] <= lo + tol {
                            cands.push((j, true));
                        } else if up.is_finite() && ip.x[j] >= up - tol {
                            cands.push((j, false));
                        }
                    }
                    let n_cand = cands.len();
                    // 確かめ: 内点法の点は解析的中心とは限らない (58 問の qnet1・nu25-pr12 では確かめなしの固定が最適解を切り、
                    // 誤った最適値を返した)。候補の境界からのずれの和を今の LP (カット込み) で最大化し、ずれた列を候補から外して
                    // やり直す (最大 `ENOMOTO_T_MIP_HO4_ACFIX_ROUNDS` 回)。和が 0 になった候補だけ固定する (LP の許容誤差の範囲で正しい)
                    let mut verified = false;
                    let mut rounds = 0usize;
                    if !cands.is_empty() {
                        let saved = self.lp.save_state();
                        let c0 = self.lp.costs();
                        let max_rounds = tunable!("ENOMOTO_T_MIP_HO4_ACFIX_ROUNDS", 3usize, usize);
                        // 確かめの LP の時間の上限: 内点法の丸めの上限か、今から `ENOMOTO_T_MIP_HO4_ACFIX_LP_MULT` (既定 2) x 根の LP の秒の
                        // 遅い方 (全体の期限まで)。satellites2-60-fs では 30 秒の丸めの上限に当たって確かめられなかった
                        let vd = deadline.max(Instant::now() + Duration::from_secs_f64((tunable!("ENOMOTO_T_MIP_HO4_ACFIX_LP_MULT", 2.0, f64) * self.root_lp_secs).min(1e6)));
                        let vd = self.deadline.map_or(vd, |g| g.min(vd));
                        while rounds < max_rounds && !cands.is_empty() && Instant::now() < vd {
                            rounds += 1;
                            let mut c = vec![0.0; p.n];
                            for &(j, at_lo) in &cands {
                                c[j] = if at_lo { -1.0 } else { 1.0 };
                            }
                            self.lp.set_costs(&c);
                            let st = self.lp.solve(&super::lp::SolveLimits { iteration_limit: u64::MAX, cutoff: f64::INFINITY, deadline: Some(vd) });
                            if st != super::lp::LpStatus::Optimal {
                                if self.params.verbose {
                                    eprintln!("MIP:   interior rounding: ENOMOTO_MIP_HO4_ACFIX: the check LP stopped ({st:?}, {:.2}s)", t0.elapsed().as_secs_f64());
                                }
                                cands.clear();
                                break;
                            }
                            let x = self.lp.col_values();
                            let before = cands.len();
                            let dev_tol = 1e-6;
                            cands.retain(|&(j, at_lo)| if at_lo { x[j] <= self.dom.global_lo[j] + dev_tol } else { x[j] >= self.dom.global_up[j] - dev_tol });
                            if cands.len() == before {
                                verified = true;
                                break;
                            }
                        }
                        self.lp.set_costs(&c0);
                        self.lp.restore_state(&saved);
                    }
                    let (mut nlo, mut nup) = (0usize, 0usize);
                    if verified {
                        for &(j, at_lo) in &cands {
                            if at_lo {
                                let v = self.dom.global_lo[j];
                                self.tighten_global_here(j, true, v);
                                nlo += 1;
                            } else {
                                let v = self.dom.global_up[j];
                                self.tighten_global_here(j, false, v);
                                nup += 1;
                            }
                        }
                    }
                    if self.params.verbose {
                        eprintln!(
                            "MIP:   interior rounding: ENOMOTO_MIP_HO4_ACFIX: {n_cand} candidates at the analytic center, verified {verified} after {rounds} LPs; fixed {nlo} integer columns at the lower bound and {nup} at the upper bound (newly fixed {}, {:.2}s)",
                            self.newly_fixed_ints(),
                            t0.elapsed().as_secs_f64()
                        );
                    }
                }
                if mode != 0 {
                    centers.push(("analytic center", ip.x));
                }
            }
        }
        if self.params.verbose {
            eprintln!("MIP:   interior rounding: {} interior points, vertex {} ({:.2}s)", centers.len(), vertex.is_some(), t0.elapsed().as_secs_f64());
        }
        // 丸めて試す点 (名前, 点, 連続部分の LP の開始基底)
        let mut seen: crate::fixhash::HashSet<Vec<i64>> = crate::fixhash::HashSet::default();
        let key = |x: &[f64]| -> Vec<i64> { (0..p.n).filter(|&j| p.is_int[j]).map(|j| x[j].round() as i64).collect() };
        let mut tried = 0usize;
        let try_point = |s: &mut Self, x: &[f64], start: Option<(&[usize], &[f64])>, seen: &mut crate::fixhash::HashSet<Vec<i64>>, tried: &mut usize| -> bool {
            if !seen.insert(key(x)) {
                return false;
            }
            *tried += 1;
            // 整数に近い列から固定する
            let mut order: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j]).collect();
            order.sort_by(|&a, &b| (x[a] - x[a].round()).abs().total_cmp(&(x[b] - x[b].round()).abs()));
            s.propagate_rounding_from(x, &order, None, start)
        };
        if let Some(f) = grace.filter(|_| !centers.is_empty() && past0()) {
            let u = Instant::now() + Duration::from_secs_f64(f * budget);
            round_until.set(Some(self.deadline.map_or(u, |g| g.min(u))));
            // 内点法の手間の期限 (`DET1T` の `i`) は丸めには持ち込まない
            drop(_det_ipm);
            drop(_det_budget);
            if self.params.verbose {
                eprintln!("MIP:   interior rounding: ENOMOTO_MIP_IPMRND_GRACE: the IPM used up its budget; rounding for {:.2}s more", f * budget);
            }
        }
        // 試作 `ENOMOTO_MIP_CENTRALRND` の `l`: 丸めた点の連続部分の LP の反復上限を HiGHS の `tryRoundedPoint` と同じ
        // max(10000, 2 × 最初の根の LP の反復) 以上にする (irish-electricity 1T では 5 点のうち 3 点が、整数を全部固定できたのに
        // 上限 1000 で止まっていた。analysis/centralrnd_20261212)
        if centralrnd('l') {
            self.rr_lp_iter_min = (2 * self.root_lp_iters).max(10_000);
        }
        let mut found = false;
        let alphas: &[f64] = crate::noconst_pre::or(crate::noconst_pre::Np::Alpha1, &[1.0], &[1.0, 0.8, 0.6, 0.4, 0.2]);
        for (_, xc) in &centers {
            for &a in alphas {
                if found || self.time_up() || past() {
                    break;
                }
                let x: Vec<f64> = (0..p.n).map(|j| xlp[j] + a * (xc[j] - xlp[j])).collect();
                found |= try_point(self, &x, None, &mut seen, &mut tried);
            }
        }
        if let Some((b, xv)) = &vertex {
            if !found && !self.time_up() {
                found |= try_point(self, xv, Some((b.as_slice(), xv.as_slice())), &mut seen, &mut tried);
            }
        }
        crate::mip::dyncount_pre::rec(crate::mip::dyncount_pre::K::IPM_TIME, past(), past() || t0.elapsed().as_secs_f64() >= 0.5 * budget, past(), past());
        if !centers.is_empty() {
            crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::IPM_ALPHAS, if found { tried as f64 - 1.0 } else { alphas.len() as f64 }, alphas.len() as f64);
        }
        self.rr_lp_iter_min = 0;
        if self.params.verbose {
            eprintln!("MIP:   interior rounding: {tried} rounded points tried, found {found}");
        }
        found
    }
}

/// 試作 `ENOMOTO_MIP_CENTRALRND` (既定は空 = 前の形、analysis/centralrnd_20261212): 内点からの丸め ([`Solver::interior_rounding`]) を HiGHS の
/// central rounding (`HighsPrimalHeuristics::centralRounding`) に寄せる。値の文字:
/// - `g`: 根の LP の秒が予算を超えるなら内点法を始めない門 (`ENOMOTO_MIP_ROOTCAP` の `k`・`ENOMOTO_MIP_IPM_HEUR_LPGATE`) を使わない
/// - `l`: 丸めた点の連続部分の LP の反復上限を max(10000, 2 × 最初の根の LP の反復) 以上にする (HiGHS の `tryRoundedPoint` と同じ)
pub(super) fn centralrnd(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_CENTRALRND").unwrap_or_default().to_string()).contains(c)
}

/// 試作 `ENOMOTO_MIP_HO4_ACFIX` の `f`・`k` ([`Solver::acfix_dual`]): 構造列の、境界の無限の側に入れてよい有限の境界 (元の空間)。
/// 大域の境界 (伝播ずみ) を始めにし、まだ無限の側は、行 `row_lo <= a x <= row_up` の残りの列の活動度の範囲から 1 回で導く
/// (残りに無限の項が 1 つでもあれば導かない)。どちらも、固定で守る点の集まり S (大域の境界を満たす、元の行の実行可能な点) のすべての
/// 点が満たすので、証明の下界 L(y) の各項に、列ごとに LP の境界とこの境界のどちらを使っても正しい (L(y) = b·y + Σ_j min(d_j l_j, d_j u_j) は、
/// S の点 x について Σ_j d_j (x_j - 使った境界) = -L(y) を与え、各項は 0 以上。固定する列は、その列の項で使った境界から測る)。
/// 丸めの余裕: 行の許容 (受け取る点は行を 1e-6 まで破る) の分 1e-6 / |a_ij| と、和の丸めの 1e-9 × (|右辺| + 残りの項の絶対値の和) / |a_ij| だけ緩める
pub(super) fn acfix_derived_bounds(p: &crate::mip::problem::MipProblem, dom: &super::domain::Domain) -> (Vec<f64>, Vec<f64>) {
    let (mut lo, mut up) = (dom.global_lo.clone(), dom.global_up.clone());
    let (lo0, up0) = (lo.clone(), up.clone());
    for (i, row) in p.rows.iter().enumerate() {
        // 活動度の最小・最大 (有限の項の和、無限の項の数と最後の列)、項の絶対値の和
        let (mut mn, mut mx, mut nmn, mut nmx, mut jmn, mut jmx, mut abs) = (0.0f64, 0.0f64, 0usize, 0usize, usize::MAX, usize::MAX, 0.0f64);
        for &(j, a) in row {
            let (tl, tu) = if a > 0.0 { (a * lo0[j], a * up0[j]) } else { (a * up0[j], a * lo0[j]) };
            if tl.is_finite() { mn += tl; abs += tl.abs() } else { nmn += 1; jmn = j }
            if tu.is_finite() { mx += tu; abs += tu.abs() } else { nmx += 1; jmx = j }
        }
        let (rl, ru) = (p.row_lo[i], p.row_up[i]);
        for &(j, a) in row {
            let (tl, tu) = if a > 0.0 { (a * lo0[j], a * up0[j]) } else { (a * up0[j], a * lo0[j]) };
            // 残りの列の活動度の最小 (j を除く): 無限の項がなければ、または唯一の無限の項が j なら有限
            let rest_mn = if nmn == 0 { Some(mn - tl) } else if nmn == 1 && jmn == j { Some(mn) } else { None };
            let rest_mx = if nmx == 0 { Some(mx - tu) } else if nmx == 1 && jmx == j { Some(mx) } else { None };
            let slack = |rhs: f64| (1e-6 + 1e-9 * (rhs.abs() + abs)) / a.abs();
            // a x_j <= ru - rest_mn、a x_j >= rl - rest_mx
            if let (true, Some(r)) = (ru.is_finite(), rest_mn) {
                let v = (ru - r) / a;
                if a > 0.0 { up[j] = up[j].min(v + slack(ru)) } else { lo[j] = lo[j].max(v - slack(ru)) }
            }
            if let (true, Some(r)) = (rl.is_finite(), rest_mx) {
                let v = (rl - r) / a;
                if a > 0.0 { lo[j] = lo[j].max(v - slack(rl)) } else { up[j] = up[j].min(v + slack(rl)) }
            }
        }
    }
    (lo, up)
}

/// 試作 `ENOMOTO_MIP_HO4_ACFIX` の `k`・`p` ([`Solver::acfix_dual`]): 下界 `-g` と被約費用 `d` の証明で、大域の境界のうち固定か締めのできる
/// 整数列の数 (本体の固定と同じ式。LP の境界が大域の境界を含まなければ 0)
fn acfix_count<L: MipLp>(p: &crate::mip::problem::MipProblem, dom: &super::domain::Domain, lp: &L, g: f64, d: &[f64]) -> usize {
    acfix_count_q(p, dom, lp, g, d).0
}

/// [`acfix_count`] と、固定・締めにいちばん近い列の比 q = g / (|d_j| × 大域の幅) の最小 (1 未満なら締められる。`k` の記録用、なければ無限大)
fn acfix_count_q<L: MipLp>(p: &crate::mip::problem::MipProblem, dom: &super::domain::Domain, lp: &L, g: f64, d: &[f64]) -> (usize, f64) {
    let (c, q, _) = acfix_count_qc(p, dom, lp, g, d);
    (c, q)
}

/// [`acfix_count_q`] と、固定・締めの本数の見込み Σ_j min(1, 1 / q_j) (q_j = g / (|d_j| × 幅) は、列 j を固定するのに g が縮まねばならない倍率。
/// 止め方 `e` の成果の見込み。q_j < 1 の列 (今の証明で固定できる列) は 1 本に数える)
fn acfix_count_qc<L: MipLp>(p: &crate::mip::problem::MipProblem, dom: &super::domain::Domain, lp: &L, g: f64, d: &[f64]) -> (usize, f64, f64) {
    if !(g.is_finite() && g >= 0.0) {
        return (0, f64::INFINITY, 0.0);
    }
    let (mut c, mut q, mut cand) = (0usize, f64::INFINITY, 0.0f64);
    for j in 0..p.n {
        let (lo, up) = (dom.global_lo[j], dom.global_up[j]);
        if !p.is_int[j] || lo >= up {
            continue;
        }
        let (llo, lup) = lp.col_bounds(j);
        if llo > lo || lup < up {
            return (0, f64::INFINITY, 0.0);
        }
        if d[j] > 0.0 && llo.is_finite() {
            c += (llo + (g / d[j] * (1.0 + 1e-9) + 1e-9).floor() < up) as usize;
            let qj = g / (d[j] * (up - llo));
            q = q.min(qj);
            cand += (1.0 / qj).min(1.0);
        } else if d[j] < 0.0 && lup.is_finite() {
            c += (lup - (g / -d[j] * (1.0 + 1e-9) + 1e-9).floor() > lo) as usize;
            let qj = g / (-d[j] * (lup - lo));
            q = q.min(qj);
            cand += (1.0 / qj).min(1.0);
        }
    }
    (c, q, cand)
}

/// 試作 `ENOMOTO_MIP_HO4_ACFIX` の `w` ([`Solver::acfix_dual`] の内点法を zrc × 根の LP の手間までにする)
pub(super) fn acfix_w() -> bool {
    env_str!("ENOMOTO_MIP_HO4_ACFIX").is_some_and(|v| v.contains('w'))
}

/// 試作 `ENOMOTO_MIP_HO4_ACFIX` の `d` ([`Solver::acfix_dual`])
pub(super) fn acfix_d() -> bool {
    env_str!("ENOMOTO_MIP_HO4_ACFIX").is_some_and(|v| v.contains('d')) || super::solver::rootrestart2('a') || super::dualstack::on('c')
}
