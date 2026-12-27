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
        let (obs_k, obs_p) = (acf.contains('k'), acf.contains('p'));
        let mut traj: Vec<(usize, usize, f64)> = Vec::new();
        let mut best: (usize, usize, Option<(f64, Vec<f64>)>) = (0, 0, None);
        let (ip, wk) = {
            let _g = crate::ticks::ipm_work_guard();
            let w0 = crate::ticks::total_with_ipm() - crate::ticks::total();
            // [`crate::ticks::ipm_over`] は (手間の合計 + 内点法の手間) を期限と比べるので、今の内点法の手間 `w0` の分を足しておく
            let _b = wcap.map(|c| crate::ticks::budget_guard(w0 + c.max(0.0)));
            let ip = if obs_k || obs_p {
                let (lp, dom, p) = (&self.lp, &self.dom, self.p);
                let plat = tunable!("ENOMOTO_T_MIP_HO4_ACFIX_PLAT", 5usize, usize);
                let mut obs = |it: usize, y: &[f64]| -> bool {
                    // 見張りの手間 (双対から L と d を 2 つの符号で作る行列とベクトルの積): `p` のときだけ内点法の手間に足す
                    if obs_p {
                        crate::ticks::ipm_add(8.0 * p.nnz as f64);
                    }
                    let f = lp.acdual_of(y).map_or(0, |(l, d)| acfix_count(p, dom, lp, -l, &d));
                    let wk_now = crate::ticks::total_with_ipm() - crate::ticks::total() - w0;
                    traj.push((it, f, wk_now));
                    if f > best.0 {
                        best = (f, it, lp.acdual_of(y));
                    }
                    obs_p && it >= best.1 + plat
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
            let tr: Vec<String> = traj.iter().map(|(it, f, w)| format!("{it}:{f}:{:.3}", w * 1e-9)).collect();
            eprintln!("MIP:   interior rounding: ENOMOTO_MIP_HO4_ACFIX=k: best F {} at it {}, final {fin:?}, iters {}; trajectory it:F:work {}", best.0, best.1, traj.len(), tr.join(" "));
        }
        // `p`: 終わりの双対が最大の F より少なく示す (か点がない) なら、最大の反復の双対に置き換える
        let ip = if obs_p && best.2.is_some() {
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

    /// 試作 `ENOMOTO_MIP_CENTRALLS` の `e`: 内点からの丸めを根のカットの途中 (HiGHS 1.16.1 の `evaluateRootNode` と同じ 5 ラウンド目の後) に
    /// 回す。枠は根の解探しの枠 ([`Self::rootcap_begin`]) と同じ決め方で、使った手間は後の根の解探しの枠から引く。5 ラウンドに届かない
    /// 問題では今までどおり根の解探しの段で回る (HiGHS も同じ)
    pub(super) fn centralls_early(&mut self) {
        if self.params.submip || self.snap.is_some() || self.pool_tid != 0 || self.params.restarts > 0 || !self.centralls_open() {
            return;
        }
        let tk0 = crate::ticks::total();
        self.rootcap_begin();
        let x = self.lp.col_values();
        let label = std::mem::replace(&mut self.heur_label, "interior rounding");
        self.interior_rounding(&x);
        self.heur_label = label;
        self.cls_done = true;
        self.rootcap_until = None;
        self.rootcap_tk = None;
        self.cls_used = (crate::ticks::total() - tk0) * 1e-9;
        if self.params.verbose {
            eprintln!("MIP:   interior rounding: CENTRALLS e: ran after 5 cut rounds, work {:.2} ({:.2}s)", self.cls_used, self.start.elapsed().as_secs_f64());
        }
    }

    /// 試作 `ENOMOTO_MIP_CENTRALLS` の形で回すか (`i` があれば暫定解がない間だけ)
    fn centralls_open(&self) -> bool {
        !centralls('i') || self.incumbent.is_none()
    }

    /// 内点法の解からの丸め。`xlp` は根の LP の (単体法の) 解。
    pub(super) fn interior_rounding(&mut self, xlp: &[f64]) -> bool {
        let p = self.p;
        if self.params.submip || !p.is_int.iter().any(|&b| b) || self.cls_done {
            return false;
        }
        // 試作 `ENOMOTO_MIP_CENTRALLS` の `i`: 暫定解があれば、ほかの文字も含めて前の形のまま回す
        let act = self.centralls_open();
        let centralls = |c: char| act && centralls(c);
        // 時間の上限: 全体の 5% (時間制限がなければ 10 秒)、残り時間の半分まで
        let frac = tunable!("ENOMOTO_T_MIP_IPM_TIME_FRAC", 0.05, f64);
        let mut budget = if self.params.frac_tl().is_finite() { frac * self.params.frac_tl() } else { 10.0 };
        if let Some(d) = self.deadline {
            let left = d.saturating_duration_since(Instant::now()).as_secs_f64();
            // `ENOMOTO_MIP_DET1T` の `R` ([`super::solver::det1t_rootcap`]): 残り時間も手間の側で数える (壁時計の残りは番人)
            let det = if super::solver::det1t_rootcap() { super::solver::det1t_left() } else { None };
            budget = budget.min(det.map_or(0.5 * left, |l| (0.5 * l).min(left)));
        }
        // 試作 `ENOMOTO_MIP_CENTRALLS` の `b` ([`centralls`]): 内点法と丸めの枠を分け、どちらも根の解探しの枠 (1 本の上限と全体の期限までの残り) にする
        let cls_b = centralls('b');
        let budget_old = budget;
        // 試作 `ENOMOTO_MIP_ROOTCAP` の `h`: 根のヒューリスティクスの 1 本の上限と全体の期限まで
        if let Some(l) = self.rootcap_left() {
            budget = if cls_b { l } else { budget.min(l) };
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
        let root_lp_secs_g = if super::solver::rr2_det() || cls_b { self.root_lp_ticks * 1e-9 } else { self.root_lp_secs };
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
        let ipm0 = crate::ticks::total_with_ipm() - crate::ticks::total();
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
        // 試作 `ENOMOTO_MIP_CENTRALLS` の `c`・`t`: カットのない前処理後の問題の LP (`c` は中心を求め、`t` は整数列を全部固定した後の LP に使う)
        let (cls_c, cls_t) = (centralls('c'), centralls('t'));
        let mut lp0 = (cls_c || cls_t).then(|| L::new(&p.col_lo, &p.col_up, &p.cost, &p.rows, &p.row_lo, &p.row_up));
        let cls_root = self.cls_root.take();
        if mode != 1 && !cls_c {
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
        if (mode != 0 || cls_c || (acfix && !acfix_d())) && !past() {
            let lp_c = lp0.as_ref().filter(|_| cls_c).unwrap_or(&self.lp);
            let (ip, cst) = crate::interior_point::boxed::with_centring(centralls('r'), || lp_c.interior_point(true, false, deadline));
            if centralls('r') && self.params.verbose {
                eprintln!("MIP:   interior rounding: CENTRALLS r: {} centring steps, max/min of the products {:.2e} -> {:.2e}, {} outside [0.1, 10] mu", cst.0, cst.1, cst.2, cst.3);
            }
            if let Some(ip) = ip {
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
                if mode != 0 || cls_c {
                    centers.push(("analytic center", ip.x));
                }
            }
        }
        // 診断用 (`ENOMOTO_MIP_DEBUG_CENTRALLS_DUMP`・`_LOAD` = ファイル、`ENOMOTO_MIP_CENTRALLS` の `c` のときだけ): 解析的中心を 1 行 1 値で書き出す・
        // 読んだ点に差し替える (中心の違いと伝播の違いを分ける。analysis/centralls_20261227)
        if let (true, Some((_, xc))) = (cls_c, centers.last_mut()) {
            if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_CENTRALLS_DUMP") {
                let _ = std::fs::write(f, xc.iter().map(|v| format!("{v:.17e}\n")).collect::<String>());
            }
            if let Some(v) = env_str!("ENOMOTO_MIP_DEBUG_CENTRALLS_LOAD").and_then(|f| std::fs::read_to_string(f).ok()).map(|t| t.lines().filter_map(|l| l.trim().parse().ok()).collect::<Vec<f64>>()).filter(|v| v.len() == p.n) {
                *xc = v;
            }
        }
        if self.params.verbose {
            eprintln!("MIP:   interior rounding: {} interior points, vertex {} ({:.2}s)", centers.len(), vertex.is_some(), t0.elapsed().as_secs_f64());
        }
        // 丸めて試す点 (名前, 点, 連続部分の LP の開始基底)
        let mut seen: crate::fixhash::HashSet<Vec<i64>> = crate::fixhash::HashSet::default();
        let key = |x: &[f64]| -> Vec<i64> { (0..p.n).filter(|&j| p.is_int[j]).map(|j| x[j].round() as i64).collect() };
        let mut tried = 0usize;
        // `rnd` は丸めた整数列の値 (`None` なら `x` に最も近い整数)
        let mut try_point = |s: &mut Self, x: &[f64], rnd: Option<&[f64]>, start: Option<(&[usize], &[f64])>, seen: &mut crate::fixhash::HashSet<Vec<i64>>, tried: &mut usize| -> bool {
            if !seen.insert(key(rnd.unwrap_or(x))) {
                return false;
            }
            *tried += 1;
            if let (true, Some(lp0), None) = (cls_t, lp0.as_mut(), start) {
                return s.try_rounded_point(rnd.unwrap_or(x), lp0, cls_root.as_ref());
            }
            // 整数に近い列から固定する
            let mut order: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j]).collect();
            order.sort_by(|&a, &b| (x[a] - x[a].round()).abs().total_cmp(&(x[b] - x[b].round()).abs()));
            // 最も近い整数と同じ列は元の値のまま渡す (矛盾したときに試す隣の値の向きは端数で決まる)
            let y: Option<Vec<f64>> = rnd.map(|r| (0..p.n).map(|j| if p.is_int[j] && r[j] != x[j].round() { r[j] } else { x[j] }).collect());
            s.propagate_rounding_from(y.as_deref().unwrap_or(x), &order, None, start)
        };
        let mut _cls_budget = None;
        if cls_b {
            // `b`: 内点法の手間をスレッドの手間の合計に足し (根の解探しの枠から引く)、丸めの枠を残りの枠から取り直す。内点法が枠を使い切っても
            // 根の解探しの最後の分 (`rootcap_late`) は残る。壁時計の期限は 10 倍の安全網
            let wk = (crate::ticks::total_with_ipm() - crate::ticks::total() - ipm0).max(0.0);
            drop(_det_ipm);
            drop(_det_budget);
            crate::ticks::add(crate::ticks::HEUR, (wk / crate::ticks::weight(crate::ticks::HEUR)) as u64);
            let left = self.rootcap_left().unwrap_or(budget_old);
            _cls_budget = det_i.then(|| crate::ticks::budget_guard(left * 1e9));
            let u = Instant::now() + Duration::from_secs_f64((if det_i { 10.0 * left } else { left }).min(1e6));
            round_until.set(Some(self.deadline.map_or(u, |g| g.min(u))));
            if self.params.verbose {
                eprintln!("MIP:   interior rounding: CENTRALLS b: IPM work {:.2} of {budget:.2}, rounding budget {left:.2} (root LP {root_lp_secs_g:.2})", wk * 1e-9);
            }
        } else if let Some(f) = grace.filter(|_| !centers.is_empty() && past0()) {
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
        // 試作 `ENOMOTO_MIP_CENTRALLS` の `s`・`a`・`d` ([`Self::linesearch_point`])
        let (cls_a, cls_d) = (centralls('a'), centralls('d'));
        let xs: &[f64] = cls_root.as_ref().filter(|r| centralls('s') && r.0.len() == p.n).map_or(xlp, |r| &r.0);
        for (_, xc) in centers.iter().filter(|_| cls_a || cls_d) {
            let (mut alpha, mut k) = (0.0f64, 0usize);
            while !found && !self.time_up() && !past() {
                if !cls_a {
                    let Some(&a) = alphas.get(k) else { break };
                    alpha = a;
                } else if alpha >= 1.0 {
                    break;
                }
                k += 1;
                let (rnd, next, reached) = self.linesearch_point(xs, xc, alpha, cls_d);
                if self.params.verbose {
                    let moved = (0..p.n).filter(|&j| p.is_int[j] && rnd[j] != xs[j].round()).count();
                    eprintln!("MIP:   interior rounding: CENTRALLS: point {k} alpha {alpha:.4} ({moved} integer columns rounded away from the start point, {:.2}s)", self.start.elapsed().as_secs_f64());
                }
                let x: Vec<f64> = (0..p.n).map(|j| xs[j] + alpha * (xc[j] - xs[j])).collect();
                found |= try_point(self, &x, Some(&rnd), None, &mut seen, &mut tried);
                if cls_a {
                    if reached {
                        break;
                    }
                    alpha = next;
                }
            }
        }
        // 試作 `ENOMOTO_MIP_CENTRALLS` の `n` ([`Self::linesearch_breaks`]): HiGHS の 1e-2 の間引きで飛ばした α も、丸めの変わり目の間を全部、
        // 粗い方から細かい方の順 (ビット反転の順) に、手間の期限まで試す (同じ丸めの点は `seen` が省く)
        for (_, xc) in centers.iter().filter(|_| centralls('n')) {
            if found || self.time_up() || past() {
                break;
            }
            let br = self.linesearch_breaks(xs, xc, cls_d);
            let (bits, t0n) = (br.len().next_power_of_two().trailing_zeros(), tried);
            for k in 0..1usize << bits {
                if found || self.time_up() || past() {
                    break;
                }
                let i = if bits == 0 { 0 } else { k.reverse_bits() >> (usize::BITS - bits) };
                if i + 1 >= br.len() {
                    continue;
                }
                let alpha = 0.5 * (br[i] + br[i + 1]);
                let (rnd, _, _) = self.linesearch_point(xs, xc, alpha, cls_d);
                let x: Vec<f64> = (0..p.n).map(|j| xs[j] + alpha * (xc[j] - xs[j])).collect();
                found |= try_point(self, &x, Some(&rnd), None, &mut seen, &mut tried);
                if found && self.params.verbose {
                    eprintln!("MIP:   interior rounding: CENTRALLS n: found at alpha {alpha:.4}");
                }
            }
            if self.params.verbose {
                eprintln!("MIP:   interior rounding: CENTRALLS n: {} of {} intervals tried ({:.2}s)", tried - t0n, br.len() - 1, self.start.elapsed().as_secs_f64());
            }
        }
        for (_, xc) in centers.iter().filter(|_| !cls_a && !cls_d) {
            for &a in alphas {
                if found || self.time_up() || past() {
                    break;
                }
                let x: Vec<f64> = (0..p.n).map(|j| xs[j] + a * (xc[j] - xs[j])).collect();
                found |= try_point(self, &x, None, None, &mut seen, &mut tried);
            }
        }
        if let Some((b, xv)) = &vertex {
            if !found && !self.time_up() {
                found |= try_point(self, xv, None, Some((b.as_slice(), xv.as_slice())), &mut seen, &mut tried);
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

    /// 試作 `ENOMOTO_MIP_CENTRALLS`: HiGHS 1.16.1 の `linesearchRounding` の 1 点 (HighsPrimalHeuristics.cpp 1052-1105)。`p1` (始点) と `p2`
    /// (解析的中心) を結ぶ線上の `alpha` の点の整数列の丸めと、次の `alpha`、`p2` の丸めに着いたかを返す。
    /// - `locks`: 上げる向きの lock のない列は両端の大きい方の切り上げ、下げる向きの lock のない列は小さい方の切り捨て (`alpha` によらない)。
    /// - 次の `alpha`: 丸めが変わる `alpha` のうち、今より 1e-2 を超えて先にある最小のもの (1e-2 の間引きも HiGHS の写し)。式も HiGHS のまま。
    ///   値が減る列 (`p2 < p1`) では、本当の変わり目 (`(p1 - r + 0.5) / |p2 - p1|`) ではなく別の値になる
    fn linesearch_point(&self, p1: &[f64], p2: &[f64], alpha: f64, locks: bool) -> (Vec<f64>, f64, bool) {
        let tol = super::domain::FEASTOL;
        let mut r = vec![0.0; self.p.n];
        let (mut next, mut reached) = (1.0f64, true);
        for j in 0..self.p.n {
            if !self.p.is_int[j] {
                continue;
            }
            let (dl, ul) = self.locks[j];
            if locks && ul == 0 {
                r[j] = (p1[j].max(p2[j]) - tol).ceil();
                continue;
            }
            if locks && dl == 0 {
                r[j] = (p1[j].min(p2[j]) + tol).floor();
                continue;
            }
            r[j] = ((1.0 - alpha) * p1[j] + alpha * p2[j] + 0.5).floor();
            if r[j] == (p2[j] + 0.5).floor() {
                continue;
            }
            reached = false;
            let t = (r[j] + 0.5 + tol - p1[j]) / (p2[j] - p1[j]).abs();
            if t < next && t > alpha + 1e-2 {
                next = t;
            }
        }
        (r, next, reached)
    }

    /// 試作 `ENOMOTO_MIP_CENTRALLS` の `n`: [`Self::linesearch_point`] の丸めが変わる `alpha` (0 と 1 を含む、昇順)。HiGHS の式と違い、値が
    /// 減る列でも本当の変わり目を使う
    fn linesearch_breaks(&self, p1: &[f64], p2: &[f64], locks: bool) -> Vec<f64> {
        let mut br = vec![0.0, 1.0];
        for j in (0..self.p.n).filter(|&j| self.p.is_int[j]) {
            let ((dl, ul), d) = (self.locks[j], p2[j] - p1[j]);
            if d == 0.0 || (locks && (dl == 0 || ul == 0)) {
                continue;
            }
            // 丸めの境 (整数 + 0.5) を p1 から p2 へ順にまたぐ
            let (r1, r2) = ((p1[j] + 0.5).floor(), (p2[j] + 0.5).floor());
            let step = d.signum();
            let mut b = r1 + 0.5 * step;
            // 幅の大きい整数列で変わり目が列の数を越えるなら、α を等分に刻む (試し切れない数なので、細かさは手間の期限で決まる)
            if br.len() as f64 + (r2 - r1).abs() > (self.p.n + 2) as f64 * 2.0 {
                return (0..=self.p.n).map(|k| k as f64 / self.p.n as f64).collect();
            }
            for _ in 0..(r2 - r1).abs() as usize {
                br.push(((b - p1[j]) / d).clamp(0.0, 1.0));
                b += step;
            }
        }
        br.sort_by(f64::total_cmp);
        br.dedup();
        br
    }

    /// 試作 `ENOMOTO_MIP_CENTRALLS` の `t`: HiGHS 1.16.1 の `tryRoundedPoint` (HighsPrimalHeuristics.cpp 963-1050)。整数列を番号の順に `r` の値
    /// (今の定義域に収める) に固定して伝播し、矛盾したら衝突を学んでやめる (隣の値は試さない)。全部固定できたら、カットのない LP `lp0` を、
    /// カットの前の根の最適基底から、反復の上限 max(10000, 2 × 最初の根の LP の反復) で解く。定義域は戻す。
    /// HiGHS と違う所: 整数列が 2 割以上でも LP の前処理はかけず、いつも根の基底から始める。LP が実行不能のときの衝突は作らない
    fn try_rounded_point(&mut self, r: &[f64], lp0: &mut L, root: Option<&(Vec<f64>, Option<Vec<usize>>)>) -> bool {
        let p = self.p;
        let pos = self.dom.stack_len();
        let nint = p.is_int.iter().filter(|&&b| b).count();
        let mut k = 0usize;
        let mut ok = true;
        for j in (0..p.n).filter(|&j| p.is_int[j]) {
            if k % 64 == 0 && self.time_up() {
                ok = false;
                break;
            }
            k += 1;
            if self.dom.is_fixed(j) {
                continue;
            }
            let v = r[j].min(self.dom.up[j]).max(self.dom.lo[j]);
            let before = self.dom.stack_len();
            self.dom.tighten_lower(p, j, v);
            self.dom.tighten_upper(p, j, v);
            if !self.heur_propagate(before, 'r') {
                self.add_conflict();
                ok = false;
                break;
            }
        }
        let mut found = false;
        if !ok {
            if self.params.verbose {
                eprintln!("MIP:   interior rounding: CENTRALLS t: stopped at int {k} of {nint}");
            }
        } else if nint == p.n {
            let x = self.dom.lo.clone();
            found = self.try_incumbent(x);
        } else {
            for j in 0..p.n {
                lp0.set_col_bounds(j, self.dom.lo[j], self.dom.up[j]);
            }
            if let Some((x0, Some(b))) = root {
                lp0.set_basis_cols(b, Some(x0));
            }
            let it0 = lp0.total_iterations();
            let st = lp0.solve(&self.limits_k((2 * self.root_lp_iters).max(10_000), 2));
            let it = lp0.total_iterations() - it0;
            self.heur_iters += it;
            if st == super::lp::LpStatus::Optimal {
                found = self.try_incumbent(lp0.col_values());
            }
            if self.params.verbose {
                eprintln!("MIP:   interior rounding: CENTRALLS t: all {nint} ints fixed, LP {st:?}, {it} iters, accepted {found} ({:.2}s)", self.start.elapsed().as_secs_f64());
            }
        }
        self.dom.backtrack_to(p, pos);
        found
    }
}

/// 試作 `ENOMOTO_MIP_CENTRALLS` (既定は空 = 前の形、analysis/centralls_20261227): 内点からの丸め ([`Solver::interior_rounding`]) を HiGHS 1.16.1 の
/// centralRounding → linesearchRounding → tryRoundedPoint の写しにする。値の文字 (`sadcbtr` で全部):
/// - `s`: 始点をカットの前の根の LP 解にする (なければカットの後の解)
/// - `a`: α を 0 から、整数列の丸めが変わる次の点へ順に進める ([`Solver::linesearch_point`])。点の数の上限はなく、手間の期限で止める
/// - `d`: 丸めの向きを locks で決める (同)
/// - `c`: 内点を、カットのない前処理後の LP の費用 0 の解析的中心にする (費用つきの内点とクロスオーバーの頂点は使わない)
/// - `b`: 内点法と丸めの枠を分け、どちらも根の解探しの枠 ([`Solver::rootcap_left`]、手間) から取る。根の LP の重さの門もその枠と比べる
/// - `r`: 費用 0 の内点法を HiGHS の IPX に寄せる: 初期点、停止 (相補積の和で見て、達したらすぐ)、centring ([`crate::interior_point::boxed::with_centring`])
/// - `n`: (HiGHS の写しではない) `a` の点で見つからなければ、1e-2 の間引きで飛ばした α も手間の期限まで全部試す
/// - `e`: 時機を HiGHS と同じカットの 5 ラウンド目の後にする ([`Solver::centralls_early`])
/// - `i`: 暫定解がない間だけ。暫定解があれば、ほかの文字も全部切 (前の形) にする ([`Solver::centralls_open`])
/// - `t`: 丸めた点の試し方を tryRoundedPoint の写しにする ([`Solver::try_rounded_point`])
pub(super) fn centralls(c: char) -> bool {
    centralls_val().contains(c)
}

fn centralls_val() -> &'static str {
    env_str!("ENOMOTO_MIP_CENTRALLS").unwrap_or_default()
}

/// [`centralls`] のどれかの文字が入っているか
pub(super) fn centralls_on() -> bool {
    !centralls_val().is_empty()
}

/// 試作 `ENOMOTO_MIP_CENTRALRND` (既定は空 = 前の形、analysis/centralrnd_20261212): 内点からの丸め ([`Solver::interior_rounding`]) を HiGHS の
/// central rounding (`HighsPrimalHeuristics::centralRounding`) に寄せる。値の文字:
/// - `g`: 根の LP の秒が予算を超えるなら内点法を始めない門 (`ENOMOTO_MIP_ROOTCAP` の `k`・`ENOMOTO_MIP_IPM_HEUR_LPGATE`) を使わない
/// - `l`: 丸めた点の連続部分の LP の反復上限を max(10000, 2 × 最初の根の LP の反復) 以上にする (HiGHS の `tryRoundedPoint` と同じ)
pub(super) fn centralrnd(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_CENTRALRND").unwrap_or_default().to_string()).contains(c)
}

/// 試作 `ENOMOTO_MIP_HO4_ACFIX` の `k`・`p` ([`Solver::acfix_dual`]): 下界 `-g` と被約費用 `d` の証明で、大域の境界のうち固定か締めのできる
/// 整数列の数 (本体の固定と同じ式。LP の境界が大域の境界を含まなければ 0)
fn acfix_count<L: MipLp>(p: &crate::mip::problem::MipProblem, dom: &super::domain::Domain, lp: &L, g: f64, d: &[f64]) -> usize {
    if !(g.is_finite() && g >= 0.0) {
        return 0;
    }
    let mut c = 0usize;
    for j in 0..p.n {
        let (lo, up) = (dom.global_lo[j], dom.global_up[j]);
        if !p.is_int[j] || lo >= up {
            continue;
        }
        let (llo, lup) = lp.col_bounds(j);
        if llo > lo || lup < up {
            return 0;
        }
        if d[j] > 0.0 && llo.is_finite() {
            c += (llo + (g / d[j] * (1.0 + 1e-9) + 1e-9).floor() < up) as usize;
        } else if d[j] < 0.0 && lup.is_finite() {
            c += (lup - (g / -d[j] * (1.0 + 1e-9) + 1e-9).floor() > lo) as usize;
        }
    }
    c
}

/// 試作 `ENOMOTO_MIP_HO4_ACFIX` の `w` ([`Solver::acfix_dual`] の内点法を zrc × 根の LP の手間までにする)
pub(super) fn acfix_w() -> bool {
    env_str!("ENOMOTO_MIP_HO4_ACFIX").is_some_and(|v| v.contains('w'))
}

/// 試作 `ENOMOTO_MIP_HO4_ACFIX` の `d` ([`Solver::acfix_dual`])
pub(super) fn acfix_d() -> bool {
    env_str!("ENOMOTO_MIP_HO4_ACFIX").is_some_and(|v| v.contains('d')) || super::solver::rootrestart2('a') || super::dualstack::on('c')
}
