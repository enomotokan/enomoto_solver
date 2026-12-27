//! DominatedRows (支配行の削除, Andersen & Andersen 1995 §3.1)。[`dominatedcol`](super::dominatedcol) の行版。
//! [`find_dominated_rows`] (LP 用) は**現在は未使用** (パイプラインから呼ばれていない。理由は履歴メモ参照)。
//! MIP の前処理の最後では範囲つきの行の版 [`find_dominated_sides`] を使う (試作 `ENOMOTO_MIP_ROWDOM`、既定オフ)。
//!
//! 2 本の `<=` 行 `p` (被支配, 削除候補) と `q` (支配, 残す) について、すべての列 `k` で
//!
//! - `G[q,k] == G[p,k]` (`TOL` 以内)、または
//! - `G[q,k] >= G[p,k]` かつ `lb[k] >= -TOL` (`x_k` が非負)
//!
//! が成り立ち、さらに `h[q] <= h[p]` なら、`G[p,:].x <= G[q,:].x <= h[q] <= h[p]` となり、
//! 行 `q` が成り立てば行 `p` も必ず成り立つので `p` を削除できる (実行可能領域は変わらない)。
//! 等式行に現れる列を含む行、および長さ 1 の行 (箱境界行) は対象外。
//!
//! 比例関係にある行 ([`parallelrows`](super::parallelrows)・`redundancy::reduce_inequalities` の担当) ではなく、
//! 係数が点ごとに順序付けられているだけの行の組を扱う。
//!
//! **候補探索**: 全行対 `O(m^2)` を避け、各行について「最も出現行数の少ない列 (anchor)」を共有する行とだけ比較する。
//!
//! **1 パス・非連鎖**: 支配関係は入力のまま一度に計算する。他の行を支配する行はこの呼び出しでは削除しない
//! (削除の根拠となる行が必ず残るようにするため)。連鎖 `p -> q -> r` は次の呼び出しで解消される。

use std::collections::BTreeMap;
use std::collections::BTreeSet;
use crate::fixhash::HashSet;

use crate::sparse::{FaerCsr, csr_row_iter};
use crate::params::presolve::TOL;

/// この呼び出しで安全に削除できる被支配行の番号 (`g` の行番号, 昇順) を返す。
/// 呼び出し側はこれらの行を `(G, h)` から除くだけでよい (境界の固定や実行不能判定はない)。
///
/// - `n`: 列数
/// - `a`: 等式行列 (ここに現れる列を含む行は対象外)
/// - `g`, `h`: 不等式制約 `G x <= h`
/// - `lb`: 変数の下限 (非負性の判定に使用)
pub fn find_dominated_rows(n: usize, a: &FaerCsr, g: &FaerCsr, h: &[f64], lb: &[f64]) -> Vec<usize> {
    let ar = a.as_ref();
    // in_equality[j]: 列 j が等式行に現れるか
    let mut in_equality = vec![false; n];
    for i in 0..ar.nrows() {
        for (j, v) in csr_row_iter(a, i) {
            if v != 0.0 {
                in_equality[j] = true;
            }
        }
    }

    let gr = g.as_ref();
    let m = gr.nrows();
    // 候補は複数変数の行のみ (長さ 1 の行は変数の箱境界行で、他所で意味を持つので削除しない)。
    // rows[i]: 行 i の (列 -> 係数)。長さ 1 の行は空、等式行の列を含む行は番兵 usize::MAX のみを持つ。
    let rows: Vec<BTreeMap<usize, f64>> = (0..m)
        .map(|i| {
            let raw: Vec<(usize, f64)> = csr_row_iter(g, i).filter(|&(_, v)| v != 0.0).collect();
            let mut row = BTreeMap::new();
            if raw.len() >= 2 {
                for (j, v) in raw {
                    if in_equality[j] {
                        // 等式行の列を含む行は対象外。番兵を入れて後で除外する。
                        row.clear();
                        row.insert(usize::MAX, 0.0);
                        break;
                    }
                    row.insert(j, v);
                }
            }
            row
        })
        .collect();

    // 比較対象となる候補行
    let candidates: Vec<usize> = (0..m).filter(|&i| !rows[i].is_empty() && !rows[i].contains_key(&usize::MAX)).collect();
    if candidates.len() < 2 {
        return Vec::new();
    }

    // col_candidates[k]: 列 k を含む候補行の集合
    let mut col_candidates: Vec<BTreeSet<usize>> = vec![BTreeSet::new(); n];
    for &i in &candidates {
        for &k in rows[i].keys() {
            col_candidates[k].insert(i);
        }
    }

    // `q` が `p` を支配するなら true (モジュール docs の列ごとの判定 + 右辺の比較)。
    let dominates = |q: usize, p: usize| -> bool {
        for (&k, &gp) in &rows[p] {
            let gq = rows[q].get(&k).copied().unwrap_or(0.0);
            if (gq - gp).abs() <= TOL {
                continue;
            }
            if gq + TOL >= gp && lb[k] >= -TOL {
                continue;
            }
            return false;
        }
        for (&k, &gq) in &rows[q] {
            if rows[p].contains_key(&k) {
                continue; // 上のループで判定済み
            }
            let gp = 0.0;
            if (gq - gp).abs() <= TOL {
                continue;
            }
            if gq + TOL >= gp && lb[k] >= -TOL {
                continue;
            }
            return false;
        }
        h[q] <= h[p] + TOL
    };

    // 候補対の列挙: 各行について最も出現の少ない列 (anchor) を共有する行とだけ組にする。
    // これで見逃す支配関係は後のラウンドに任せる。pairs は (小さい番号, 大きい番号) の決定的な集合。
    let mut pairs: BTreeSet<(usize, usize)> = BTreeSet::new();
    for &i in &candidates {
        let anchor = *rows[i].keys().min_by_key(|&&k| col_candidates[k].len()).unwrap();
        for &j in &col_candidates[anchor] {
            if j != i {
                pairs.insert((i.min(j), i.max(j)));
            }
        }
    }

    // dominated_by[p]: p を支配する行 q の一覧 / ever_dominates: 何らかの行を支配した行の集合
    let mut dominated_by: Vec<Vec<usize>> = vec![Vec::new(); m];
    let mut ever_dominates: HashSet<usize> = HashSet::default();
    for (x, y) in pairs {
        if dominates(x, y) {
            dominated_by[y].push(x);
            ever_dominates.insert(x);
        }
        if dominates(y, x) {
            dominated_by[x].push(y);
            ever_dominates.insert(y);
        }
    }

    // 他の行を支配した行はこの呼び出しでは削除しない。したがって dominated_by[p] の q は必ず残り、
    // p を削除する根拠として常に安全である。
    let mut drop = Vec::new();
    for &p in &candidates {
        if ever_dominates.contains(&p) {
            continue; // 他の行の削除根拠なので、この呼び出しでは削除しない
        }
        if !dominated_by[p].is_empty() {
            drop.push(p);
        }
    }
    drop.sort_unstable();
    drop
}

/// MIP の前処理の最後 (試作 `ENOMOTO_MIP_ROWDOM`、analysis/rowdom_20261201) で使う、範囲つきの行 `row_lo <= a x <= row_up` 版の支配の判定。
/// 行の有限な側を 1 本ずつ `<=` の側 (`up`: `a x <= row_up`、`lo`: `-a x <= -row_lo`) として扱い、側 q が側 p を支配するとき p を外せる。
///
/// [`find_dominated_rows`] からの見直し (MIP では双対の後処理が要らず、主の実行可能領域だけを保てばよい):
/// - 列ごとの「係数が等しいか、q のほうが大きく x_k >= 0」の判定を、列の上下限を使う形に広げた。d = g_q − g_p として
///   g_p x = g_q x − d x <= h_q + max_{l <= x <= u} (−d x) なので、h_q − Σ_{d_k > 0} d_k l_k − Σ_{d_k < 0} d_k u_k <= h_p なら p は q から出る
///   (使う上下限が無限なら支配しない)。l_k = 0 で d_k >= 0 の場合が元の規則。
/// - 等式に現れる列を含む行を対象外にする規則はやめた (LP の双対の後処理のための制限で、主の領域には関わらない)。
///   等式の行 (`row_lo == row_up`) は外さないが、ほかの側を支配する側としては使う。`protect[i]` の行も外さない (支配する側としては使う)。
/// - 外すのは側で、範囲つきの行は片側だけ外れることがある (呼び出し側はその側を無限にし、両側とも無くなれば行を消す)。
/// - 許容誤差は元と同じ `TOL` (係数の差と右辺の比較)。新しい閾値は無い。
/// - 候補の組は元と同じく、p の側の行で出現の最も少ない列 (anchor) を共有する行の側だけ。ほかの側を支配した側はこの呼び出しでは外さない
///   (外す根拠の側が必ず残る)。
///
/// 戻り値: 外せる側 (行の番号, `true` なら `up` の側) の昇順の一覧と、比べた組の数
/// `stop(見込みの手間, ここまでの手間, 得の上限)` は止めるかを答える (真なら何も外さずに返す)。始める前に (ここまでの手間 0 で) 1 回、
/// その後は側 p の行ごとに呼ぶ。手間は組を比べるときに 2 本の行を合わせる歩数 (見込みは組ごとの 2 本の行の長さの和の総和)。
/// 得の上限は外しうる行 (守る行と等式を除く対象の行) の非零の和 (前処理の得の物差し: 外した非零)
#[allow(clippy::too_many_arguments)]
pub fn find_dominated_sides(n: usize, rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], col_lo: &[f64], col_up: &[f64], protect: &[bool], stop: &mut dyn FnMut(f64, f64, f64) -> bool) -> (Vec<(usize, bool)>, u64) {
    // 大きな問題 (neos-3402454-bohle、288 万行) で前処理の最後に数 GB を確保していた (analysis/rowdom_mem_20261203) ので、次のようにしている:
    // - 候補の組を表 (以前は BTreeSet) にためず、側 p ごとに候補を流しながらその場で比べる。外す側は「支配されて、ほかの側を支配していない側」で、
    //   比べる順に依らないので、結果は表にためる形と同じ。
    // - 行の写しは作らない。列の番号の順に並んでいない行だけ、並べた写しを持つ (係数 0 は比べるときに飛ばす)。
    // - 列ごとの行の索引は、行ごとの Vec の代わりに詰めた配列 (CSC の形、行の番号は u32) にする。
    // - 支配された・支配した側の印は、集合の代わりに行ごとの 2 ビット (u8) にする。
    // - `stop` (前処理の期限・止めの合図) を側 p の行ごとに見て、真なら何も外さずに返す。
    let m = rows.len();
    // 側の有限さと、対象の行 (2 列以上で、有限な側があるもの)
    let qual = |i: usize| rows[i].len() >= 2 && (row_up[i].is_finite() || row_lo[i].is_finite());
    let nsides: usize = (0..m).filter(|&i| qual(i)).map(|i| row_up[i].is_finite() as usize + row_lo[i].is_finite() as usize).sum();
    if nsides < 2 {
        return (Vec::new(), 0);
    }
    // 列の番号の順に並んでいない行の、並べた写し (係数 0 を除く)
    let mut unsorted: crate::fixhash::HashMap<usize, Vec<(usize, f64)>> = crate::fixhash::HashMap::default();
    for i in 0..m {
        if qual(i) && !rows[i].windows(2).all(|w| w[0].0 < w[1].0) {
            let mut r: Vec<(usize, f64)> = rows[i].iter().copied().filter(|&(_, v)| v != 0.0).collect();
            r.sort_unstable_by_key(|&(j, _)| j);
            unsorted.insert(i, r);
        }
    }
    let row_of = |i: usize| -> &[(usize, f64)] { unsorted.get(&i).map_or(&rows[i][..], |r| &r[..]) };
    // 列ごとの対象の行 (CSC の形)。行の中の係数 0 の項は数えない (以前の `col_rows` と同じ)
    let mut start = vec![0u32; n + 1];
    for i in 0..m {
        if qual(i) {
            for &(j, v) in row_of(i) {
                if v != 0.0 {
                    start[j + 1] += 1;
                }
            }
        }
    }
    for j in 0..n {
        start[j + 1] += start[j];
    }
    let mut fill: Vec<u32> = start[..n].to_vec();
    let mut idx = vec![0u32; start[n] as usize];
    for i in 0..m {
        if qual(i) {
            for &(j, v) in row_of(i) {
                if v != 0.0 {
                    idx[fill[j] as usize] = i as u32;
                    fill[j] += 1;
                }
            }
        }
    }
    drop(fill);
    let col_len = |k: usize| start[k + 1] - start[k];
    let droppable = |i: usize| !protect[i] && row_lo[i] != row_up[i];
    let nside = |i: usize| row_up[i].is_finite() as usize + row_lo[i].is_finite() as usize;
    // 見込みの手間 (始める前に、O(非零) で): 列 k ごとに A_k = Σ 側の数、B_k = Σ 側の数 × 行の長さ (対象の行) を数えておくと、
    // 側 p の組の歩数の和は len_p × (A − 自分) + (B − 自分) (anchor の列の行を相手にする)
    let mut col_a = vec![0f64; n];
    let mut col_b = vec![0f64; n];
    for k in 0..n {
        for &i in &idx[start[k] as usize..start[k + 1] as usize] {
            let i = i as usize;
            let (ns, l) = (nside(i) as f64, rows[i].len() as f64);
            col_a[k] += ns;
            col_b[k] += ns * l;
        }
    }
    let anchor_of = |pi: usize| row_of(pi).iter().filter(|&&(_, v)| v != 0.0).map(|&(k, _)| k).min_by_key(|&k| col_len(k));
    let mut est = 0f64;
    let mut gain_ub = 0f64;
    for pi in 0..m {
        if !qual(pi) || !droppable(pi) {
            continue;
        }
        gain_ub += rows[pi].len() as f64;
        if let Some(k) = anchor_of(pi) {
            let (ns, l) = (nside(pi) as f64, rows[pi].len() as f64);
            est += ns * (l * (col_a[k] - ns) + (col_b[k] - ns * l));
        }
    }
    drop(col_a);
    drop(col_b);
    if stop(est, 0.0, gain_ub) {
        return (Vec::new(), 0);
    }
    let steps = std::cell::Cell::new(0f64);
    // 行の全部の列が 0 をまたぐ (l <= 0 <= u) か。q・p とも真なら、下の和の各項 max(−d_k x_k) は 0 以上 (x_k = 0 が取れる) で、和は項を足すたびに
    // 減らない (0 以上の数を足す丸めは単調)。途中で右辺を越えたら終わりの答えも「支配しない」なので、そこでやめる (答えも歩数の数えも同じ)。
    // neos-2075418-temuka は 1467 万組を終わりまで足して 15 秒かけていた (analysis/prespeed_20261224 の 4 節)
    let straddle: Vec<bool> = (0..m).map(|i| qual(i) && rows[i].iter().all(|&(j, _)| col_lo[j] <= 0.0 && col_up[j] >= 0.0)).collect();
    // 側 q が側 p を支配するか。両方の行の列を、行の中で列の番号の順に並べて合わせる (係数 0 の項は飛ばす)
    // 桁落ちした行は、支配する側・される側の誤差の分だけ外しにくくする ([`super::rowerr::guard`]、表が空なら 0)
    let errs: Vec<f64> = if super::rowerr::any() { rows.iter().map(|r| super::rowerr::guard(r)).collect() } else { Vec::new() };
    let dominates = |q: (usize, bool), p: (usize, bool)| -> bool {
        let (sq, sp) = (if q.1 { 1.0 } else { -1.0 }, if p.1 { 1.0 } else { -1.0 });
        let hq = if q.1 { row_up[q.0] } else { -row_lo[q.0] };
        let hp = if p.1 { row_up[p.0] } else { -row_lo[p.0] } - if errs.is_empty() { 0.0 } else { errs[p.0] + errs[q.0] };
        // h_q + Σ max(−d_k x_k) <= h_p
        let mut lhs = hq;
        let early = straddle[q.0] && straddle[p.0];
        let (rq, rp) = (row_of(q.0), row_of(p.0));
        steps.set(steps.get() + (rq.len() + rp.len()) as f64);
        if early && lhs > hp + TOL {
            return false;
        }
        let (mut a, mut b) = (0, 0);
        loop {
            while a < rq.len() && rq[a].1 == 0.0 {
                a += 1;
            }
            while b < rp.len() && rp[b].1 == 0.0 {
                b += 1;
            }
            if a >= rq.len() && b >= rp.len() {
                break;
            }
            let (k, gq, gp) = match (rq.get(a), rp.get(b)) {
                (Some(&(ka, va)), Some(&(kb, vb))) if ka == kb => {
                    a += 1;
                    b += 1;
                    (ka, sq * va, sp * vb)
                }
                (Some(&(ka, va)), Some(&(kb, _))) if ka < kb => {
                    a += 1;
                    (ka, sq * va, 0.0)
                }
                (Some(&(ka, va)), None) => {
                    a += 1;
                    (ka, sq * va, 0.0)
                }
                (_, Some(&(kb, vb))) => {
                    b += 1;
                    (kb, 0.0, sp * vb)
                }
                (None, None) => unreachable!(),
            };
            let d = gq - gp;
            if d.abs() <= TOL {
                continue;
            }
            let bnd = if d > 0.0 { col_lo[k] } else { col_up[k] };
            if !bnd.is_finite() {
                return false;
            }
            lhs -= d * bnd;
            if !lhs.is_finite() || (early && lhs > hp + TOL) {
                return false;
            }
        }
        lhs <= hp + TOL
    };
    // 行ごとの印: ビット 0・1 = lo・up の側が支配された、ビット 2・3 = lo・up の側がほかの側を支配した
    let bit = |up: bool| if up { 2u8 } else { 1u8 };
    let mut mark = vec![0u8; m];
    let mut npairs = 0u64;
    for pi in 0..m {
        if !qual(pi) || !droppable(pi) {
            continue;
        }
        if stop(est, steps.get(), gain_ub) {
            return (Vec::new(), npairs);
        }
        // anchor: p の行の (係数 0 でない) 列のうち、対象の行の出現が最も少ない列 (同じなら列の番号の小さい方。以前の `min_by_key` と同じ)
        let Some(anchor) = anchor_of(pi) else { continue };
        for up_p in [true, false] {
            let fin_p = if up_p { row_up[pi].is_finite() } else { row_lo[pi].is_finite() };
            if !fin_p {
                continue;
            }
            let p = (pi, up_p);
            for &i in &idx[start[anchor] as usize..start[anchor + 1] as usize] {
                let i = i as usize;
                if i == pi {
                    continue;
                }
                for up_q in [true, false] {
                    let fin_q = if up_q { row_up[i].is_finite() } else { row_lo[i].is_finite() };
                    if !fin_q {
                        continue;
                    }
                    npairs += 1;
                    if dominates((i, up_q), p) {
                        mark[pi] |= bit(up_p);
                        mark[i] |= bit(up_q) << 2;
                    }
                }
            }
        }
    }
    // 外す側: 支配されて、ほかの側を支配していない側 (行の番号の順、同じ行では lo、up の順。以前の BTreeSet の順と同じ)
    let mut out = Vec::new();
    for (i, &mk) in mark.iter().enumerate() {
        for up in [false, true] {
            if mk & bit(up) != 0 && mk & (bit(up) << 2) == 0 {
                out.push((i, up));
            }
        }
    }
    (out, npairs)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::sparse::csr_from_rows;

    #[test]
    fn sides_use_column_bounds_and_keep_equalities() {
        // row0: x0 + x1 <= 5、row1: x0 + 2 x1 <= 3 (x1 >= 0 なので row1 から row0 が出る)、row2: x0 + x1 == 1 (等式は外さない)
        let rows = vec![vec![(0, 1.0), (1, 1.0)], vec![(0, 1.0), (1, 2.0)], vec![(0, 1.0), (1, 1.0)]];
        let (lo, up) = (vec![f64::NEG_INFINITY, f64::NEG_INFINITY, 1.0], vec![5.0, 3.0, 1.0]);
        let (d, _) = find_dominated_sides(2, &rows, &lo, &up, &[-10.0, 0.0], &[10.0, 10.0], &[false; 3], &mut |_, _, _| false);
        // row0 の up は row1 (3 − 1·0 <= 5) と row2 の up (1 <= 5) から出る。row1 の up は row2 (1 + 1·10? いいえ: d = 1 − 2 = −1 < 0 で u = 10、1 + 10 > 3) からは出ない
        assert_eq!(d, vec![(0, true)]);
        // x1 の下限が無限なら row1 からは出ないが、等式の row2 (係数が同じ) からは出る
        let (d, _) = find_dominated_sides(2, &rows, &lo, &up, &[-10.0, f64::NEG_INFINITY], &[10.0, 10.0], &[false; 3], &mut |_, _, _| false);
        assert_eq!(d, vec![(0, true)]);
        // 守る行は外さない
        let (d, _) = find_dominated_sides(2, &rows, &lo, &up, &[-10.0, 0.0], &[10.0, 10.0], &[true, false, false], &mut |_, _, _| false);
        assert!(d.is_empty());
    }

    #[test]
    fn sides_brute_force_keeps_the_integer_feasible_set() {
        // 小さい整数の箱で、外した側を除いても整数の実行可能な点の集合が変わらないことを確かめる
        let mut seed = 12345u64;
        let mut rnd = |k: i64| -> i64 {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((seed >> 33) % (k as u64)) as i64
        };
        let mut total = 0;
        for _ in 0..3000 {
            let n = 3;
            let m = 2 + rnd(4) as usize;
            let lo: Vec<f64> = (0..n).map(|_| -(rnd(3) as f64)).collect();
            let up: Vec<f64> = (0..n).map(|j| lo[j] + 1.0 + rnd(3) as f64).collect();
            let mut rows = Vec::new();
            let (mut rlo, mut rup) = (Vec::new(), Vec::new());
            for _ in 0..m {
                let r: Vec<(usize, f64)> = (0..n).filter_map(|j| { let c = rnd(5) - 2; (c != 0).then_some((j, c as f64)) }).collect();
                let r = if r.len() < 2 { vec![(0, 1.0), (1, 1.0 + rnd(2) as f64)] } else { r };
                let b = (rnd(9) - 3) as f64;
                match rnd(3) { 0 => { rlo.push(f64::NEG_INFINITY); rup.push(b) } 1 => { rlo.push(b); rup.push(f64::INFINITY) } _ => { rlo.push(b - rnd(3) as f64); rup.push(b) } }
                rows.push(r);
            }
            let (d, _) = find_dominated_sides(n, &rows, &rlo, &rup, &lo, &up, &vec![false; m], &mut |_, _, _| false);
            total += d.len();
            let (mut rlo2, mut rup2) = (rlo.clone(), rup.clone());
            for &(i, u) in &d { if u { rup2[i] = f64::INFINITY } else { rlo2[i] = f64::NEG_INFINITY } }
            let feas = |rl: &[f64], ru: &[f64], x: &[f64]| rows.iter().enumerate().all(|(i, r)| { let a: f64 = r.iter().map(|&(j, c)| c * x[j]).sum(); a >= rl[i] - 1e-9 && a <= ru[i] + 1e-9 });
            let mut x = lo.clone();
            loop {
                assert_eq!(feas(&rlo, &rup, &x), feas(&rlo2, &rup2, &x), "rows {rows:?} lo {rlo:?} up {rup:?} box {lo:?} {up:?} dropped {d:?} at {x:?}");
                let mut j = 0;
                while j < n { x[j] += 1.0; if x[j] <= up[j] { break } x[j] = lo[j]; j += 1 }
                if j == n { break }
            }
        }
        assert!(total > 0);
    }

    #[test]
    fn drops_the_row_dominated_by_a_tighter_pointwise_larger_row() {
        // row0: x0 + x1 <= 5 (dominated)
        // row1: 2*x0 + 2*x1 <= 3 (dominating: coeffs pointwise >=, bound tighter)
        // x0,x1 >= 0, so row1 holding forces 2*(x0+x1) <= 3 -> x0+x1 <= 1.5 <= 5.
        let a = csr_from_rows(&[], 2);
        let g = csr_from_rows(&[vec![(0, 1.0), (1, 1.0)], vec![(0, 2.0), (1, 2.0)]], 2);
        let h = vec![5.0, 3.0];
        let lb = vec![0.0, 0.0];

        let dropped = find_dominated_rows(2, &a, &g, &h, &lb);
        assert_eq!(dropped, vec![0]);
    }

    #[test]
    fn keeps_both_when_a_column_can_go_negative() {
        // Same coefficients as above, but x1 is free (lb < 0) -- the
        // pointwise argument for column 1 no longer holds, so neither row
        // may be dropped via this rule.
        let a = csr_from_rows(&[], 2);
        let g = csr_from_rows(&[vec![(0, 1.0), (1, 1.0)], vec![(0, 2.0), (1, 2.0)]], 2);
        let h = vec![5.0, 3.0];
        let lb = vec![0.0, -1.0];

        let dropped = find_dominated_rows(2, &a, &g, &h, &lb);
        assert!(dropped.is_empty());
    }

    #[test]
    fn keeps_both_when_bounds_disagree_with_coefficient_order() {
        // row1's coefficients pointwise dominate row0's, but its own bound
        // is looser (12 > 5), so row1 holding does NOT force row0 -- no
        // domination either way.
        let a = csr_from_rows(&[], 2);
        let g = csr_from_rows(&[vec![(0, 1.0), (1, 1.0)], vec![(0, 2.0), (1, 2.0)]], 2);
        let h = vec![5.0, 12.0];
        let lb = vec![0.0, 0.0];

        let dropped = find_dominated_rows(2, &a, &g, &h, &lb);
        assert!(dropped.is_empty());
    }

    #[test]
    fn excludes_rows_touching_an_equality_locked_column() {
        let a = csr_from_rows(&[vec![(1, 1.0)]], 2);
        let g = csr_from_rows(&[vec![(0, 1.0), (1, 1.0)], vec![(0, 2.0), (1, 2.0)]], 2);
        let h = vec![5.0, 3.0];
        let lb = vec![0.0, 0.0];

        let dropped = find_dominated_rows(2, &a, &g, &h, &lb);
        assert!(dropped.is_empty());
    }

    #[test]
    fn leaves_box_bound_rows_untouched() {
        let a = csr_from_rows(&[], 1);
        let g = csr_from_rows(&[vec![(0, 1.0)], vec![(0, 2.0)]], 1);
        let h = vec![5.0, 3.0];
        let lb = vec![0.0];

        let dropped = find_dominated_rows(1, &a, &g, &h, &lb);
        assert!(dropped.is_empty());
    }

    #[test]
    fn a_row_used_to_justify_a_drop_is_never_itself_dropped_in_the_same_call() {
        // row0: x0+x1 <= 10 (dominated by row1)
        // row1: 2*x0+2*x1 <= 6 (dominates row0; also dominated by row2)
        // row2: 3*x0+3*x1 <= 3 (dominates row1)
        // row1 is cited to justify dropping row0, so row1 itself must
        // survive this call even though row2 also dominates it -- that
        // second link (row1 dominated by row2) is left for the pipeline's
        // next call to resolve, once row1's own removal can no longer
        // invalidate anything else's justification from this pass.
        let a = csr_from_rows(&[], 2);
        let g = csr_from_rows(&[vec![(0, 1.0), (1, 1.0)], vec![(0, 2.0), (1, 2.0)], vec![(0, 3.0), (1, 3.0)]], 2);
        let h = vec![10.0, 6.0, 3.0];
        let lb = vec![0.0, 0.0];

        let dropped = find_dominated_rows(2, &a, &g, &h, &lb);
        assert_eq!(dropped, vec![0], "only row0 is safe to drop this call -- its dominator row1 survives since row1 is never dropped while justifying row0");
    }

    /// 前の実装 (候補の組を BTreeSet にためる形。メモリの直しの前) の写し。新しい実装と結果・比べた組の数が同じことを確かめる
    #[allow(clippy::too_many_arguments)]
    fn find_dominated_sides_ref(n: usize, rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], col_lo: &[f64], col_up: &[f64], protect: &[bool]) -> (Vec<(usize, bool)>, u64) {
        let m = rows.len();
        // 側: (行, up か)。係数は up なら a、lo なら -a、右辺は up なら row_up、lo なら -row_lo
        let mut sides: Vec<(usize, bool)> = Vec::new();
        let mut col_rows: Vec<Vec<usize>> = vec![Vec::new(); n];
        for i in 0..m {
            if rows[i].len() < 2 {
                continue;
            }
            let mut any = false;
            if row_up[i].is_finite() {
                sides.push((i, true));
                any = true;
            }
            if row_lo[i].is_finite() {
                sides.push((i, false));
                any = true;
            }
            if any {
                for &(j, v) in &rows[i] {
                    if v != 0.0 {
                        col_rows[j].push(i);
                    }
                }
            }
        }
        if sides.len() < 2 {
            return (Vec::new(), 0);
        }
        let droppable = |i: usize| !protect[i] && row_lo[i] != row_up[i];
        // 側 q が側 p を支配するか。両方の行の列を、行の中で列の番号の順に並べて合わせる
        let sorted: Vec<Vec<(usize, f64)>> = rows.iter().map(|r| {
            let mut r: Vec<(usize, f64)> = r.iter().copied().filter(|&(_, v)| v != 0.0).collect();
            r.sort_unstable_by_key(|&(j, _)| j);
            r
        }).collect();
        let dominates = |q: (usize, bool), p: (usize, bool)| -> bool {
            let (sq, sp) = (if q.1 { 1.0 } else { -1.0 }, if p.1 { 1.0 } else { -1.0 });
            let hq = if q.1 { row_up[q.0] } else { -row_lo[q.0] };
            let hp = if p.1 { row_up[p.0] } else { -row_lo[p.0] };
            // h_q + Σ max(−d_k x_k) <= h_p
            let mut lhs = hq;
            let (rq, rp) = (&sorted[q.0], &sorted[p.0]);
            let (mut a, mut b) = (0, 0);
            while a < rq.len() || b < rp.len() {
                let (k, gq, gp) = match (rq.get(a), rp.get(b)) {
                    (Some(&(ka, va)), Some(&(kb, vb))) if ka == kb => {
                        a += 1;
                        b += 1;
                        (ka, sq * va, sp * vb)
                    }
                    (Some(&(ka, va)), Some(&(kb, _))) if ka < kb => {
                        a += 1;
                        (ka, sq * va, 0.0)
                    }
                    (Some(&(ka, va)), None) => {
                        a += 1;
                        (ka, sq * va, 0.0)
                    }
                    (_, Some(&(kb, vb))) => {
                        b += 1;
                        (kb, 0.0, sp * vb)
                    }
                    (None, None) => unreachable!(),
                };
                let d = gq - gp;
                if d.abs() <= TOL {
                    continue;
                }
                let bnd = if d > 0.0 { col_lo[k] } else { col_up[k] };
                if !bnd.is_finite() {
                    return false;
                }
                lhs -= d * bnd;
                if !lhs.is_finite() {
                    return false;
                }
            }
            lhs <= hp + TOL
        };
        let mut pairs: BTreeSet<((usize, bool), (usize, bool))> = BTreeSet::new();
        for &p in &sides {
            if !droppable(p.0) {
                continue;
            }
            let anchor = sorted[p.0].iter().map(|&(k, _)| k).min_by_key(|&k| col_rows[k].len()).unwrap();
            for &i in &col_rows[anchor] {
                if i == p.0 {
                    continue;
                }
                if row_up[i].is_finite() {
                    pairs.insert(((i, true), p));
                }
                if row_lo[i].is_finite() {
                    pairs.insert(((i, false), p));
                }
            }
        }
        let npairs = pairs.len() as u64;
        let mut dominated: BTreeSet<(usize, bool)> = BTreeSet::new();
        let mut dominating: HashSet<(usize, bool)> = HashSet::default();
        for (q, p) in pairs {
            if dominates(q, p) {
                dominated.insert(p);
                dominating.insert(q);
            }
        }
        (dominated.into_iter().filter(|p| !dominating.contains(p)).collect(), npairs)
    }


    #[test]
    fn sides_streaming_matches_the_previous_form() {
        let mut seed = 777u64;
        let mut rnd = |k: u64| -> u64 {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (seed >> 33) % k
        };
        let mut total = 0usize;
        for case in 0..400 {
            let n = 4 + rnd(12) as usize;
            let m = 3 + rnd(40) as usize;
            let col_lo: Vec<f64> = (0..n).map(|_| if rnd(6) == 0 { f64::NEG_INFINITY } else { -(rnd(3) as f64) }).collect();
            let col_up: Vec<f64> = (0..n).map(|j| if rnd(6) == 0 { f64::INFINITY } else { col_lo[j].max(-3.0) + 1.0 + rnd(3) as f64 }).collect();
            let (mut rows, mut rlo, mut rup) = (Vec::new(), Vec::new(), Vec::new());
            for _ in 0..m {
                let k = 1 + rnd(5) as usize;
                let mut r: Vec<(usize, f64)> = Vec::new();
                for _ in 0..k {
                    let j = rnd(n as u64) as usize;
                    if r.iter().any(|&(c, _)| c == j) && rnd(4) != 0 {
                        continue;
                    }
                    // 係数 0 と、ときどき同じ列の重なりも混ぜる
                    let c = rnd(5) as f64 - 2.0;
                    r.push((j, c));
                }
                // 係数が全部 0 の行は作らない (前の形は 2 項以上で全部 0 の行で anchor が無く止まる。新しい形はその行を飛ばす)
                if r.iter().all(|t| t.1 == 0.0) {
                    r[0].1 = 1.0;
                }
                // 半分は列の番号の順に並べない
                if rnd(2) == 0 {
                    r.sort_unstable_by_key(|t| t.0);
                }
                let b = rnd(7) as f64 - 2.0;
                match rnd(4) {
                    0 => { rlo.push(f64::NEG_INFINITY); rup.push(b) }
                    1 => { rlo.push(b); rup.push(f64::INFINITY) }
                    2 => { rlo.push(b - rnd(3) as f64); rup.push(b) }
                    _ => { rlo.push(b); rup.push(b) }
                }
                rows.push(r);
            }
            let protect: Vec<bool> = (0..m).map(|_| rnd(10) == 0).collect();
            let (a, na) = find_dominated_sides(n, &rows, &rlo, &rup, &col_lo, &col_up, &protect, &mut |_, _, _| false);
            let (b, nb) = find_dominated_sides_ref(n, &rows, &rlo, &rup, &col_lo, &col_up, &protect);
            // 同じ列の重なりがある行では、前の形は組を重ねて数えず、新しい形は重ねて数えるので、組の数は重なりの無い場合だけ比べる
            let dup = rows.iter().any(|r| { let mut c: Vec<usize> = r.iter().filter(|t| t.1 != 0.0).map(|t| t.0).collect(); c.sort_unstable(); c.windows(2).any(|w| w[0] == w[1]) });
            assert_eq!(a, b, "case {case}: rows {rows:?} lo {rlo:?} up {rup:?}");
            if !dup {
                assert_eq!(na, nb, "case {case}");
            }
            total += a.len();
        }
        assert!(total > 50, "{total}");
    }
}
