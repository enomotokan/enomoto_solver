//! ParallelColumns (平行列の併合, HiGHS の "Parallel rows and columns" の列側 /
//! Andersen & Andersen 1995 の行重複除去 [`parallelrows`](super::parallelrows) の転置版)。
//!
//! 全実制約行にわたって `A[:,j] = s * A[:,k]` (非零スカラー `s`) となる 2 列は、各行の活動値を
//! 常に同じ比率で動かすので、併合変数 `z = x_k + s*x_j` 1 本に置き換えられる。`z` は列 `k` の位置に置き、
//! `k` の境界を `z` の到達範囲に広げる。列 `j` は全行と目的関数から取り除く。
//!
//! ## 健全性の条件
//!
//! `x_k = z - s*x_j` を代入すると目的関数は `c_k*z + (c_j - s*c_k)*x_j` になる。
//! `c_j == s*c_k` (相対 `TOL` で判定) のときに限り併合する。このとき `z` の分け方によらず目的値が
//! 同じなので、どの分割も最適であり、[`Substitution::apply`] で代数的に分割を復元できる。
//! 目的関数が一方を厳密に好む場合は [`dominatedcol`](super::dominatedcol) の担当 (現在は無効)。
//!
//! ## 対象範囲
//!
//! - 列の下限は有限でなければならない (復元式の基準点になるため)。上限は有限でも `+inf` でもよい。
//! - 自由列 (両側無限) は [`super::freevar`] の担当なので対象外。
//! - 既に固定された列 (`lb == ub`) は飛ばす。
//! - 併合で `kept` の下限が `-inf` になる (自由列ができる) 組は併合しない。
//!
//! 既定で有効 (`ENOMOTO_DISABLE_PARALLELCOLS` で無効化可)。計測結果・不具合修正の経緯は履歴メモ参照。
//!
//! ## 候補探索
//!
//! 各列を、その列の最初の (符号付き) 要素で割って正規化した「署名」で分類する (`parallelrows` と同じ方法)。
//! 同じ署名の群では番号最小の列を併合先 `kept` とし、他の条件を満たす列を番号順にすべて畳み込む。
//! 各 [`Substitution`] はその時点での `kept` の下限 (`kept_lb`) を記録するので、ポストソルブは
//! 逆順に 1 層ずつ正しく分解できる。1 呼び出しで群全体を吸収する (大きな群を外側ラウンド数に依存せず潰すため)。

use crate::sparse::{FaerCsr, CscMat, csr_rows};
use crate::params::presolve::TOL;

/// 1 回の列併合のポストソルブ記録。併合変数 `z = x[kept]` の値から `x[var]` と `x[kept]` の
/// 本来の値を復元する。
///
/// 書き込み先が 2 か所で、しかも `kept` は入力でもあるため、
/// [`super::colsingleton::Substitution`] の単一の線形式では表せない。
#[derive(Clone)]
pub struct Substitution {
    /// 消去された列
    pub var: usize,
    /// 併合先の列 (`z` を保持する)
    pub kept: usize,
    /// 比率 `s` (`A[:,var] = s * A[:,kept]`、`z = x_kept + s * x_var`)
    pub s: f64,
    /// 併合時点での `var` の下限
    pub var_lb: f64,
    /// 併合時点での `var` の上限
    pub var_ub: f64,
    /// この併合を行った時点での `kept` の下限 (同じ `kept` に複数併合した場合、元問題の下限とは限らない)
    pub kept_lb: f64,
}

impl Substitution {
    /// `x[kept]` に入っている `z = x_kept + s * x[var]` から本来の分割を復元して `x` に書き戻す。
    ///
    /// `raw = (z - kept_lb) / s` は `kept` が `kept_lb` にあるときの `var` の値。これを
    /// `[var_lb, var_ub]` にクランプすれば、`x[kept] = z - s*x[var]` は `kept` の範囲内に収まる
    /// (`s` の符号によらず成り立つ)。
    pub fn apply(&self, x: &mut [f64]) {
        let z = x[self.kept];
        let raw = (z - self.kept_lb) / self.s;
        let xj = raw.max(self.var_lb).min(self.var_ub.max(self.var_lb));
        x[self.var] = xj;
        x[self.kept] = z - self.s * xj;
    }
}

/// 平行列併合の結果。消去された列は係数を行から除き、`c`・`lb`・`ub` を 0 にしてある (列番号は保持)。
pub struct ParallelColsResult {
    /// 消去列を除いた等式行列
    pub a: FaerCsr,
    /// 目的関数係数 (消去列は 0)
    pub c: Vec<f64>,
    /// 下限 (併合先は `z` の範囲に拡大、消去列は 0)
    pub lb: Vec<f64>,
    /// 上限 (併合先は `z` の範囲に拡大、消去列は 0)
    pub ub: Vec<f64>,
    /// 消去列を含んでいた `G` の実制約行 `(行番号, 消去列を除いた行)`。ほかの行は変わらない
    pub changed_real_rows: Vec<(usize, Vec<(usize, f64)>)>,
    /// ポストソルブ用の併合記録 (発見順)
    pub substitutions: Vec<Substitution>,
}

/// 平行列を併合する (入力スナップショットから候補を決める 1 パス。連鎖はしない)。
/// 何も併合しなかった場合は入力の複製を返す。現在はテストからのみ使用
/// (本番のパイプラインは [`merge_parallel_columns_if_any`] を呼ぶ)。
#[cfg_attr(not(test), allow(dead_code))]
pub fn merge_parallel_columns(n: usize, a: &FaerCsr, real_rows: &[Vec<(usize, f64)>], c: &[f64], lb: &[f64], ub: &[f64]) -> ParallelColsResult {
    merge_parallel_columns_if_any(n, a, real_rows, c, lb, ub).unwrap_or_else(|| ParallelColsResult {
        a: a.clone(),
        c: c.to_vec(),
        lb: lb.to_vec(),
        ub: ub.to_vec(),
        changed_real_rows: Vec::new(),
        substitutions: Vec::new(),
    })
}

/// [`merge_parallel_columns`] と同じだが、何も併合しなかった場合 (よくある場合) は入力を複製せず `None` を返す。
///
/// - `n`: 列数
/// - `a`: 等式行列
/// - `real_rows`: `G` の実制約行
/// - `c`, `lb`, `ub`: 目的関数係数と境界
pub fn merge_parallel_columns_if_any(n: usize, a: &FaerCsr, real_rows: &[Vec<(usize, f64)>], c: &[f64], lb: &[f64], ub: &[f64]) -> Option<ParallelColsResult> {
    let ar = a.as_ref();
    let n_a_rows = ar.nrows();
    // `ENOMOTO_PRESOLVE_PARALLEL_INT` (試作): 整数列どうしも、比 s = ±1 で境界が整数なら併合する (HiGHS の前処理は整数の平行列も
    // 併合する)。z = x_k ± x_j の整数値はどれも整数の x_k, x_j に分けられる。同じ列 (対称性の 2 列の入れ替え) を対称性の扱いに
    // 回さずに消す。整数列と連続列は併合しない
    let par_int = std::env::var_os("ENOMOTO_PRESOLVE_PARALLEL_INT").is_some();
    let int_bounds = |j: usize| lb[j] == lb[j].round() && (ub[j] == f64::INFINITY || ub[j] == ub[j].round());
    // 診断用 (`ENOMOTO_DEBUG_PARALLELCOLS_COL=j`): 列 j が候補になるか、どの群に入り、併合でどう扱われたか
    let dbg_col: Option<usize> = std::env::var("ENOMOTO_DEBUG_PARALLELCOLS_COL").ok().and_then(|v| v.parse().ok());

    // この呼び出し内だけの通し行番号: `a` の行が 0..n_a_rows、`real_rows` がその後。
    let each_entry = |f: &mut dyn FnMut(usize, usize, f64)| {
        for i in 0..n_a_rows {
            for (&j, &v) in ar.col_indices_of_row_raw(i).iter().zip(ar.values_of_row(i)) {
                if v != 0.0 {
                    f(i, j, v);
                }
            }
        }
        for (gi, row) in real_rows.iter().enumerate() {
            for &(j, v) in row {
                if v != 0.0 {
                    f(n_a_rows + gi, j, v);
                }
            }
        }
    };

    // 正規化した署名 (行番号, 係数/先頭係数 のビット列) で列を群に分ける。
    // 署名を実体化せず、安価な乗算ハッシュで候補群を引き、群の代表列の署名を再計算して要素ごとに厳密比較する。
    // sig_hash(col, inv): 列 col を inv (= 1/先頭係数) 倍した署名のハッシュ
    let sig_hash = |col: &[(usize, f64)], inv: f64| -> u64 {
        let mut hash = col.len() as u64;
        for &(row_id, v) in col {
            hash = (hash.rotate_left(5) ^ row_id as u64).wrapping_mul(0x517c_c1b7_2722_0a95);
            hash = (hash.rotate_left(5) ^ (v * inv).to_bits()).wrapping_mul(0x517c_c1b7_2722_0a95);
        }
        hash
    };
    // ハッシュ連鎖: `heads[hash]` はそのハッシュの最新の群、`group_next[gid]` は次に古い群。
    // 署名が一致する群は高々 1 つなので、走査順は結果に影響しない。
    // group_members[gid]: 群 gid に属する列 (番号昇順に追加される)
    let mut group_members: Vec<Vec<usize>> = Vec::new();
    let mut group_next: Vec<usize> = Vec::new();
    let mut heads: std::collections::HashMap<u64, usize, std::hash::BuildHasherDefault<crate::presolve::redundancy::IdentityU64Hasher>> = std::collections::HashMap::default();
    // 試作 `ENOMOTO_MIP_ORDINV` の `p` ([`super::ordkey`]): 正規化を「先頭の行の係数」でなく「絶対値の最大の係数 (符号は値の和の向き)」で行い、
    // ハッシュは正規化した値を 1e-9 の格子に丸めて取り、比べは相対 1e-12 の許容誤差にする。先頭の行の係数で割った値のビット比べは、
    // 行の並びで先頭の行が変わると丸めが変わり、同じ平行列の組を見落とす (physiciansched6-2 で併合が 100 本対 51〜56 本)
    let tol_mode = super::ordkey::ordinv('p');
    let okeys = if tol_mode { super::ordkey::keys() } else { None };
    let norm_inv = |col: &[(usize, f64)]| -> f64 {
        if !tol_mode {
            return 1.0 / col[0].1;
        }
        let m = col.iter().map(|&(_, v)| v.abs()).fold(0.0f64, f64::max);
        let sum: f64 = col.iter().map(|&(_, v)| v / m).sum();
        let sg = if sum.abs() > 1e-9 * col.len() as f64 { sum.signum() } else { col.iter().find(|&&(_, v)| v.abs() == m).map_or(1.0, |&(_, v)| v.signum()) };
        sg / m
    };
    let sig_hash_tol = |col: &[(usize, f64)], inv: f64| -> u64 {
        let mut hash = col.len() as u64;
        for &(row_id, v) in col {
            hash = (hash.rotate_left(5) ^ row_id as u64).wrapping_mul(0x517c_c1b7_2722_0a95);
            hash = (hash.rotate_left(5) ^ ((v * inv * 1e9).round() as i64) as u64).wrapping_mul(0x517c_c1b7_2722_0a95);
        }
        hash
    };
    let same_sig = |rep: &[(usize, f64)], rep_inv: f64, col: &[(usize, f64)], inv: f64| -> bool {
        rep.len() == col.len()
            && rep.iter().zip(col).all(|(&(ri, rv), &(ci, cv))| {
                ri == ci && if tol_mode { let (x, y) = (rv * rep_inv, cv * inv); (x - y).abs() <= 1e-12 * x.abs().max(1.0) } else { (rv * rep_inv).to_bits() == (cv * inv).to_bits() }
            })
    };
    // 候補条件: 下限が有限 (上限は `+inf` でもよい)、固定されていない (実制約行に現れることは下で見る)。
    let eligible = |j: usize| lb[j].is_finite() && !((ub[j] - lb[j]).abs() < TOL) && !(crate::presolve::is_int_col(j) && !(par_int && int_bounds(j)));
    // 同じ署名の相手がいない列は群の大きさが 1 で、併合に関わらない。行を 1 度流し読みして列ごとに署名のハッシュを作り、同じハッシュの列が
    // ほかにもある列だけを下の群分けに回す (列の形を作るのもその列だけ)。ハッシュの下の桁の衝突で余分に残るのは害がない (署名は下で厳密に比べる)。
    // `ORDINV` の `p` は許容誤差で比べるので、全部の列を回す
    let keep: Vec<bool> = if tol_mode {
        (0..n).map(eligible).collect()
    } else {
        let mut keep: Vec<bool> = (0..n).map(eligible).collect();
        // (先頭係数の逆数、ハッシュ)。逆数の 0 はまだ現れていない印
        let mut st: Vec<(f64, u64)> = vec![(0.0, 0); n];
        each_entry(&mut |i, j, v| {
            if keep[j] {
                let (inv, hash) = &mut st[j];
                if *hash == 0 {
                    *inv = 1.0 / v;
                    *hash = 1;
                }
                *hash = (hash.rotate_left(5) ^ i as u64).wrapping_mul(0x517c_c1b7_2722_0a95);
                *hash = (hash.rotate_left(5) ^ (v * *inv).to_bits()).wrapping_mul(0x517c_c1b7_2722_0a95) | 1;
            }
        });
        let bits = (16 * n.max(4)).next_power_of_two();
        let shift = 64 - bits.trailing_zeros();
        let (mut once, mut twice) = (vec![0u64; bits / 64 + 1], vec![0u64; bits / 64 + 1]);
        let slot = |hash: u64| {
            let k = (hash.wrapping_mul(0x9e37_79b9_7f4a_7c15) >> shift) as usize;
            (k / 64, 1u64 << (k % 64))
        };
        for &(_, hash) in st.iter().filter(|s| s.1 != 0) {
            let (w, m) = slot(hash);
            twice[w] |= once[w] & m;
            once[w] |= m;
        }
        for (kp, &(_, hash)) in keep.iter_mut().zip(&st) {
            let (w, m) = slot(hash);
            *kp = hash != 0 && twice[w] & m != 0;
        }
        keep
    };
    // 圧縮列形式へ直接流し込む。行順に出力するので各列は行番号昇順になる (署名計算の前提)。
    let columns = CscMat::from_entry_stream(n_a_rows + real_rows.len(), n, |emit| {
        each_entry(&mut |i, j, v| {
            if keep[j] {
                emit(i, j, v);
            }
        })
    });
    let mut scan: Vec<usize> = (0..n).collect();
    if okeys.is_some() {
        scan.sort_by_key(|&j| super::ordkey::sort_key(&okeys, j));
    }
    for j in scan {
        let col = columns.col(j);
        if dbg_col == Some(j) {
            eprintln!("DEBUG_PARALLELCOLS_COL {j}: nnz {} lb {} ub {} int {} c {} col {:?}", col.len(), lb[j], ub[j], crate::presolve::is_int_col(j), c[j], &col[..col.len().min(6)]);
        }
        if !keep[j] || col.is_empty() {
            continue;
        }
        // 先頭係数の逆数 (正規化用)
        let inv = norm_inv(col);
        let hash = if tol_mode { sig_hash_tol(col, inv) } else { sig_hash(col, inv) };
        let head = heads.get(&hash).copied().unwrap_or(usize::MAX);
        let mut found = None;
        let mut gid = head;
        while gid != usize::MAX {
            let rep = columns.col(group_members[gid][0]);
            let rep_inv = norm_inv(rep);
            if same_sig(rep, rep_inv, col, inv) {
                found = Some(gid);
                break;
            }
            gid = group_next[gid];
        }
        if dbg_col == Some(j) {
            eprintln!("DEBUG_PARALLELCOLS_COL {j}: candidate, group {:?} (size {})", found, found.map_or(0, |g| group_members[g].len()));
        }
        match found {
            Some(gid) => group_members[gid].push(j),
            None => {
                heads.insert(hash, group_members.len());
                group_next.push(head);
                group_members.push(vec![j]);
            }
        }
    }

    // 群を先頭の列番号順に並べたもの
    let mut groups_by_first: Vec<&Vec<usize>> = group_members.iter().collect();
    groups_by_first.sort_by_key(|v| v[0]);

    // used[j]: 列 j がこの呼び出しで既に併合 (併合先または消去) に使われたか
    let mut used = vec![false; n];
    let mut new_lb = lb.to_vec();
    let mut new_ub = ub.to_vec();
    let mut new_c = c.to_vec();
    let mut substitutions = Vec::new();
    // 消去された列の印
    let mut eliminated = vec![false; n];

    // 併合先の選び直し (既定で使う。`ENOMOTO_PRESOLVE_PARALLEL_NO_ALL_KEPT` で使わない): 群の先頭の列と併合できない列 (費用の比が違う、整数性が違う) があっても、
    // 残りの列の中で併合先を選び直して続ける。以前は先頭の列だけを併合先にしたので、先頭が費用の違う列だと群全体が併合されな
    // かった (swath1: 行 0 の費用 0 の同じ連続列 54 本が、係数の比が -1116.57 で費用 1 の列 0 と同じ群に入り、1 本も併合されない)。
    // 併合先の選び直しは群ごとに `ENOMOTO_T_PRESOLVE_PARALLEL_KEPT_TRIES` 回 (既定 64) まで
    let all_kept = std::env::var_os("ENOMOTO_PRESOLVE_PARALLEL_NO_ALL_KEPT").is_none();
    let cost_range = tunable!("ENOMOTO_T_PARALLELCOLS_COST_RANGE", 1usize, usize) != 0;
    let kept_tries = if all_kept { std::env::var("ENOMOTO_T_PRESOLVE_PARALLEL_KEPT_TRIES").ok().and_then(|v| v.parse().ok()).unwrap_or(64usize) } else { 1 };
    // 診断 `ENOMOTO_MIP_DYNCOUNT` 用: 1 つの群で併合先を選び直した回数の最大
    let mut max_tries_used = 0usize;
    for members in groups_by_first {
        if members.len() < 2 {
            continue;
        }
        let mut members = members.clone();
        // 試作 `p`: 併合先の同点を列の鍵で崩す (切なら列番号の順)
        members.sort_unstable_by_key(|&j| super::ordkey::sort_key(&okeys, j));
        let mut tries = 0usize;
        for ki in 0..members.len() - 1 {
            let kept = members[ki];
            if dbg_col.is_some_and(|d| members.contains(&d)) {
                eprintln!("DEBUG_PARALLELCOLS_COL: group of {} members, kept {kept} (used {}), first {:?}", members.len(), used[kept], &members[..members.len().min(6)]);
            }
            if used[kept] {
                if all_kept {
                    continue;
                }
                break;
            }
            if tries >= kept_tries {
                break;
            }
            max_tries_used = max_tries_used.max(tries + 1);
            tries += 1;
            // kept_lead: 併合先の先頭係数 / cur_lb, cur_ub: 併合を重ねた時点での z の範囲
            let kept_lead = columns.col(kept)[0].1;
            let mut cur_lb = new_lb[kept];
            let mut cur_ub = new_ub[kept];
            let mut any_merged = false;
            for &var in &members[ki + 1..] {
                if used[var] {
                    continue;
                }
                let var_lead = columns.col(var)[0].1;
                let mut s = var_lead / kept_lead;
                let (int_kept, int_var) = (crate::presolve::is_int_col(kept), crate::presolve::is_int_col(var));
                if int_kept != int_var {
                    continue;
                }
                if int_kept {
                    if (s.abs() - 1.0).abs() > 1e-12 {
                        continue;
                    }
                    s = s.signum();
                }
                // 比例コスト条件 c_var == s * c_kept を相対許容誤差で判定
                let predicted_c_var = s * new_c[kept];
                let tol = TOL * (1.0 + new_c[var].abs().max(predicted_c_var.abs()));
                if (new_c[var] - predicted_c_var).abs() > tol {
                    continue;
                }
                // 費用の差を 0 とみなしてよいのは、`var` を幅いっぱいに動かしたときの目的の差 `|c_var - s c_kept| (ub - lb)` も
                // `TOL` 以内のときだけ (dualfix の `ENOMOTO_T_DUALFIX_COST_RANGE` と同じ形)。スケーリング後の小さな費用 (5.8e-10) の列を
                // 幅 1.7e11 のまま費用 0 の列に併合し、目的を 0.087 失っていた (fuzz_smallcoef 種 1960。`ENOMOTO_T_PARALLELCOLS_COST_RANGE=0` で前の形)
                if cost_range && new_c[var] != predicted_c_var && !((new_c[var] - predicted_c_var).abs() * (new_ub[var] - new_lb[var]) <= TOL) {
                    continue;
                }
                // s * x_var の取りうる範囲 (z の範囲の増分)。符号で向きを決める (min/max で並べ替えると
                // 矛盾した境界 lb > ub が正常な区間に化けて実行不能性が失われる)。
                let (lo, hi) = if s >= 0.0 { (s * new_lb[var], s * new_ub[var]) } else { (s * new_ub[var], s * new_lb[var]) };
                // 負の s と `var` の上限 `+inf` の組では lo = -inf となり、併合先が自由列になってしまう。
                // その形は下流で非常に退化しやすいため、この併合は行わず `var` を未併合のまま残す (経緯は履歴メモ参照)。
                if lo == f64::NEG_INFINITY {
                    continue;
                }
                substitutions.push(Substitution { var, kept, s, var_lb: new_lb[var], var_ub: new_ub[var], kept_lb: cur_lb });
                cur_lb += lo;
                cur_ub += hi;
                used[var] = true;
                any_merged = true;
                eliminated[var] = true;
            }
            if any_merged {
                new_lb[kept] = cur_lb;
                new_ub[kept] = cur_ub;
                used[kept] = true;
            }
        }
    }

    if all_kept {
        crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::PARALLEL_KEPT_TRIES, max_tries_used as f64, kept_tries as f64);
    }
    if substitutions.is_empty() {
        return None;
    }

    // 消去列は係数・境界を 0 にし (列番号は残す)、全行からその項を取り除く。
    for s in &substitutions {
        new_c[s.var] = 0.0;
        new_lb[s.var] = 0.0;
        new_ub[s.var] = 0.0;
    }

    // 桁落ちした行の誤差を引き継ぐ (併合する相手の列が残るので、列が 1 本だけになる行は同じ 2 列の行だけ。不等式の右辺はここでは持たないので緩めない)
    let note_err = super::rowerr::any() || super::rowerr::small_any();
    let strip = |row: &[(usize, f64)]| -> Option<Vec<(usize, f64)>> {
        if !row.iter().any(|&(j, _)| eliminated[j]) {
            return None;
        }
        let new: Vec<(usize, f64)> = row.iter().copied().filter(|&(j, _)| !eliminated[j]).collect();
        if note_err {
            let _ = super::rowerr::without_col(row, &new, 0.0, 0.0);
        }
        Some(new)
    };
    let mut a_rows = csr_rows(a);
    for row in a_rows.iter_mut() {
        if let Some(new) = strip(row) {
            *row = new;
        }
    }
    let changed_real_rows = real_rows.iter().enumerate().filter_map(|(i, row)| strip(row).map(|new| (i, new))).collect();

    Some(ParallelColsResult { a: crate::sparse::csr_from_rows(&a_rows, n), c: new_c, lb: new_lb, ub: new_ub, changed_real_rows, substitutions })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::sparse::csr_from_rows;
    use crate::sparse::csr_row_vec;

    #[test]
    fn picks_another_kept_column_when_the_first_has_a_different_cost() {
        // 列 0 は列 1, 2, 3 に平行 (比 -2) だが費用の比が合わない。列 1, 2, 3 は同じ列で費用 0。
        // 既定では列 1 を併合先に選び直し、2 と 3 を併合する (ENOMOTO_PRESOLVE_PARALLEL_NO_ALL_KEPT の以前の形では群全体を併合しない)
        let a = csr_from_rows(&[vec![(0, 1.0), (1, -2.0), (2, -2.0), (3, -2.0)]], 4);
        let c = vec![1.0, 0.0, 0.0, 0.0];
        let lb = vec![0.0; 4];
        let ub = vec![10.0, 1.0, 1.0, 1.0];
        std::env::set_var("ENOMOTO_PRESOLVE_PARALLEL_NO_ALL_KEPT", "1");
        let old = merge_parallel_columns(4, &a, &[], &c, &lb, &ub);
        std::env::remove_var("ENOMOTO_PRESOLVE_PARALLEL_NO_ALL_KEPT");
        assert!(old.substitutions.is_empty());
        let r = merge_parallel_columns(4, &a, &[], &c, &lb, &ub);
        let merged: Vec<(usize, usize)> = r.substitutions.iter().map(|s| (s.kept, s.var)).collect();
        assert_eq!(merged, vec![(1, 2), (1, 3)]);
        assert_eq!((r.lb[1], r.ub[1]), (0.0, 3.0));
        assert_eq!(r.ub[0], 10.0);
    }

    #[test]
    fn merges_integer_columns_only_with_unit_scale() {
        // 整数列 0, 1 は同じ列 (s = 1)、整数列 2 は列 0 の 2 倍 (s = 2)、連続列 3 は列 0 と同じ。
        // ENOMOTO_PRESOLVE_PARALLEL_INT では 0 と 1 だけを併合する (2 は s が 1 でない、3 は整数列と連続列)。
        std::env::set_var("ENOMOTO_PRESOLVE_PARALLEL_INT", "1");
        crate::presolve::INT_MASK.with(|m| *m.borrow_mut() = Some(std::rc::Rc::new(vec![true, true, true, false])));
        let a = csr_from_rows(&[vec![(0, 1.0), (1, 1.0), (2, 2.0), (3, 1.0)], vec![(0, 3.0), (1, 3.0), (2, 6.0), (3, 3.0)]], 4);
        let c = vec![2.0, 2.0, 4.0, 2.0];
        let lb = vec![0.0; 4];
        let ub = vec![1.0, 1.0, 1.0, 1.0];
        let r = merge_parallel_columns(4, &a, &[], &c, &lb, &ub);
        crate::presolve::INT_MASK.with(|m| *m.borrow_mut() = None);
        std::env::remove_var("ENOMOTO_PRESOLVE_PARALLEL_INT");
        assert_eq!(r.substitutions.len(), 1);
        let sub = &r.substitutions[0];
        assert_eq!((sub.kept, sub.var, sub.s), (0, 1, 1.0));
        assert_eq!((r.lb[0], r.ub[0]), (0.0, 2.0));
        // z の整数値はどれも整数の x0, x1 に分かれる
        for z in 0..=2 {
            let mut x = vec![z as f64, 0.0, 0.0, 0.0];
            sub.apply(&mut x);
            assert_eq!(x[0] + x[1], z as f64);
            assert!(x[..2].iter().all(|v| v.fract() == 0.0 && (0.0..=1.0).contains(v)));
        }
    }

    #[test]
    fn merges_two_identical_columns_with_equal_cost() {
        // x0 + x1 + x2 = 10, cost x0 and x1 identical (s=1) -- must merge
        // into one, x2 left alone (different pattern: only x2 appears in
        // the second row).
        let a = csr_from_rows(&[vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(2, 1.0)]], 3);
        let c = vec![5.0, 5.0, 2.0];
        let lb = vec![0.0, 0.0, 0.0];
        let ub = vec![4.0, 6.0, 3.0];
        let r = merge_parallel_columns(3, &a, &[], &c, &lb, &ub);
        assert_eq!(r.substitutions.len(), 1);
        let sub = &r.substitutions[0];
        assert_eq!(sub.kept, 0);
        assert_eq!(sub.var, 1);
        assert!((sub.s - 1.0).abs() < 1e-9);
        assert!((r.lb[0] - 0.0).abs() < 1e-9);
        assert!((r.ub[0] - 10.0).abs() < 1e-9); // 4 + 6
        assert_eq!(r.lb[1], 0.0);
        assert_eq!(r.ub[1], 0.0);
        assert_eq!(r.c[1], 0.0);
        // Column 1 dropped from the row.
        let row0 = csr_row_vec(&r.a, 0);
        assert!(!row0.iter().any(|&(j, _)| j == 1));
    }

    #[test]
    fn recovers_a_feasible_split_at_every_extreme_and_interior_point() {
        let a = csr_from_rows(&[vec![(0, 2.0), (1, 3.0)]], 2);
        let c = vec![4.0, 6.0]; // s = 2/3 col-wise; c0 = s*c1 => 4 = (2/3)*6 OK
        let lb = vec![1.0, 0.5];
        let ub = vec![3.0, 4.0];
        let r = merge_parallel_columns(2, &a, &[], &c, &lb, &ub);
        assert_eq!(r.substitutions.len(), 1);
        let sub = &r.substitutions[0];
        assert_eq!(sub.kept, 0);
        assert_eq!(sub.var, 1);

        // z range: lb0 + min(s*lb1,s*ub1) .. ub0 + max(...)
        let z_lo = r.lb[0];
        let z_hi = r.ub[0];
        for frac in [0.0, 0.25, 0.5, 0.75, 1.0] {
            let z = z_lo + frac * (z_hi - z_lo);
            let mut x = vec![0.0; 2];
            x[0] = z;
            sub.apply(&mut x);
            let x1 = x[sub.var];
            let x0 = x[sub.kept];
            assert!(x1 >= lb[1] - 1e-9 && x1 <= ub[1] + 1e-9, "x1={x1} out of [{}, {}]", lb[1], ub[1]);
            assert!(x0 >= lb[0] - 1e-9 && x0 <= ub[0] + 1e-9, "x0={x0} out of [{}, {}]", lb[0], ub[0]);
            assert!((x0 + sub.s * x1 - z).abs() < 1e-9);
        }
    }

    #[test]
    fn handles_negative_scale() {
        let a = csr_from_rows(&[vec![(0, 1.0), (1, -2.0)]], 2);
        let lb = vec![0.0, 0.0];
        let ub = vec![5.0, 5.0];
        // col0 leading=1.0, col1 leading=-2.0 => s = -2.0/1.0 = -2.0 for
        // var=1 relative to kept=0. Cost check needs c[1] == s*c[0]: pick
        // c0=-3.0 => predicted c1 = -2.0*-3.0 = 6.0.
        let c = vec![-3.0, 6.0];
        let r = merge_parallel_columns(2, &a, &[], &c, &lb, &ub);
        assert_eq!(r.substitutions.len(), 1);
        let sub = &r.substitutions[0];
        assert!((sub.s - (-2.0)).abs() < 1e-9);
        let z_lo = r.lb[0];
        let z_hi = r.ub[0];
        for frac in [0.0, 0.33, 0.5, 0.9, 1.0] {
            let z = z_lo + frac * (z_hi - z_lo);
            let mut x = vec![0.0; 2];
            x[0] = z;
            sub.apply(&mut x);
            let x1 = x[sub.var];
            let x0 = x[sub.kept];
            assert!(x1 >= lb[1] - 1e-9 && x1 <= ub[1] + 1e-9, "x1={x1}");
            assert!(x0 >= lb[0] - 1e-9 && x0 <= ub[0] + 1e-9, "x0={x0}");
            assert!((x0 + sub.s * x1 - z).abs() < 1e-9);
        }
    }

    #[test]
    fn leaves_unequal_cost_ratio_untouched() {
        // Same pattern, but cost isn't proportional -- dominatedcol's job,
        // not this module's.
        let a = csr_from_rows(&[vec![(0, 1.0), (1, 1.0)]], 2);
        let c = vec![1.0, 2.0]; // s=1, but c1 != s*c0
        let lb = vec![0.0, 0.0];
        let ub = vec![5.0, 5.0];
        let r = merge_parallel_columns(2, &a, &[], &c, &lb, &ub);
        assert!(r.substitutions.is_empty());
    }

    #[test]
    fn merges_an_upper_unbounded_column_the_standgub_shape() {
        // lb=0, ub=+inf, cost=0 on both -- the exact shape of `standgub`'s
        // own 108-column GUB block this module was written for. Only the
        // *lower* bound needs to be finite; the merged `z`'s own upper
        // bound must come out `+inf` too, and postsolve must still recover
        // a feasible split at an arbitrarily large (but finite, as any
        // real solved value is) `z`.
        let a = csr_from_rows(&[vec![(0, 1.0), (1, 1.0)]], 2);
        let c = vec![0.0, 0.0];
        let lb = vec![0.0, 0.0];
        let ub = vec![5.0, f64::INFINITY];
        let r = merge_parallel_columns(2, &a, &[], &c, &lb, &ub);
        assert_eq!(r.substitutions.len(), 1);
        assert!(r.ub[0].is_infinite() && r.ub[0] > 0.0);
        let sub = &r.substitutions[0];
        for &z in &[0.0, 3.0, 1_000_000.0] {
            let mut x = vec![0.0; 2];
            x[0] = z;
            sub.apply(&mut x);
            let x1 = x[sub.var];
            let x0 = x[sub.kept];
            assert!(x1 >= lb[1] - 1e-9 && x1 <= ub[1] + 1e-9);
            assert!(x0 >= lb[0] - 1e-9 && x0 <= ub[0] + 1e-9);
            assert!((x0 + sub.s * x1 - z).abs() < 1e-6);
        }
    }

    #[test]
    fn leaves_a_fully_free_column_untouched() {
        // Both sides infinite -- `freevar`'s job, not this module's (see
        // the module docs' "Scope" section).
        let a = csr_from_rows(&[vec![(0, 1.0), (1, 1.0)]], 2);
        let c = vec![3.0, 3.0];
        let lb = vec![0.0, f64::NEG_INFINITY];
        let ub = vec![5.0, f64::INFINITY];
        let r = merge_parallel_columns(2, &a, &[], &c, &lb, &ub);
        assert!(r.substitutions.is_empty());
    }

    #[test]
    fn refuses_a_merge_that_would_make_the_result_lower_unbounded() {
        // `standgub`-shaped columns (`lb=0`, `ub=+inf`, `cost=0`) but with
        // *opposite-signed* leading matrix entries (`s=-1`) -- the exact
        // shape a real Netlib instance (`greenbea`) hit: both columns are
        // individually candidacy-eligible (finite `lb`), but folding `var`
        // into `kept` at `s=-1` would send `kept`'s own merged lower bound
        // to `-inf` (`lo = min(s*lb[var], s*ub[var]) = min(0, -inf) =
        // -inf`), producing a genuinely free (`lb=-inf` *and* `ub=+inf`)
        // structural column downstream -- exactly what
        // `presolve::freevar`/`simplex::slope_intercept_dual`'s own preconditions
        // require never exists past this point (see this loop's own
        // comment). Must be refused outright, not merged.
        let a = csr_from_rows(&[vec![(0, 1.0), (1, -1.0)]], 2);
        let c = vec![0.0, 0.0];
        let lb = vec![0.0, 0.0];
        let ub = vec![f64::INFINITY, f64::INFINITY];
        let r = merge_parallel_columns(2, &a, &[], &c, &lb, &ub);
        assert!(r.substitutions.is_empty());
        assert!(r.lb[0].is_finite());
    }

    #[test]
    fn merges_a_whole_group_in_one_call() {
        // Five identical columns, one call absorbs all four duplicates
        // into column 0.
        let a = csr_from_rows(&[vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0), (4, 1.0)]], 5);
        let c = vec![7.0; 5];
        let lb = vec![0.0; 5];
        let ub = vec![2.0; 5];
        let r = merge_parallel_columns(5, &a, &[], &c, &lb, &ub);
        assert_eq!(r.substitutions.len(), 4);
        assert!((r.ub[0] - 10.0).abs() < 1e-9); // 5 * 2.0
        for j in 1..5 {
            assert_eq!(r.lb[j], 0.0);
            assert_eq!(r.ub[j], 0.0);
        }
    }

    #[test]
    fn ignores_columns_with_no_real_row_appearance() {
        let a = csr_from_rows(&[], 2);
        let c = vec![1.0, 1.0];
        let lb = vec![0.0, 0.0];
        let ub = vec![5.0, 5.0];
        let r = merge_parallel_columns(2, &a, &[], &c, &lb, &ub);
        assert!(r.substitutions.is_empty());
    }
}
