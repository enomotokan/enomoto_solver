//! 試作 `ENOMOTO_MIP_CLSIMP` (既定は切。親の依頼・利用者の依頼、analysis/clsimp_20261207): LCG の探索役の学んだ節 (衝突、
//! [`LitConflictPool`]) をまとめて強くする。
//!
//! 節は「文字が全部は同時に成り立たない」組 (nogood)。文字 `(j, true, v)` は x_j <= v、`(j, false, v)` は x_j >= v。
//! - 包摂 (`s`): 節 A の文字がどれも節 B のどれかの文字から出る (B の文字の方が強い) なら、B は A から出るので消す。
//! - 自己包摂による短縮 (`s`): A = {a} ∪ R、B = {b} ∪ S で、a ∨ b がいつも成り立ち (整数列の x <= w と x >= u で w >= u − 1)、
//!   R の文字がどれも S の文字から出るなら、S だけで成り立たない (a のときも b のときも矛盾) ので B から b を除く。
//! - vivification (`v`): 節の文字を前から順に仮に置き (成り立つとして)、行・学んだ節・論理の制約で伝播する。
//!   - 置いた所までで矛盾 → 置いた文字だけの節に縮める。
//!   - 次の文字が偽になった → 置いた文字とその文字の節に縮める。
//!   - 次の文字がすでに成り立つ → その文字を除く (置いた文字から出る)。
//!   対象は順位 ((使われた回数 + 1) / LBD) の高い節から。文字がすべて整数列の節だけ (連続列の境界の伝播は置く順で結果が変わりうる)。
//! - 導出に使うのは、作り直す前の溜めの節と問題の行・論理の制約だけ (打ち切り値は使わない)。溜めの節が大域的に正しければ縮めた節も正しい。
//!   溜めにノードの中だけの節 (確かめられない葉を外した節) や打ち切り値に頼る節があれば、縮めた節も同じ性質になる
//!   (呼ぶ側がその性質に合わせて使う)。
//! - 手数の配り方 (決め打ちの値・新しい閾値なし): 成果 (縮んだ文字の数 + 消えた節の数 + 長さ 1 になった節の数) / 手間 を効率とし、
//!   探索の効率 (学んだ節の数 / 探索の手間) と比べて、前の呼び出しから後の探索の手間を配る
//!   (予算 = 探索の手間 × e_簡 / (e_簡 + e_探))。まだ回していなければ e_簡 = e_探 (半分)。成果が出なければ効率が下がり、自然に回らなくなる。
//! - 文字: `s` 包摂・自己包摂、`v` vivification、`p` 前処理の LCG の回の終わりで回す、`r` LCG の探索役の再スタートで回す。
//!   `1` は `svpr`。
//! - 長さ 1・2 になった節は、前処理の LCG の回の終わりでは前処理の縮約 (固定・`conflict_edges`) に戻す (呼ぶ側、[`super::prelcg`])。
//!   木の含意の表には入れない (LEARN2 の落とし穴: 木の伝播の理由が行でなく決定になり、衝突の解析と木の進み方が変わった)。
//! - 診断 `ENOMOTO_MIP_CLSIMP_CHECK=1`: 縮めた節を、作り直す前の溜めで確かめる (文字を全部置いて伝播し、矛盾が出るか)。
//!   出なければ数える (誤りの印)。`ENOMOTO_MIP_CLSIMP_DIAG=1`: 呼び出しごとに `CLSIMP: {...}` (通算) を標準エラーへ出す。
use super::conflict_pool::{Lit, LitConflictPool};
use super::domain::Domain;
use super::logic::LogicView;
use super::problem::MipProblem;
use std::cell::Cell;
use std::sync::atomic::{AtomicU64, Ordering};

fn val() -> &'static str {
    env_str!("ENOMOTO_MIP_CLSIMP").unwrap_or("")
}

/// 使うか (`ENOMOTO_MIP_CLSIMP` が空・`0`・`off` 以外)
pub(crate) fn on() -> bool {
    !matches!(val(), "" | "0" | "off")
}

/// 文字 `c` があるか (`1` は全部)
pub(crate) fn has(c: char) -> bool {
    on() && (val().contains(c) || val().contains('1'))
}

fn check_on() -> bool {
    env_str!("ENOMOTO_MIP_CLSIMP_CHECK").is_some_and(|v| v == "1")
}

fn diag_on() -> bool {
    env_str!("ENOMOTO_MIP_CLSIMP_DIAG").is_some_and(|v| v == "1")
}

thread_local! {
    /// このスレッドの通算: 簡単にした手間・成果、前の呼び出しの終わりの手間
    static SIMP_TICKS: Cell<f64> = const { Cell::new(0.0) };
    static SIMP_GAIN: Cell<f64> = const { Cell::new(0.0) };
    static LAST_END: Cell<f64> = const { Cell::new(f64::NAN) };
}

/// 診断の通算 (全部のスレッド): [呼び出し, 回した呼び出し, 消えた節, 縮んだ節, 縮んだ文字, 長さ 1 になった節, 長さ 2 になった節,
/// vivify した節, 自己包摂で縮めた節, 確かめで矛盾が出なかった節 (誤りの印), 確かめた節, 手間 (×1)]
static DIAG: [AtomicU64; 12] = [const { AtomicU64::new(0) }; 12];

/// 呼び出しの結果
#[derive(Default, Debug)]
pub(crate) struct Out {
    /// 消えた節の数・縮んだ節の数・縮んだ文字の数
    pub removed: usize,
    pub shrunk: usize,
    pub shrunk_lits: usize,
    /// 縮んで長さ 1・2 になった節 (元から短かったものは含めない)
    pub units: Vec<Lit>,
    pub pairs: Vec<Vec<Lit>>,
    /// 縮んだ節 (縮んだ後の形。長さ 1・2 も含む)
    pub new_clauses: Vec<Vec<Lit>>,
    pub ticks: f64,
}

/// 文字 `a` が成り立てば文字 `b` も成り立つか (同じ列・同じ向きで、`a` の方が強い)
fn implies(a: &Lit, b: &Lit) -> bool {
    a.0 == b.0 && a.1 == b.1 && if a.1 { a.2 <= b.2 } else { a.2 >= b.2 }
}

/// 整数列 `p` で、`a ∨ b` がいつも成り立つか (x <= w と x >= u で w >= u − 1)
fn covers(p: &MipProblem, a: &Lit, b: &Lit) -> bool {
    a.0 == b.0 && p.is_int[a.0] && a.1 != b.1 && {
        let (w, u) = if a.1 { (a.2, b.2) } else { (b.2, a.2) };
        w >= u - 1.0 - 1e-9
    }
}

fn holds(p: &MipProblem, d: &Domain, &(j, up, v): &Lit) -> bool {
    let tol = if p.is_int[j] { 1e-9 * (1.0 + v.abs()) } else { 0.0 };
    if up {
        d.up[j] <= v + tol
    } else {
        d.lo[j] >= v - tol
    }
}

/// 文字が偽 (否定が成り立つ)
fn falsified(p: &MipProblem, d: &Domain, &(j, up, v): &Lit) -> bool {
    let tol = if p.is_int[j] { 1e-9 * (1.0 + v.abs()) } else { 0.0 };
    if up {
        d.lo[j] > v + tol
    } else {
        d.up[j] < v - tol
    }
}

/// 文字を成り立たせる (境界を締める)。矛盾なら偽
fn assert_lit(p: &MipProblem, d: &mut Domain, &(j, up, v): &Lit) -> bool {
    d.set_external(false);
    let ok = if up { d.tighten_upper(p, j, v) } else { d.tighten_lower(p, j, v) };
    ok && !d.infeasible
}

/// 固定点まで伝播する (行・学んだ節・論理の制約。[`super::lcg::Engine::probe_sweep`] と同じ形)。
/// 矛盾なら `Some(false)`、手間の予算 (`end`) を越えて途中で止めたら `None`
fn fix(p: &MipProblem, d: &mut Domain, pool: &mut LitConflictPool, logic: &mut Option<&mut LogicView>, from: usize, end: f64) -> Option<bool> {
    let mut pos = from;
    let mut halt = || crate::ticks::total() > end;
    loop {
        let s0 = d.stack_len();
        d.set_external(false);
        match d.propagate_stop(p, &mut halt) {
            None => return None,
            Some(false) => return Some(false),
            Some(true) => {}
        }
        if pool.propagate_tag(p, d, pos.min(s0), None).is_err() {
            d.set_external(false);
            return Some(false);
        }
        d.set_external(false);
        if let Some(l) = logic.as_deref_mut() {
            if l.propagate(p, d, pos.min(s0)).is_err() {
                return Some(false);
            }
        }
        pos = s0;
        if d.infeasible {
            return Some(false);
        }
        if d.stack_len() == s0 {
            return Some(true);
        }
        if halt() {
            return None;
        }
    }
}

/// 戻す (矛盾の印も消す)
fn undo(p: &MipProblem, d: &mut Domain, mark: usize) {
    d.backtrack_to(p, mark);
    d.infeasible = false;
    d.conflict = None;
}

/// この呼び出しの予算 (手間)。`search_ticks` は前の呼び出しから後の探索の手間、`search_gain` はその間に学んだ節の数
fn budget(search_ticks: f64, search_gain: f64) -> f64 {
    if !(search_ticks > 0.0) {
        return 0.0;
    }
    let e_s = search_gain / search_ticks;
    let (st, sg) = (SIMP_TICKS.with(|c| c.get()), SIMP_GAIN.with(|c| c.get()));
    let e_c = if st > 0.0 { sg / st } else { e_s };
    if !(e_c > 0.0) {
        return 0.0;
    }
    // 探索の成果がなければ、簡単にする方に全部
    if !(e_s > 0.0) {
        return search_ticks;
    }
    search_ticks * e_c / (e_c + e_s)
}

/// 探索役の溜め `pool` を簡単にして置き直す。`d` は探索役の写しで、始め (`base`) まで戻してあること。
/// 探索の手間は、このスレッドの前の呼び出しの終わりからの手間。`search_gain` はその間に学んだ節の数。
/// 予算が 0 なら何もしない (`None`)。`d` は `base` に戻して返す (伝播は呼ぶ側が流し直す)
pub(crate) fn run(p: &MipProblem, d: &mut Domain, pool: &mut LitConflictPool, mut logic: Option<&mut LogicView>, base: usize, search_gain: f64) -> Option<Out> {
    DIAG[0].fetch_add(1, Ordering::Relaxed);
    let now = crate::ticks::total();
    let last = LAST_END.with(|c| c.get());
    let search_ticks = if last.is_finite() { now - last } else { now };
    let b = budget(search_ticks, search_gain);
    LAST_END.with(|c| c.set(now));
    if !(b > 0.0) || !(has('s') || has('v')) {
        return None;
    }
    let t0 = now;
    let end = t0 + b;
    DIAG[1].fetch_add(1, Ordering::Relaxed);
    let mut out = Out::default();
    // 節 (文字は列・向き・値で並べる), 使われた回数, LBD, 生きているか
    let mut cl: Vec<(Vec<Lit>, u32, u32, bool)> = pool
        .live_meta()
        .into_iter()
        .map(|(mut c, u, l)| {
            c.sort_by(|a, b| a.0.cmp(&b.0).then(a.1.cmp(&b.1)).then(a.2.total_cmp(&b.2)));
            (c, u, l, true)
        })
        .collect();
    let n0 = cl.len();
    // 確かめの診断用: 始めの溜めの節 (伝播で年齢が進むと溜めから消える節があるので、始めに写しておく)
    let orig: Vec<(Vec<Lit>, u32)> = if check_on() { cl.iter().map(|c| (c.0.clone(), c.2)).collect() } else { Vec::new() };
    let mut changed = vec![false; n0];
    // 縮めた順の節 (確かめの診断で、それまでに縮めた節も溜めに足しながら確かめる)
    let mut deriv: Vec<(Vec<Lit>, &'static str, Vec<Lit>)> = Vec::new();
    // ---- 包摂・自己包摂 ----
    if has('s') && n0 > 1 {
        let mut occ: Vec<Vec<u32>> = vec![Vec::new(); p.n];
        for (i, c) in cl.iter().enumerate() {
            for l in &c.0 {
                if l.0 < p.n && occ[l.0].last() != Some(&(i as u32)) {
                    occ[l.0].push(i as u32);
                }
            }
        }
        let mut order: Vec<usize> = (0..n0).collect();
        order.sort_by_key(|&i| (cl[i].0.len(), i));
        let mut work = 0u64;
        let mut counted = 0u64;
        'outer: for &a in &order {
            if !cl[a].3 || cl[a].0.is_empty() {
                continue;
            }
            // 出現の少ない列から候補を取る
            let Some(jr) = cl[a].0.iter().map(|l| l.0).filter(|&j| j < p.n).min_by_key(|&j| occ[j].len()) else { continue };
            let cands = occ[jr].clone();
            for &bi in &cands {
                let bi = bi as usize;
                if bi == a || !cl[bi].3 || cl[bi].0.len() < cl[a].0.len() {
                    continue;
                }
                work += (cl[a].0.len() * cl[bi].0.len()) as u64;
                // 比べた文字の組の数を手間に数える (まとめて足す)
                if work - counted >= 4096 {
                    crate::ticks::add(crate::ticks::HEUR, work - counted);
                    counted = work;
                    if crate::ticks::total() > end {
                        break 'outer;
                    }
                }
                let (ca, cb) = (&cl[a].0, &cl[bi].0);
                // A の文字ごとに、B に強い文字があるか。なければ、B の文字と相補か (1 つだけ許す)
                let mut flip: Option<usize> = None;
                let mut ok = true;
                for la in ca {
                    if cb.iter().any(|lb| implies(lb, la)) {
                        continue;
                    }
                    if flip.is_none() {
                        if let Some(k) = cb.iter().position(|lb| covers(p, la, lb)) {
                            flip = Some(k);
                            continue;
                        }
                    }
                    ok = false;
                    break;
                }
                if !ok {
                    continue;
                }
                match flip {
                    None => {
                        // B は A から出る: 消す
                        cl[bi].3 = false;
                        out.removed += 1;
                    }
                    Some(k) => {
                        // B から相補の文字を除く (残りの S で R が出ることは確かめた。ただし除く文字自身が R の文字の強い方として使われていないこと)
                        let rest: Vec<Lit> = cl[bi].0.iter().enumerate().filter(|&(i, _)| i != k).map(|(_, l)| *l).collect();
                        let fine = ca.iter().all(|la| covers(p, la, &cl[bi].0[k]) || rest.iter().any(|lb| implies(lb, la)));
                        if !fine || rest.is_empty() {
                            continue;
                        }
                        // 同じ列の文字が A に 2 つあると、相補の文字を 2 度使いうる: A の相補でない文字が全部 rest から出ることを上で確かめた
                        let before = cl[bi].0.clone();
                        cl[bi].0 = rest;
                        changed[bi] = true;
                        if check_on() {
                            deriv.push((cl[bi].0.clone(), "ssr", before));
                        }
                        out.shrunk_lits += 1;
                        DIAG[8].fetch_add(1, Ordering::Relaxed);
                    }
                }
            }
        }
        crate::ticks::add(crate::ticks::HEUR, work - counted);
    }
    // ---- vivification ----
    if has('v') && crate::ticks::total() < end {
        // 始めの固定点
        let r0 = fix(p, d, pool, &mut logic, 0, end);
        if r0 == Some(true) {
            let mark0 = d.stack_len();
            // 文字がすべて整数列の節だけ (連続列の境界の伝播は締める幅の扱いで置く順・回数により結果が変わりうるので、
            // 連続列の文字を含む節は vivify しない。確かめの診断で再現できない節が出た: fc_big の 4T)
            let mut idx: Vec<usize> = (0..n0).filter(|&i| cl[i].3 && cl[i].0.len() >= 2 && cl[i].0.iter().all(|l| l.0 < p.n && p.is_int[l.0])).collect();
            // 順位 (使われた回数 + 1) / LBD の高い順 (同じなら短い順)
            idx.sort_by(|&x, &y| {
                let rx = (f64::from(cl[x].1) + 1.0) / f64::from(cl[x].2);
                let ry = (f64::from(cl[y].1) + 1.0) / f64::from(cl[y].2);
                ry.total_cmp(&rx).then(cl[x].0.len().cmp(&cl[y].0.len())).then(x.cmp(&y))
            });
            for i in idx {
                if crate::ticks::total() > end {
                    break;
                }
                DIAG[7].fetch_add(1, Ordering::Relaxed);
                let c = cl[i].0.clone();
                let mut kept: Vec<Lit> = Vec::new();
                let mut res: Option<Vec<Lit>> = None;
                let mut halted = false;
                for l in &c {
                    if holds(p, d, l) {
                        // 置いた文字から出る: 除く
                        continue;
                    }
                    if falsified(p, d, l) {
                        kept.push(*l);
                        res = Some(kept.clone());
                        break;
                    }
                    let mark = d.stack_len();
                    kept.push(*l);
                    if !assert_lit(p, d, l) {
                        res = Some(kept.clone());
                        break;
                    }
                    match fix(p, d, pool, &mut logic, mark, end) {
                        Some(true) => {}
                        Some(false) => {
                            res = Some(kept.clone());
                            break;
                        }
                        None => {
                            halted = true;
                            break;
                        }
                    }
                }
                undo(p, d, mark0);
                if halted {
                    break;
                }
                if let Some(r) = res.filter(|r| r.len() < cl[i].0.len() && !r.is_empty()) {
                    out.shrunk_lits += cl[i].0.len() - r.len();
                    if check_on() {
                        deriv.push((r.clone(), "viv", cl[i].0.clone()));
                    }
                    cl[i].0 = r;
                    changed[i] = true;
                }
            }
        }
        undo(p, d, base);
    }
    // ---- 確かめ (診断) と置き直し ----
    let mut newc: Vec<(Vec<Lit>, u32)> = Vec::new();
    for (i, c) in cl.iter().enumerate() {
        if !c.3 {
            continue;
        }
        if changed[i] {
            out.shrunk += 1;
            out.new_clauses.push(c.0.clone());
            match c.0.len() {
                1 => {
                    out.units.push(c.0[0]);
                    DIAG[5].fetch_add(1, Ordering::Relaxed);
                }
                2 => {
                    out.pairs.push(c.0.clone());
                    DIAG[6].fetch_add(1, Ordering::Relaxed);
                }
                _ => {}
            }
        }
        newc.push((c.0.clone(), c.2.min(c.0.len() as u32).max(1)));
    }
    if check_on() && !deriv.is_empty() {
        // 作り直す前の溜めの写しに、縮めた順に節を足しながら確かめる: 節の文字を全部置いて伝播し、矛盾が出るか
        // (自己包摂で縮めた節からさらに縮めることがあるので、それまでに縮めた節も使う)。手間の予算は数えない
        let mut cp = pool.rebuilt(p.n, &orig);
        cp.set_max_age(u32::MAX);
        for (c, src, before) in &deriv {
            undo(p, d, base);
            if fix(p, d, &mut cp, &mut logic, 0, f64::INFINITY) != Some(true) {
                break;
            }
            let mark0 = d.stack_len();
            DIAG[10].fetch_add(1, Ordering::Relaxed);
            // 導いたときと同じに、文字を 1 つ置くたびに伝播する (連続列の境界の締めは置く順と伝播の回数で固定点が変わりうる)
            let mut conflict = false;
            for l in c {
                if holds(p, d, l) {
                    continue;
                }
                let mark = d.stack_len();
                if falsified(p, d, l) || !assert_lit(p, d, l) || fix(p, d, &mut cp, &mut logic, mark, f64::INFINITY) == Some(false) {
                    conflict = true;
                    break;
                }
            }
            undo(p, d, mark0);
            if !conflict {
                DIAG[9].fetch_add(1, Ordering::Relaxed);
                if diag_on() {
                    eprintln!("CLSIMP: check failed ({src}): {c:?} from {before:?}");
                }
            }
            cp.add(c, false);
            let _ = (src, before);
        }
        undo(p, d, base);
    }
    if out.removed > 0 || out.shrunk > 0 {
        *pool = pool.rebuilt(p.n, &newc);
    }
    out.ticks = crate::ticks::total() - t0;
    let gain = (out.shrunk_lits + out.removed + out.units.len()) as f64;
    SIMP_TICKS.with(|c| c.set(c.get() + out.ticks));
    SIMP_GAIN.with(|c| c.set(c.get() + gain));
    LAST_END.with(|c| c.set(crate::ticks::total()));
    DIAG[2].fetch_add(out.removed as u64, Ordering::Relaxed);
    DIAG[3].fetch_add(out.shrunk as u64, Ordering::Relaxed);
    DIAG[4].fetch_add(out.shrunk_lits as u64, Ordering::Relaxed);
    DIAG[11].fetch_add(out.ticks as u64, Ordering::Relaxed);
    if diag_on() {
        let g = |i: usize| DIAG[i].load(Ordering::Relaxed);
        eprintln!(
            "CLSIMP: {{\"calls\": {}, \"ran\": {}, \"removed\": {}, \"shrunk\": {}, \"shrunk_lits\": {}, \"units\": {}, \"pairs\": {}, \"vivified\": {}, \"ssr\": {}, \"check_fail\": {}, \"checked\": {}, \"ticks\": {}, \"clauses\": {}, \"budget\": {:.4e}}}",
            g(0), g(1), g(2), g(3), g(4), g(5), g(6), g(7), g(8), g(9), g(10), g(11), n0, b
        );
    }
    Some(out)
}
