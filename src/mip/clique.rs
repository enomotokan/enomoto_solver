//! clique カット: 2 値列の衝突グラフ (両方を 1 にすると (否定を含む) 行を必ず破る組) を元の行から作り、LP 解で
//! 重みの和が 1 を超える clique を貪欲に探して `clique の中で 1 になれるのは高々 1 つ` のカットにする。
//! 文字 (literal) は `2j` が `x_j`、`2j + 1` が `1 - x_j`。

use super::cuts::RawCut;
use crate::fixhash::HashSet;

/// 衝突グラフ (文字ごとに隣接する文字、昇順)。
pub struct CliqueGraph {
    adj: Vec<Vec<u32>>,
    /// 試作 `ENOMOTO_MIP_CLQROW` ([`clqrow_on`]): 上限 ([`MAX_ROW_EDGES`]) で辺にしなかった行のうち、行全体が clique
    /// (どの 2 文字も衝突する) のものの文字 (昇順)。辺の組の形では持てない長い集合分割の行 (nw04 は 81.6 億組) を行の形のまま持ち、分離だけで使う
    crows: Vec<Vec<u32>>,
    /// 文字ごとに、その文字を含む `crows` の番号 (昇順)。`ENOMOTO_MIP_CLQROW` でなければ空
    lit_crows: Vec<Vec<u32>>,
    /// `ENOMOTO_MIP_CLQTAB` (既定) ([`clqtab_on`]) で作ったか。行の衝突はすべてクリークの表 (`crows`、3 文字以上) と 2 文字の組 (`adj`) で持つ
    tab: bool,
    /// `tab` のとき、文字ごとの隣接を初めて聞かれたときに展開して取っておく ([`Self::neighbors`]、互換のため)
    exp: Vec<std::sync::OnceLock<Vec<u32>>>,
    /// `tab` のとき、`crows` のクリークごとに、旧来の 1 行の上限 ([`MAX_ROW_EDGES`]) の内側の行から来たか。
    /// [`Self::neighbors`] (互換の展開) はこのクリークだけを展開する (旧来のグラフより大きくしない。上限を越える行まで展開して取っておくと、
    /// 隣接を全部たどる使う側 (VBCLQ の pseudoobj など) で集合分割の問題 (nw04・square47・s100) のメモリが 13GB を越えた)
    ccompat: Vec<bool>,
}

/// `ENOMOTO_MIP_CLQTAB` (2026-12-21 に既定にした (利用者の承認)、analysis/clqtab_20261220/README.md。`=0`・`off` で前の形に戻す。
/// 下調べは analysis/cliquetable_20261220): 衝突グラフを HiGHS の `HighsCliqueTable` と同じ
/// 行ごとのクリークの表で持つ。行の片側ごとに重みを大きい順に並べ、先頭の「どの 2 つも衝突する」部分を 1 つのクリーク、
/// 残りの文字ごとに「その文字 + 衝突する先頭の部分」をクリークにする (`extractCliques` と同じ)。1 行の上限
/// ([`MAX_ROW_EDGES`]) は使わず、行の衝突を落とさない。隣接の問い合わせ ([`CliqueGraph::adjacent`]) は 2 文字の組か共通のクリーク、
/// 隣接の並び ([`CliqueGraph::neighbors`]) は互換のため文字ごとに展開する (旧来の上限の内側の行から来たクリークだけ)。
/// 既定化の根拠: 答えの食い違い・crash 0 (fuzz 一式 1T・4T、check_default、600 秒の解く測定)、作る時間は長いクリーク行の多い問題で
/// ほぼ消え (nursesched 5.2 → 0.12 秒)、P58 の 600 秒・種 1 は 1T で解けた数 48 → 48・時間の比 1.000、4T で 53 → 53・0.966
pub fn clqtab_on() -> bool {
    env_def!("ENOMOTO_MIP_CLQTAB", "1").is_some()
}

/// 診断 `ENOMOTO_MIP_DIAG_CLQTAB_USE=<文字>` (付けなければ既定の動きと同じ。analysis/v031cmp_20261221/slowrest.md、HEAD5 2026-12-22):
/// `ENOMOTO_MIP_CLQTAB` の表を使い道ごとに入れ切りする。値に入っている文字の使い道だけ表で持ち、ほかは前の形 (1 行の上限つきの辺) で作る。
/// - `a`: 前処理のクリーク行の拡張 (`extend_clique_rows`)
/// - `b`: それ以外で作るグラフ (前処理の最後の表 `PreStruct::clique`・プロービング・VB01・支配など、分離の元のグラフもこれ)
/// - `c`: 根のカットのクリーク拡張 (分離器の `extend_cuts_clique`)
/// - `d`: クリークのカットの分離など、分離器でグラフを使うほかの所
///
/// `c`・`d` で `b` と入り切りが違うときは、分離器が `b` のグラフと別に、その時の大域の境界・`conflict_edges` で作り直したグラフを使う
/// (`ENOMOTO_MIP_DEPDROP` の前の行で作る `b` のグラフと、使う行が少し違う)。CLQTAB が切なら何もしない
pub fn clqtab_use(c: char) -> bool {
    clqtab_on() && env_str!("ENOMOTO_MIP_DIAG_CLQTAB_USE").map_or(true, |v| v.contains(c))
}

/// 診断 `ENOMOTO_MIP_DIAG_CLQTAB_USE` が付いているか ([`clqtab_use`])
pub fn clqtab_use_diag() -> bool {
    env_str!("ENOMOTO_MIP_DIAG_CLQTAB_USE").is_some()
}

/// 試作 `ENOMOTO_MIP_CLQROW` (既定では使わない、analysis/cutrobust_20261124): 長い行の clique を行の形のまま持ち、clique カットの分離で
/// 「同じ長い行に入っている 2 文字は隣接」とみなす (nw04 は長い集合分割の行の衝突が全部落ちていて、clique のカットの候補が 0 本だった)
pub fn clqrow_on() -> bool {
    env_str!("ENOMOTO_MIP_CLQROW").is_some_and(|v| v != "0")
}

/// 1 行から作る辺の数の上限。
const MAX_ROW_EDGES: usize = 20_000;

/// `ENOMOTO_T_MIP_CLQ_MAX_ROW_EDGES` (試作、CLQPRB の続き): 行の上限を変える (既定は上の値。長い行の記憶の暴走止めを兼ねる: 外すと nw04 で 14 GB)。
/// 落ちている行の衝突を入れたときに根の LP・クリークのカットが変わるかを、クリーク表の持ち方を変える前に安く確かめる
fn max_row_edges() -> usize {
    tunable!("ENOMOTO_T_MIP_CLQ_MAX_ROW_EDGES", crate::noconst_pre::or(crate::noconst_pre::Np::ClqEdge, usize::MAX, MAX_ROW_EDGES), usize)
}

/// 診断 `ENOMOTO_MIP_DEBUG_CLQTAB_CHECK` ([`CliqueGraph::build_impl`]): クリーク `chk` の組 (短いクリークは全部、長いものは無作為に `pairs` 組) を、
/// 元の行から検算する。2 文字の両方が真 (文字 2j は x_j = 1、2j + 1 は x_j = 0) で、ほかの列を行の活動が最も小さくなる値に置いたとき、
/// 両方の文字の列を含むどれかの行のどちらかの側を破れば衝突。結果を `CLQTAB-CHECK` の行で標準エラーに出す (誤りは最初の 5 組を詳しく)
#[allow(clippy::too_many_arguments)]
fn check_cliques(n: usize, rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], lo: &[f64], up: &[f64], chk: &[(bool, Vec<u32>)], pairs: usize) {
    let mut col: Vec<Vec<(usize, f64)>> = vec![Vec::new(); n];
    for (i, r) in rows.iter().enumerate() {
        for &(j, a) in r {
            col[j].push((i, a));
        }
    }
    // 行 i の活動の最小 (符号 sg で `sg * row <= sg * 右辺` の形)。無限なら None
    let minact = |i: usize, sg: f64| -> Option<f64> {
        let mut m = 0.0;
        for &(j, a0) in &rows[i] {
            let a = sg * a0;
            let v = if a > 0.0 { a * lo[j] } else { a * up[j] };
            if !v.is_finite() {
                return None;
            }
            m += v;
        }
        Some(m)
    };
    let conflict = |u: u32, v: u32| -> bool {
        let (ju, jv) = ((u / 2) as usize, (v / 2) as usize);
        let (xu, xv) = (if u % 2 == 0 { 1.0 } else { 0.0 }, if v % 2 == 0 { 1.0 } else { 0.0 });
        for &(i, au) in &col[ju] {
            let Some(&(_, av)) = col[jv].iter().find(|t| t.0 == i) else { continue };
            for (sg, b) in [(1.0, row_up[i]), (-1.0, -row_lo[i])] {
                if !b.is_finite() {
                    continue;
                }
                let Some(m) = minact(i, sg) else { continue };
                let (a, c) = (sg * au, sg * av);
                let mu = if a > 0.0 { a * lo[ju] } else { a * up[ju] };
                let mv = if c > 0.0 { c * lo[jv] } else { c * up[jv] };
                let act = m - mu - mv + a * xu + c * xv;
                if act > b + 1e-9 * (1.0 + b.abs()) {
                    return true;
                }
            }
        }
        false
    };
    let mut rng = 0x2545f4914f6cdd1du64;
    let mut next = |m: usize| -> usize {
        rng ^= rng << 13;
        rng ^= rng >> 7;
        rng ^= rng << 17;
        (rng % m as u64) as usize
    };
    let (mut np, mut bad) = ([0usize; 2], [0usize; 2]);
    let mut shown = 0;
    for (compat, l) in chk {
        let k = l.len();
        let mut todo: Vec<(usize, usize)> = Vec::new();
        if k * (k - 1) / 2 <= pairs {
            for a in 0..k {
                for b in a + 1..k {
                    todo.push((a, b));
                }
            }
        } else {
            for _ in 0..pairs {
                let a = next(k);
                let b = next(k - 1);
                todo.push((a, if b >= a { b + 1 } else { b }));
            }
        }
        for (a, b) in todo {
            let (u, v) = (l[a], l[b]);
            if u / 2 == v / 2 {
                continue;
            }
            np[*compat as usize] += 1;
            if !conflict(u, v) {
                bad[*compat as usize] += 1;
                if shown < 5 {
                    shown += 1;
                    eprintln!("CLQTAB-CHECK bad pair {u} {v} in a clique of {k} literals (compat {compat})");
                }
            }
        }
    }
    eprintln!(
        "CLQTAB-CHECK cliques {} (over the row caps {}) pairs over-cap {} bad {} / within-cap {} bad {}",
        chk.len(),
        chk.iter().filter(|c| !c.0).count(),
        np[0],
        bad[0],
        np[1],
        bad[1]
    );
}

impl CliqueGraph {
    /// 列を詰めた問題の番号にする ([`super::finaldrop`])。落とした列の文字は外す (クリークの部分もクリーク)
    pub(crate) fn renumber(&self, c: &super::finaldrop::Cols) -> Self {
        let lit = |l: u32| Some(c.map[(l / 2) as usize]).filter(|&k| k != usize::MAX).map(|k| 2 * k as u32 + l % 2);
        let lits = |v: &[u32]| v.iter().filter_map(|&l| lit(l)).collect::<Vec<u32>>();
        let per_lit = |v: &[Vec<u32>]| -> Vec<Vec<u32>> { if v.is_empty() { Vec::new() } else { c.keep.iter().flat_map(|&j| [lits(&v[2 * j]), lits(&v[2 * j + 1])]).collect() } };
        let (mut crows, mut ccompat) = (Vec::new(), Vec::new());
        for (k, r) in self.crows.iter().enumerate() {
            let r = lits(r);
            if r.len() > 1 {
                crows.push(r);
                ccompat.extend(self.ccompat.get(k));
            }
        }
        let mut lit_crows = if self.lit_crows.is_empty() { Vec::new() } else { vec![Vec::new(); 2 * c.keep.len()] };
        if !lit_crows.is_empty() {
            for (k, r) in crows.iter().enumerate() {
                r.iter().for_each(|&l| lit_crows[l as usize].push(k as u32));
            }
        }
        let exp = if self.exp.is_empty() { Vec::new() } else { (0..2 * c.keep.len()).map(|_| std::sync::OnceLock::new()).collect() };
        CliqueGraph { adj: per_lit(&self.adj), crows, lit_crows, tab: self.tab, exp, ccompat }
    }

    /// 行 `row_lo <= sum a_j x_j <= row_up` から作る。`binary[j]` は 2 値列か、`lo`/`up` は列の境界 (大域的)。
    pub fn build(n: usize, rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], binary: &[bool], lo: &[f64], up: &[f64]) -> Self {
        Self::build_with(n, rows, row_lo, row_up, binary, lo, up, &[])
    }

    /// [`Self::build`] に、行以外から分かった衝突の組 (`extra`、文字の組) を加える。
    #[allow(clippy::too_many_arguments)]
    pub fn build_with(n: usize, rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], binary: &[bool], lo: &[f64], up: &[f64], extra: &[(u32, u32)]) -> Self {
        Self::build_with_stop(n, rows, row_lo, row_up, binary, lo, up, extra, &|| false).unwrap()
    }

    /// [`Self::build_with`] を、`stop` が真を返したら途中でやめる (`None`) 形で作る (`extra` の 65536 組ごと・行の 64 本ごとに見る)。
    #[allow(clippy::too_many_arguments)]
    pub fn build_with_stop(n: usize, rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], binary: &[bool], lo: &[f64], up: &[f64], extra: &[(u32, u32)], stop: &dyn Fn() -> bool) -> Option<Self> {
        Self::build_with_stop_rows(n, rows, row_lo, row_up, binary, lo, up, extra, stop, clqrow_on())
    }

    /// [`Self::build_with_stop`] で、上限で辺にしきれない行のうち行全体が clique の行を行の形 (`crows`) で持つか (`clqrow`) を
    /// 呼ぶ側が決める形。`ENOMOTO_MIP_CLQEXT_ROWS` (既定) (クリーク行の拡張) が `ENOMOTO_MIP_CLQROW` と別に使う
    #[allow(clippy::too_many_arguments)]
    pub fn build_with_stop_rows(n: usize, rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], binary: &[bool], lo: &[f64], up: &[f64], extra: &[(u32, u32)], stop: &dyn Fn() -> bool, clqrow: bool) -> Option<Self> {
        Self::build_impl(n, rows, row_lo, row_up, binary, lo, up, extra, stop, clqrow, clqtab_use('b'))
    }

    /// [`Self::build_with_stop_rows`] で、クリークの表で持つか (`tab`) も呼ぶ側が決める形 (診断 [`clqtab_use`] の使い道ごとの入り切り)
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn build_with_stop_rows_tab(n: usize, rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], binary: &[bool], lo: &[f64], up: &[f64], extra: &[(u32, u32)], stop: &dyn Fn() -> bool, clqrow: bool, tab: bool) -> Option<Self> {
        Self::build_impl(n, rows, row_lo, row_up, binary, lo, up, extra, stop, clqrow, tab)
    }

    /// [`Self::build_with_stop_rows`] で、クリークの表で持つか (`tab`、`ENOMOTO_MIP_CLQTAB`) を呼ぶ側が決める形 (確かめの単体テスト用)
    #[allow(clippy::too_many_arguments)]
    fn build_impl(n: usize, rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], binary: &[bool], lo: &[f64], up: &[f64], extra: &[(u32, u32)], stop: &dyn Fn() -> bool, clqrow: bool, tab: bool) -> Option<Self> {
        let _fc = super::pretime::fine("clq_build");
        // `ENOMOTO_MIP_EFFFIX` の `c`: 隣接を Vec に積み、最後に並べ替えて重複を除く (出力は昇順・重複なしで、HashSet の形と同じ)。
        // 確かめ (`ENOMOTO_MIP_EFFFIX_CHECK`) では両方に積んで比べる
        let fast = super::efffix('c');
        let check = fast && super::efffix_check();
        let mut adj: Vec<HashSet<u32>> = if !fast || check { vec![HashSet::default(); 2 * n] } else { Vec::new() };
        let mut adjv: Vec<Vec<u32>> = if fast { vec![Vec::new(); 2 * n] } else { Vec::new() };
        let mut ins = |a: u32, b: u32| {
            if fast {
                adjv[a as usize].push(b);
                adjv[b as usize].push(a);
            }
            if !fast || check {
                adj[a as usize].insert(b);
                adj[b as usize].insert(a);
            }
        };
        let mut crows: Vec<Vec<u32>> = Vec::new();
        // `ENOMOTO_MIP_CLQTAB`: 文字の並びをクリークとして持つ (同じ列の文字は 1 つだけ残す。3 文字以上は表、2 文字は組)
        let mut ccompat: Vec<bool> = Vec::new();
        // 診断 `ENOMOTO_MIP_DEBUG_CLQTAB_CHECK=<組の数>` ([`check_cliques`]): 表のクリークを無作為に (上限を越える行から 2000 本、内側から 200 本)
        // 取っておき、作った後に元の行から組ごとに衝突を検算する (クリークの取り出しと別の書き方で)
        let chk_pairs: usize = if tab { env_str!("ENOMOTO_MIP_DEBUG_CLQTAB_CHECK").and_then(|v| v.parse().ok()).unwrap_or(0) } else { 0 };
        let mut chk: Vec<(bool, Vec<u32>)> = Vec::new();
        let (mut chk_seen, mut chk_rng) = ([0u64; 2], 0x9e3779b97f4a7c15u64);
        let mut chk_take = |compat: bool, l: &Vec<u32>, chk: &mut Vec<(bool, Vec<u32>)>| {
            let cap = if compat { 200 } else { 2000 };
            let ci = compat as usize;
            chk_seen[ci] += 1;
            let have: Vec<usize> = chk.iter().enumerate().filter(|(_, c)| c.0 == compat).map(|(i, _)| i).collect();
            if have.len() < cap {
                chk.push((compat, l.clone()));
            } else {
                chk_rng ^= chk_rng << 13;
                chk_rng ^= chk_rng >> 7;
                chk_rng ^= chk_rng << 17;
                let r = (chk_rng % chk_seen[ci]) as usize;
                if r < cap {
                    chk[have[r]] = (compat, l.clone());
                }
            }
        };
        fn push_clique(l: &mut Vec<u32>, compat: bool, crows: &mut Vec<Vec<u32>>, ccompat: &mut Vec<bool>, ins: &mut dyn FnMut(u32, u32)) {
            l.sort_unstable();
            l.dedup_by(|a, b| *a / 2 == *b / 2);
            match l.len() {
                0 | 1 => {}
                2 => ins(l[0], l[1]),
                _ => {
                    crows.push(std::mem::take(l));
                    ccompat.push(compat);
                }
            }
        }
        for (k, &(a, b)) in extra.iter().enumerate() {
            if k % 65536 == 0 && stop() {
                return None;
            }
            let (ja, jb) = ((a / 2) as usize, (b / 2) as usize);
            if ja == jb || ja >= n || jb >= n || !binary[ja] || !binary[jb] || lo[ja] == up[ja] || lo[jb] == up[jb] {
                continue;
            }
            ins(a, b);
        }
        for (i, r) in rows.iter().enumerate() {
            if i % 64 == 0 && stop() {
                return None;
            }
            // 前処理の途中で作るとき、桁落ちした行は誤差の分だけ辺を緩めて読む ([`crate::presolve::rowerr::logic`])
            let err = crate::presolve::rowerr::logic(r);
            // `sum a x <= b` の形 (>= は符号を反転) ごとに
            for (sign, b) in [(1.0, row_up[i] + err), (-1.0, err - row_lo[i])] {
                if !b.is_finite() {
                    continue;
                }
                let mut minact = 0.0;
                let mut lits: Vec<(f64, u32)> = Vec::new(); // (文字を真にしたときの増分, 文字)
                let mut ok = true;
                for &(j, a0) in r {
                    let a = sign * a0;
                    let m = if a > 0.0 { a * lo[j] } else { a * up[j] };
                    // `ENOMOTO_MIP_HUGEACT` ([`super::domain::act_fin`]): 絶対値が 1e15 を越える寄与は無限と同じ (和に入れると桁落ちで誤った衝突の組を作りうる)
                    if !super::domain::act_fin(m) {
                        ok = false;
                        break;
                    }
                    minact += m;
                    if binary[j] && lo[j] < up[j] {
                        if a > 0.0 {
                            lits.push((a, 2 * j as u32));
                        } else if a < 0.0 {
                            lits.push((-a, 2 * j as u32 + 1));
                        }
                    }
                }
                if !ok || lits.len() < 2 {
                    continue;
                }
                let slack = b - minact;
                let tol = 1e-9 * (1.0 + b.abs());
                lits.sort_by(|a, b| b.0.total_cmp(&a.0));
                // 増分の大きい順: 先頭 2 つでも行を破らなければ組はない
                if lits[0].0 + lits[1].0 <= slack + tol {
                    continue;
                }
                let k = lits.len();
                if tab {
                    crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::CLQ_ROW_EDGES, (k * (k - 1) / 2) as f64, max_row_edges() as f64 + 0.5);
                    let compat = k * (k - 1) / 2 <= max_row_edges();
                    // 先頭の「どの 2 つも衝突する」部分 (増分の大きい順なので、末尾の 2 つが衝突すれば全部の組が衝突する)
                    let mut c = 2;
                    while c < k && lits[c].0 + lits[c - 1].0 > slack + tol {
                        c += 1;
                    }
                    let mut l: Vec<u32> = lits[..c].iter().map(|t| t.1).collect();
                    if chk_pairs > 0 {
                        chk_take(compat, &l, &mut chk);
                    }
                    push_clique(&mut l, compat, &mut crows, &mut ccompat, &mut ins);
                    // 残りの文字 v ごとに、v と衝突する先頭の部分 (増分の大きい順の前から、c を越えない) と v のクリーク
                    for t in &lits[c..] {
                        let p = lits[..c].partition_point(|u| u.0 + t.0 > slack + tol);
                        if p == 0 {
                            break;
                        }
                        let mut l: Vec<u32> = lits[..p].iter().map(|u| u.1).collect();
                        l.push(t.1);
                        if chk_pairs > 0 {
                            chk_take(compat, &l, &mut chk);
                        }
                        push_clique(&mut l, compat, &mut crows, &mut ccompat, &mut ins);
                    }
                    continue;
                }
                // 上限で辺にしきれない行: `ENOMOTO_MIP_CLQROW` なら、行全体が clique (増分の小さい 2 つでも行を破る) のときだけ行の形で持つ
                let whole = lits[k - 1].0 + lits[k - 2].0 > slack + tol;
                let capped = k * (k - 1) / 2 > max_row_edges();
                if capped && whole && clqrow {
                    let mut l: Vec<u32> = lits.iter().map(|t| t.1).collect();
                    l.sort_unstable();
                    l.dedup_by(|a, b| *a / 2 == *b / 2);
                    crows.push(l);
                    continue;
                }
                let mut edges = 0usize;
                'outer: for u in 0..lits.len() {
                    for v in (u + 1)..lits.len() {
                        if lits[u].0 + lits[v].0 <= slack + tol {
                            break;
                        }
                        if lits[u].1 / 2 == lits[v].1 / 2 {
                            continue;
                        }
                        ins(lits[u].1, lits[v].1);
                        edges += 1;
                        if edges >= max_row_edges() {
                            break 'outer;
                        }
                    }
                }
            }
        }
        let old = |adj: Vec<HashSet<u32>>| -> Vec<Vec<u32>> {
            adj.into_iter()
                .map(|s| {
                    let mut v: Vec<u32> = s.into_iter().collect();
                    v.sort_unstable();
                    v
                })
                .collect()
        };
        let adj = if fast {
            for v in adjv.iter_mut() {
                v.sort_unstable();
                v.dedup();
            }
            if check {
                let o = old(adj);
                super::efffix_report('c', o == adjv, &|| format!("clique graph: {} vs {} edges", o.iter().map(|v| v.len()).sum::<usize>(), adjv.iter().map(|v| v.len()).sum::<usize>()));
            }
            adjv
        } else {
            old(adj)
        };
        let mut lit_crows: Vec<Vec<u32>> = if crows.is_empty() { Vec::new() } else { vec![Vec::new(); 2 * n] };
        for (r, l) in crows.iter().enumerate() {
            for &u in l {
                lit_crows[u as usize].push(r as u32);
            }
        }
        if chk_pairs > 0 {
            check_cliques(n, rows, row_lo, row_up, lo, up, &chk, chk_pairs);
        }
        let exp = if tab { (0..adj.len()).map(|_| std::sync::OnceLock::new()).collect() } else { Vec::new() };
        Some(CliqueGraph { adj, crows, lit_crows, tab, exp, ccompat })
    }

    /// 診断 (CLQPRB の続き、クリーク表の持ち方の数え上げ): [`Self::build_with`] の行の上限 ([`MAX_ROW_EDGES`]) で
    /// 落ちる行と組の数。(辺の上限に当たる行, 上限を超えて落ちる組の数, 行から出る組の総数)。
    /// 組の数は重みを並べて 2 本の指で数える (行の中の重複・同じ列の組も数えるので上限の目安)
    pub fn row_cap_stats(rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], binary: &[bool], lo: &[f64], up: &[f64]) -> [u64; 3] {
        let mut st = [0u64; 3];
        for (i, r) in rows.iter().enumerate() {
            for (sign, b) in [(1.0, row_up[i]), (-1.0, -row_lo[i])] {
                if !b.is_finite() {
                    continue;
                }
                let mut minact = 0.0;
                let mut w: Vec<f64> = Vec::new();
                let mut ok = true;
                for &(j, a0) in r {
                    let a = sign * a0;
                    let m = if a > 0.0 { a * lo[j] } else { a * up[j] };
                    // `ENOMOTO_MIP_HUGEACT` ([`super::domain::act_fin`]): 絶対値が 1e15 を越える寄与は無限と同じ (和に入れると桁落ちで誤った衝突の組を作りうる)
                    if !super::domain::act_fin(m) {
                        ok = false;
                        break;
                    }
                    minact += m;
                    if binary[j] && lo[j] < up[j] && a != 0.0 {
                        w.push(a.abs());
                    }
                }
                if !ok || w.len() < 2 {
                    continue;
                }
                let slack = b - minact;
                let tol = 1e-9 * (1.0 + b.abs());
                w.sort_by(|a, b| b.total_cmp(a));
                // 重みの和が slack を超える組の数 (降順の w で、u ごとに v > u のうち w_u + w_v > slack の数)
                let mut pairs = 0u64;
                let mut hi = w.len();
                for u in 0..w.len() {
                    while hi > u + 1 && w[u] + w[hi - 1] <= slack + tol {
                        hi -= 1;
                    }
                    if hi <= u + 1 {
                        break;
                    }
                    pairs += (hi - u - 1) as u64;
                }
                st[2] += pairs;
                if pairs > MAX_ROW_EDGES as u64 {
                    st[0] += 1;
                    st[1] += pairs - MAX_ROW_EDGES as u64;
                }
            }
        }
        st
    }

    /// 診断 `ENOMOTO_MIP_DEBUG_CLQEXTTAB` (analysis/cliquetable_20261220、求解は変えない): 行の片側ごとの衝突の組を、クリーク表
    /// (HiGHS の `HighsCliqueTable` の形、行から作るクリークを文字の並びのまま持つ) にしたときの大きさと、今の 1 行の上限
    /// ([`MAX_ROW_EDGES`]、tunable を含む) に当たる行を数える。クリーク表の大きさは、重みの大きい順の先頭の
    /// 「どの 2 つも衝突する」部分 C を 1 つのクリークに、C の外の文字 v ごとに「v + C のうち v と衝突する先頭の部分」を 1 つのクリークにした
    /// ときの文字の総数 (閾値のグラフの分け方。行から出る組はどれもどれかのクリークに入る)。
    /// 返す値: JSON の中身 (中かっこなし)
    pub(crate) fn table_census(rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], binary: &[bool], lo: &[f64], up: &[f64]) -> String {
        let me = max_row_edges() as u64;
        let (mut sides, mut pairs_total, mut tab_lits, mut tab_cliques) = (0u64, 0u64, 0u64, 0u64);
        let (mut whole, mut whole_lits) = (0u64, 0u64);
        let (mut cap_edges, mut cap_whole, mut cap_pairs_whole, mut cap_lost_partial) = (0u64, 0u64, 0u64, 0u64);
        let mut cap_lens: Vec<usize> = Vec::new();
        for (i, r) in rows.iter().enumerate() {
            for (sign, b) in [(1.0, row_up[i]), (-1.0, -row_lo[i])] {
                if !b.is_finite() {
                    continue;
                }
                let mut minact = 0.0;
                let mut w: Vec<f64> = Vec::new();
                let mut ok = true;
                for &(j, a0) in r {
                    let a = sign * a0;
                    let m = if a > 0.0 { a * lo[j] } else { a * up[j] };
                    if !super::domain::act_fin(m) {
                        ok = false;
                        break;
                    }
                    minact += m;
                    if binary[j] && lo[j] < up[j] && a != 0.0 {
                        w.push(a.abs());
                    }
                }
                if !ok || w.len() < 2 {
                    continue;
                }
                let slack = b - minact;
                let tol = 1e-9 * (1.0 + b.abs());
                w.sort_by(|a, b| b.total_cmp(a));
                if w[0] + w[1] <= slack + tol {
                    continue;
                }
                let k = w.len();
                // 先頭の「どの 2 つも衝突する」部分の長さ c (w[c-2] + w[c-1] > slack の最大の c)
                let mut c = 2;
                while c < k && w[c - 1] + w[c] > slack + tol {
                    c += 1;
                }
                // C の外の文字 v ごとに、C のうち v と衝突する先頭の長さ p_v (v が後ろほど短い)
                let (mut pairs, mut tl, mut tc) = ((c * (c - 1) / 2) as u64, c as u64, 1u64);
                let mut p = c;
                for &wv in &w[c..] {
                    while p > 0 && w[p - 1] + wv <= slack + tol {
                        p -= 1;
                    }
                    if p == 0 {
                        break;
                    }
                    pairs += p as u64;
                    tl += p as u64 + 1;
                    tc += 1;
                }
                sides += 1;
                pairs_total += pairs;
                tab_lits += tl;
                tab_cliques += tc;
                let is_whole = c == k;
                if is_whole {
                    whole += 1;
                    whole_lits += k as u64;
                }
                if pairs > me {
                    cap_edges += 1;
                    cap_lens.push(k);
                    if is_whole {
                        cap_whole += 1;
                        cap_pairs_whole += pairs;
                    } else {
                        // 今の作り方で入る組は、辺の上限まで
                        cap_lost_partial += pairs - me;
                    }
                }
            }
        }
        cap_lens.sort_unstable_by(|a, b| b.cmp(a));
        let top: Vec<String> = cap_lens.iter().take(8).map(|l| l.to_string()).collect();
        format!(
            "\"sides\":{sides},\"row_pairs\":{pairs_total},\"tab_lits\":{tab_lits},\"tab_cliques\":{tab_cliques},\"whole\":{whole},\"whole_lits\":{whole_lits},\"cap_edges\":{cap_edges},\"cap_whole\":{cap_whole},\"cap_pairs_whole\":{cap_pairs_whole},\"cap_lost_partial\":{cap_lost_partial},\"cap_len_sum\":{},\"cap_len_top\":[{}]",
            cap_lens.iter().sum::<usize>(),
            top.join(",")
        )
    }

    /// 診断 `ENOMOTO_MIP_DEBUG_CLQEXTTAB` (HEAD5 の追加の (5)): 衝突グラフの「双子」の数え上げ。隣接が 1 つ以上ある文字を、
    /// (a) 閉じた隣 (自分 + 隣の文字 + 自分を含む長い行 `crows` の番号) が同じもの (互いに衝突し、外との衝突の相手が同じ。同じクリークの中の
    /// 入れ替えのきく文字)、(b) 開いた隣 (隣の文字 + 長い行の番号) が同じもの (互いには衝突せず、相手が同じ) に分ける。
    /// 同じかどうかはハッシュ (64 ビット) で比べる (衝突は無視できるとみる)。返す値: JSON の中身 (中かっこなし)
    pub(crate) fn twin_census(&self) -> String {
        use crate::fixhash::HashMap;
        use std::hash::{Hash, Hasher};
        let hash = |u: u32, closed: bool| -> u64 {
            let mut h = std::collections::hash_map::DefaultHasher::new();
            let a = &self.adj[u as usize];
            if closed {
                // 自分を並びの位置に入れる (昇順を保つ)
                // (slice の hash は長さも混ぜるので、要素を 1 つずつ入れる)
                let k = a.partition_point(|&x| x < u);
                for &x in &a[..k] {
                    x.hash(&mut h);
                }
                u.hash(&mut h);
                for &x in &a[k..] {
                    x.hash(&mut h);
                }
            } else {
                for &x in a {
                    x.hash(&mut h);
                }
            }
            if !self.lit_crows.is_empty() {
                u32::MAX.hash(&mut h);
                for &x in &self.lit_crows[u as usize] {
                    x.hash(&mut h);
                }
            }
            h.finish()
        };
        let mut out = String::new();
        for (name, closed) in [("twin_c", true), ("twin_o", false)] {
            let mut groups: HashMap<u64, u32> = HashMap::default();
            for u in 0..self.adj.len() as u32 {
                let deg = self.adj[u as usize].len() + if self.lit_crows.is_empty() { 0 } else { self.lit_crows[u as usize].len() };
                if deg == 0 {
                    continue;
                }
                *groups.entry(hash(u, closed)).or_insert(0) += 1;
            }
            let mut sizes: Vec<u32> = groups.values().copied().filter(|&c| c >= 2).collect();
            sizes.sort_unstable_by(|a, b| b.cmp(a));
            let lits: u64 = sizes.iter().map(|&c| c as u64).sum();
            let top: Vec<String> = sizes.iter().take(5).map(|c| c.to_string()).collect();
            out.push_str(&format!("\"{name}_groups\":{},\"{name}_lits\":{lits},\"{name}_top\":[{}],", sizes.len(), top.join(",")));
        }
        out.pop();
        out
    }

    /// 隣の表 (`adj`) の要素の数の和 (`ENOMOTO_MIP_TICKFILL` の `p` の数)
    pub(crate) fn adj_lits(&self) -> usize {
        self.adj.iter().map(|a| a.len()).sum()
    }

    /// 行の形で持つ長い行 (`crows`) の文字の数の和 (診断の表示用)
    pub(crate) fn long_rows_lits(&self) -> usize {
        self.crows.iter().map(|r| r.len()).sum()
    }

    /// 辺の数。`ENOMOTO_MIP_CLQTAB` では 2 文字の組とクリークの表の組の数の和 (クリークどうしの重なりも数えるので上からの見積もり)
    pub fn num_edges(&self) -> usize {
        let pairs = self.adj.iter().map(|a| a.len()).sum::<usize>() / 2;
        if self.tab {
            pairs + self.crows.iter().map(|r| r.len() * (r.len() - 1) / 2).sum::<usize>()
        } else {
            pairs
        }
    }

    /// このグラフに衝突の組 `extra` (文字の組) を足したグラフ (`ENOMOTO_MIP_CLQROW` の長い行はそのまま持つ)。
    pub fn with_extra(&self, extra: &[(u32, u32)]) -> Self {
        let mut adj = self.adj.clone();
        for &(a, b) in extra {
            if a / 2 == b / 2 || a as usize >= adj.len() || b as usize >= adj.len() {
                continue;
            }
            adj[a as usize].push(b);
            adj[b as usize].push(a);
        }
        for a in adj.iter_mut() {
            a.sort_unstable();
            a.dedup();
        }
        let exp = if self.tab { (0..adj.len()).map(|_| std::sync::OnceLock::new()).collect() } else { Vec::new() };
        CliqueGraph { adj, crows: self.crows.clone(), lit_crows: self.lit_crows.clone(), tab: self.tab, exp, ccompat: self.ccompat.clone() }
    }

    /// 文字 `u` を含む表のクリークの番号
    pub fn cliques_of(&self, u: u32) -> &[u32] {
        self.lit_crows.get(u as usize).map_or(&[], |v| v.as_slice())
    }

    /// 表のクリーク `c` の文字 (昇順)
    pub fn clique(&self, c: u32) -> &[u32] {
        &self.crows[c as usize]
    }

    /// 文字の数 (2 × 列の数)。
    pub fn num_lits(&self) -> usize {
        self.adj.len()
    }

    /// 文字 `u` に隣接する文字 (昇順)。`ENOMOTO_MIP_CLQTAB` では 2 文字の組と、旧来の 1 行の上限の内側の行から来たクリーク (`ccompat`) を
    /// 展開したもの (初めて聞かれたときに作って取っておく)。上限を越える行の衝突は [`Self::adjacent`]・[`Self::neighbors_rows`] だけで見える
    pub fn neighbors(&self, u: u32) -> &[u32] {
        if self.tab {
            return self.exp[u as usize].get_or_init(|| self.expand(u, true));
        }
        &self.adj[u as usize]
    }

    /// 2 文字の組 (`adj`) で隣接か。`ENOMOTO_MIP_CLQTAB` では共通のクリークも見る ([`Self::adjacent_rows`])
    pub fn adjacent(&self, u: u32, v: u32) -> bool {
        if self.tab {
            return self.adjacent_rows(u, v);
        }
        self.adj[u as usize].binary_search(&v).is_ok()
    }

    /// [`Self::adjacent`] に、`ENOMOTO_MIP_CLQROW` の長い行 (`crows`) を共有する組も含めたもの (分離と、`ENOMOTO_MIP_CLQEXT_ROWS` (既定) の拡張で使う)
    pub(crate) fn adjacent_rows(&self, u: u32, v: u32) -> bool {
        if self.adj[u as usize].binary_search(&v).is_ok() {
            return true;
        }
        self.adjacent_crows(u, v)
    }

    /// [`Self::adjacent_rows`] の長い行 (`crows`) を共有するかの部分
    fn adjacent_crows(&self, u: u32, v: u32) -> bool {
        if self.lit_crows.is_empty() || u / 2 == v / 2 {
            return false;
        }
        let (a, b) = (&self.lit_crows[u as usize], &self.lit_crows[v as usize]);
        // 短い方を走り、長い方を二分探索 (クリークの表では 1 文字が数千のクリークに入ることがある)
        let (a, b) = if a.len() <= b.len() { (a, b) } else { (b, a) };
        if a.is_empty() {
            return false;
        }
        if b.len() > 16 * a.len() {
            return a.iter().any(|r| b.binary_search(r).is_ok());
        }
        let (mut i, mut k) = (0, 0);
        while i < a.len() && k < b.len() {
            match a[i].cmp(&b[k]) {
                std::cmp::Ordering::Equal => return true,
                std::cmp::Ordering::Less => i += 1,
                std::cmp::Ordering::Greater => k += 1,
            }
        }
        false
    }

    /// 昇順の `cands` のうち、`u` と隣接する ([`Self::adjacent_rows`] が真の) ものだけを順を保って残す。1 つずつ [`Self::adjacent_rows`] を
    /// 当てたのと同じ結果で、2 文字の組の隣接 (`adj[u]`) が `cands` に比べて長すぎなければ二分探索でなく並びを合わせて走る
    /// (クリーク行の拡張で、候補ごとの二分探索のキャッシュの外れが ns1760995 の拡張 49 秒の 8 割だった。analysis/dynparam_20261223/prebreak2.md)
    pub(crate) fn retain_adjacent_rows(&self, u: u32, cands: &mut Vec<u32>, mk: &mut CrowMark) {
        self.retain_adjacent_rows_from(u, cands, 0, |_| true, mk);
    }

    /// [`Self::retain_adjacent_rows`] を `cands[from..]` だけに当て (前の `from` 個はそのまま)、`keep` が偽のものも落とす。
    /// 長い行 (`crows`) を共有するかは、`u` の長い行に印を付けて (`mk`)、候補の長い行に印があるかで見る ([`Self::adjacent_crows`] と同じ判定)
    pub(crate) fn retain_adjacent_rows_from(&self, u: u32, cands: &mut Vec<u32>, from: usize, keep: impl Fn(u32) -> bool, mk: &mut CrowMark) {
        let a = &self.adj[u as usize];
        let merge = a.len() <= 8 * (cands.len() - from);
        // `ENOMOTO_MIP_TICKFILL` の `p` の数 ([`CrowMark::work`]): 見る候補の数と、突き合わせなら隣の表の長さ、二分探索なら候補ごとの段数
        let nc = (cands.len() - from) as u64;
        mk.work += nc + if merge { a.len() as u64 } else { nc * (usize::BITS - a.len().leading_zeros()) as u64 };
        let ur: &[u32] = if self.lit_crows.is_empty() { &[] } else { &self.lit_crows[u as usize] };
        if !ur.is_empty() {
            mk.mark(self.crows.len(), ur);
        }
        let crow_hit = |c: u32| !ur.is_empty() && u / 2 != c / 2 && self.lit_crows[c as usize].iter().any(|&r| mk.has(r));
        let (mut k, mut w) = (0, from);
        for r in from..cands.len() {
            let c = cands[r];
            if !keep(c) {
                continue;
            }
            let hit = if merge {
                while k < a.len() && a[k] < c {
                    k += 1;
                }
                (k < a.len() && a[k] == c) || crow_hit(c)
            } else {
                a.binary_search(&c).is_ok() || crow_hit(c)
            };
            if hit {
                cands[w] = c;
                w += 1;
            }
        }
        cands.truncate(w);
    }

    /// 文字 `u` に隣接する文字 (昇順、重複なし)。辺のほかに、`u` を含む長い行 (`crows`) の文字も含める (同じ列の文字は除く)
    pub(crate) fn neighbors_rows(&self, u: u32) -> Vec<u32> {
        self.expand(u, false)
    }

    /// 2 文字の組と、`u` を含む `crows` の文字 (`compat_only` なら `ccompat` のクリークだけ)
    fn expand(&self, u: u32, compat_only: bool) -> Vec<u32> {
        let mut v: Vec<u32> = self.adj[u as usize].clone();
        if !self.lit_crows.is_empty() {
            for &r in &self.lit_crows[u as usize] {
                if compat_only && !self.ccompat[r as usize] {
                    continue;
                }
                v.extend(self.crows[r as usize].iter().copied().filter(|&w| w / 2 != u / 2));
            }
            v.sort_unstable();
            v.dedup();
        }
        v
    }

    /// 文字 `u` の隣接の数の上からの見積もり (辺の数 + `u` を含む長い行の文字の数の和)。拡張の起点の選びに使う
    pub(crate) fn degree_rows(&self, u: u32) -> usize {
        self.adj[u as usize].len() + if self.lit_crows.is_empty() { 0 } else { self.lit_crows[u as usize].iter().map(|&r| self.crows[r as usize].len()).sum() }
    }

    /// `ENOMOTO_MIP_CLQROW` の長い行の数 (診断の表示用)
    pub fn num_long_rows(&self) -> usize {
        self.crows.len()
    }

    /// LP 解 `x` で破れる clique カットを最大 `max_cuts` 本探す。
    pub fn separate(&self, x: &[f64], max_cuts: usize) -> Vec<RawCut> {
        self.separate_from(x, max_cuts, 500)
    }

    /// 表のクリーク・文字 `u` の 2 文字の組の相手・文字 `u` を含む表のクリークの番号 (診断 [`super::clqstr`] 用)
    pub(crate) fn long_rows(&self) -> &[Vec<u32>] {
        &self.crows
    }
    pub(crate) fn pairs_of(&self, u: u32) -> &[u32] {
        &self.adj[u as usize]
    }
    pub(crate) fn rows_of(&self, u: u32) -> &[u32] {
        if self.lit_crows.is_empty() { &[] } else { &self.lit_crows[u as usize] }
    }

    /// [`Self::separate`] の本体。始点の文字の数の上限 `max_starts` を変えられる (診断 [`super::clqstr`] は上限なしでも呼ぶ)
    pub(crate) fn separate_from(&self, x: &[f64], max_cuts: usize, max_starts: usize) -> Vec<RawCut> {
        let n = x.len();
        let val = |l: u32| -> f64 {
            let j = (l / 2) as usize;
            if l % 2 == 0 { x[j] } else { 1.0 - x[j] }
        };
        // 診断用の手間 ([`crate::ticks::diag_add`]、既定の手間・期限には入れない): 文字の数 + 始点ごとの隣接の長さ x clique の大きさ
        crate::ticks::diag_add(2 * n as u64);
        let mut starts: Vec<u32> = (0..2 * n as u32)
            .filter(|&l| (!self.adj[l as usize].is_empty() || self.tab && !self.lit_crows.is_empty() && !self.lit_crows[l as usize].is_empty()) && val(l) > 1e-6 && val(l) < 1.0 - 1e-6)
            .collect();
        starts.sort_by(|&a, &b| val(b).total_cmp(&val(a)));
        let mut cuts: Vec<RawCut> = Vec::new();
        let mut seen: HashSet<Vec<u32>> = HashSet::default();
        // `ENOMOTO_MIP_CLQROW`: 長い行ごとに、値が正の文字 (行の形で持つので、始点ごとに行を全部たどらないよう先にまとめる)
        let rows_on = !self.lit_crows.is_empty();
        let mut row_pos: Vec<Vec<u32>> = Vec::new();
        if rows_on {
            row_pos = vec![Vec::new(); self.crows.len()];
            for l in 0..2 * n as u32 {
                if val(l) > 1e-9 {
                    for &r in &self.lit_crows[l as usize] {
                        row_pos[r as usize].push(l);
                    }
                }
            }
        }
        let adjf = |a: u32, b: u32| if rows_on { self.adjacent_rows(a, b) } else { self.adjacent(a, b) };
        for &u in starts.iter().take(max_starts) {
            if cuts.len() >= max_cuts {
                break;
            }
            // 貪欲: 隣接する文字を値の大きい順に、clique の全員と隣接するものだけ加える
            let mut cand: Vec<u32> = self.adj[u as usize].iter().copied().filter(|&v| val(v) > 1e-9).collect();
            if rows_on {
                for &r in &self.lit_crows[u as usize] {
                    cand.extend(row_pos[r as usize].iter().copied().filter(|&v| v / 2 != u / 2));
                }
                cand.sort_unstable();
                cand.dedup();
            }
            cand.sort_by(|&a, &b| val(b).total_cmp(&val(a)));
            let mut clique = vec![u];
            let mut w = val(u);
            for v in cand {
                if clique.iter().all(|&c| adjf(c, v)) {
                    clique.push(v);
                    w += val(v);
                }
            }
            crate::ticks::diag_add((self.adj[u as usize].len() * clique.len()) as u64);
            if w <= 1.0 + 1e-4 {
                continue;
            }
            // 値 0 の文字も全員と隣接すれば加える (カットが強くなる、少しだけ)
            for &v in self.adj[u as usize].iter().take(200) {
                if val(v) <= 1e-9 && !clique.contains(&v) && clique.iter().all(|&c| adjf(c, v)) {
                    clique.push(v);
                }
            }
            // `ENOMOTO_MIP_CLQROW`: 長い行の値 0 の文字も同じ上限 (始点の行から 200 文字) まで見る
            if rows_on {
                let mut seen0 = 0usize;
                'ext: for &r in &self.lit_crows[u as usize] {
                    for &v in &self.crows[r as usize] {
                        if seen0 >= 200 {
                            break 'ext;
                        }
                        if val(v) > 1e-9 || v / 2 == u / 2 {
                            continue;
                        }
                        seen0 += 1;
                        if !clique.contains(&v) && clique.iter().all(|&c| adjf(c, v)) {
                            clique.push(v);
                        }
                    }
                }
            }
            let mut key = clique.clone();
            key.sort_unstable();
            if !seen.insert(key) {
                continue;
            }
            // sum_{x 文字} x_j + sum_{否定} (1 - x_j) <= 1
            let mut coefs: Vec<(usize, f64)> = Vec::with_capacity(clique.len());
            let mut neg = 0.0;
            for &l in &clique {
                let j = (l / 2) as usize;
                if l % 2 == 0 {
                    coefs.push((j, 1.0));
                } else {
                    coefs.push((j, -1.0));
                    neg += 1.0;
                }
            }
            coefs.sort_by_key(|&(j, _)| j);
            cuts.push(RawCut { coefs, rhs: 1.0 - neg, kind: 0 });
        }
        cuts
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn triangle_clique_cut() {
        // x0 + x1 <= 1, x1 + x2 <= 1, x0 + x2 <= 1 で x = (0.5, 0.5, 0.5) は x0 + x1 + x2 <= 1 で切れる
        let rows = vec![vec![(0, 1.0), (1, 1.0)], vec![(1, 1.0), (2, 1.0)], vec![(0, 1.0), (2, 1.0)]];
        let g = CliqueGraph::build(3, &rows, &[f64::NEG_INFINITY; 3], &[1.0; 3], &[true; 3], &[0.0; 3], &[1.0; 3]);
        assert_eq!(g.num_edges(), 3);
        let cuts = g.separate(&[0.5, 0.5, 0.5], 10);
        assert_eq!(cuts.len(), 1);
        assert_eq!(cuts[0].coefs.len(), 3);
        assert!((cuts[0].rhs - 1.0).abs() < 1e-12);
    }

    /// `ENOMOTO_MIP_CLQTAB` のクリークの表は、1 行の上限の内側では旧来の衝突グラフと同じ隣接になる (乱数の行で、2 値と連続の列、
    /// 正負の係数、両側の行、含意の組を混ぜる)。分離のカットも、作ったクリークが旧来の隣接で本当にクリークであることを確かめる
    #[test]
    fn table_matches_pairs() {
        let mut seed = 12345u64;
        let mut rnd = |m: u64| {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            seed % m
        };
        for _case in 0..200 {
            let n = 3 + rnd(12) as usize;
            let binary: Vec<bool> = (0..n).map(|_| rnd(5) != 0).collect();
            let lo = vec![0.0; n];
            let up: Vec<f64> = (0..n).map(|j| if binary[j] { 1.0 } else { 1.0 + rnd(3) as f64 }).collect();
            let m = 1 + rnd(8) as usize;
            let mut rows = Vec::new();
            let (mut rlo, mut rup) = (Vec::new(), Vec::new());
            for _ in 0..m {
                let mut r: Vec<(usize, f64)> = Vec::new();
                for j in 0..n {
                    if rnd(2) == 0 {
                        let a = (1 + rnd(6)) as f64 * if rnd(3) == 0 { -1.0 } else { 1.0 };
                        r.push((j, a));
                    }
                }
                let b = rnd(8) as f64;
                rows.push(r);
                match rnd(3) {
                    0 => {
                        rlo.push(f64::NEG_INFINITY);
                        rup.push(b);
                    }
                    1 => {
                        rlo.push(b - 3.0);
                        rup.push(f64::INFINITY);
                    }
                    _ => {
                        rlo.push(b - 4.0);
                        rup.push(b + 1.0);
                    }
                }
            }
            let extra: Vec<(u32, u32)> = (0..rnd(4)).map(|_| (rnd(2 * n as u64) as u32, rnd(2 * n as u64) as u32)).collect();
            let old = CliqueGraph::build_impl(n, &rows, &rlo, &rup, &binary, &lo, &up, &extra, &|| false, false, false).unwrap();
            let tab = CliqueGraph::build_impl(n, &rows, &rlo, &rup, &binary, &lo, &up, &extra, &|| false, false, true).unwrap();
            for u in 0..2 * n as u32 {
                assert_eq!(old.neighbors(u), tab.neighbors(u), "u {u} rows {rows:?} lo {rlo:?} up {rup:?}");
                assert_eq!(tab.neighbors_rows(u), old.neighbors_rows(u));
                for v in 0..2 * n as u32 {
                    assert_eq!(old.adjacent(u, v), tab.adjacent(u, v));
                }
            }
            let x: Vec<f64> = (0..n).map(|_| rnd(5) as f64 / 4.0).collect();
            for c in tab.separate(&x, 20) {
                let lits: Vec<u32> = c.coefs.iter().map(|&(j, a)| if a > 0.0 { 2 * j as u32 } else { 2 * j as u32 + 1 }).collect();
                for (i, &a) in lits.iter().enumerate() {
                    for &b in &lits[i + 1..] {
                        assert!(old.adjacent(a, b));
                    }
                }
            }
        }
    }

    /// 1 行の辺の上限 ([`MAX_ROW_EDGES`]) を越える行: 旧来は上限まで辺にして残りの組を落とし (`clqrow` でなければ)、クリークの表は全部の組を持つ
    #[test]
    fn table_keeps_long_rows() {
        let n = 2100;
        let rows = vec![(0..n).map(|j| (j, 1.0)).collect::<Vec<_>>()];
        let binary = vec![true; n];
        let (lo, up) = (vec![0.0; n], vec![1.0; n]);
        let old = CliqueGraph::build_impl(n, &rows, &[f64::NEG_INFINITY], &[1.0], &binary, &lo, &up, &[], &|| false, false, false).unwrap();
        let tab = CliqueGraph::build_impl(n, &rows, &[f64::NEG_INFINITY], &[1.0], &binary, &lo, &up, &[], &|| false, false, true).unwrap();
        assert_eq!(old.num_edges(), MAX_ROW_EDGES);
        assert!(!old.adjacent(2 * 2098, 2 * 2099));
        assert!(tab.adjacent(2 * 2098, 2 * 2099));
        // 互換の展開 (neighbors) は上限を越える行を入れず、拡張の展開 (neighbors_rows) は入れる
        assert!(tab.neighbors(0).is_empty());
        assert_eq!(tab.neighbors_rows(0).len(), n - 1);
        assert_eq!(tab.num_edges(), n * (n - 1) / 2);
    }

    /// 桁落ちした行は誤差の分だけ緩めて読む: 11 x0 - 3 x1 <= 10.999998 (正しくは 11) から「x0 = 1 なら x1 = 1」と言わない。印がなければ言う
    #[test]
    fn cancelled_rows_make_no_marginal_edges() {
        use crate::presolve::rowerr;
        let rows = vec![vec![(0, 11.0), (1, -3.0)]];
        let build = || CliqueGraph::build(2, &rows, &[f64::NEG_INFINITY], &[11.0 - 1.9e-6], &[true; 2], &[0.0; 2], &[1.0; 2]).num_edges();
        let _none = rowerr::Carried::enter(None);
        assert_eq!(build(), 1);
        let t = rowerr::renumbered(&rows, &[1.4e-5], &mut [f64::NEG_INFINITY], &mut [11.0], &[0.0; 2], &[1.0; 2]);
        let _tab = rowerr::Carried::enter(t);
        assert_eq!(build(), 0);
    }

    #[test]
    fn complemented_literals() {
        // x0 - x1 <= 0 (x0 = 1 なら x1 = 1): 文字 x0 と not x1 が衝突。x = (0.8, 0.3) は x0 + (1 - x1) <= 1 で切れる
        let rows = vec![vec![(0, 1.0), (1, -1.0)]];
        let g = CliqueGraph::build(2, &rows, &[f64::NEG_INFINITY], &[0.0], &[true; 2], &[0.0; 2], &[1.0; 2]);
        let cuts = g.separate(&[0.8, 0.3], 10);
        assert_eq!(cuts.len(), 1);
        // x0 - x1 <= 0
        let mut c = cuts[0].coefs.clone();
        c.sort_by_key(|&(j, _)| j);
        assert_eq!(c, vec![(0, 1.0), (1, -1.0)]);
        assert!(cuts[0].rhs.abs() < 1e-12);
    }
}

/// [`CliqueGraph::retain_adjacent_rows_from`] の印 (長い行の番号ごとの世代の印。1 回ごとに世代を進めて、印を消さずに使い回す)
#[derive(Default)]
pub(crate) struct CrowMark {
    stamp: Vec<u32>,
    gen: u32,
    /// `ENOMOTO_MIP_TICKFILL` の `p` (既定は切) の手間の数 ([`CliqueGraph::retain_adjacent_rows_from`] が足す。呼び手が [`crate::ticks::pre_add`] に渡す)
    pub(crate) work: u64,
}

impl CrowMark {
    fn mark(&mut self, n: usize, rows: &[u32]) {
        if self.stamp.len() < n {
            self.stamp.resize(n, 0);
        }
        self.gen = self.gen.wrapping_add(1);
        if self.gen == 0 {
            self.stamp.iter_mut().for_each(|x| *x = 0);
            self.gen = 1;
        }
        for &r in rows {
            self.stamp[r as usize] = self.gen;
        }
    }

    fn has(&self, r: u32) -> bool {
        self.stamp[r as usize] == self.gen
    }
}
