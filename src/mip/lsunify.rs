//! 試作 `ENOMOTO_MIP_LSUNIFY` (既定は切。analysis/lsunify_20261209): FJ と Local-MIP を 1 つの点・1 組の重みで回す局所探索。
//!
//! 今の [`super::heuristics::fj_lmip_mix`] は、FJ2 を 1 回ごとに作り直し (重みは毎回 1 に戻る)、解だけを FJ → Local-MIP に渡す。
//! ここでは:
//! - FJ は [`super::fj::FjEngine`] を作り直さずに続きから回す。jump の手と手のキャッシュの差分の更新は FJ2 のまま (速さを保つ)。
//! - 点を分け合う: 腕の切れが終わるたびに、動いた列だけをもう一方に当てる (FJ へは跳び先をその値にした `do_move`、Local-MIP へは
//!   手を当てるのと同じ `apply`)。どちらも差分で直るので、作り直しは要らない。
//! - 重みを分け合う: 切れの間に上がった問題の行ごとの重みの増分を、もう一方の同じ行に足す (FJ の等式・両側の行は 2 本の重みの比で分ける)。
//!   目的の重み (FJ の目的の重み、Local-MIP の目的の行の重み) は形が違うので分け合わない。
//! - 腕: `jump` (FJ)、`lm` (Local-MIP の tight・lift・breakthrough・swap・連鎖)、`flip` (FJ に NuPBO の目的の項の反転と、同点を「最後に
//!   動かしてから長い」で崩す形を足したもの。値に `f` を含めたときだけ)。
//!
//! 値の文字:
//! - `m`: 腕を今の [`super::heuristics::fj_lmip_mix`] と同じ配分 (使った秒の割合で、解がなければ半々、最良を出した腕に 0.75) で交互に回す
//!   (段 2: 点・重みを分け合う効きだけを見る)。
//! - `t`: 腕を Thompson 抽出で選ぶ (段 3)。報酬は切れの前後の「違反の量 (行の係数の絶対値の平均で割る) の相対の減り + 最良の目的値の
//!   相対の改善 (解が初めて出たら 1)」を、使った手間で割ったもの。古い観測は割り引く (`ENOMOTO_T_MIP_LSUNIFY_DISCOUNT`、0.9)。
//!   最初の切れは jump (今の既定と同じく FJ が最初の解を探す)、ほかの腕はそれぞれ 1 回ずつ試してから抽出に入る。
//! - `f`: flip の腕を足す (`t` と組で使う)。
//! - `j`: jump の腕だけ (段 1 の確かめ用。FJ を作り直さずに続ける)。
//! - `r`: 1 スレッドの根の同期の FJ2 ([`super::solver::Solver::feasibility_jump`]) の代わりにも回す (`m`・`t` の配分で)。
//!   切れの長さと終わりは手間で決め、壁時計を見ないので 1 スレッドの決定性を保つ。止めるのは FJ2 と同じ手間の上限 (全体で非零 × 1024、
//!   最後の改善 (解の改善か違反の行の数の最少の更新) から非零 × 256)。FJ2 の秒の上限 × 1e9 の手間は安全網。
//! `1` は `tf`。

use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

use super::problem::MipProblem;

/// 値 (なければ空)。`1` は `tf`
fn letters() -> &'static str {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_LSUNIFY") {
        None => String::new(),
        Some("1") => "tf".to_string(),
        Some(v) => v.to_string(),
    })
}

/// 試作を使うか (値に `m`・`t`・`j` のどれかを含む)
pub(super) fn on() -> bool {
    letters().chars().any(|c| matches!(c, 'm' | 't' | 'j'))
}

/// 1 スレッドの根の同期の FJ2 の代わりにも回すか (`r`)
pub(super) fn on_1t() -> bool {
    on() && has('r')
}

pub(super) fn has(c: char) -> bool {
    letters().contains(c)
}

const JUMP: usize = 0;
const LM: usize = 1;
const FLIP: usize = 2;
const NAMES: [&str; 3] = ["jump", "lm", "flip"];

/// 割り引いた正規分布の Thompson 抽出の腕の記録
#[derive(Clone, Copy, Default)]
struct Arm {
    n: f64,
    s: f64,
    q: f64,
    tried: u64,
}

struct Rng(u64);

impl Rng {
    fn next(&mut self) -> u64 {
        self.0 ^= self.0 >> 12;
        self.0 ^= self.0 << 25;
        self.0 ^= self.0 >> 27;
        self.0.wrapping_mul(0x2545_F491_4F6C_DD1D)
    }
    fn uniform(&mut self) -> f64 {
        ((self.next() >> 11) as f64 + 0.5) / ((1u64 << 53) as f64)
    }
    /// 標準正規 (Box-Muller)
    fn gauss(&mut self) -> f64 {
        let (u, v) = (self.uniform(), self.uniform());
        (-2.0 * u.ln()).sqrt() * (std::f64::consts::TAU * v).cos()
    }
}

/// [`super::heuristics::fj_lmip_mix`] の代わり (同じ受け渡し)。`now` は呼び出し側の時計 (秒)、`end_now(解があるか)` はその時点の終わりの秒。
/// 良くなった解は `on_sol` に渡し、最良の解を返す。
#[allow(clippy::too_many_arguments)]
pub(super) fn mix(p: &MipProblem, lo: &[f64], up: &[f64], seed: u64, stop: &AtomicBool, on_sol: &dyn Fn(&[f64]), now: &dyn Fn() -> f64, end_now: &dyn Fn(bool) -> f64) -> Option<Vec<f64>> {
    mix_impl(p, lo, up, seed, stop, on_sol, now, end_now, None)
}

/// `r` (1 スレッドの根): 手間 `budget` ([`crate::ticks::total`] の量) だけ回す。壁時計を見ない
pub(super) fn mix_work(p: &MipProblem, lo: &[f64], up: &[f64], seed: u64, budget: f64) -> Option<Vec<f64>> {
    let stop = AtomicBool::new(false);
    let tk0 = crate::ticks::total();
    let used = move || crate::ticks::total() - tk0;
    mix_impl(p, lo, up, seed, &stop, &|_| {}, &used, &|_| budget, Some(budget))
}

#[allow(clippy::too_many_arguments)]
fn mix_impl(p: &MipProblem, lo: &[f64], up: &[f64], seed: u64, stop: &AtomicBool, on_sol: &dyn Fn(&[f64]), now: &dyn Fn() -> f64, end_now: &dyn Fn(bool) -> f64, det: Option<f64>) -> Option<Vec<f64>> {
    let halt = || stop.load(Ordering::Relaxed) || now() >= end_now(false).max(end_now(true));
    let mut fj = super::fj::FjEngine::new(p, lo, up, None, seed, &halt)?;
    let jump_only = has('j') && !has('m') && !has('t');
    let mut lm = if jump_only { None } else { super::localmip::LocalMip::new(p, lo, up, seed ^ 0x6A09_E667_F3BC_C909, !super::lsboost('n')) };
    let nnz = fj.nnz().max(1);
    let (slice_total, slice_since) = (nnz << 10, nnz << 8);
    let m = p.m;
    // 違反の量の尺度 (報酬用): 行の係数の絶対値の平均の逆数
    let scale: Vec<f64> = (0..m)
        .map(|r| {
            let row = &p.rows[r];
            let mean = if row.is_empty() { 1.0 } else { row.iter().map(|e| e.1.abs()).sum::<f64>() / row.len() as f64 };
            if mean > 0.0 && mean.is_finite() { 1.0 / mean } else { 1.0 }
        })
        .collect();
    let mut wf0: Vec<f64> = (0..m).map(|r| fj.row_weight(r)).collect();
    let mut wl0: Vec<f64> = match lm.as_ref() { Some(l) => (0..m).map(|r| l.row_weight(r)).collect(), None => Vec::new() };
    let thompson = has('t');
    let use_flip = thompson && has('f') && p.cost.iter().any(|&c| c != 0.0);
    let discount = tunable!("ENOMOTO_T_MIP_LSUNIFY_DISCOUNT", 0.9, f64).clamp(0.0, 1.0);
    let lead = tunable!("ENOMOTO_T_MIP_FJ_MIX_LEAD", 0.75, f64).clamp(0.0, 1.0);
    let mut arms = [Arm::default(); 3];
    let mut rng = Rng(seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1);
    let mut best: Option<(f64, Vec<f64>)> = None;
    let mut leader = 0usize; // `m`: 0 = なし、1 = FJ、2 = Local-MIP
    let mut used = [0.0f64; 3];
    let mut wins = [0u64; 3];
    let mut last_jump_secs: Option<f64> = None;
    let mut work_unit: Option<f64> = None;
    let (mut n_sync_cols, mut n_sync_rows) = (0u64, 0u64);
    let t_start = now();
    // `r` (手間で回す 1 スレッドの根): FJ2 と同じ手間の上限で止める (全体で非零 × 1024、最後の改善から非零 × 256)。
    // 秒の上限 × 1e9 の手間は安全網。Local-MIP の切れは直前の jump の切れと同じ手間として数える (同じ量の手間で回すので)
    let (mut work, mut work_imp, mut last_jump_eff) = (0u64, 0u64, 0u64);
    let mut least_nv = usize::MAX;
    loop {
        let has_best = best.is_some();
        let t_end = end_now(has_best);
        if now() >= t_end || stop.load(Ordering::Relaxed) {
            break;
        }
        let lm_ok = lm.as_ref().is_some_and(|l| !l.done);
        // 腕を選ぶ
        let arm = if jump_only || !lm_ok && !use_flip {
            JUMP
        } else if thompson {
            let avail: Vec<usize> = [JUMP, LM, FLIP].into_iter().filter(|&a| a == JUMP || (a == LM && lm_ok) || (a == FLIP && use_flip)).collect();
            if let Some(&a) = avail.iter().find(|&&a| arms[a].tried == 0) {
                a
            } else {
                let mut bestv = (f64::NEG_INFINITY, JUMP);
                for &a in &avail {
                    let ar = arms[a];
                    let mean = ar.s / ar.n.max(1e-12);
                    let var = (ar.q / ar.n.max(1e-12) - mean * mean).max(mean.abs() * 0.01 + 1e-12);
                    let v = mean + (var / ar.n.max(1e-12)).sqrt() * rng.gauss();
                    if v > bestv.0 {
                        bestv = (v, a);
                    }
                }
                bestv.1
            }
        } else {
            // `m`: 使った秒の割合 (fj_lmip_mix と同じ)
            let share = match leader {
                0 => 0.5,
                2 => lead,
                _ => 1.0 - lead,
            };
            if lm_ok && used[LM] < share * (used[JUMP] + used[LM]) - 1e-9 { LM } else { JUMP }
        };
        let t = now();
        let tk0 = crate::ticks::total();
        let v0 = match lm.as_ref() { Some(l) => l.scaled_violation(&scale), None => fj.n_violated() as f64 };
        let z0 = best.as_ref().map(|b| b.0);
        let eff0 = fj.effort();
        let got: Option<Vec<f64>> = if arm == LM {
            let l = lm.as_mut().unwrap();
            let before = l.best_obj();
            let sl = last_jump_secs.unwrap_or(0.2).min((t_end - t).max(0.0));
            if det.is_some() {
                // `r`: 「秒」は手間なので、直前の jump の切れと同じ手間だけ回す
                l.run_work(sl, Some(stop), &|_| {});
            } else {
                l.run(Instant::now() + Duration::from_secs_f64(sl), Some(stop), &|_| {});
            }
            let got = if l.best_obj() < before { l.res.best.clone() } else { None };
            // Local-MIP → FJ: 動いた列と重みの増分
            let ch: Vec<(usize, f64)> = (0..p.n).filter(|&j| l.x()[j] != fj.x()[j]).map(|j| (j, l.x()[j])).collect();
            n_sync_cols += ch.len() as u64;
            fj.set_values(&ch);
            for r in 0..m {
                let d = l.row_weight(r) - wl0[r];
                if d != 0.0 {
                    fj.add_row_weight(r, d);
                    n_sync_rows += 1;
                }
                wl0[r] = l.row_weight(r);
                wf0[r] = fj.row_weight(r);
            }
            got
        } else {
            fj.set_flip(arm == FLIP, p);
            let limit = fj.effort().saturating_add(slice_total);
            let got = fj.run(limit, slice_since, &|| stop.load(Ordering::Relaxed) || now() >= t_end);
            last_jump_secs = Some((now() - t).max(1e-3));
            if let Some(l) = lm.as_mut() {
                // FJ → Local-MIP
                let ch: Vec<(usize, f64)> = (0..p.n).filter(|&j| fj.x()[j] != l.x()[j]).map(|j| (j, fj.x()[j])).collect();
                n_sync_cols += ch.len() as u64;
                l.set_values(&ch);
                for r in 0..m {
                    let d = fj.row_weight(r) - wf0[r];
                    if d != 0.0 {
                        l.add_row_weight(r, d);
                        n_sync_rows += 1;
                    }
                    wf0[r] = fj.row_weight(r);
                    wl0[r] = l.row_weight(r);
                }
            }
            got
        };
        used[arm] += now() - t;
        let mut got_new = false;
        if let Some(x) = got {
            let z = p.objective(&x);
            if best.as_ref().is_none_or(|(bz, _)| super::solver::better_obj(z, *bz, *bz)) {
                wins[arm] += 1;
                got_new = true;
                leader = if arm == LM { 2 } else { 1 };
                on_sol(&x);
                fj.note_best(z - p.offset);
                if arm != LM {
                    // FJ の解を Local-MIP に渡し、そこから磨かせる (fj_lmip_mix と同じ)。Local-MIP の点がその解に移るので FJ にも当てる
                    if let Some(l) = lm.as_mut() {
                        if l.inject(&x) {
                            let ch: Vec<(usize, f64)> = (0..p.n).filter(|&j| l.x()[j] != fj.x()[j]).map(|j| (j, l.x()[j])).collect();
                            n_sync_cols += ch.len() as u64;
                            fj.set_values(&ch);
                        }
                    }
                }
                best = Some((z, x));
            }
        }
        // 報酬 (Thompson)
        if thompson {
            let v1 = match lm.as_ref() { Some(l) => l.scaled_violation(&scale), None => fj.n_violated() as f64 };
            let dv = if v0 > 1e-12 { (v0 - v1) / v0 } else { 0.0 };
            let dz = match (z0, best.as_ref().map(|b| b.0)) {
                (None, Some(_)) => 1.0,
                (Some(a), Some(b)) => ((a - b) / a.abs().max(1.0)).max(0.0),
                _ => 0.0,
            };
            let work = (crate::ticks::total() - tk0).max(1.0);
            let unit = *work_unit.get_or_insert(work);
            let r = (dv + dz) * unit / work;
            for a in arms.iter_mut() {
                a.n *= discount;
                a.s *= discount;
                a.q *= discount;
            }
            let a = &mut arms[arm];
            a.n += 1.0;
            a.s += r;
            a.q += r * r;
        }
        arms[arm].tried += 1;
        if det.is_some() {
            let w = if arm == LM { last_jump_eff } else { fj.effort() - eff0 };
            if arm != LM {
                last_jump_eff = w;
            }
            work += w;
            let nv = fj.n_violated();
            if got_new || nv < least_nv {
                work_imp = work;
                least_nv = least_nv.min(nv);
            }
            if work > nnz << 10 || work - work_imp > nnz << 8 {
                break;
            }
        }
        if lm.as_ref().is_none_or(|l| l.done) && end_now(best.is_some()) - now() < 1e-3 {
            break;
        }
    }
    if env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() {
        eprintln!(
            "MIP:   LSUNIFY {}: jump {:.2}s ({} improvements, {} slices), lm {:.2}s ({} improvements, {} slices), flip {:.2}s ({} improvements, {} slices), synced columns {n_sync_cols}, rows with shared weight {n_sync_rows}, best {}, {:.2}s",
            letters(),
            used[JUMP],
            wins[JUMP],
            arms[JUMP].tried,
            used[LM],
            wins[LM],
            arms[LM].tried,
            used[FLIP],
            wins[FLIP],
            arms[FLIP].tried,
            best.as_ref().map_or("none".to_string(), |b| format!("{:.6e}", b.0)),
            now() - t_start
        );
        let _ = NAMES;
    }
    best.map(|b| b.1)
}
