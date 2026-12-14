//! 試作 `ENOMOTO_MIP_LAZYPROBE` (既定は切。analysis/highsgap_20261214 の 8 節): 根の切除平面ループの中のプロービング。
//!
//! HiGHS 1.16.1 の `HighsImplications::separateImpliedBounds` (H/mip/HighsImplications.cpp:779-) は、分離のたびに
//! LP 解で小数になった 0-1 列のうち、まだ探っていない列をその場で探る (`runProbing`)。得た衝突の組はクリーク表に、
//! 含意による境界は implied bound カットの元に入る。HiGHS でこれだけを切ると、cutgap の問題の根の閉じ方が
//! doon 0.40 → 0.00、niemur 0.54 → 0.36、supportcase40 0.42 → 0.32、turia 1.00 → 0.88 に落ちる。
//! 当方の前処理のプロービングは予算で途中で止まり、doon で 42416 列中 15904 列、turia で 190201 列中 1888 列しか探らない。
//!
//! ここでは、ラウンドの終わりに、LP 解で小数の 0-1 列のうちまだ試していない列を [`super::probe_spec_block`] で探る
//! (今の定義域の写しで x_j = 0 と x_j = 1 を伝播する。打ち切り値の行は使わないので、得たものは全ての実行可能解で成り立つ)。
//! - 片側が成り立たない列は、大域で反対側に固定する。
//! - 両側が成り立てば、衝突の組をクリーク表 (`SepMats::clique_graph`) と定義域の含意に足し、含意による境界を
//!   implied bound カットの元 (`LazyProbeState::implied`) に足す。両側で締まる境界 (hull) は大域で締める。
//!
//! 続けるか止めるか: 既定では独自の止め方を持たず、カットのループが続く間は毎ラウンド探る (HiGHS と同じ)。
//! 1 列はループの中で 1 回しか探らないので、手間は 0-1 列を 1 巡する分で頭打ちになる。カットのループの止め方
//! (「伸び ÷ 手間」、Gsd6・Gzxc の持ち場) がそのまま探りの止め方になる。
//! doon (根だけ) で探りに使ったのは合わせて 4.0 秒 (ループ全体は約 116 秒)。
//!
//! 値の文字:
//! - `1` (または任意の値): 上の形で入れる。
//! - 切り分け用: `G` クリーク表に足さない、`D` 定義域の含意に足さない、`I` implied bound カットの元に足さない。
//! - `s`: 探ってから次に探るまでの LP 値の上がりの速さ (手間は `cap_clock`) が、最初に探ってからの平均の速さを下回ったら、
//!   このループでは探るのをやめる。doon では 1 ラウンドの上がりが 0 になった所で止まり、閉じ方が 0.44 → 0.34 に下がった。

use super::lp_api::MipLp;
use super::solver::Solver;
use super::domain::FEASTOL;

pub(super) fn flags() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_LAZYPROBE").filter(|v| *v != "0" && *v != "off")
}

#[derive(Default)]
pub(super) struct LazyProbeState {
    /// 列ごとに試したか (このループの間)
    tried: Vec<bool>,
    /// 根で得た含意による境界 (y, y の値, k, 上限か, 値)。`p.implied_bounds` と同じ形で、implied bound カットの元に足す
    pub(super) implied: Vec<(u32, bool, u32, bool, f64)>,
    /// 最初に探った時点の (LP 値, 手間の時計)
    first: Option<(f64, f64)>,
    /// 前に探った時点の (LP 値, 手間の時計)
    last: Option<(f64, f64)>,
    stopped: bool,
    calls: usize,
    probed: usize,
    fixed: usize,
    tightened: usize,
    edges: usize,
    secs: f64,
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// ラウンドの終わりに 1 回呼ぶ。`round == 0` でループの状態を捨てる。何か固定・締めたら LP を解き直して `true`
    pub(super) fn lazyprobe_round(&mut self, round: usize) -> bool {
        let Some(v) = flags() else { return false };
        if self.params.submip || self.dom.infeasible || self.time_up() {
            return false;
        }
        let p = self.p;
        if round == 0 || self.lzp.tried.len() != p.n {
            let implied = std::mem::take(&mut self.lzp.implied);
            self.lzp = LazyProbeState { tried: vec![false; p.n], implied, ..Default::default() };
        }
        if self.lzp.stopped {
            return false;
        }
        let z = self.lp.objective() + p.offset;
        let now = super::cap_clock();
        // 止める判定: 前に探ってからの速さが、最初に探ってからの平均の速さを下回ったら止める
        if let (Some((z0, t0)), Some((zl, tl))) = (self.lzp.first, self.lzp.last) {
            if v.contains('s') && now > tl && now > t0 {
                let recent = (z - zl) / (now - tl);
                let avg = (z - z0) / (now - t0);
                if recent < avg || z - z0 <= 0.0 {
                    self.lzp.stopped = true;
                    if self.params.verbose {
                        eprintln!("MIP: LAZYPROBE: round {round}: stop (rate since the last probing {recent:.3e} < average since the first {avg:.3e})");
                    }
                    return false;
                }
            }
        }
        let x = self.lp.col_values();
        let cands: Vec<usize> = (0..p.n)
            .filter(|&j| p.is_int[j] && !self.lzp.tried[j] && self.dom.global_lo[j] == 0.0 && self.dom.global_up[j] == 1.0)
            .filter(|&j| self.dom.lo[j] == 0.0 && self.dom.up[j] == 1.0 && x[j] > FEASTOL && x[j] < 1.0 - FEASTOL)
            .collect();
        if self.lzp.first.is_none() {
            self.lzp.first = Some((z, now));
        }
        self.lzp.last = Some((z, now));
        if cands.is_empty() {
            return false;
        }
        let tw = std::time::Instant::now();
        for &j in &cands {
            self.lzp.tried[j] = true;
        }
        let bin0: Vec<bool> = (0..p.n).map(|k| p.is_int[k] && self.dom.global_lo[k] == 0.0 && self.dom.global_up[k] == 1.0).collect();
        let genint_on = super::implbd_genint_for(&p.is_int, &self.dom.global_lo, &self.dom.global_up);
        let cx = super::ProbeSpecCtx { bin0: &bin0, genint_on, want_impl: true, want_implied: true, want_equiv: false };
        let res = super::probe_spec_block(p, &self.dom, &cands, &cx);
        let mut fix: Vec<(usize, f64)> = Vec::new();
        let mut tight: Vec<(usize, bool, f64)> = Vec::new();
        let mut edges: Vec<(u32, u32)> = Vec::new();
        let mut nboth = 0usize;
        for (&j, r) in cands.iter().zip(res) {
            let Some(r) = r else { continue };
            match (r.ok0, r.ok1) {
                (false, false) => nboth += 1,
                (false, true) => fix.push((j, 1.0)),
                (true, false) => fix.push((j, 0.0)),
                (true, true) => {
                    if let Some(d) = r.derived {
                        edges.extend(d.edges);
                        if !v.contains('I') {
                            self.lzp.implied.extend(d.implied);
                        }
                        tight.extend(d.tight);
                    }
                }
            }
        }
        edges.sort_unstable();
        edges.dedup();
        let mut changed = false;
        for &(j, v) in &fix {
            if self.dom.lo[j] == self.dom.up[j] {
                continue;
            }
            self.tighten_global_here(j, v == 0.0, v);
            changed = true;
        }
        let mut ntight = 0usize;
        for &(k, upper, v) in &tight {
            let cur = if upper { self.dom.global_up[k] } else { self.dom.global_lo[k] };
            let better = if upper { v < cur - 1e-9 * (1.0 + v.abs()) } else { v > cur + 1e-9 * (1.0 + v.abs()) };
            if better && v.is_finite() {
                let v = if p.is_int[k] { if upper { (v + 1e-9).floor() } else { (v - 1e-9).ceil() } } else { v };
                self.tighten_global_here(k, upper, v);
                ntight += 1;
                changed = true;
            }
        }
        if !edges.is_empty() {
            if !v.contains('D') {
                self.dom.add_implications(p.n, &edges);
            }
            if !v.contains('G') {
                let g = self.clique_graph_get();
                self.smat.clique_graph = Some(std::sync::Arc::new(g.with_extra(&edges)));
            }
        }
        let mut resolved = false;
        if changed {
            if self.dom.propagate(p) {
                self.sync_lp();
                let _ = self.lp.solve(&self.limits(u64::MAX));
                resolved = true;
            }
        }
        let dt = tw.elapsed().as_secs_f64();
        self.lzp.calls += 1;
        self.lzp.probed += cands.len();
        self.lzp.fixed += fix.len();
        self.lzp.tightened += ntight;
        self.lzp.edges += edges.len();
        self.lzp.secs += dt;
        if self.params.verbose {
            eprintln!(
                "MIP: LAZYPROBE: round {round}: {} probed, {} fixed, {ntight} tightened, {} pairs, {} implied bounds in total{} ({dt:.2}s; total {} probed, {:.2}s), LP {z:.10e}{}",
                cands.len(),
                fix.len(),
                edges.len(),
                self.lzp.implied.len(),
                if nboth > 0 { format!(", {nboth} with both sides infeasible (left alone)") } else { String::new() },
                self.lzp.probed,
                self.lzp.secs,
                if resolved { format!(" -> {:.10e}", self.lp.objective() + p.offset) } else { String::new() },
            );
        }
        resolved
    }
}
