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
//! - 手数の配り方 (決め打ちの値・新しい閾値なし): 前の呼び出しから後の探索の手間を、予算 = 探索の手間 × e_簡 / (e_簡 + e_探) で配る。
//!   成果はどちらも「その後の伝播・矛盾で節が使われた回数」(溜めの `uses`。境界を締めた回数と矛盾を出した回数、つまり刈れた量) で測る。
//!   - e_簡 = 縮めた節・消した節を包摂した節 (手を入れた節) が、置き直してから使われた回数の増え分 / 簡単にした手間 (通算)。
//!     増え分は、手を入れる前のその節の使われ方 (前の置き直しからの回数 / その間の探索の手間) を差し引いた分 (0 未満は 0)。
//!     使われた回数は後から積もるので、呼び出しのたびに、まだ数えていない増え分を足す。
//!   - e_探 = 前の置き直しの後に学んだ節が使われた回数 / その間の探索の手間。
//!   - まだ回していなければ e_簡 = e_探 (半分)。手を入れた節が使われなければ効率が下がり、自然に回らなくなる
//!     (回らない間も、残った節が後で使われれば増え分が足されて戻る)。
//!   - 前は成果を「縮んだ文字の数 + 消えた節の数 + 長さ 1 になった節の数」で測っていた (analysis/clsimp_20261207 の 3 節)。
//!     探索の成果 (学んだ節の数) と物差しが合わず、bnatt で縮む文字が多いだけで手間を多く配っていた。
//! - 文字: `s` 包摂・自己包摂、`v` vivification、`p` 前処理の LCG の回の終わりで回す、`r` LCG の探索役の再スタートで回す。
//!   `1` は `svpr`。
//! - 長さ 1・2 になった節は、前処理の LCG の回の終わりでは前処理の縮約 (固定・`conflict_edges`) に戻す (呼ぶ側、[`super::prelcg`])。
//!   木の含意の表には入れない (LEARN2 の落とし穴: 木の伝播の理由が行でなく決定になり、衝突の解析と木の進み方が変わった)。
//! - 診断 `ENOMOTO_MIP_CLSIMP_CHECK=1`: 縮めた節を、作り直す前の溜めで確かめる (文字を全部置いて伝播し、矛盾が出るか)。
//!   出なければ別の検算をする: 節の文字を列の境界として入れた問題をサブ MIP で解く。
//!   作り直す前の溜めの節も行として足す (0-1 の節はそのまま、他は文字ごとの 0-1 の印と境界の幅の係数で)。
//!   - 実行不能なら、節は行と溜めの節から出る (正しい)。
//!   - 点が出て、その点が作り直す前の溜めの節をどれも満たすなら、節は誤り (溜めと行を満たす点を切っている)。
//!   - 点が溜めの節のどれかを破るなら、決められない (打ち切り値に頼る節を使った導出でありうる)。
//!   - 時間内に決まらなければ、決められない。`ENOMOTO_MIP_CLSIMP_DIAG=1`: 呼び出しごとに `CLSIMP: {...}` (通算) を標準エラーへ出す。
use super::conflict_pool::{Lit, LitConflictPool};
use super::domain::Domain;
use super::logic::LogicView;
use super::problem::MipProblem;
use std::cell::{Cell, RefCell};
use std::collections::{HashMap, HashSet};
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
    /// 前の置き直しの記録 (成果を後から数える)
    static TRACK: RefCell<Option<Track>> = const { RefCell::new(None) };
    /// 確かめのサブ MIP の中 (入れ子にしない)
    static IN_CHECK: Cell<bool> = const { Cell::new(false) };
}

/// 節の鍵 (文字を並べたもの。値はビットで比べる)
type Key = Vec<(usize, bool, u64)>;

fn key(c: &[Lit]) -> Key {
    let mut k: Key = c.iter().map(|l| (l.0, l.1, l.2.to_bits())).collect();
    k.sort_unstable();
    k
}

/// 置き直したときの記録
struct Track {
    /// 手を入れた節 → 手を入れる前の使われ方 (探索の手間あたりの回数)
    touched: HashMap<Key, f64>,
    /// 置き直した溜めにあった節 (その後に学んだ節と分ける)
    known: HashSet<Key>,
    /// 置き直した時の手間
    t0: f64,
    /// もう成果として足した増え分
    credited: f64,
}

/// 診断の通算 (全部のスレッド): [呼び出し, 回した呼び出し, 消えた節, 縮んだ節, 縮んだ文字, 長さ 1 になった節, 長さ 2 になった節,
/// vivify した節, 自己包摂で縮めた節, 確かめで矛盾が出なかった節, 確かめた節, 手間 (×1),
/// 手を入れた節が使われた回数の増え分 (成果), 学んだ節が使われた回数 (探索の成果),
/// サブ MIP の検算: 実行不能 (正しい), 誤り, 決められない]
static DIAG: [AtomicU64; 17] = [const { AtomicU64::new(0) }; 17];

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

/// この呼び出しの予算 (手間)。`search_ticks` は前の呼び出しから後の探索の手間、`e_s` は探索の効率 (使われた回数 / 手間)
fn budget(search_ticks: f64, e_s: f64) -> f64 {
    if !(search_ticks > 0.0) {
        return 0.0;
    }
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

/// 前の置き直しからの成果を数える: 手を入れた節の使われた回数の増え分のうちまだ足していない分を通算に足し、探索の効率
/// (その後に学んだ節が使われた回数 / 置き直してからの手間) を返す。置き直していなければ、溜めの全部の節を学んだ節とする
fn credit(meta: &[(Vec<Lit>, u32, u32)], now: f64, search_ticks: f64) -> f64 {
    TRACK.with(|t| {
        let mut t = t.borrow_mut();
        let (span, mut g_search, mut g_simp) = match t.as_ref() {
            Some(tr) => (now - tr.t0, 0.0, 0.0),
            None => (search_ticks, 0.0, 0.0),
        };
        for (c, u, _) in meta {
            let u = f64::from(*u);
            match t.as_ref() {
                Some(tr) => {
                    let k = key(c);
                    if let Some(&rate) = tr.touched.get(&k) {
                        g_simp += (u - rate * span).max(0.0);
                    } else if !tr.known.contains(&k) {
                        g_search += u;
                    }
                }
                None => g_search += u,
            }
        }
        if let Some(tr) = t.as_mut() {
            let add = g_simp - tr.credited;
            if add > 0.0 {
                SIMP_GAIN.with(|c| c.set(c.get() + add));
                DIAG[12].fetch_add(add as u64, Ordering::Relaxed);
                tr.credited = g_simp;
            }
        }
        DIAG[13].fetch_add(g_search as u64, Ordering::Relaxed);
        if span > 0.0 { g_search / span } else { 0.0 }
    })
}

/// 探索役の溜め `pool` を簡単にして置き直す。`d` は探索役の写しで、始め (`base`) まで戻してあること。
/// 探索の手間は、このスレッドの前の呼び出しの終わりからの手間。成果の物差しは節が使われた回数 ([`credit`])。
/// 予算が 0 なら何もしない (`None`)。`d` は `base` に戻して返す (伝播は呼ぶ側が流し直す)
pub(crate) fn run(p: &MipProblem, d: &mut Domain, pool: &mut LitConflictPool, mut logic: Option<&mut LogicView>, base: usize) -> Option<Out> {
    if IN_CHECK.with(|c| c.get()) {
        return None;
    }
    DIAG[0].fetch_add(1, Ordering::Relaxed);
    let now = crate::ticks::total();
    let last = LAST_END.with(|c| c.get());
    let search_ticks = if last.is_finite() { now - last } else { now };
    let meta = pool.live_meta();
    let e_s = credit(&meta, now, search_ticks);
    // 手を入れる前の使われ方を測る間 (前の置き直しから、またはこのスレッドの前の呼び出しから)
    let span_before = TRACK.with(|t| t.borrow().as_ref().map(|tr| now - tr.t0)).unwrap_or(search_ticks);
    let b = budget(search_ticks, e_s);
    LAST_END.with(|c| c.set(now));
    if !(b > 0.0) || !(has('s') || has('v')) {
        return None;
    }
    let t0 = now;
    let end = t0 + b;
    DIAG[1].fetch_add(1, Ordering::Relaxed);
    let mut out = Out::default();
    // 節 (文字は列・向き・値で並べる), 使われた回数, LBD, 生きているか
    let mut cl: Vec<(Vec<Lit>, u32, u32, bool)> = meta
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
    // 他の節を包摂して消した節 (成果を数える。手を入れた節に入れる)
    let mut subsumer = vec![false; n0];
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
                        subsumer[a] = true;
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
                let v = submip_check(p, c, &orig);
                DIAG[14 + v as usize].fetch_add(1, Ordering::Relaxed);
                if diag_on() {
                    eprintln!("CLSIMP: check failed ({src}), sub-MIP {}: {c:?} from {before:?}", ["valid", "WRONG", "unknown"][v as usize]);
                }
            }
            cp.add(c, false);
            let _ = (src, before);
        }
        undo(p, d, base);
    }
    if out.removed > 0 || out.shrunk > 0 {
        *pool = pool.rebuilt(p.n, &newc);
        // 手を入れた節 (縮めた節・他を包摂した節) と、手を入れる前の使われ方を覚える
        let rate = |u: u32| if span_before > 0.0 { f64::from(u) / span_before } else { 0.0 };
        let touched: HashMap<Key, f64> = cl.iter().enumerate().filter(|(i, c)| c.3 && (changed[*i] || subsumer[*i])).map(|(_, c)| (key(&c.0), rate(c.1))).collect();
        let known: HashSet<Key> = newc.iter().map(|c| key(&c.0)).collect();
        TRACK.with(|t| *t.borrow_mut() = Some(Track { touched, known, t0: crate::ticks::total(), credited: 0.0 }));
    }
    out.ticks = crate::ticks::total() - t0;
    // 成果 (使われた回数の増え分) は後の呼び出しで足す ([`credit`])
    SIMP_TICKS.with(|c| c.set(c.get() + out.ticks));
    LAST_END.with(|c| c.set(crate::ticks::total()));
    DIAG[2].fetch_add(out.removed as u64, Ordering::Relaxed);
    DIAG[3].fetch_add(out.shrunk as u64, Ordering::Relaxed);
    DIAG[4].fetch_add(out.shrunk_lits as u64, Ordering::Relaxed);
    DIAG[11].fetch_add(out.ticks as u64, Ordering::Relaxed);
    if diag_on() {
        let g = |i: usize| DIAG[i].load(Ordering::Relaxed);
        eprintln!(
            "CLSIMP: {{\"calls\": {}, \"ran\": {}, \"removed\": {}, \"shrunk\": {}, \"shrunk_lits\": {}, \"units\": {}, \"pairs\": {}, \"vivified\": {}, \"ssr\": {}, \"check_fail\": {}, \"checked\": {}, \"ticks\": {}, \"clauses\": {}, \"budget\": {:.4e}, \"gain_simp\": {}, \"gain_search\": {}, \"submip\": [{}, {}, {}]}}",
            g(0), g(1), g(2), g(3), g(4), g(5), g(6), g(7), g(8), g(9), g(10), g(11), n0, b, g(12), g(13), g(14), g(15), g(16)
        );
    }
    Some(out)
}

/// 確かめの診断の別の検算 ([`run`] の確かめで矛盾が出なかった節): 節 `c` の文字を列の境界として入れ、`orig` の節を行として足した問題を
/// サブ MIP で解く (時間の上限 30 秒)。
/// - 文字がどれも 0-1 列の節は、成り立つ文字の数 <= 長さ − 1 の行にする。
/// - それ以外の節は、文字ごとに 0-1 の印 z を足し (z = 0 なら文字は偽: x <= v の否定を x >= v + δ、x >= v の否定を x <= v − δ。
///   δ は整数列で 1、連続列で 1e-6。境界の幅を大きな係数に使う)、印の和 <= 長さ − 1 にする。境界が無限の列の文字があれば足さない。
///
/// 0 = 実行不能 (節は行と溜めの節から出る)、1 = 誤り (出た点が `orig` の節をどれも満たす)、2 = 決められない
fn submip_check(p: &MipProblem, c: &[Lit], orig: &[(Vec<Lit>, u32)]) -> u8 {
    let (mut lo, mut up) = (p.col_lo.clone(), p.col_up.clone());
    for &(j, u, v) in c {
        if u {
            up[j] = up[j].min(v);
        } else {
            lo[j] = lo[j].max(v);
        }
        if lo[j] > up[j] {
            return 0;
        }
    }
    let bin = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0;
    let (mut rows, mut rlo, mut rup) = (p.rows.clone(), p.row_lo.clone(), p.row_up.clone());
    let (mut cost, mut is_int) = (p.cost.clone(), p.is_int.clone());
    for (oc, _) in orig {
        if oc.is_empty() {
            continue;
        }
        if oc.iter().all(|l| bin(l.0)) {
            // 文字 x <= 0 は 1 − x、x >= 1 は x が成り立つ印
            let mut r: Vec<(usize, f64)> = Vec::new();
            let mut k = 0.0;
            for &(j, u, v) in oc {
                match (u, v < 0.5) {
                    (true, true) => {
                        r.push((j, -1.0));
                        k += 1.0;
                    }
                    (false, false) => r.push((j, 1.0)),
                    // x <= 1・x >= 0 はいつも成り立つ
                    _ => k += 1.0,
                }
            }
            rows.push(r);
            rlo.push(f64::NEG_INFINITY);
            rup.push(oc.len() as f64 - 1.0 - k);
            continue;
        }
        if !oc.iter().all(|l| p.col_lo[l.0].is_finite() && p.col_up[l.0].is_finite()) {
            continue;
        }
        let mut sum: Vec<(usize, f64)> = Vec::new();
        for &(j, u, v) in oc {
            let z = lo.len();
            lo.push(0.0);
            up.push(1.0);
            cost.push(0.0);
            is_int.push(true);
            let dl = if p.is_int[j] { 1.0 } else { 1e-6 };
            if u {
                // z = 0 なら x >= v + δ: x + (v + δ − lo) z >= v + δ
                let w = v + dl;
                rows.push(vec![(j, 1.0), (z, w - p.col_lo[j])]);
                rlo.push(w);
                rup.push(f64::INFINITY);
            } else {
                // z = 0 なら x <= v − δ: x − (up − v + δ) z <= v − δ
                let w = v - dl;
                rows.push(vec![(j, 1.0), (z, -(p.col_up[j] - w))]);
                rlo.push(f64::NEG_INFINITY);
                rup.push(w);
            }
            sum.push((z, 1.0));
        }
        rows.push(sum);
        rlo.push(f64::NEG_INFINITY);
        rup.push(oc.len() as f64 - 1.0);
    }
    let n = p.n;
    let q = MipProblem::from_rows(lo, up, cost, p.offset, p.sense_sign, is_int, rows, rlo, rup);
    IN_CHECK.with(|f| f.set(true));
    let params = super::solver::MipParams::submip_base(30.0, u64::MAX, 0);
    let r = super::solve_problem(&q, params, true);
    IN_CHECK.with(|f| f.set(false));
    match (r.status, r.x) {
        (super::solver::MipStatus::Infeasible, _) => 0,
        (_, Some(x)) => {
            let x = &x[..n];
            let sat = |l: &Lit| if l.1 { x[l.0] <= l.2 + 1e-6 } else { x[l.0] >= l.2 - 1e-6 };
            // 節 (nogood) を満たす = 文字のどれかが成り立たない
            if orig.iter().all(|(oc, _)| !oc.iter().all(sat)) { 1 } else { 2 }
        }
        _ => 2,
    }
}
