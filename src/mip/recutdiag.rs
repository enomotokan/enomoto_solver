//! 診断 (既定では使わない。analysis/recut_20261222、利用者の発案・HEAD5 の依頼 2026-12-22): 探索中に下界が伸びないとき、固定の増えた問題で
//! 大域的なカットを作り直す見込みを調べるための書き出しと、書き出した問題での深いノードの LP の値の測り。
//!
//! - `ENOMOTO_MIP_DIAG_RECUTDUMP=<接頭辞>`: 初めて木に入ってから (木の中の再スタートをまたいで数える) `ENOMOTO_T_MIP_DIAG_RECUTDUMP_AT` (既定 `60,200,400`、秒、`,` 区切り) の各時刻を
//!   初めて過ぎた所 (主の木のループで根まで戻した所、大域の締めが置かれた後) で、次を書く (主のスレッドだけ、サブ MIP・写しでは書かない)。
//!   - `<接頭辞>_t<秒>_base.mps`: 木が解いている問題 (前処理の後) を、その問題の元の境界で。
//!   - `<接頭辞>_t<秒>_fix.mps`: 同じ問題を、その時点の大域の境界 (固定・締め) で。
//!   - `<接頭辞>_t<秒>_pool.mps`: `fix` にカットプールの全部のカット (根のカットと木の分離のカット。大域に成り立つ) を行として足したもの。
//!   - `<接頭辞>_t<秒>_info.json`: 木の下界・刈りの上限・根の界・固定の数。
//!   - `<接頭辞>_t<秒>_nodes.txt`: 深さの深い順の開いたノード (`ENOMOTO_T_MIP_DIAG_RECUTDUMP_NODES`、既定 40) の分枝の境界の変更
//!     (1 行目 `n 列数`、各行 `深さ 下界 (列 上か 値)...`。列の番号は書き出した問題の列の番号)。
//!   - 大域の境界には打ち切り値 (暫定解) を使った固定も入る。プールのカットにも打ち切り値つきで成り立つもの (knowscope の印) がある。
//!     書き出した問題は、`info.json` の `cutoff` を打ち切り値 (`ENOMOTO_MIP_CUTOFF`) にして解く (それより良い解だけを探す問題として成り立つ)。
//! - `ENOMOTO_MIP_DIAG_RECUTEVAL=<nodes.txt>`: 書き出した問題を前処理なし・再スタートなしで解くとき、根の後に初めて根まで戻った所で、
//!   `nodes.txt` の各ノードの境界を当てて伝播し LP を解き、値を `MIP: RECUTEVAL` の行に書いて終える (列の数が合わなければ測らない)。

use super::Solver;
use crate::mip::lp::LpStatus;
use crate::mip::lp_api::MipLp;
use crate::mip::MipProblem;

/// 書き出した時刻の数 (時刻の並びの前から)。木の中の再スタートで求解を作り直しても数え直さないよう、プロセス全体で持つ
/// (初めは求解ごとに持っていて、再スタートの後の木で同じ時刻をもう一度書き、前のものを上書きしていた)
static DONE: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
/// 初めて木に入った時刻 (主の求解の木のループで初めて根まで戻った所。時刻はここから数える)
static T0: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();

fn times() -> Vec<f64> {
    let s = env_str!("ENOMOTO_T_MIP_DIAG_RECUTDUMP_AT").unwrap_or("60,200,400");
    s.split(',').filter_map(|t| t.trim().parse::<f64>().ok()).collect()
}

/// `p` を境界 `lo`・`up` で、行 `extra` (係数, 下, 上) を足して自由 MPS 形式で書く ([`super::dump_mps`] と同じ形、列は `C{j}`)
fn write_mps(p: &MipProblem, lo: &[f64], up: &[f64], extra: &[(&[(usize, f64)], f64, f64)], f: &str) {
    use std::fmt::Write as _;
    let mut ecols: Vec<Vec<(usize, f64)>> = vec![Vec::new(); p.n];
    for (k, (c, _, _)) in extra.iter().enumerate() {
        for &(j, a) in c.iter() {
            if a != 0.0 {
                ecols[j].push((p.m + k, a));
            }
        }
    }
    let m = p.m + extra.len();
    let rlo = |i: usize| if i < p.m { p.row_lo[i] } else { extra[i - p.m].1 };
    let rup = |i: usize| if i < p.m { p.row_up[i] } else { extra[i - p.m].2 };
    let mut s = String::new();
    let _ = writeln!(s, "NAME recut\nROWS\n N OBJ");
    for i in 0..m {
        let t = if rlo(i) == rup(i) { "E" } else if rup(i).is_finite() { "L" } else { "G" };
        let _ = writeln!(s, " {t} R{i}");
    }
    let _ = writeln!(s, "COLUMNS");
    let mut in_int = false;
    for j in 0..p.n {
        if p.is_int[j] != in_int {
            let _ = writeln!(s, "    M{j} 'MARKER' {}", if p.is_int[j] { "'INTORG'" } else { "'INTEND'" });
            in_int = p.is_int[j];
        }
        if p.cost[j] != 0.0 {
            let _ = writeln!(s, "    C{j} OBJ {:e}", p.cost[j]);
        }
        for &(i, a) in p.cols[j].iter().chain(ecols[j].iter()) {
            let _ = writeln!(s, "    C{j} R{i} {a:e}");
        }
        if p.cost[j] == 0.0 && p.cols[j].is_empty() && ecols[j].is_empty() {
            let _ = writeln!(s, "    C{j} OBJ 0");
        }
    }
    if in_int {
        let _ = writeln!(s, "    MEND 'MARKER' 'INTEND'");
    }
    let _ = writeln!(s, "RHS");
    if p.offset != 0.0 {
        let _ = writeln!(s, "    RHS OBJ {:.17e}", -p.offset);
    }
    for i in 0..m {
        let r = if rup(i).is_finite() { rup(i) } else { rlo(i) };
        if r != 0.0 && r.is_finite() {
            let _ = writeln!(s, "    RHS R{i} {r:e}");
        }
    }
    let _ = writeln!(s, "RANGES");
    for i in 0..m {
        if rlo(i) != rup(i) && rlo(i).is_finite() && rup(i).is_finite() {
            let _ = writeln!(s, "    RNG R{i} {:e}", rup(i) - rlo(i));
        }
    }
    let _ = writeln!(s, "BOUNDS");
    for j in 0..p.n {
        let (l, u) = (lo[j], up[j]);
        if l == u {
            let _ = writeln!(s, " FX BND C{j} {l:e}");
            continue;
        }
        if l == f64::NEG_INFINITY {
            let _ = writeln!(s, " MI BND C{j}");
        } else if l != 0.0 {
            let _ = writeln!(s, " LO BND C{j} {l:e}");
        }
        if u.is_finite() {
            let _ = writeln!(s, " UP BND C{j} {u:e}");
        } else if p.is_int[j] {
            let _ = writeln!(s, " PL BND C{j}");
        }
    }
    let _ = writeln!(s, "ENDATA");
    let _ = std::fs::write(f, s);
}

fn jf(v: f64) -> String {
    if v.is_finite() {
        format!("{v:.17e}")
    } else {
        "null".to_string()
    }
}

impl<L: MipLp> Solver<'_, L> {
    /// 木のループで根まで戻した所で呼ぶ ([`RecutDump`] の書き出し)
    pub(super) fn recut_dump_tick(&mut self) {
        let Some(pre) = env_str!("ENOMOTO_MIP_DIAG_RECUTDUMP") else { return };
        if self.params.submip || self.snap.is_some() || self.pool_tid != 0 || self.dom.infeasible || self.dom.stack_len() != 0 {
            return;
        }
        let ts = times();
        use std::sync::atomic::Ordering;
        let tree_t = T0.get_or_init(std::time::Instant::now).elapsed().as_secs_f64();
        let mut done = DONE.load(Ordering::Relaxed);
        if done >= ts.len() || tree_t < ts[done] {
            return;
        }
        let t = ts[done];
        // 飛ばした時刻 (まとめて過ぎた) は今の一回で済ませる
        while done < ts.len() && tree_t >= ts[done] {
            done += 1;
        }
        DONE.store(done, Ordering::Relaxed);
        let p = self.p;
        let c0 = std::time::Instant::now();
        let tag = format!("{pre}_t{}", t as u64);
        let (glo, gup) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        write_mps(p, &p.col_lo, &p.col_up, &[], &format!("{tag}_base.mps"));
        write_mps(p, &glo, &gup, &[], &format!("{tag}_fix.mps"));
        let extra: Vec<(&[(usize, f64)], f64, f64)> = self.cut_pool.iter().map(|(c, r, _)| (&c[..], f64::NEG_INFINITY, *r)).collect();
        write_mps(p, &glo, &gup, &extra, &format!("{tag}_pool.mps"));
        let mut fixed = [0usize; 2];
        let mut tight = [0usize; 2];
        for j in 0..p.n {
            let k = usize::from(!p.is_int[j]);
            if glo[j] == gup[j] && p.col_lo[j] < p.col_up[j] {
                fixed[k] += 1;
            } else if glo[j] > p.col_lo[j] || gup[j] < p.col_up[j] {
                tight[k] += 1;
            }
        }
        let fixed0 = (0..p.n).filter(|&j| p.col_lo[j] == p.col_up[j]).count();
        let nmax = tunable!("ENOMOTO_T_MIP_DIAG_RECUTDUMP_NODES", 40usize, usize);
        let mut nodes: Vec<&crate::mip::queue::OpenNode> = self.queue.iter().collect();
        nodes.sort_by(|a, b| b.depth.cmp(&a.depth).then(a.lower_bound.total_cmp(&b.lower_bound)));
        nodes.truncate(nmax);
        let mut js = String::new();
        use std::fmt::Write as _;
        let _ = write!(
            js,
            "{{\"t_tree\":{tree_t:.3},\"t\":{:.3},\"n\":{},\"m\":{},\"pool\":{},\"nodes_done\":{},\"open\":{},\"tree_lb\":{},\"cutoff\":{},\"incumbent\":{},\"root_lb\":{},\"fixed0\":{fixed0},\"fixed_int\":{},\"fixed_cont\":{},\"tight_int\":{},\"tight_cont\":{},\"restarts\":{}",
            self.start.elapsed().as_secs_f64(),
            p.n,
            p.m,
            self.cut_pool.len(),
            self.nodes,
            self.queue.len(),
            jf(self.global_lower_bound()),
            jf(self.prune_limit()),
            jf(self.incumbent.as_ref().map_or(f64::INFINITY, |(z, _)| *z)),
            jf(self.root_lb_now()),
            fixed[0],
            fixed[1],
            tight[0],
            tight[1],
            self.params.restarts
        );
        js.push_str("}\n");
        let mut nt = format!("n {}\n", p.n);
        for nd in &nodes {
            let _ = write!(nt, "{} {}", nd.depth, jf(nd.lower_bound));
            for c in &nd.changes {
                let _ = write!(nt, " {} {} {:.17e}", c.col, u8::from(c.upper), c.value);
            }
            nt.push('\n');
        }
        let _ = std::fs::write(format!("{tag}_nodes.txt"), nt);
        let _ = std::fs::write(format!("{tag}_info.json"), js);
        eprintln!(
            "MIP: RECUTDUMP: wrote {tag}_*.mps at tree {tree_t:.1}s (pool {} cuts, fixed int {} cont {}, tightened int {} cont {}, tree lb {:.10e}, cutoff {:.10e}, nodes {}, {} open, {:.2}s)",
            self.cut_pool.len(),
            fixed[0],
            fixed[1],
            tight[0],
            tight[1],
            self.global_lower_bound(),
            self.prune_limit(),
            self.nodes,
            self.queue.len(),
            c0.elapsed().as_secs_f64()
        );
    }

    /// `ENOMOTO_MIP_DIAG_RECUTEVAL`: 根の後に初めて根まで戻った所で呼ぶ。測ったら終える
    pub(super) fn recut_eval_tick(&mut self) {
        let Some(f) = env_str!("ENOMOTO_MIP_DIAG_RECUTEVAL") else { return };
        if self.params.submip || self.snap.is_some() || self.pool_tid != 0 || self.dom.stack_len() != 0 {
            return;
        }
        let p = self.p;
        let root = self.root_lb_now();
        let s = std::fs::read_to_string(f).unwrap_or_default();
        let mut lines = s.lines();
        let n = lines.next().and_then(|l| l.strip_prefix("n ")).and_then(|v| v.trim().parse::<usize>().ok()).unwrap_or(0);
        eprintln!("MIP: RECUTEVAL root {:.10e} rows {} (problem {}) pool {} restarts {} t {:.2}", root, self.lp.num_rows(), p.m, self.cut_pool.len(), self.params.restarts, self.start.elapsed().as_secs_f64());
        if n != p.n || self.params.restarts > 0 {
            eprintln!("MIP: RECUTEVAL skipped: columns {} vs {n}, restarts {}", p.n, self.params.restarts);
            std::process::exit(0);
        }
        for (k, l) in lines.enumerate() {
            let w: Vec<&str> = l.split_whitespace().collect();
            if w.len() < 2 {
                continue;
            }
            let t0 = std::time::Instant::now();
            self.dom.reset_to_root(p);
            let mut ok = true;
            for c in w[2..].chunks(3) {
                let (Some(j), Some(up), Some(val)) = (c.first().and_then(|x| x.parse::<usize>().ok()), c.get(1), c.get(2).and_then(|x| x.parse::<f64>().ok())) else { continue };
                if *up == "1" {
                    self.dom.tighten_upper(p, j, val);
                } else {
                    self.dom.tighten_lower(p, j, val);
                }
                if self.dom.infeasible {
                    ok = false;
                    break;
                }
            }
            let (z, st) = if ok && self.dom.propagate(p) {
                self.sync_lp();
                let st = self.lp.solve(&self.limits(u64::MAX));
                let z = match st {
                    LpStatus::Optimal => self.lp.objective() + p.offset,
                    LpStatus::Infeasible | LpStatus::ObjectiveBound => f64::INFINITY,
                    _ => f64::NAN,
                };
                (z, format!("{st:?}"))
            } else {
                (f64::INFINITY, "propagation".to_string())
            };
            eprintln!("MIP: RECUTEVAL node {k} depth {} lb {} lp {:.10e} ({st}) {:.3}s", w[0], w[1], z, t0.elapsed().as_secs_f64());
        }
        std::process::exit(0);
    }
}
