//! 試作 `ENOMOTO_MIP_SYMCUT` (既定は切、`1` で使う。analysis/memtree_20261224 の 5.28 節): 再スタートで問題の行にして渡したカットのせいで、
//! orbital fixing の生成元が確かめ直し ([`super::sym_of_reverify`]) で落ちるのを防ぐ。
//!
//! 理屈: 解いていた問題 P0 の「打ち切り値より良い実行可能解の集合」を F(P0) とする。生成元 g が F(P0) を自分に写すなら、カットの行を足し、
//! 推論で境界を締めた再スタートの問題 P でも F(P) = F(P0) なので g は F(P) を自分に写す (カットの行や境界が対称でなくてもよい)。
//! 前処理の後の問題 Q は、F(Q) = (F(P) ∩ Q の境界 ∩ 前処理が作った・変えた行) から消した列を除いたもの。よって次が全部成り立てば
//! g は F(Q) を自分に写す:
//! 1. Q の列の目的・境界・整数性が g で変わらない (支配・双対の固定で片側だけ締まった所はここで落ちる)
//! 2. P にそのままある行 (側が P と同じか緩い) 以外の、g が動かす列に触れる行 r について、g(r) も Q にある
//!    (推論だけの段 (クリーク行の拡張・PROPROW の書き換え) が作った行も、F(P) ∩ Q の境界の点で成り立つので疑わない。[`infer`]。ただし段の前の
//!    行が全部、P の行か既に信じた行のときだけ: 支配で足した行を元に広げた行まで信じると、片側だけの制限を見逃す)
//! 3. 前処理が消した・意味を変えた列 (後処理の段に出る列) を g が動かさない
//!
//! 根のノード (分枝なし) の orbital fixing は使っていてよい: 軌道の 1 列が F(P0) の全部の点で 0 なら、g で写した列も全部の点で 0 なので、
//! 軌道をまとめた固定は推論だけで F(P0) を変えない (GLOBALFIX の `a` がこれを大域に入れても同じ)。
//!
//! カットや締めが対称性を崩す推論に頼っていれば F(P) = F(P0) が言えない。そこで、外側の求解がまだ一度も木に入っていない再スタートで、オービトープも lex の行もなく、
//! (一度でもあれば、以後ずっと。[`taint`]) 生成元が P0 で確かめられている (か、前の再スタートでこの確かめを通った) ときだけ使う ([`trusted`])。
use super::problem::MipProblem;
use super::symmetry::row_hash;
use crate::fixhash::{HashMap, HashSet};
use crate::presolve::PostsolveStep;
use std::cell::RefCell;

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_SYMCUT").is_some_and(|v| !matches!(v, "" | "0" | "off"))
}

thread_local! {
    /// 次の再スタートで使ってよい生成元と、列の数
    static ARMED: RefCell<Option<(usize, Vec<Vec<usize>>)>> = const { RefCell::new(None) };
    /// 前の再スタートでこの確かめを通った生成元 (今の問題の行では普通の確かめを通らない)
    static PASSED: RefCell<Vec<Vec<usize>>> = const { RefCell::new(Vec::new()) };
    /// 外側の求解の始めから一度でも木に入ったか。段ごとのノード数だけでは足りない: 木からの再スタートの次の段はノード 0 で始まるが、
    /// 木の軌道固定に頼った固定・節・カットを引き継いでいるかもしれない (Eug の指摘)
    static TREE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 点を全部調べて確かめる行の長さの上限
const ENUM_MAX: usize = 12;

type Row = (Vec<(usize, f64)>, f64, f64);

thread_local! {
    /// 推論だけの段の記録: (段の前の行, 段が作った・変えた行)
    static STAGES: RefCell<Vec<(Vec<Row>, Vec<Row>)>> = const { RefCell::new(Vec::new()) };
}

/// 推論だけの段 `f` (整数解の集合を変えない) を回し、行の変わり方を控える。次の [`holds`] を待っているとき以外は `f` を回すだけ
pub(crate) fn infer<R>(p: MipProblem, f: impl FnOnce(MipProblem) -> (MipProblem, R)) -> (MipProblem, R) {
    let Some(before) = snapshot(&p) else { return f(p) };
    let (q, r) = f(p);
    record(before, &q);
    (q, r)
}

/// [`infer`] の、問題をその場で書き換える形
pub(crate) fn infer_mut<R>(p: &mut MipProblem, f: impl FnOnce(&mut MipProblem) -> R) -> R {
    let before = snapshot(p);
    let r = f(p);
    if let Some(b) = before {
        record(b, p);
    }
    r
}

fn rows_of(p: &MipProblem) -> Vec<Row> {
    (0..p.m).map(|i| (p.rows[i].clone(), p.row_lo[i], p.row_up[i])).collect()
}

fn snapshot(p: &MipProblem) -> Option<Vec<Row>> {
    let armed = ARMED.with(|a| a.borrow().as_ref().is_some_and(|a| a.0 == p.n)) && super::heuristics::SUBMIP_DEPTH.with(|d| d.get()) == 0;
    armed.then(|| rows_of(p))
}

fn record(before: Vec<Row>, q: &MipProblem) {
    let h = |r: &Row| row_hash(r.1, r.2, &mut r.0.clone());
    let old: HashSet<u64> = before.iter().map(h).collect();
    let new: Vec<Row> = rows_of(q).into_iter().filter(|r| !old.contains(&h(r))).collect();
    if !new.is_empty() {
        STAGES.with(|s| s.borrow_mut().push((before, new)));
    }
}

/// 診断 (値に `d`): 疑う行と、同じ列を持つ P の行・その段の信じ方を出す
fn diag() -> bool {
    env_str!("ENOMOTO_MIP_SYMCUT").is_some_and(|v| v.contains('d'))
}

/// 控えを空にする (外側の最初の求解の始めと終わり)
pub(crate) fn reset() {
    ARMED.with(|a| *a.borrow_mut() = None);
    PASSED.with(|a| a.borrow_mut().clear());
    TREE.with(|t| t.set(false));
    STAGES.with(|s| s.borrow_mut().clear());
}

/// 対称性の扱いを変える試作の札 (前提を崩しうるので、入っているときは使わない)
fn other_sym_flags() -> bool {
    let set = |v: Option<&str>| v.is_some_and(|v| !matches!(v, "" | "0" | "off"));
    set(env_str!("ENOMOTO_MIP_SYMDYN")) || set(env_str!("ENOMOTO_MIP_LCGSYM")) || set(env_str!("ENOMOTO_MIP_SUBB_SYM")) || set(env_str!("ENOMOTO_MIP_ORBITOPE_REASON"))
        // 強分枝の下の子で軌道をまとめて 0 にする: 「下が空」から出る x_j = 1 は、軌道の代表を選んだ片側だけの固定
        || env_str!("ENOMOTO_MIP_SB_OF").is_some()
}

/// 対称性の選び (オービトープ・lex の行・色の組の固定) を外側の求解で使った。以後この求解では使わない: 後でオービトープが消えても、
/// それに頼った固定・節・カットを引き継いでいるかもしれない (GLOBALFIX の `a` は根のノードの固定を印なしで大域に入れる)
pub(crate) fn taint() {
    if super::heuristics::SUBMIP_DEPTH.with(|d| d.get()) == 0 {
        TREE.with(|t| t.set(true));
    }
}

/// 値に `t` (試作): 木に入った後の再スタートでも使う。木の軌道固定は衝突の解析で葉 (それ以上遡らない締め) になるので、節は軌道固定の締めを
/// リテラルに含み、代表の選びに頼らず F(P0) の全部の点で成り立つ。開いたノードの箱の和からの締め (`tighten_by_open_nodes`) は
/// 生成元があると動かない。試作 `ENOMOTO_MIP_TC` の `g` は開いたノードから締めるので、入っていれば使わない
fn tree_ok() -> bool {
    let has = |v: Option<&str>, c: char| v.is_some_and(|v| v.contains(c));
    (has(env_str!("ENOMOTO_MIP_SYMCUT"), 't') || has(env_str!("ENOMOTO_MIP_SYMFIXW"), 't')) && !has(env_str!("ENOMOTO_MIP_TC"), 'g')
}

/// 検査用 (`ENOMOTO_MIP_SYMCUT_DUMP=接頭辞`): 解いていた問題 `p`・渡す問題 `q`・使った生成元を書き出す。打ち切り値より良い `p` の解が
/// `q` に全部残っているかを外で確かめる (analysis/memtree_20261224/symcut/fchk.py)
pub(crate) fn dump(p: &MipProblem, q: &MipProblem, k: usize, nodes: u64, cut: f64) {
    let Some(f) = env_str!("ENOMOTO_MIP_SYMCUT_DUMP") else { return };
    let gens = super::SYM_OF_GENS.with(|t| t.borrow().as_ref().map(|g| (**g).clone())).unwrap_or_default();
    super::dump_mps(p, &format!("{f}_{k}_p.mps"));
    super::dump_mps(q, &format!("{f}_{k}_q.mps"));
    let _ = std::fs::write(format!("{f}_{k}.txt"), format!("{nodes} {cut:.17e} {}\n{gens:?}\n", p.offset));
}

/// 解いていた問題 `p` の F(P0) を自分に写すと言える生成元。`root` は木に入る前か。使えない場合 (モジュールの説明) は空
fn trusted(p: &MipProblem, root: bool) -> Vec<Vec<usize>> {
    TREE.with(|t| t.set(t.get() || !(root || tree_ok())));
    let some = |t: &'static std::thread::LocalKey<RefCell<Option<std::rc::Rc<Vec<Vec<usize>>>>>>| t.with(|t| t.borrow().clone()).filter(|g| !g.is_empty());
    let orb = super::ORBITOPES.with(|t| t.borrow().as_ref().is_some_and(|o| !o.is_empty()));
    if orb || some(&super::SYM_LEX_GENS).is_some() || super::clrsym::applied() {
        TREE.with(|t| t.set(true));
    }
    let Some(gens) = some(&super::SYM_OF_GENS) else { return Vec::new() };
    if TREE.with(|t| t.get()) || other_sym_flags() {
        return Vec::new();
    }
    PASSED.with(|q| {
        let q = q.borrow();
        gens.iter().filter(|g| q.contains(g) || !super::symmetry::verify_generators(p, std::slice::from_ref(g)).is_empty()).cloned().collect()
    })
}

/// 再スタートの直前に呼ぶ。`p` は解いていた問題、`root` は木に入る前か
pub(crate) fn arm(p: &MipProblem, root: bool) {
    ARMED.with(|a| *a.borrow_mut() = None);
    STAGES.with(|s| s.borrow_mut().clear());
    let ok = trusted(p, root);
    if on() && !ok.is_empty() {
        ARMED.with(|a| *a.borrow_mut() = Some((p.n, ok)));
    }
}

/// 試作 `ENOMOTO_MIP_SYMFIXW` (既定は切、`1` で使う): 再スタートの問題の境界の締めを、対称性の軌道で広げる
pub(crate) fn widen_on() -> bool {
    env_str!("ENOMOTO_MIP_SYMFIXW").is_some_and(|v| !matches!(v, "" | "0" | "off"))
}

/// [`widen_on`]: 再スタートの問題 `q` の境界のうち、解いていた問題 `p` より締まったものを、使ってよい生成元の軌道で閉じるまで広げる。
///
/// 理屈: 木に入る前の大域の締めは推論だけから出ているので、F(P0) の全部の点で成り立つ。g が F(P0) を自分に写すなら、g で写した締めも全部の点で
/// 成り立つ。片側だけを選ぶ締め (オービトープなど) が混ざりうるときは [`trusted`] が空を返すので広げない。
/// 返りは (広げた境界の数, 新たに固定になった整数列の数, 使った生成元の数, 下限が上限を越えるので置かなかった数)
pub(crate) fn widen(p: &MipProblem, q: &mut MipProblem, root: bool) -> (usize, usize, usize, usize) {
    let gens = trusted(p, root);
    if gens.is_empty() || q.n != p.n || gens.iter().any(|g| g.len() != p.n) {
        return (0, 0, gens.len(), 0);
    }
    let (mut added, mut fixed, mut crossed) = (0, 0, 0);
    let mut queue: Vec<usize> = (0..p.n).filter(|&j| q.col_lo[j] > p.col_lo[j] || q.col_up[j] < p.col_up[j]).collect();
    // 締めは単調で、写した先の値は元の締めの値のどれかなので止まる
    while let Some(j) = queue.pop() {
        for g in &gens {
            let k = g[j];
            let (l, u) = (q.col_lo[k].max(q.col_lo[j]), q.col_up[k].min(q.col_up[j]));
            if k == j || (l == q.col_lo[k] && u == q.col_up[k]) {
                continue;
            }
            if l > u {
                crossed += 1;
                continue;
            }
            fixed += usize::from(q.is_int[k] && l == u && q.col_lo[k] < q.col_up[k]);
            q.col_lo[k] = l;
            q.col_up[k] = u;
            added += 1;
            queue.push(k);
        }
    }
    (added, fixed, gens.len(), crossed)
}

/// 再スタートの問題 `p` から固定の列を落とすとき ([`super::restart_drop_fixed`])、使ってよい生成元を詰めた番号に写す (`keep` は残す列、
/// `map` は元の番号から詰めた番号、落とす列は `usize::MAX`)。落とす列を落とす列に、同じ値で写す生成元だけを残す: F(P) を自分に写す g が
/// 固定の列どうしを同じ値で入れ替えるなら、残す列への制限も、落とした後の問題の F を自分に写す
pub(crate) fn drop_cols(lo: &[f64], up: &[f64], keep: &[usize], map: &[usize]) {
    if super::heuristics::SUBMIP_DEPTH.with(|d| d.get()) != 0 {
        return;
    }
    ARMED.with(|a| {
        let mut a = a.borrow_mut();
        let Some((n, ok)) = a.as_mut() else { return };
        if *n != map.len() || ok.iter().any(|g| g.len() != map.len()) {
            *a = None;
            return;
        }
        *ok = ok
            .iter()
            .filter(|g| g.iter().enumerate().all(|(j, &k)| (map[j] == usize::MAX) == (map[k] == usize::MAX) && (map[j] != usize::MAX || (lo[j], up[j]) == (lo[k], up[k]))))
            .map(|g| keep.iter().map(|&j| map[g[j]]).collect())
            .collect();
        *n = keep.len();
    });
}

/// 行を比べる鍵: 固定の列を除いて (`fixed` が値を返す列)、いちばん小さい番号の係数を 1 にした係数の並び。返りは (鍵, 下側, 上側)
fn key(row: &[(usize, f64)], lo: f64, up: f64, fixed: impl Fn(usize) -> Option<f64>) -> Option<(Vec<(u32, i64)>, f64, f64)> {
    let mut c = 0.0;
    let mut r: Vec<(usize, f64)> = Vec::with_capacity(row.len());
    for &(j, a) in row {
        match fixed(j) {
            Some(v) => c += a * v,
            None => r.push((j, a)),
        }
    }
    r.sort_unstable_by_key(|t| t.0);
    let s = r.first()?.1;
    let q: Option<Vec<(u32, i64)>> = r
        .iter()
        .map(|&(j, a)| {
            let v = a / s * 1e9;
            (v.abs() < 9e18).then(|| (j as u32, v.round() as i64))
        })
        .collect();
    let (l, u) = ((lo - c) / s, (up - c) / s);
    Some(if s > 0.0 { (q?, l, u) } else { (q?, u, l) })
}

/// 前処理の後の問題 `q` で使い続けてよい生成元の印 (`gens` の順)。`p` は前処理に渡した再スタートの問題、`d` は列の尺度 (空なら 1)、
/// `post` は後処理の段。使えないときは `None`。返りの 2 つ目は疑う行の数と落ちた理由の内訳
pub(crate) fn holds(p: &MipProblem, q: &MipProblem, post: &[PostsolveStep], d: &[f64], gens: &[Vec<usize>]) -> Option<(Vec<bool>, String)> {
    let (n, ok) = ARMED.with(|a| a.borrow_mut().take())?;
    if n != p.n || q.n != n || gens.iter().any(|g| g.len() != n) {
        return None;
    }
    let ok: Vec<bool> = gens.iter().map(|g| ok.contains(g)).collect();
    let mut gone = vec![false; n];
    for s in post {
        for j in s.cols() {
            gone[j] = true;
        }
    }
    // 消した列の境界は仮の値なので、固定とはみなさない (消した列を含む行は Q の行とは合わない)
    let fixed = |j: usize| (!gone[j] && q.col_lo[j] == q.col_up[j]).then_some(q.col_lo[j]);
    let sc = |j: usize| d.get(j).copied().unwrap_or(1.0);
    // P の行。同じ係数の行は、いちばんきつい側を持つ
    let mut known: HashMap<Vec<(u32, i64)>, (f64, f64)> = HashMap::default();
    let add = |known: &mut HashMap<Vec<(u32, i64)>, (f64, f64)>, row: &[(usize, f64)], lo: f64, up: f64, scaled: bool| {
        let r: Vec<(usize, f64)> = row.iter().map(|&(j, a)| (j, if scaled { a } else { a * sc(j) })).collect();
        if let Some((k, l, u)) = key(&r, lo, up, fixed) {
            let e = known.entry(k).or_insert((f64::NEG_INFINITY, f64::INFINITY));
            *e = (e.0.max(l), e.1.min(u));
        }
    };
    let tol = |b: f64| 1e-9 * (1.0 + b.abs());
    // 0-1 列だけの短い行は、同じ列を持つ P の行を全部満たす 0-1 の点がこの行も満たすかを、点を全部調べて確かめる
    // (固定で短くなった行の係数を前処理が締めると、P の行とは形が合わないが、集合は変わっていない)
    let bin = |j: usize| q.is_int[j] && !gone[j] && q.col_lo[j] == 0.0 && q.col_up[j] == 1.0;
    let implied = |known: &HashMap<Vec<(u32, i64)>, (f64, f64)>, k: &[(u32, i64)], l: f64, u: f64| -> bool {
        if k.len() > ENUM_MAX || !k.iter().all(|t| bin(t.0 as usize)) {
            return false;
        }
        let same: Vec<_> = known.iter().filter(|(kk, _)| kk.len() == k.len() && kk.iter().zip(k).all(|(x, y)| x.0 == y.0)).collect();
        !same.is_empty()
            && (0u32..1 << k.len()).all(|m| {
                let act = |c: &[(u32, i64)]| c.iter().enumerate().filter(|&(i, _)| m >> i & 1 == 1).map(|(_, t)| t.1 as f64 * 1e-9).sum::<f64>();
                let slack = |b: f64| 1e-6 * (1.0 + b.abs());
                let v = act(k);
                (v >= l - slack(l) || l == f64::NEG_INFINITY) && (v <= u + slack(u) || u == f64::INFINITY)
                    || same.iter().any(|(kk, &(kl, ku))| {
                        let w = act(kk);
                        kl.is_finite() && w < kl - slack(kl) || ku.is_finite() && w > ku + slack(ku)
                    })
            })
    };
    let is_known = |known: &HashMap<Vec<(u32, i64)>, (f64, f64)>, row: &[(usize, f64)], lo: f64, up: f64| match key(row, lo, up, fixed) {
        None => true, // 自由な列のない行は境界の確かめで足りる
        Some((k, l, u)) => {
            known.get(&k).is_some_and(|&(kl, ku)| (l == f64::NEG_INFINITY || l <= kl + tol(l)) && (u == f64::INFINITY || u >= ku - tol(u))) || implied(known, &k, l, u)
        }
    };
    for i in 0..p.m {
        add(&mut known, &p.rows[i], p.row_lo[i], p.row_up[i], false);
        // 消した列を含む行は、その列の項を P の境界での範囲に置き換えて緩めた形も成り立つ (和 + 余りの列 = 1 → 和 <= 1)
        if p.rows[i].iter().any(|&(j, _)| gone[j]) {
            let (mut lo, mut up) = (0.0f64, 0.0f64);
            for &(j, a) in p.rows[i].iter().filter(|t| gone[t.0]) {
                let (x, y) = (a * p.col_lo[j], a * p.col_up[j]);
                lo += x.min(y);
                up += x.max(y);
            }
            let rest: Vec<(usize, f64)> = p.rows[i].iter().copied().filter(|t| !gone[t.0]).collect();
            if !lo.is_nan() && !up.is_nan() {
                add(&mut known, &rest, p.row_lo[i] - up, p.row_up[i] - lo, false);
            }
        }
    }
    // 推論だけの段の行 (列の尺度が 1 でなければ、段がどちらの尺度で動いたか分からないので使わない)
    let stages = STAGES.with(|s| std::mem::take(&mut *s.borrow_mut()));
    if d.iter().all(|&v| v == 1.0) {
        for (before, new) in &stages {
            if diag() {
                let bad: Vec<&Row> = before.iter().filter(|(r, l, u)| !is_known(&known, r, *l, *u)).collect();
                eprintln!("SYMCUT_D: stage: {} rows before, {} unknown, {} new", before.len(), bad.len(), new.len());
                for r in bad.iter().take(4) {
                    eprintln!("SYMCUT_D:   unknown before: {:?}", key(&r.0, r.1, r.2, fixed));
                }
            }
            if before.iter().all(|(r, l, u)| is_known(&known, r, *l, *u)) {
                for (r, l, u) in new {
                    add(&mut known, r, *l, *u, true);
                }
            }
        }
    }
    let mut tmp: Vec<(usize, f64)> = Vec::new();
    let mut all: HashSet<u64> = HashSet::default();
    let mut sus: Vec<usize> = Vec::new();
    for i in 0..q.m {
        tmp.clear();
        tmp.extend_from_slice(&q.rows[i]);
        all.insert(row_hash(q.row_lo[i], q.row_up[i], &mut tmp));
        if !is_known(&known, &q.rows[i], q.row_lo[i], q.row_up[i]) {
            sus.push(i);
            if diag() && sus.len() <= 16 {
                let k = key(&q.rows[i], q.row_lo[i], q.row_up[i], fixed);
                eprintln!("SYMCUT_D: suspect row {i}: {k:?}");
                if let Some((k, _, _)) = k {
                    let cols: HashSet<u32> = k.iter().map(|t| t.0).collect();
                    let near = known.iter().map(|(kk, b)| (kk.iter().filter(|t| cols.contains(&t.0)).count() * 2, kk, b)).max_by_key(|t| (t.0 * 1000) / (t.1.len() + cols.len()));
                    if let Some((c, kk, b)) = near {
                        eprintln!("SYMCUT_D:   nearest ({} of {} columns shared): {kk:?} {b:?}", c / 2, cols.len());
                    }
                }
            }
        }
    }
    // 0 = 残せる、1 = 解いていた問題で確かめられない、2 = 消した列を動かす、3 = 列の目的・境界・整数性、4 = 疑う行
    let why = |g: &Vec<usize>, o: bool| -> usize {
        let moved = || (0..n).filter(|&j| g[j] != j);
        if !o {
            1
        } else if moved().any(|j| gone[j]) {
            2
        } else if moved().any(|j| {
            let k = g[j];
            q.cost[j] != q.cost[k] || q.col_lo[j] != q.col_lo[k] || q.col_up[j] != q.col_up[k] || q.is_int[j] != q.is_int[k]
        }) {
            3
        } else if sus.iter().any(|&i| {
            q.rows[i].iter().any(|&(j, _)| g[j] != j) && {
                let mut r: Vec<(usize, f64)> = q.rows[i].iter().map(|&(j, a)| (g[j], a)).collect();
                !all.contains(&row_hash(q.row_lo[i], q.row_up[i], &mut r))
            }
        }) {
            4
        } else {
            0
        }
    };
    let w: Vec<usize> = gens.iter().zip(&ok).map(|(g, &o)| why(g, o)).collect();
    let c = |k: usize| w.iter().filter(|&&x| x == k).count();
    let note = format!("{} rows made by the presolve; dropped by the parent {}, eliminated columns {}, columns {}, rows {}", sus.len(), c(1), c(2), c(3), c(4));
    Some((w.iter().map(|&x| x == 0).collect(), note))
}

/// この確かめで残した生成元を、次の再スタートのために覚える
pub(crate) fn note(gens: Vec<Vec<usize>>) {
    PASSED.with(|q| *q.borrow_mut() = gens);
}

#[cfg(test)]
mod tests {
    use super::*;

    fn prob(up: Vec<f64>, rows: Vec<(Vec<(usize, f64)>, f64)>) -> MipProblem {
        let n = up.len();
        let (r, b): (Vec<_>, Vec<_>) = rows.into_iter().unzip();
        MipProblem::from_rows(vec![0.0; n], up, vec![-1.0; n], 0.0, 1.0, vec![true; n], r, vec![f64::NEG_INFINITY; b.len()], b)
    }

    fn check(p: &MipProblem, q: &MipProblem, post: &[PostsolveStep]) -> bool {
        ARMED.with(|a| *a.borrow_mut() = Some((p.n, vec![vec![1, 0, 2]])));
        holds(p, q, post, &[], &[vec![1, 0, 2]]).unwrap().0[0]
    }

    #[test]
    fn carried_cuts_do_not_drop_a_generator() {
        let base = (vec![(0, 2.0), (1, 2.0), (2, 3.0)], 4.0);
        let cut = (vec![(0, 1.0), (2, 1.0)], 1.0);
        let p = prob(vec![1.0; 3], vec![base.clone(), cut.clone()]);
        // 片側だけのカットは P にそのままあるので構わない。比例した行・緩めた行も同じ
        assert!(super::super::symmetry::verify_generators(&p, &[vec![1, 0, 2]]).is_empty());
        assert!(check(&p, &p, &[]));
        assert!(check(&p, &prob(vec![1.0; 3], vec![base.clone(), (vec![(0, 2.0), (2, 2.0)], 3.0)]), &[]));
        // 元の行がカットに支配されて消えても、集合は同じ
        assert!(check(&p, &prob(vec![1.0; 3], vec![cut.clone()]), &[]));
        // 前処理が作った片側だけの行・きつくした行・片側だけの固定は落とす
        assert!(!check(&p, &prob(vec![1.0; 3], vec![base.clone(), (vec![(0, 1.0), (1, -1.0)], 0.0)]), &[]));
        assert!(!check(&p, &prob(vec![1.0; 3], vec![base.clone(), (cut.0.clone(), 0.0)]), &[]));
        assert!(!check(&p, &prob(vec![0.0, 1.0, 1.0], vec![base.clone(), cut.clone()]), &[]));
        // 前処理が作った対称な行の組は構わない
        let pair = vec![(vec![(0, 1.0), (2, -1.0)], 0.0), (vec![(1, 1.0), (2, -1.0)], 0.0)];
        assert!(check(&p, &prob(vec![1.0; 3], [vec![base.clone(), cut], pair].concat()), &[]));
    }

    /// 推論だけの段の行は疑わない。ただし段の前に支配で足したような知らない行があれば、その段は信じない
    #[test]
    fn inference_stages_are_trusted_only_from_known_rows() {
        let (base, cut) = ((vec![(0, 2.0), (1, 2.0), (2, 3.0)], 4.0), (vec![(0, 1.0), (2, 1.0)], 1.0));
        let p = prob(vec![1.0; 3], vec![base.clone(), cut.clone()]);
        let wide = (vec![(0, 1.0), (1, 2.0), (2, 1.0)], 2.0);
        let run = |from: MipProblem| {
            ARMED.with(|a| *a.borrow_mut() = Some((3, vec![vec![1, 0, 2]])));
            let (q, _) = infer(from, |_| (prob(vec![1.0; 3], vec![base.clone(), wide.clone()]), ()));
            holds(&p, &q, &[], &[], &[vec![1, 0, 2]]).unwrap().0[0]
        };
        assert!(run(prob(vec![1.0; 3], vec![base.clone(), cut.clone()])));
        assert!(!run(prob(vec![1.0; 3], vec![base.clone(), cut.clone(), (vec![(0, 1.0), (1, -1.0)], 0.0)])));
        reset();
    }

    /// 余りの列を消した行 (x0 + x1' + s = 1 → x0 + x1' <= 1) は認める。緩めた範囲よりきつい行は認めない
    #[test]
    fn rows_that_lost_an_eliminated_column_are_known() {
        let inf = f64::NEG_INFINITY;
        let p = MipProblem::from_rows(vec![0.0; 5], vec![1.0; 5], vec![-1.0; 5], 0.0, 1.0, vec![true; 5], vec![vec![(0, 1.0), (2, 1.0), (4, 1.0)]], vec![1.0], vec![1.0]);
        let post = [PostsolveStep::ParallelCol(crate::presolve::parallelcols::Substitution { var: 4, kept: 4, s: 1.0, var_lb: 0.0, var_ub: 1.0, kept_lb: 0.0 })];
        let run = |b: f64| {
            ARMED.with(|a| *a.borrow_mut() = Some((5, vec![vec![1, 0, 2, 3, 4]])));
            let q = MipProblem::from_rows(vec![0.0; 5], vec![1.0, 1.0, 1.0, 1.0, 0.0], vec![-1.0; 5], 0.0, 1.0, vec![true; 5], vec![vec![(0, 1.0), (2, 1.0)]], vec![inf], vec![b]);
            holds(&p, &q, &post, &[], &[vec![1, 0, 2, 3, 4]]).unwrap().0[0]
        };
        assert!(run(1.0));
        assert!(!run(0.0));
        reset();
    }

    /// 固定で短くなった行を締めた形 (5 x0 + 4 x1 + 3 x2 <= 6 → x0 + x1 + x2 <= 1) は、点を全部調べて認める。導けない行は認めない
    #[test]
    fn short_rows_are_proved_by_enumeration() {
        let cut = (vec![(0, 5.0), (2, 4.0), (3, 3.0)], 6.0);
        let p = prob(vec![1.0; 4], vec![cut]);
        let run = |r: (Vec<(usize, f64)>, f64)| {
            ARMED.with(|a| *a.borrow_mut() = Some((4, vec![vec![1, 0, 2, 3]])));
            holds(&p, &prob(vec![1.0; 4], vec![r]), &[], &[], &[vec![1, 0, 2, 3]]).unwrap().0[0]
        };
        assert!(run((vec![(0, 1.0), (2, 1.0), (3, 1.0)], 1.0)));
        assert!(!run((vec![(0, 1.0), (2, 1.0), (3, 1.0)], 0.0)));
        assert!(!run((vec![(0, 1.0), (2, 1.0)], 0.0)));
        assert!(!run((vec![(0, 2.0), (2, 1.0), (3, 1.0)], 1.0)));
        reset();
    }

    /// 片側だけの固定を軌道で閉じるまで広げる。木に入った後は広げない
    #[test]
    fn root_fixings_are_widened_along_the_orbits() {
        reset();
        let p = prob(vec![1.0; 4], vec![(vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 2.0)], 2.0)]);
        super::super::SYM_OF_GENS.with(|t| *t.borrow_mut() = Some(std::rc::Rc::new(vec![vec![1, 2, 0, 3]])));
        let start = prob(vec![0.0, 1.0, 1.0, 1.0], vec![]);
        let mut q = start.clone();
        assert_eq!(widen(&p, &mut q, true), (2, 2, 1, 0));
        assert_eq!(q.col_up, [0.0, 0.0, 0.0, 1.0]);
        let mut q = start.clone();
        assert_eq!(widen(&p, &mut q, false).0, 0);
        assert_eq!(widen(&p, &mut q, true).0, 0);
        assert_eq!(q.col_up, start.col_up);
        super::super::SYM_OF_GENS.with(|t| *t.borrow_mut() = None);
        reset();
    }

    /// 一度木に入ったら、その後の段がノード 0 でも使わない
    #[test]
    fn not_armed_after_the_tree() {
        reset();
        TREE.with(|t| assert!(!t.get()));
        let p = prob(vec![1.0; 2], vec![(vec![(0, 1.0), (1, 1.0)], 1.0)]);
        arm(&p, false);
        arm(&p, true);
        TREE.with(|t| assert!(t.get()));
        reset();
        TREE.with(|t| assert!(!t.get()));
    }

    /// オービトープを一度使ったら、それが消えて生成元が今の行で確かめられても使わない
    #[test]
    fn not_armed_after_an_orbitope_is_gone() {
        reset();
        taint();
        let p = prob(vec![1.0; 2], vec![(vec![(0, 1.0), (1, 1.0)], 1.0)]);
        crate::mip::SYM_OF_GENS.with(|t| *t.borrow_mut() = Some(std::rc::Rc::new(vec![vec![1, 0]])));
        arm(&p, true);
        crate::mip::SYM_OF_GENS.with(|t| *t.borrow_mut() = None);
        ARMED.with(|a| assert!(a.borrow().is_none()));
        TREE.with(|t| assert!(t.get()));
        reset();
    }

    /// 固定の列を落としても、固定の列どうしを同じ値で入れ替える生成元は残る。自由な列に写す・値の違う固定に写すものは外す
    #[test]
    fn dropped_columns_are_renumbered() {
        let max = usize::MAX;
        let gens = vec![vec![1, 0, 3, 2, 4], vec![1, 0, 2, 4, 3], vec![2, 1, 0, 3, 4]];
        ARMED.with(|a| *a.borrow_mut() = Some((5, gens)));
        // 列 2・3 は 0 に、列 4 は 1 に固定
        drop_cols(&[0.0, 0.0, 0.0, 0.0, 1.0], &[1.0, 1.0, 0.0, 0.0, 1.0], &[0, 1], &[0, 1, max, max, max]);
        ARMED.with(|a| assert_eq!(*a.borrow(), Some((2, vec![vec![1, 0]]))));
        let p = prob(vec![1.0; 2], vec![(vec![(0, 2.0), (1, 2.0)], 3.0), (vec![(0, 1.0)], 1.0)]);
        assert!(holds(&p, &p, &[], &[], &[vec![1, 0]]).unwrap().0[0]);
        reset();
    }

    #[test]
    fn eliminated_columns_drop_the_generator() {
        use crate::presolve::parallelcols::Substitution;
        let p = prob(vec![1.0; 3], vec![(vec![(0, 2.0), (1, 2.0), (2, 3.0)], 4.0)]);
        let post = [PostsolveStep::ParallelCol(Substitution { var: 2, kept: 0, s: 1.0, var_lb: 0.0, var_ub: 1.0, kept_lb: 0.0 })];
        assert!(check(&p, &p, &[]));
        assert!(!check(&p, &p, &post));
    }
}
