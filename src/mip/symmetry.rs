//! 対称性の検出 (列の置換で問題全体 (費用・境界・整数性・行) が変わらないもの) と、対称性を崩す不等式。
//!
//! **検出**: 行と列の二部グラフ (辺の重みは係数) の色の細分化 (color refinement) で、入れ替えうる列の組
//! (同じ色の列) を求め、列 `a` を `b` に写す置換を個別化 (individualization) と細分化を繰り返して作る
//! (色が全て 1 列ずつになるまで。残った同じ色の列は、なるべく同じ列どうし (固定) を対応させる)。
//! 得た置換は費用・境界・整数性と全ての行 (行の多重集合が置換で写り合う) を確かめてから生成元にする。
//! 生成元で同じ軌道 (union-find) に入った列の組は試さない。HiGHS の `HighsSymmetryDetection` (個別化・細分化による
//! 自己同型の探索) を簡略化したもの (探索木の後戻りはせず、貪欲に 1 本だけ辿る)。
//!
//! **対称性を崩す不等式** (lex-leader): 列の番号の順の辞書式で最大の解 `x*` は、群の全ての元 `σ` について
//! `x* >=_lex σ(x*)` (`σ(x)_k = x_{σ^{-1}(k)}`) を満たす。`σ` が最初に動かす番号を `i` とすると、それより前は同じなので
//! `x_i >= x_{σ^{-1}(i)}` が成り立つ。これを (1) 生成元ごとに、(2) 全ての元の中で最初に動かされる番号 `i0` の軌道の
//! 全ての列 `k` について `x_{i0} >= x_k` (`i0` より前を動かす元はないので) 加える。どれも同じ辞書式の順から
//! 導くので同時に成り立つ (最適解のうち辞書式で最大のものを残す)。

use super::problem::MipProblem;

pub(crate) fn mix(a: u64, b: u64) -> u64 {
    // splitmix64 の混ぜ方
    let mut z = a ^ b.wrapping_add(0x9E37_79B9_7F4A_7C15).wrapping_add(a << 6).wrapping_add(a >> 2);
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

fn fbits(v: f64) -> u64 {
    if v == 0.0 { 0 } else { v.to_bits() }
}

/// 見つけた対称性。
pub struct Symmetry {
    /// 生成元 (列の置換 `perm[j] = σ(j)`)。
    pub generators: Vec<Vec<usize>>,
    /// 列の軌道の番号 (動かない列は `usize::MAX`)。
    pub orbit: Vec<usize>,
    /// 軌道の数 (2 列以上のもの)。
    pub num_orbits: usize,
}

thread_local! {
    /// 検出の手間 (色の細分化・置換の確かめで読んだ非零と列・行の数の合計、スレッドごと)。`ENOMOTO_MIP_PRESOLVE_WORK` の上限に使う
    static WORK: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

thread_local! {
    /// 細分化の手間を行・列の長さ L の L (1 + log2 L) で数えたもの ([`refine_unit`])。`ENOMOTO_MIP_PRESOLVE_WORK` の 2 つ目の上限に使う
    static LWORK: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    /// 細分化にかかった時間の合計 (秒、診断用)
    static RTIME: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
    /// [`WORK`] のうち `search` の色ごとの列の表を作る分 (較正用)
    static SWORK: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    /// 確かめ (`verify`) の手間 (較正用)
    static VWORK: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

/// 診断 `ENOMOTO_MIP_SYMPROF` (analysis/symprof_20261206、振る舞いは変えない): 検出の秒を部分ごとに数える。
/// 秒の番号: 0 最初の細分化、1 準備 (色の組・行のハッシュの多重集合)、2 疎な探り (`SYMPRE` の probe) の全体、3 探索・探りの中の細分化 (`refine_inc`)、
/// 4 探索・探りの中の色ごとの列の表、5 確かめ (`verify`)、6 近道の置換 (`shortcut_perm`)、7 深い探索 (`search`) の全体、8 色の写し (`to_vec`)。
/// 回数の番号: 0 深い探索の試し、1 `refine_inc` の呼び、2 確かめの呼び、3 探索の段 (個別化)、4 探りの試し
pub(crate) fn symprof() -> bool {
    env_str!("ENOMOTO_MIP_SYMPROF").is_some()
}

thread_local! {
    static SYMPROF_T: std::cell::RefCell<[f64; 9]> = const { std::cell::RefCell::new([0.0; 9]) };
    static SYMPROF_N: std::cell::RefCell<[u64; 5]> = const { std::cell::RefCell::new([0; 5]) };
    /// `add_symmetry_rows` の区切り (名前、始めからの秒)
    static SYMPROF_MARKS: std::cell::RefCell<Vec<(&'static str, f64)>> = const { std::cell::RefCell::new(Vec::new()) };
}

/// [`symprof`] の秒を足す (`t` からの経過)
pub(crate) fn prof_t(k: usize, t: Option<std::time::Instant>) {
    if let Some(t) = t {
        let e = t.elapsed().as_secs_f64();
        SYMPROF_T.with(|a| a.borrow_mut()[k] += e);
    }
}

/// [`symprof`] の回数を足す
pub(crate) fn prof_n(k: usize, v: u64) {
    if symprof() {
        SYMPROF_N.with(|a| a.borrow_mut()[k] += v);
    }
}

/// [`symprof`] なら今の時刻
pub(crate) fn prof_now() -> Option<std::time::Instant> {
    symprof().then(std::time::Instant::now)
}

/// [`symprof`] の区切りを置く
pub(crate) fn prof_mark(name: &'static str, secs: f64) {
    if symprof() {
        SYMPROF_MARKS.with(|m| m.borrow_mut().push((name, secs)));
    }
}

/// [`symprof`] の数えを出して空にする
pub(crate) fn prof_dump(tag: &str, total: f64) {
    if !symprof() {
        return;
    }
    let t = SYMPROF_T.with(|a| std::mem::take(&mut *a.borrow_mut()));
    let n = SYMPROF_N.with(|a| std::mem::take(&mut *a.borrow_mut()));
    let marks = SYMPROF_MARKS.with(|m| std::mem::take(&mut *m.borrow_mut()));
    let ms: Vec<String> = marks.iter().map(|(k, v)| format!("{k} {v:.3}")).collect();
    eprintln!(
        "MIP: SYMPROF {tag}: total {total:.3}s; marks [{}]; detect: refine0 {:.3} setup {:.3} probe {:.3} search {:.3} | inside: refine_inc {:.3} groups {:.3} verify {:.3} shortcut {:.3} copies {:.3} | counts: tries {} refine_inc {} verify {} levels {} probes {}",
        ms.join(", "), t[0], t[1], t[2], t[7], t[3], t[4], t[5], t[6], t[8], n[0], n[1], n[2], n[3], n[4]
    );
}

/// [`LWORK`] の値。
pub fn log_work() -> u64 {
    LWORK.with(|c| c.get())
}

/// [`RTIME`] の値。
pub fn refine_time() -> f64 {
    RTIME.with(|c| c.get())
}

/// [`VWORK`] の値。
pub fn verify_work() -> u64 {
    VWORK.with(|c| c.get())
}

/// [`SWORK`] の値。
pub fn search_work() -> u64 {
    SWORK.with(|c| c.get())
}

fn add_work(w: usize) {
    WORK.with(|c| c.set(c.get() + w as u64));
}

fn work() -> u64 {
    WORK.with(|c| c.get())
}

/// 細分化 1 回の手間: 行・列ごとに並べ替える長さ L の L (1 + log2 L) の和と行・列の数 (長い行の並べ替えが重い: nw04 は 36 行で
/// 1 行 1.7 万の非零)。問題ごとに 1 回だけ数える (同じ問題で何度も呼ばれる)
fn refine_unit(p: &MipProblem) -> usize {
    thread_local! {
        static CACHE: std::cell::Cell<(usize, usize, usize, usize)> = const { std::cell::Cell::new((usize::MAX, 0, 0, 0)) };
    }
    let key = (p.m, p.n, p.nnz);
    let (m0, n0, z0, u0) = CACHE.with(|c| c.get());
    if (m0, n0, z0) == key {
        return u0;
    }
    let f = |l: usize| if l == 0 { 0.0 } else { l as f64 * (1.0 + (l as f64).log2()) };
    let u = (p.rows.iter().map(|r| f(r.len())).sum::<f64>() + p.cols.iter().map(|c| f(c.len())).sum::<f64>()) as usize + p.m + p.n;
    CACHE.with(|c| c.set((p.m, p.n, p.nnz, u)));
    u
}

/// 探索の色の細分化の回数の上限。既定 50。`ENOMOTO_MIP_HO6_SYMREFINE` (2026-11-06 から既定、`=0` で止める) なら
/// `ENOMOTO_T_MIP_HO6_SYMREFINE_ITERS` (既定 100000、実質は不動点まで)。時刻で鎖のようにつながる模型 (unit commitment の
/// uccase12 など) では、1 回の細分化で区別が鎖を 1 段しか伝わらないので、50 回では不動点 (等しい分割) に届かない
pub(super) fn refine_iters() -> usize {
    if env_def!("ENOMOTO_MIP_HO6_SYMREFINE", "1").is_some() {
        tunable!("ENOMOTO_T_MIP_HO6_SYMREFINE_ITERS", 100000usize, usize)
    } else {
        50
    }
}

thread_local! {
    /// 診断 (`ENOMOTO_MIP_HO6_SYMWORK` のログ): 細分化が回数の上限で止まった (不動点の前) 回数と、呼んだ回数
    static REFINE_CAPPED: std::cell::Cell<(u64, u64)> = const { std::cell::Cell::new((0, 0)) };
}

/// 色の細分化。色の種類の数が増えなくなるまで (最大 `max_iter` 回) 繰り返す。
fn refine(p: &MipProblem, col: &mut [u64], row: &mut [u64], max_iter: usize) {
    let mut capped = true;
    refine_body(p, col, row, max_iter, &mut capped);
    REFINE_CAPPED.with(|c| {
        let (a, b) = c.get();
        c.set((a + capped as u64, b + 1));
    });
}

/// `ENOMOTO_MIP_HO6_SYMREFINE` (2026-11-06 から既定): 探索の中の細分化を、色が変わった列 `seeds` から始めて、前の回で色が変わった要素の隣だけを
/// 塗り直す形 (作業リスト) で行う。全ての行・列を毎回塗り直す [`refine`] と同じく、行は列の色から、列は新しい行の色から作る。
/// 色の種類の数 (列と行の色ごとの数を持って数える) が増えなくなるか、塗り直す要素がなくなれば止める。A と B の両方に同じ手順を
/// 使うので、同型な組では対応する結果になる (見つけた置換は呼び出し側が [`verify`] で確かめる)
pub(super) fn refine_inc(p: &MipProblem, col: &mut [u64], row: &mut [u64], seeds: &[usize], max_iter: usize) {
    let tr = std::time::Instant::now();
    let tp = prof_now();
    prof_n(1, 1);
    let mut cnt: crate::fixhash::HashMap<u64, u32> = crate::fixhash::HashMap::with_capacity_and_hasher(p.n + p.m, Default::default());
    for &c in col.iter().chain(row.iter()) {
        *cnt.entry(c).or_insert(0) += 1;
    }
    let mut classes = cnt.len();
    let mut changed_cols: Vec<usize> = seeds.to_vec();
    let mut stamp_r = vec![u32::MAX; p.m];
    let mut stamp_c = vec![u32::MAX; p.n];
    let mut buf: Vec<u64> = Vec::new();
    let mut capped = true;
    let mut upd = |cnt: &mut crate::fixhash::HashMap<u64, u32>, old: u64, new: u64| {
        if let Some(k) = cnt.get_mut(&old) {
            *k -= 1;
            if *k == 0 {
                cnt.remove(&old);
            }
        }
        *cnt.entry(new).or_insert(0) += 1;
    };
    for it in 0..max_iter as u32 {
        let mut rows_to: Vec<usize> = Vec::new();
        for &j in &changed_cols {
            for &(i, _) in &p.cols[j] {
                if stamp_r[i] != it {
                    stamp_r[i] = it;
                    rows_to.push(i);
                }
            }
        }
        let mut work = 0usize;
        let new_rows: Vec<u64> = rows_to
            .iter()
            .map(|&i| {
                buf.clear();
                buf.extend(p.rows[i].iter().map(|&(j, a)| mix(col[j], fbits(a))));
                work += buf.len();
                buf.sort_unstable();
                buf.iter().fold(row[i], |h, &v| mix(h, v))
            })
            .collect();
        let rows_ch = relabel_filter(&rows_to, &new_rows, row, &cnt);
        for &(i, v) in &rows_ch {
            upd(&mut cnt, row[i], v);
            row[i] = v;
        }
        let mut cols_to: Vec<usize> = Vec::new();
        for &(i, _) in &rows_ch {
            for &(j, _) in &p.rows[i] {
                if stamp_c[j] != it {
                    stamp_c[j] = it;
                    cols_to.push(j);
                }
            }
        }
        let new_cols: Vec<u64> = cols_to
            .iter()
            .map(|&j| {
                buf.clear();
                buf.extend(p.cols[j].iter().map(|&(i, a)| mix(row[i], fbits(a))));
                work += buf.len();
                buf.sort_unstable();
                buf.iter().fold(col[j], |h, &v| mix(h, v))
            })
            .collect();
        let cols_ch = relabel_filter(&cols_to, &new_cols, col, &cnt);
        for &(j, v) in &cols_ch {
            upd(&mut cnt, col[j], v);
            col[j] = v;
        }
        add_work(work + rows_to.len() + cols_to.len());
        LWORK.with(|c| c.set(c.get() + (work + rows_to.len() + cols_to.len()) as u64));
        changed_cols = cols_ch.iter().map(|&(j, _)| j).collect();
        if changed_cols.is_empty() || cnt.len() == classes {
            capped = false;
            break;
        }
        classes = cnt.len();
    }
    REFINE_CAPPED.with(|c| {
        let (a, b) = c.get();
        c.set((a + capped as u64, b + 1));
    });
    RTIME.with(|c| c.set(c.get() + tr.elapsed().as_secs_f64()));
    prof_t(3, tp);
}

/// `ENOMOTO_MIP_SYMFAST` の `r` (既定、`=0` で前の形。analysis/symprof_20261206): 検出の最初の細分化を、分割の細分化
/// (bliss・Traces と同じ、割り手のセルの待ち行列と Hopcroft の「小さい側」) で行う。
/// - 頂点は列 0..n と行 n..n+m。初めのセルは今の色 (列と行は別のセル)。
/// - 待ち行列から割り手のセル S を取り、S の頂点の隣 u ごとに「S への辺の係数の多重集合」のハッシュ (係数のハッシュの和) を数え、
///   触れたセルを値で割る (触れていない頂点は値 0 の組)。割れたセルは、待ち行列に入っていれば全部の断片を、入っていなければ
///   最大の断片を除いて待ち行列に入れる (除いた断片への多重集合は、元のセルへの多重集合から他の断片の分を引いたもので決まる)。
/// - 待ち行列が空になったら、どのセルも全部のセルについて割れない (安定)。これは [`refine`] の不動点 (隣の色と係数の多重集合で
///   割れなくなる、初めの色の最も粗い細分) と同じ分割。色の値はセルの番号から作り直す (値は前と違う)。
///
/// [`refine`] は不動点まで毎回全部の行と列を塗り直すので、区別が 1 回に 1 段しか伝わらない問題 (chromaticindex1024-7 で約 2000 回・12 秒)
/// で回数が大きさに比例して増える。こちらは全体で非零 × log の手間
fn refine_pt(p: &MipProblem, col: &mut [u64], row: &mut [u64]) {
    let tr = std::time::Instant::now();
    let mut pt = Part::from_colors(p, col, row);
    let mut sc = PartScratch::new(p.n + p.m);
    let all: Vec<usize> = (0..pt.start.len()).collect();
    let work = pt.refine(p, &mut sc, all, true);
    pt.write_colors(col, row);
    add_work(work + p.n + p.m);
    LWORK.with(|c| c.set(c.get() + (work + p.n + p.m) as u64));
    REFINE_CAPPED.with(|c| {
        let (a, b) = c.get();
        c.set((a, b + 1));
    });
    RTIME.with(|c| c.set(c.get() + tr.elapsed().as_secs_f64()));
}

/// 頂点 (列 0..n、行 n..n+m) の分割 (bliss・Traces と同じ持ち方): セルごとに `elem` の中の続いた区間 (`start`・`len`) を持ち、
/// 頂点の位置 `pos` とセルの番号 `cell` を持つ。セルの番号は構造だけで決まる順に振るので ([`Part::refine`])、同じ形の 2 つの分割
/// (探索の A と B) では対応するセルが同じ番号になる。`inq` はセルが割り手の待ち行列にあるか (安定なら全部 `false`)
#[derive(Clone)]
pub(super) struct Part {
    elem: Vec<usize>,
    pos: Vec<usize>,
    cell: Vec<usize>,
    start: Vec<usize>,
    len: Vec<usize>,
    inq: Vec<bool>,
    n: usize,
}

/// [`Part::refine`] の作業用の配列 (呼び出しの間で使い回す。`acc` は使い終わりに 0 に戻す)
pub(super) struct PartScratch {
    acc: Vec<u64>,
    touched: Vec<usize>,
}

impl PartScratch {
    pub(super) fn new(nv: usize) -> Self {
        PartScratch { acc: vec![0; nv], touched: Vec::new() }
    }
}

impl Part {
    /// 色 (列 `col`、行 `row`) から分割を作る。セルは (列か行か, 色) の順、セルの中は頂点の番号の順
    pub(super) fn from_colors(p: &MipProblem, col: &[u64], row: &[u64]) -> Part {
        let (n, m) = (p.n, p.m);
        let nv = n + m;
        let key0 = |v: usize| if v < n { (0u8, col[v]) } else { (1u8, row[v - n]) };
        let mut elem: Vec<usize> = (0..nv).collect();
        elem.sort_unstable_by_key(|&v| (key0(v), v));
        let mut pos = vec![0usize; nv];
        let mut cell = vec![0usize; nv];
        let mut start: Vec<usize> = Vec::new();
        let mut len: Vec<usize> = Vec::new();
        for (k, &v) in elem.iter().enumerate() {
            pos[v] = k;
            if k == 0 || key0(elem[k - 1]) != key0(v) {
                start.push(k);
                len.push(0);
            }
            let c = start.len() - 1;
            cell[v] = c;
            len[c] += 1;
        }
        let inq = vec![false; start.len()];
        Part { elem, pos, cell, start, len, inq, n }
    }

    /// セルの数
    pub(super) fn num_cells(&self) -> usize {
        self.start.len()
    }

    /// 色を書き戻す (セルの番号から、一対一の混ぜ方 fmix64 で)。セルの番号は列と行を通して重ならないので、違うセルは必ず違う値になる。
    /// [`mix`] (splitmix64 の形) で種と番号を混ぜると、種が数ビットだけ違う列と行の値が重なり ((a<<6) などの線形の部分)、
    /// 後の [`refine_inc`] が列と行の色を同じ色として数えて、細分化が変わった (chromaticindex512-7 の探りで色の数 39911 -> 39135)
    pub(super) fn write_colors(&self, col: &mut [u64], row: &mut [u64]) {
        let fmix = |x: u64| {
            let mut z = x ^ 0x5EED_C0C0_5A17_0001;
            z = (z ^ (z >> 33)).wrapping_mul(0xFF51_AFD7_ED55_8CCD);
            z = (z ^ (z >> 33)).wrapping_mul(0xC4CE_B9FE_1A85_EC53);
            z ^ (z >> 33)
        };
        for (j, c) in col.iter_mut().enumerate() {
            *c = fmix(self.cell[j] as u64);
        }
        for (i, r) in row.iter_mut().enumerate() {
            *r = fmix(self.cell[self.n + i] as u64);
        }
    }

    /// 割り手の待ち行列 `queue` (順に処理する) から安定になるまで細分化する。戻り値は読んだ隣の数 (手間)。`stop` なら 1024 回ごとに
    /// 前処理の止めの合図を見る。
    /// - 割り手のセル S を取り、S の頂点の隣 u ごとに「S への辺の係数の多重集合」のハッシュ (係数のハッシュの和) を数え、
    ///   触れたセルを値で割る (触れていない頂点は値 0 の組)。割れたセルは、待ち行列に入っていれば全部の断片を、入っていなければ
    ///   最大の断片を除いて待ち行列に入れる (除いた断片への多重集合は、元のセルへの多重集合から他の断片の分を引いたもので決まる)。
    /// - 断片の順は (触れていない組、値の小さい順) で、新しいセルの番号はその順に振る。最大の断片が同じ大きさで並ぶときは前の断片。
    ///   どれも頂点の番号によらないので、セルの番号は構造だけで決まる。
    /// - 待ち行列が空になったら、どのセルも全部のセルについて割れない (安定)。これは [`refine`] の不動点 (隣の色と係数の多重集合で
    ///   割れなくなる、初めの色の最も粗い細分) と同じ分割。
    pub(super) fn refine(&mut self, p: &MipProblem, sc: &mut PartScratch, queue: Vec<usize>, stop: bool) -> usize {
        let n = self.n;
        let mut queue: std::collections::VecDeque<usize> = queue.into();
        for &c in &queue {
            self.inq[c] = true;
        }
        let (acc, touched) = (&mut sc.acc, &mut sc.touched);
        let (elem, pos, cell, start, len, inq) = (&mut self.elem, &mut self.pos, &mut self.cell, &mut self.start, &mut self.len, &mut self.inq);
        let mut work = 0usize;
        let mut steps = 0usize;
        let wh = |a: f64| mix(0x5EED_5717_0000_0001, fbits(a)) | 1;
        while let Some(scl) = queue.pop_front() {
            inq[scl] = false;
            steps += 1;
            if stop && steps & 1023 == 0 && super::presolve_stop() {
                break;
            }
            // 割り手の頂点の隣に、辺の係数のハッシュを足す (割り手を読み終えてから割る。割る間に割り手のセルの並びが変わるため)
            let (s0, sl) = (start[scl], len[scl]);
            for k in s0..s0 + sl {
                let v = elem[k];
                let adj: &[(usize, f64)] = if v < n { &p.cols[v] } else { &p.rows[v - n] };
                work += adj.len();
                for &(w, a) in adj {
                    let u = if v < n { n + w } else { w };
                    if acc[u] == 0 {
                        touched.push(u);
                    }
                    acc[u] = acc[u].wrapping_add(wh(a));
                    if acc[u] == 0 {
                        // 和がちょうど 0 になったときは値を変えて「触れた」を保つ (多重集合のハッシュの衝突の扱い)
                        acc[u] = 1;
                    }
                }
            }
            // 触れたセルを値で割る。触れた頂点だけを (セル、値、番号) で並べ、セルの後ろに寄せる (触れていない頂点は前に残り、値 0 の断片)。
            // セル全体を並べ替えると、大きなセルに少しだけ触れる回が続く問題で手間が 2 乗になる (neos-873061)
            touched.sort_unstable_by_key(|&u| (cell[u], acc[u], u));
            let mut t = 0;
            while t < touched.len() {
                let c = cell[touched[t]];
                let mut te = t + 1;
                while te < touched.len() && cell[touched[te]] == c {
                    te += 1;
                }
                let (c0, cl) = (start[c], len[c]);
                let nt = te - t;
                if nt == cl && acc[touched[t]] == acc[touched[te - 1]] {
                    // 全部触れて同じ値: 割れない
                    t = te;
                    continue;
                }
                // 触れた頂点を並べた順にセルの後ろへ
                let base = c0 + cl - nt;
                for (k, &v) in touched[t..te].iter().enumerate() {
                    let (pv, pt) = (pos[v], base + k);
                    let w = elem[pt];
                    elem.swap(pv, pt);
                    pos[w] = pv;
                    pos[v] = pt;
                }
                // 断片: 触れていない頂点 (あれば) と、触れた頂点の同じ値の続き
                let mut frags: Vec<(usize, usize)> = Vec::new();
                if nt < cl {
                    frags.push((0, cl - nt));
                }
                let mut k = t;
                while k < te {
                    let mut e = k + 1;
                    while e < te && acc[touched[e]] == acc[touched[k]] {
                        e += 1;
                    }
                    frags.push((cl - nt + (k - t), e - k));
                    k = e;
                }
                // 最初の断片は元のセルの番号を継ぐ。ほかは新しいセル
                let largest = frags.iter().enumerate().max_by_key(|&(i, &(_, l))| (l, std::cmp::Reverse(i))).map(|(i, _)| i).unwrap();
                let was_in = inq[c];
                for (i, &(fs, fl)) in frags.iter().enumerate() {
                    let id = if i == 0 {
                        len[c] = fl;
                        c
                    } else {
                        start.push(c0 + fs);
                        len.push(fl);
                        inq.push(false);
                        let id = start.len() - 1;
                        for k in c0 + fs..c0 + fs + fl {
                            cell[elem[k]] = id;
                        }
                        id
                    };
                    if (was_in || i != largest) && !inq[id] {
                        inq[id] = true;
                        queue.push_back(id);
                    }
                }
                t = te;
            }
            for &u in touched.iter() {
                acc[u] = 0;
            }
            touched.clear();
        }
        // 止めの合図で抜けたときは、残りの印を外す
        for c in queue {
            inq[c] = false;
        }
        work
    }

    /// 頂点 `v` を個別化する: 今のセルから 1 つだけの新しいセルに分け (新しいセルの番号は次の番号)、そのセルを割り手にする
    /// (元のセルは安定だったので、小さい側の {v} だけでよい)。元から 1 つだけのセルなら何もせず `None`
    pub(super) fn individualize(&mut self, v: usize) -> Option<usize> {
        let c = self.cell[v];
        let (c0, cl) = (self.start[c], self.len[c]);
        if cl <= 1 {
            return None;
        }
        // v をセルの最後へ
        let (pv, last) = (self.pos[v], c0 + cl - 1);
        let w = self.elem[last];
        self.elem.swap(pv, last);
        self.pos[w] = pv;
        self.pos[v] = last;
        self.len[c] = cl - 1;
        self.start.push(last);
        self.len.push(1);
        self.inq.push(false);
        let id = self.start.len() - 1;
        self.cell[v] = id;
        Some(id)
    }

    /// セル `c` の頂点
    pub(super) fn cell_elems(&self, c: usize) -> &[usize] {
        &self.elem[self.start[c]..self.start[c] + self.len[c]]
    }

    /// 列 `j` のセル
    pub(super) fn cell_of(&self, j: usize) -> usize {
        self.cell[j]
    }

    /// セルの大きさ
    pub(super) fn cell_len(&self, c: usize) -> usize {
        self.len[c]
    }
}

/// `ENOMOTO_MIP_SYMFAST` (既定 `rp`、`=r` で `p` を外す、`=0`・`off` で前の形): 対称性の検出の速さの直し (analysis/symprof_20261206)。
/// `r`: 最初の細分化を分割の細分化の形に ([`refine_pt`])。
/// `p` (既定、P の 58 問で中立): 探り (`sympre::probe`) と深い探索 ([`search_part`]) の個別化と細分化も分割の構造の上で行い、段ごとの色の表を作り直さない
pub(crate) fn symfast(c: char) -> bool {
    env_def!("ENOMOTO_MIP_SYMFAST", "rp").is_some_and(|v| v.contains(c))
}

/// [`refine_inc`] の 1 段: 塗り直した要素 `idx` (新しい値 `new`) のうち、分割を変えるものだけを返す。元の色のクラスの要素が全て
/// 塗り直され、全て同じ新しい値になったなら、それはただの付け替え (分割は変わらない) なので元の値のままにする
fn relabel_filter(idx: &[usize], new: &[u64], cur: &[u64], cnt: &crate::fixhash::HashMap<u64, u32>) -> Vec<(usize, u64)> {
    // 元の色 -> (塗り直した数, 最初の新しい値, 全て同じか)
    let mut g: crate::fixhash::HashMap<u64, (u32, u64, bool)> = crate::fixhash::HashMap::default();
    for (&k, &v) in idx.iter().zip(new) {
        let e = g.entry(cur[k]).or_insert((0, v, true));
        e.0 += 1;
        if e.1 != v {
            e.2 = false;
        }
    }
    idx.iter()
        .zip(new)
        .filter(|&(&k, _)| {
            let (c, _, same) = g[&cur[k]];
            !(same && cnt.get(&cur[k]).copied().unwrap_or(0) == c)
        })
        .map(|(&k, &v)| (k, v))
        .collect()
}

fn refine_body(p: &MipProblem, col: &mut [u64], row: &mut [u64], max_iter: usize, capped: &mut bool) {
    let mut prev = usize::MAX;
    let mut buf: Vec<u64> = Vec::new();
    let unit = refine_unit(p);
    let tr = std::time::Instant::now();
    for _ in 0..max_iter {
        // 前処理の期限・止めの合図を細分化の 1 回ごとに見る (止めたら呼び手が「対称性なし」とする。analysis/hybrid_20261202 34 節)
        if super::presolve_stop() {
            break;
        }
        add_work(2 * p.nnz + p.m + p.n);
        LWORK.with(|c| c.set(c.get() + unit as u64));
        let mut new_row = vec![0u64; p.m];
        for i in 0..p.m {
            buf.clear();
            buf.extend(p.rows[i].iter().map(|&(j, a)| mix(col[j], fbits(a))));
            buf.sort_unstable();
            new_row[i] = buf.iter().fold(row[i], |h, &v| mix(h, v));
        }
        let mut new_col = vec![0u64; p.n];
        for j in 0..p.n {
            buf.clear();
            buf.extend(p.cols[j].iter().map(|&(i, a)| mix(new_row[i], fbits(a))));
            buf.sort_unstable();
            new_col[j] = buf.iter().fold(col[j], |h, &v| mix(h, v));
        }
        row.copy_from_slice(&new_row);
        col.copy_from_slice(&new_col);
        let mut all: Vec<u64> = col.to_vec();
        all.extend_from_slice(row);
        all.sort_unstable();
        all.dedup();
        if all.len() == prev {
            *capped = false;
            break;
        }
        prev = all.len();
    }
    RTIME.with(|c| c.set(c.get() + tr.elapsed().as_secs_f64()));
}

/// 行の中身 (境界と (列, 係数) の並び) のハッシュ。
pub(crate) fn row_hash(lo: f64, up: f64, entries: &mut [(usize, f64)]) -> u64 {
    entries.sort_unstable_by_key(|&(j, _)| j);
    entries.iter().fold(mix(fbits(lo), fbits(up)), |h, &(j, a)| mix(mix(h, j as u64), fbits(a)))
}

/// [`verify`] を外から呼ぶ形 (`ENOMOTO_MIP_SYMPRE`、[`super::sympre`])。
pub(crate) fn verify_perm(p: &MipProblem, perm: &[usize], row_counts: &crate::fixhash::HashMap<u64, i64>) -> bool {
    verify(p, perm, row_counts)
}

/// 置換 `perm` が問題の対称性か確かめる。`row_counts` は `p` の全部の行の [`row_hash`] の多重集合 (呼び手はみなそう作る)。
/// `ENOMOTO_MIP_EFFFIX` の `v`: 置換が動かす列と、その列に触れる行だけで同じ判定をする ([`verify_moved`])。手間の数えは前と同じ名目の量
fn verify(p: &MipProblem, perm: &[usize], row_counts: &crate::fixhash::HashMap<u64, i64>) -> bool {
    let tp = prof_now();
    prof_n(2, 1);
    let r = verify_body(p, perm, row_counts);
    prof_t(5, tp);
    r
}

fn verify_body(p: &MipProblem, perm: &[usize], row_counts: &crate::fixhash::HashMap<u64, i64>) -> bool {
    add_work(p.nnz + p.m + p.n);
    VWORK.with(|c| c.set(c.get() + (p.nnz + p.m + p.n) as u64));
    LWORK.with(|c| c.set(c.get() + (p.nnz + p.m + p.n) as u64));
    if super::efffix('v') && p.cols.len() == p.n {
        let r = verify_moved(p, perm);
        if super::efffix_check() {
            let o = verify_all(p, perm, row_counts);
            super::efffix_report('v', o == r, &|| format!("symmetry verify {o} vs {r}"));
        }
        return r;
    }
    verify_all(p, perm, row_counts)
}

/// [`verify`] の `v` の形: 動かない列は自分に写るので、列の比べは動く列だけ、行は動く列に触れる行の集合 R だけで、R の行のハッシュの多重集合と
/// R の行を置換した行のハッシュの多重集合が等しいかを見る (R の外の行は自分に写るので、全部の行の多重集合の比べ [`verify_all`] と同じ判定)
fn verify_moved(p: &MipProblem, perm: &[usize]) -> bool {
    thread_local! {
        static MARK: std::cell::RefCell<(Vec<u32>, u32)> = const { std::cell::RefCell::new((Vec::new(), 0)) };
    }
    let mut rows: Vec<usize> = Vec::new();
    let ok = MARK.with(|mk| {
        let mut mk = mk.borrow_mut();
        let (mark, ep) = &mut *mk;
        if mark.len() < p.m {
            mark.resize(p.m, 0);
        }
        if *ep == u32::MAX {
            mark.iter_mut().for_each(|x| *x = 0);
            *ep = 0;
        }
        *ep += 1;
        for j in 0..p.n {
            let k = perm[j];
            if k == j {
                continue;
            }
            if p.cost[j] != p.cost[k] || p.col_lo[j] != p.col_lo[k] || p.col_up[j] != p.col_up[k] || p.is_int[j] != p.is_int[k] {
                return false;
            }
            for &(i, _) in &p.cols[j] {
                if mark[i] != *ep {
                    mark[i] = *ep;
                    rows.push(i);
                }
            }
        }
        true
    });
    if !ok {
        return false;
    }
    let mut tmp: Vec<(usize, f64)> = Vec::new();
    let mut ha: Vec<u64> = Vec::with_capacity(rows.len());
    let mut hb: Vec<u64> = Vec::with_capacity(rows.len());
    for &i in &rows {
        tmp.clear();
        tmp.extend_from_slice(&p.rows[i]);
        ha.push(row_hash(p.row_lo[i], p.row_up[i], &mut tmp));
        tmp.clear();
        tmp.extend(p.rows[i].iter().map(|&(j, a)| (perm[j], a)));
        hb.push(row_hash(p.row_lo[i], p.row_up[i], &mut tmp));
    }
    ha.sort_unstable();
    hb.sort_unstable();
    ha == hb
}

/// 置換 `perm` で行の集まりが自分に写るか (行の比べだけ。列の目的・境界・整数性は見ない)。動く列に触れる行の集合 R で、R の行のハッシュの
/// 多重集合と、R の行を置換した行のハッシュの多重集合が等しいかを見る ([`verify_moved`] の行の部分と同じ判定。R の外の行は自分に写る)。
/// SYMKEEP の確かめ直しの控え (`symkeep::valid_idx`) が、行が変わらない間この結果を使い回す
pub(crate) fn rows_map_onto_rows(p: &MipProblem, perm: &[usize]) -> bool {
    // 動く列に触れる行は、行の表から探す (前処理の途中では列の向きの表 `p.cols` が行の表とずれていることがあり、
    // それをたどると消えた行の番号を引く。analysis/rowsymh_20261210)
    let rows: Vec<usize> = (0..p.m).filter(|&i| p.rows[i].iter().any(|&(j, _)| perm[j] != j)).collect();
    let mut tmp: Vec<(usize, f64)> = Vec::new();
    let mut ha: Vec<u64> = Vec::with_capacity(rows.len());
    let mut hb: Vec<u64> = Vec::with_capacity(rows.len());
    for &i in &rows {
        tmp.clear();
        tmp.extend_from_slice(&p.rows[i]);
        ha.push(row_hash(p.row_lo[i], p.row_up[i], &mut tmp));
        tmp.clear();
        tmp.extend(p.rows[i].iter().map(|&(j, a)| (perm[j], a)));
        hb.push(row_hash(p.row_lo[i], p.row_up[i], &mut tmp));
    }
    ha.sort_unstable();
    hb.sort_unstable();
    ha == hb
}

/// [`verify`] の前の形 (全部の列と全部の行で比べる)
fn verify_all(p: &MipProblem, perm: &[usize], row_counts: &crate::fixhash::HashMap<u64, i64>) -> bool {
    for j in 0..p.n {
        let k = perm[j];
        if p.cost[j] != p.cost[k] || p.col_lo[j] != p.col_lo[k] || p.col_up[j] != p.col_up[k] || p.is_int[j] != p.is_int[k] {
            return false;
        }
    }
    let mut counts = row_counts.clone();
    let mut tmp: Vec<(usize, f64)> = Vec::new();
    for i in 0..p.m {
        tmp.clear();
        tmp.extend(p.rows[i].iter().map(|&(j, a)| (perm[j], a)));
        let h = row_hash(p.row_lo[i], p.row_up[i], &mut tmp);
        match counts.get_mut(&h) {
            Some(c) if *c > 0 => *c -= 1,
            _ => return false,
        }
    }
    true
}

/// 行の向きの比べ (`ENOMOTO_MIP_HO3_SYMNORM` と同じ): (下限, 上限, 係数を並べた列) と (-上限, -下限, -係数を並べた列) の比べ。
/// `Greater` なら -1 倍した向きの方が小さく、`Equal` なら -1 倍しても形が同じ (同点の行)。
fn orient_cmp(lo: f64, up: f64, row: &[(usize, f64)]) -> std::cmp::Ordering {
    let mut a: Vec<f64> = row.iter().map(|t| t.1).collect();
    a.sort_by(f64::total_cmp);
    let mut b: Vec<f64> = row.iter().map(|t| -t.1).collect();
    b.sort_by(f64::total_cmp);
    // -0.0 を 0.0 にそろえて比べる (`total_cmp` は -0.0 < 0.0 とするので、右辺 0 の等式 (`a + b - c - d = 0`) は係数によらず
    // 必ず `Greater` になり、同点にもならない。既定の `ENOMOTO_MIP_HO3_SYMNORM` はこの形のまま)
    let (lo, up) = (lo + 0.0, up + 0.0);
    lo.total_cmp(&(-up + 0.0)).then(up.total_cmp(&(-lo + 0.0))).then_with(|| {
        for (x, y) in a.iter().zip(&b) {
            let c = x.total_cmp(y);
            if c != std::cmp::Ordering::Equal {
                return c;
            }
        }
        std::cmp::Ordering::Equal
    })
}

/// 仮数を 40 ビットに丸める (`ENOMOTO_MIP_SYMSCALE`): 倍率で割った係数の 1 ulp 程度の違い (前処理で 1/3 倍した行など) を
/// 吸収する。相対で約 1e-12 より近い値は同じ値になる。無限・0 はそのまま。
fn snap40(x: f64) -> f64 {
    if x == 0.0 || !x.is_finite() {
        return x;
    }
    const DROP: u32 = 52 - 40;
    let b = x.to_bits();
    let r = (b + (1u64 << (DROP - 1))) & !((1u64 << DROP) - 1);
    let y = f64::from_bits(r);
    if y.is_finite() { y } else { x }
}

/// 試作 `ENOMOTO_MIP_SYMSIGN`・`ENOMOTO_MIP_SYMSCALE`・`ENOMOTO_MIP_SYMZERO` (analysis/symsign_20261106.md) の検出に渡す写し。どれかが立つときだけ
/// 使い、`ENOMOTO_MIP_HO3_SYMNORM` の向きのそろえ (-1 倍) も必ず合わせて行う (`HO3_SYMNORM=0` は効かない)。
/// - `scale`: 各行を係数の絶対値の最大で割り (正の倍率なので実行可能な集合は同じ)、係数と有限の左右辺を [`snap40`] で丸める。
///   2 倍・1/3 倍などで写る行が同じ係数になる。丸めで相対 1e-12 より近い値は同じとみなすので、見つかる置換は
///   その誤差の範囲での対称性 (確かめ ([`verify`]) も丸めた写しの上で行う)
/// - `sign`: 向きをそろえても -1 倍で形が変わらない行 (同点の行、例 `-2 <= a + b - c - d <= 2`) に、-1 倍した行を写しに
///   足す。足した行は元の行と同じ実行可能な集合を持つ冗長な行なので、写しの対称性 (行の多重集合を保つ列の置換) は元の問題の
///   対称性。列の置換が同点の行 r を r' の -1 倍に写すとき、写しでは r → (r' の -1 倍の行)、(r の -1 倍の行) → r' と対応し、
///   係数をそのまま比べる今の検出・確かめで見つかる (符号つきの置換を行の側で扱うのと同じ)
/// - どちらでもなければ (`ENOMOTO_MIP_SYMZERO`) 向きのそろえだけ。`HO3_SYMNORM` と違い、右辺 0 の等式も係数で向きを決める ([`orient_cmp`])
/// 返す値は (写し, [-1 倍した行, 倍率で割った行, 同点の行])。
pub fn detection_copy(p: &MipProblem, scale: bool, sign: bool) -> (MipProblem, [usize; 3]) {
    let mut rows = p.rows.clone();
    let (mut lo, mut up) = (p.row_lo.clone(), p.row_up.clone());
    let (mut flipped, mut scaled, mut ties) = (0usize, 0usize, Vec::new());
    for i in 0..p.m {
        if scale {
            let f = rows[i].iter().fold(0.0f64, |m, t| m.max(t.1.abs()));
            if f > 0.0 && f.is_finite() && f != 1.0 {
                scaled += 1;
                for t in rows[i].iter_mut() {
                    t.1 = snap40(t.1 / f);
                }
                lo[i] = snap40(lo[i] / f);
                up[i] = snap40(up[i] / f);
            } else {
                for t in rows[i].iter_mut() {
                    t.1 = snap40(t.1);
                }
                lo[i] = snap40(lo[i]);
                up[i] = snap40(up[i]);
            }
        }
        match orient_cmp(lo[i], up[i], &rows[i]) {
            std::cmp::Ordering::Greater => {
                flipped += 1;
                let (l, u) = (-up[i] + 0.0, -lo[i] + 0.0);
                lo[i] = l;
                up[i] = u;
                for t in rows[i].iter_mut() {
                    t.1 = -t.1;
                }
            }
            std::cmp::Ordering::Equal if sign && !rows[i].is_empty() => ties.push(i),
            _ => {}
        }
    }
    for &i in &ties {
        let r: Vec<(usize, f64)> = rows[i].iter().map(|&(j, a)| (j, -a)).collect();
        rows.push(r);
        lo.push(-up[i] + 0.0);
        up.push(-lo[i] + 0.0);
    }
    let nt = ties.len();
    let q = MipProblem::from_rows(p.col_lo.clone(), p.col_up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, lo, up);
    (q, [flipped, scaled, nt])
}

pub(super) fn find(uf: &mut [usize], mut x: usize) -> usize {
    while uf[x] != x {
        uf[x] = uf[uf[x]];
        x = uf[x];
    }
    x
}

/// 対称性を探す。`time_cap` 秒・`max_tries` 回・手間 `work_cap` ([`WORK`] の増分) で打ち切る。見つからなければ `None`。
/// 2 つ目の値は使った手間。
pub fn detect(p: &MipProblem, time_cap: f64, max_tries: usize, work_cap: u64) -> (Option<Symmetry>, u64) {
    detect2(p, time_cap, max_tries, work_cap, u64::MAX)
}

/// [`detect`] に 2 つ目の手間の上限 `log_cap` ([`LWORK`] の増分) を足したもの。
pub fn detect2(p: &MipProblem, time_cap: f64, max_tries: usize, work_cap: u64, log_cap: u64) -> (Option<Symmetry>, u64) {
    detect_skip_twins(p, time_cap, max_tries, work_cap, log_cap, &[])
}

/// [`detect2`] で、同じ列の組 `twins` ([`twin_classes`]) を始めから同じ軌道として扱い、その中の組は探さないもの。
/// 返す生成元は探索で見つけたものだけ (`twins` の入れ替えは含まない。軌道も生成元だけから作る)。
pub fn detect_skip_twins(p: &MipProblem, time_cap: f64, max_tries: usize, work_cap: u64, log_cap: u64, twins: &[Vec<usize>]) -> (Option<Symmetry>, u64) {
    let (r, w, _) = detect_seeded(p, time_cap, max_tries, work_cap, log_cap, twins, None, &[]);
    (r, w)
}

/// [`detect_skip_twins`] に、前の検出から引き継ぐ 2 つの口を足したもの (試作 F・PRELCG のため。既定の道は `None` と `&[]` で今と同じ)。
/// - `init_col_colors` (長さ `p.n`、同じ値 = 同じ色): 検出の基本の色 (費用・境界・整数性) に重ねてから細分化する。渡した色が
///   本当の分割より細かいと群は小さくなる (結果は正しい)。長さが合わなければ使わない。
/// - `prior_gens`: 前の生成元。今の `p` で確かめ ([`verify`])、通ったものを最初から生成元に入れて軌道を結ぶ (その後の探り・探索は
///   同じ軌道の組を試さない)。長さが `p.n` でないものは捨てる。
///
/// 3 つ目の値は最初の細分化の後の列の色 (列の番号の順に出てきた順に 0 から詰めた番号)。次の検出の `init_col_colors` に渡せる。
/// 細分化の前に止まったとき (対称性なし) は空
#[allow(clippy::too_many_arguments)]
pub fn detect_seeded(
    p: &MipProblem, time_cap: f64, max_tries: usize, work_cap: u64, log_cap: u64, twins: &[Vec<usize>], init_col_colors: Option<&[u32]>, prior_gens: &[Vec<usize>],
) -> (Option<Symmetry>, u64, Vec<u32>) {
    let (w0, l0) = (work(), log_work());
    let mut colors = Vec::new();
    let r = detect_inner(p, time_cap, max_tries, (w0.saturating_add(work_cap), l0.saturating_add(log_cap)), twins, init_col_colors, prior_gens, &mut colors);
    (r, work() - w0, colors)
}

/// 同じ列 (双子) の組: 境界・整数性・費用と、全ての行の (行, 係数) が一致する列 (2 列以上の組だけ、各組は番号の昇順、
/// 組は先頭の番号の順)。組の中の 2 列の入れ替えは確かめなくても問題の対称性。固定された列と行に現れない列は除く。
/// 列ごとのハッシュで分けてから中身を比べるので O(非零の数)。
pub fn twin_classes(p: &MipProblem) -> Vec<Vec<usize>> {
    let key = |j: usize| -> u64 {
        let mut h = mix(mix(fbits(p.cost[j]), fbits(p.col_lo[j])), mix(fbits(p.col_up[j]), p.is_int[j] as u64));
        for &(i, a) in &p.cols[j] {
            h = mix(mix(h, i as u64), fbits(a));
        }
        h
    };
    let same = |a: usize, b: usize| {
        p.cost[a] == p.cost[b] && p.col_lo[a] == p.col_lo[b] && p.col_up[a] == p.col_up[b] && p.is_int[a] == p.is_int[b] && p.cols[a] == p.cols[b]
    };
    let mut buckets: crate::fixhash::HashMap<u64, Vec<Vec<usize>>> = crate::fixhash::HashMap::default();
    for j in 0..p.n {
        if p.col_lo[j] == p.col_up[j] || p.cols[j].is_empty() {
            continue;
        }
        let groups = buckets.entry(key(j)).or_default();
        match groups.iter_mut().find(|g| same(g[0], j)) {
            Some(g) => g.push(j),
            None => groups.push(vec![j]),
        }
    }
    let mut out: Vec<Vec<usize>> = buckets.into_values().flatten().filter(|g| g.len() >= 2).collect();
    out.sort_unstable_by_key(|g| g[0]);
    out
}

impl Symmetry {
    /// 生成元から軌道を作る (2 列以上の軌道だけ番号を付ける)。生成元がなければ `None`。
    pub fn from_generators(n: usize, generators: Vec<Vec<usize>>) -> Option<Symmetry> {
        if generators.is_empty() {
            return None;
        }
        let mut uf: Vec<usize> = (0..n).collect();
        for g in &generators {
            for j in 0..n {
                let (x, y) = (find(&mut uf, j), find(&mut uf, g[j]));
                if x != y {
                    uf[x] = y;
                }
            }
        }
        let mut size = vec![0usize; n];
        for j in 0..n {
            let r = find(&mut uf, j);
            size[r] += 1;
        }
        let (mut id, mut num, mut orbit) = (vec![usize::MAX; n], 0, vec![usize::MAX; n]);
        for j in 0..n {
            let r = find(&mut uf, j);
            if size[r] >= 2 {
                if id[r] == usize::MAX {
                    id[r] = num;
                    num += 1;
                }
                orbit[j] = id[r];
            }
        }
        Some(Symmetry { generators, orbit, num_orbits: num })
    }
}

/// 診断: 細分化が回数の上限で止まった回数と呼んだ回数 (`ENOMOTO_MIP_HO6_SYMWORK`・`ENOMOTO_MIP_HO6_SYMREFINE` のログ用)
pub fn refine_capped() -> (u64, u64) {
    REFINE_CAPPED.with(|c| c.get())
}

/// `ENOMOTO_MIP_HO6_SYMWORK` (2026-11-06 から既定): 対称性の検出の上限を細分化の後の探索の分だけに数えるか ([`detect_inner`])。
fn ho6_symwork() -> bool {
    env_def!("ENOMOTO_MIP_HO6_SYMWORK", "1").is_some()
}

/// 手間の上限 (`WORK` の終わり, `LWORK` の終わり) を越えたか。
/// 手間の上限を越えたか (`ENOMOTO_MIP_SUBMIP_HALT` なら止める合図でも真)
pub(super) fn over(end: (u64, u64)) -> bool {
    work() > end.0 || log_work() > end.1 || crate::cancel::halt_requested()
}

#[allow(clippy::too_many_arguments)]
fn detect_inner(
    p: &MipProblem, time_cap: f64, max_tries: usize, work_end: (u64, u64), twins: &[Vec<usize>], init_col_colors: Option<&[u32]>, prior_gens: &[Vec<usize>], colors_out: &mut Vec<u32>,
) -> Option<Symmetry> {
    let mut t0 = std::time::Instant::now();
    let mut work_end = work_end;
    let n = p.n;
    if n < 2 || p.m == 0 {
        return None;
    }
    let mut col: Vec<u64> = (0..n).map(|j| mix(mix(fbits(p.cost[j]), fbits(p.col_lo[j])), mix(fbits(p.col_up[j]), p.is_int[j] as u64))).collect();
    // `ENOMOTO_MIP_SYM_SKIP_FIXED` (試作): 固定された列 (下限 = 上限) は 1 列ずつ別の色にして動かさない。前処理の後も固定列は
    // 列として残り (timtab1 では 397 列のうち 196 列が固定・空)、互いに入れ替えられるので互換 194 個・lex-leader の行 170 本
    // (どれも 0 >= 0) と 1x25 のオービトープが出ていた。意味のない対称性で、LP の行と対称性の処理を増やすだけ
    // 値が `empty` なら、行に現れない固定列だけ (misc07 は固定された列が行に残ったまま 79x3 のオービトープの一部で、全部の固定列に
    // 別の色をつけると対称性が見つからなくなり、orbitopal fixing (8559 本) がなくなって 11 秒 -> 時間切れ。analysis/cand9bisect_20261024.md)
    if let Some(v) = env_def!("ENOMOTO_MIP_SYM_SKIP_FIXED", "empty") {
        let empty_only = v == "empty";
        if env_str!("ENOMOTO_MIP_DEBUG_SYM_FIXED").is_some() {
            let nf = (0..n).filter(|&j| p.col_lo[j] == p.col_up[j]).count();
            let ne = (0..n).filter(|&j| p.col_lo[j] == p.col_up[j] && p.cols[j].is_empty()).count();
            eprintln!("MIP: symmetry: fixed columns {nf} of {n}, of which empty {ne}");
        }
        for j in 0..n {
            if p.col_lo[j] == p.col_up[j] && (!empty_only || p.cols[j].is_empty()) {
                col[j] = mix(col[j], mix(0x5EED_F1CE_D000_0000, j as u64));
            }
        }
    }
    // [`detect_seeded`] の初めの色: 基本の色に重ねる
    if let Some(ic) = init_col_colors.filter(|c| c.len() == n) {
        for j in 0..n {
            col[j] = mix(col[j], mix(0x5EED_1417_C010_0000, ic[j] as u64));
        }
    }
    let mut row: Vec<u64> = (0..p.m).map(|i| mix(fbits(p.row_lo[i]), fbits(p.row_up[i]))).collect();
    let (rw0, rl0, rt0) = (work(), log_work(), std::time::Instant::now());
    let tp = prof_now();
    // `ENOMOTO_MIP_SYMFAST` の `r`: 分割の細分化の形 (分割は同じ)。細分化の手間を上限に数えない `HO6_SYMWORK` のときだけ (数えるときは
    // 前の形の手間の数えのまま)
    if symfast('r') && ho6_symwork() {
        // 診断 `ENOMOTO_MIP_SYMFAST_CHECK`: 前の形でも細分化し、分割が同じかを比べて出す (前の形の手間は数えに入る)
        let old = env_str!("ENOMOTO_MIP_SYMFAST_CHECK").is_some().then(|| {
            let (mut c2, mut r2) = (col.clone(), row.clone());
            let t = std::time::Instant::now();
            refine(p, &mut c2, &mut r2, refine_iters());
            (c2, r2, t.elapsed().as_secs_f64())
        });
        let t = std::time::Instant::now();
        refine_pt(p, &mut col, &mut row);
        if let Some((c2, r2, t_old)) = old {
            // 2 つの色付けが同じ分割か: 色の対応 (新 -> 旧、旧 -> 新) が両向きで一意
            let same = |a: &[u64], b: &[u64]| {
                let (mut f, mut g) = (crate::fixhash::HashMap::default(), crate::fixhash::HashMap::default());
                a.iter().zip(b).all(|(&x, &y)| *f.entry(x).or_insert(y) == y && *g.entry(y).or_insert(x) == x)
            };
            let classes = |a: &[u64]| a.iter().collect::<crate::fixhash::HashSet<_>>().len();
            eprintln!(
                "MIP: symmetry: SYMFAST check: partition same {} (columns {} classes, rows {} classes; old {} / {} classes), refine old {t_old:.3}s new {:.3}s",
                same(&col, &c2) && same(&row, &r2),
                classes(&col),
                classes(&row),
                classes(&c2),
                classes(&r2),
                t.elapsed().as_secs_f64()
            );
        }
    } else {
        refine(p, &mut col, &mut row, refine_iters());
    }
    prof_t(0, tp);
    let tp = prof_now();
    // 前処理の期限・止めの合図で止めたら「対称性なし」(変化なし)。細分化の時間は時間の上限に数えない (下の HO6_SYMWORK) ので、期限の直前に
    // 始めると期限を越えて回っていた (square47 の 4T で 1.7 秒、analysis/hybrid_20261202 34 節)
    if super::presolve_stop() {
        return None;
    }
    // `ENOMOTO_MIP_HO6_SYMWORK` (2026-11-06 から既定、`=0` で止める): 時間・手間の上限を、色の細分化の後の探索の分だけに数える (細分化に
    // 使った分を上限に足す)。uccase12 (前処理の後 8.9 万行・34 万非零) は細分化だけで手間 8.97e7 を使い、上限 2.5e7
    // (`ENOMOTO_T_MIP_PRESOLVE_WORK_SYM`) を越えて探索に 1 度も入らず「対称性なし」になっていた (HiGHS は同じ模型で生成元 33 個)
    if ho6_symwork() {
        work_end = (work_end.0.saturating_add(work() - rw0), work_end.1.saturating_add(log_work() - rl0));
        t0 += rt0.elapsed();
        if env_str!("ENOMOTO_MIP_LOG").is_some() {
            eprintln!("MIP: symmetry: refinement {:.2}s, work {} (ENOMOTO_MIP_HO6_SYMWORK: not counted in the caps)", rt0.elapsed().as_secs_f64(), work() - rw0);
        }
    }
    // [`detect_seeded`] の戻りの色 (列の番号の順に出てきた順に詰めた番号)
    {
        let mut ids: crate::fixhash::HashMap<u64, u32> = crate::fixhash::HashMap::default();
        colors_out.clear();
        colors_out.extend(col.iter().map(|&c| {
            let k = ids.len() as u32;
            *ids.entry(c).or_insert(k)
        }));
    }
    // 同じ色の列の組 (2 列以上)
    let mut cells: crate::fixhash::HashMap<u64, Vec<usize>> = crate::fixhash::HashMap::default();
    for j in 0..n {
        cells.entry(col[j]).or_default().push(j);
    }
    let mut cells: Vec<Vec<usize>> = cells.into_values().filter(|c| c.len() >= 2).collect();
    if cells.is_empty() {
        return None;
    }
    cells.sort_by_key(|c| c[0]);
    let mut row_counts: crate::fixhash::HashMap<u64, i64> = crate::fixhash::HashMap::default();
    let mut tmp: Vec<(usize, f64)> = Vec::new();
    for i in 0..p.m {
        tmp.clear();
        tmp.extend_from_slice(&p.rows[i]);
        *row_counts.entry(row_hash(p.row_lo[i], p.row_up[i], &mut tmp)).or_insert(0) += 1;
    }
    prof_t(1, tp);
    let mut uf: Vec<usize> = (0..n).collect();
    // 双子は始めから同じ軌道にしておき、その組は探さない (生成元にはしない。呼び出し側が扱う)
    for t in twins {
        for &j in &t[1..] {
            let (x, y) = (find(&mut uf, t[0]), find(&mut uf, j));
            if x != y {
                uf[x] = y;
            }
        }
    }
    let mut generators: Vec<Vec<usize>> = Vec::new();
    // [`detect_seeded`] の前の生成元: 今の問題で確かめ、通ったものを最初から入れる
    for g in prior_gens {
        // 長さ n の置換 (0..n の一対一) で、恒等でないものだけ
        let is_perm = g.len() == n && {
            let mut seen = vec![false; n];
            g.iter().all(|&k| k < n && !std::mem::replace(&mut seen[k], true))
        };
        if is_perm && (0..n).any(|j| g[j] != j) && verify(p, g, &row_counts) {
            for j in 0..n {
                let (x, y) = (find(&mut uf, j), find(&mut uf, g[j]));
                if x != y {
                    uf[x] = y;
                }
            }
            generators.push(g.clone());
        }
    }
    let mut tries = 0usize;
    // `ENOMOTO_T_MIP_SYM_TIME_EXT` = e (> `time_cap`、試作。既定 0 で使わない): 上限 `time_cap` に達した時点で、生成元が
    // `ENOMOTO_T_MIP_SYM_EXT_MIN_GENS` (既定 100) 個以上、試した組の `ENOMOTO_T_MIP_SYM_EXT_RATE` (既定 0.5) 以上で見つかって
    // いれば、上限を e 秒に延ばす。beasleyC3 では 0.3 秒で 773 個のうち 190〜490 個 (時刻しだい) で打ち切られ、根の下界
    // (背景のカットの後) が回ごとに 730〜746 と揺れた。全部見つけるのに 0.64 秒。生成元が遅くしか見つからない問題 (nw04: 0.3 秒で
    // 2 個) まで延ばすと nw04 が 11 -> 26 秒、h80x6320d (40 個) が 34〜38 -> 40〜48 秒になった (analysis/beasleyC3_r3_20261020.md)
    let ext = tunable!("ENOMOTO_T_MIP_SYM_TIME_EXT", 0.0, f64);
    let ext_rate = tunable!("ENOMOTO_T_MIP_SYM_EXT_RATE", 0.5, f64);
    let ext_min = tunable!("ENOMOTO_T_MIP_SYM_EXT_MIN_GENS", 100usize, usize);
    let mut time_cap = time_cap;
    // `ENOMOTO_MIP_SYMPRE` の (3) (試作): 深い探索の前に、全ての色の組で浅い探り (個別化 1 回と細分化) の疎な置換を集める
    // 探りは自分の上限 (残りの時間・手間の `ENOMOTO_T_MIP_SYMPRE_PROBE_FRAC` 倍、既定 0.5) で止め、使った分は深い探索の上限に足す
    // (探りが上限を先に使うと、深い探索で拾えた生成元を落とす: cod105・mushroom-best。analysis/sassy_20261110.md)
    // `ENOMOTO_MIP_SYMFAST` の `p` (既定): 探りと深い探索を分割の構造の上で行う。土台は最初の細分化の後の色の分割 (探索の後戻りの `HO3_SYMBT`・
    // 細分化を作業リストにしない `HO6_SYMREFINE=0` のときは使わない)
    let mut part_ctx = (symfast('p') && env_str!("ENOMOTO_MIP_HO3_SYMBT").is_none() && env_def!("ENOMOTO_MIP_HO6_SYMREFINE", "1").is_some()).then(|| {
        let nv = p.n + p.m;
        (Part::from_colors(p, &col, &row), (PartScratch::new(nv), PartScratch::new(nv), vec![0u8; p.n]))
    });
    if super::sympre::probe_on() {
        let (tp, w0, l0) = (std::time::Instant::now(), work(), log_work());
        let frac = tunable!("ENOMOTO_T_MIP_SYMPRE_PROBE_FRAC", 0.5, f64);
        let part = |end: u64, now: u64| now.saturating_add((end.saturating_sub(now) as f64 * frac).min(u64::MAX as f64) as u64);
        let pend = (part(work_end.0, w0), part(work_end.1, l0));
        let ptime = (time_cap - t0.elapsed().as_secs_f64()).max(0.0) * frac;
        let tq = prof_now();
        super::sympre::probe(p, &col, &row, &cells, &mut uf, &mut generators, &row_counts, (tp, ptime, pend), part_ctx.as_mut());
        prof_t(2, tq);
        work_end = (work_end.0.saturating_add(work() - w0), work_end.1.saturating_add(log_work() - l0));
        t0 += tp.elapsed();
    }
    // ログ用 (道筋は変えない、analysis/dynparam_20261223/symcap.md): 深い探索の始めの手間・時刻・生成元の数と、止めた理由
    let (dw0, dl0, dt0, dg0, mut stop_why) = (work(), log_work(), t0.elapsed().as_secs_f64(), generators.len(), "end");
    'cells: for cell in &cells {
        let a = cell[0];
        for &b in &cell[1..] {
            if ext > time_cap && t0.elapsed().as_secs_f64() > time_cap && generators.len() >= ext_min.max(1) && generators.len() as f64 >= ext_rate * tries as f64 {
                time_cap = ext;
            }
            if tries >= max_tries || t0.elapsed().as_secs_f64() > time_cap || over(work_end) {
                stop_why = if tries >= max_tries {
                    "tries"
                } else if work() > work_end.0 {
                    "work"
                } else if log_work() > work_end.1 {
                    "logwork"
                } else {
                    "time"
                };
                break 'cells;
            }
            // 前処理の期限・止めの合図で止めたら「対称性なし」(変化なし)
            if super::presolve_stop() {
                return None;
            }
            if find(&mut uf, a) == find(&mut uf, b) {
                continue;
            }
            tries += 1;
            prof_n(0, 1);
            // 延長するときは 1 回の探索の中の上限も延長後の値にする (`time_cap` をまたいだ探索が打ち切られて、見つかる生成元が
            // 772 / 773 個と回ごとに変わった)
            let tq = prof_now();
            let found = match part_ctx.as_mut() {
                Some((base, sc)) => search_part(p, base, sc, a, b, t0, time_cap.max(ext), work_end, &row_counts),
                None => search(p, &col, &row, a, b, t0, time_cap.max(ext), work_end, &row_counts),
            };
            prof_t(7, tq);
            if let Some(perm) = found {
                if verify(p, &perm, &row_counts) {
                    for j in 0..n {
                        let (x, y) = (find(&mut uf, j), find(&mut uf, perm[j]));
                        if x != y {
                            uf[x] = y;
                        }
                    }
                    generators.push(perm);
                }
            }
        }
    }
    super::dyncount_pre::cap(super::dyncount_pre::K::SYM_WALL, t0.elapsed().as_secs_f64(), time_cap);
    if env_str!("ENOMOTO_MIP_LOG").is_some() {
        eprintln!(
            "MIP: symmetry: deep search: stopped by {stop_why}, {} cells, {tries} tries, {} generators after {dg0} of the probe, work {} (left {}), log work {} (left {}), {:.3}s",
            cells.len(),
            generators.len() - dg0,
            work() - dw0,
            work_end.0.saturating_sub(work()),
            log_work() - dl0,
            work_end.1.saturating_sub(log_work()),
            t0.elapsed().as_secs_f64() - dt0
        );
    }
    if generators.is_empty() {
        return None;
    }
    if !twins.is_empty() {
        return Symmetry::from_generators(n, generators);
    }
    // 軌道 (2 列以上)
    let mut size = vec![0usize; n];
    for j in 0..n {
        let r = find(&mut uf, j);
        size[r] += 1;
    }
    let mut id = vec![usize::MAX; n];
    let mut num = 0;
    let mut orbit = vec![usize::MAX; n];
    for j in 0..n {
        let r = find(&mut uf, j);
        if size[r] >= 2 {
            if id[r] == usize::MAX {
                id[r] = num;
                num += 1;
            }
            orbit[j] = id[r];
        }
    }
    Some(Symmetry { generators, orbit, num_orbits: num })
}

/// `ENOMOTO_MIP_SYMFAST` の `p` ([`search_part`]・`sympre::probe`): 分割 `pa` と `pb` が同じ形か (セルの数と、同じ番号のセルの大きさが等しい)。
/// セルの番号は構造だけで決まるので、同じ形の細分化なら対応するセルが同じ番号になる。
/// 2026-12-20 (analysis/stein15inf_crash_20261220): 同じ番号のセルが列か行かも同じかを比べる。大きさだけを比べていたので、
/// stein15inf (前処理の後は 15 列・37 行) で A のセルは列・B の同じ番号のセルは行という形が通り、[`shortcut_part`] が列を行の頂点 (番号 n 以上) に
/// 写す置換を作り、[`verify_moved`] が範囲の外を読んで panic した。対称性は列と行を入れ替えないので、種類の違うセルがあれば
/// A と B は同じ形ではない (この 2 列を写す対称性はない)
pub(super) fn part_match(pa: &Part, pb: &Part) -> bool {
    pa.num_cells() == pb.num_cells()
        && (0..pa.num_cells()).all(|c| pa.cell_len(c) == pb.cell_len(c) && (pa.cell_elems(c)[0] < pa.n) == (pb.cell_elems(c)[0] < pb.n))
}

/// [`shortcut_perm`] の分割の形 (`ENOMOTO_MIP_SYMFAST` の `p`): 列のセルごとに、A と B の両方にある列は動かさず、片側にしかない列どうしを
/// 番号の順に対応させる (1 列だけのセルはそのまま対応)。色ごとの表 (HashMap) を作り直さず、同じ番号のセルの区間を直接比べる。
/// 呼び手が [`part_match`] を確かめてから呼ぶ
pub(super) fn shortcut_part(n: usize, pa: &Part, pb: &Part, mark: &mut [u8]) -> Vec<usize> {
    let mut perm = vec![usize::MAX; n];
    let (mut onlya, mut onlyb): (Vec<usize>, Vec<usize>) = (Vec::new(), Vec::new());
    for c in 0..pa.num_cells() {
        let (ea, eb) = (pa.cell_elems(c), pb.cell_elems(c));
        if ea[0] >= n {
            continue;
        }
        if ea.len() == 1 {
            perm[ea[0]] = eb[0];
            continue;
        }
        for &j in ea {
            mark[j] |= 1;
        }
        for &j in eb {
            mark[j] |= 2;
        }
        onlya.clear();
        onlyb.clear();
        for &j in ea {
            if mark[j] == 3 {
                perm[j] = j;
            } else {
                onlya.push(j);
            }
        }
        for &j in eb {
            if mark[j] == 2 {
                onlyb.push(j);
            }
        }
        for &j in ea.iter().chain(eb) {
            mark[j] = 0;
        }
        onlya.sort_unstable();
        onlyb.sort_unstable();
        for (&x, &y) in onlya.iter().zip(&onlyb) {
            perm[x] = y;
        }
    }
    perm
}

/// 個別化して細分化する (`ENOMOTO_MIP_SYMFAST` の `p`)。手間を数えに足す
pub(super) fn indiv_refine(p: &MipProblem, pt: &mut Part, sc: &mut PartScratch, v: usize) {
    let tp = prof_now();
    prof_n(1, 1);
    let tr = std::time::Instant::now();
    let w = match pt.individualize(v) {
        Some(id) => pt.refine(p, sc, vec![id], false),
        None => 0,
    };
    add_work(w + 1);
    LWORK.with(|c| c.set(c.get() + (w + 1) as u64));
    RTIME.with(|c| c.set(c.get() + tr.elapsed().as_secs_f64()));
    prof_t(3, tp);
}

/// [`search`] の分割の形 (`ENOMOTO_MIP_SYMFAST` の `p`): 個別化と細分化を分割の構造 ([`Part`]) の上で行う。列の選び方・近道・確かめは
/// [`search`] と同じ (A は 2 列以上のセルの最小の列 x、B は x が同じ番号のセルにあれば x、なければそのセルの最小の列)
#[allow(clippy::too_many_arguments)]
pub(super) fn search_part(
    p: &MipProblem, base: &Part, sc: &mut (PartScratch, PartScratch, Vec<u8>), a: usize, b: usize, t0: std::time::Instant, time_cap: f64, work_end: (u64, u64),
    row_counts: &crate::fixhash::HashMap<u64, i64>,
) -> Option<Vec<usize>> {
    let use_shortcut = env_str!("ENOMOTO_MIP_SYM_NO_SHORTCUT").is_none();
    let n = p.n;
    let tp = prof_now();
    let (mut pa, mut pb) = (base.clone(), base.clone());
    prof_t(8, tp);
    let (sa, sb, mark) = (&mut sc.0, &mut sc.1, &mut sc.2);
    indiv_refine(p, &mut pa, sa, a);
    indiv_refine(p, &mut pb, sb, b);
    for _ in 0..n {
        if t0.elapsed().as_secs_f64() > time_cap || over(work_end) {
            return None;
        }
        add_work(2 * n);
        SWORK.with(|c| c.set(c.get() + 2 * n as u64));
        LWORK.with(|c| c.set(c.get() + 2 * n as u64));
        prof_n(3, 1);
        let tp = prof_now();
        let ok = part_match(&pa, &pb);
        prof_t(4, tp);
        if !ok {
            return None;
        }
        if use_shortcut {
            let tp = prof_now();
            let perm = shortcut_part(n, &pa, &pb, mark);
            prof_t(6, tp);
            if verify(p, &perm, row_counts) {
                return Some(perm);
            }
        }
        // A の 2 列以上のセルの最小の列
        let Some(x) = (0..n).find(|&j| pa.cell_len(pa.cell_of(j)) >= 2) else {
            // 全て 1 列ずつ: セルで対応させる
            let mut perm = vec![0usize; n];
            for (j, pj) in perm.iter_mut().enumerate() {
                *pj = pb.cell_elems(pa.cell_of(j))[0];
            }
            return Some(perm);
        };
        let cx = pa.cell_of(x);
        let y = if pb.cell_of(x) == cx { x } else { *pb.cell_elems(cx).iter().min().unwrap() };
        indiv_refine(p, &mut pa, sa, x);
        indiv_refine(p, &mut pb, sb, y);
    }
    None
}

/// 列 `a` を `b` に写す置換を、個別化と細分化で 1 本作る (色が全て 1 列ずつになるまで)。作れなければ `None`。
/// `search` の近道 (`ENOMOTO_MIP_SYM_NO_SHORTCUT` で使わない): 今の色で、1 列だけの色は色で対応させ、2 列以上の色は A と B の
/// 両方にある列を動かさず、片側にしかない列どうしを対応させた置換を作る (呼び出し側で確かめる)。同じ形のブロックが多数ある
/// 問題 (neos-3381206-awhea: 同じ箱が 475 個) で、箱 a と b の入れ替えは最初の細分化の直後にこれで得られる
/// (A 側の残りの箱の色は {b, 他}、B 側は {a, 他} なので、他は動かさず b -> a)。個別化を全ての色が
/// 1 列になるまで続けると 1 回の試行に数百回の細分化が要り、時間の上限 (0.3 秒) までに生成元が 1 つしか見つからなかった
pub(super) fn shortcut_perm(n: usize, ma: &crate::fixhash::HashMap<u64, Vec<usize>>, mb: &crate::fixhash::HashMap<u64, Vec<usize>>) -> Option<Vec<usize>> {
    let mut perm = vec![usize::MAX; n];
    for (c, va) in ma {
        let vb = mb.get(c)?;
        if va.len() != vb.len() {
            return None;
        }
        // 両側にある列は動かさず、片側にしかない列どうしを番号の順に対応させる (1 列だけの色はそのまま対応)
        let (mut onlya, mut onlyb): (Vec<usize>, Vec<usize>) = (Vec::new(), Vec::new());
        let (mut i, mut k) = (0, 0);
        while i < va.len() || k < vb.len() {
            if i < va.len() && k < vb.len() && va[i] == vb[k] {
                perm[va[i]] = va[i];
                i += 1;
                k += 1;
            } else if k >= vb.len() || (i < va.len() && va[i] < vb[k]) {
                onlya.push(va[i]);
                i += 1;
            } else {
                onlyb.push(vb[k]);
                k += 1;
            }
        }
        if onlya.len() != onlyb.len() {
            return None;
        }
        for (x, y) in onlya.into_iter().zip(onlyb) {
            perm[x] = y;
        }
    }
    Some(perm)
}

#[allow(clippy::too_many_arguments)]
fn search(p: &MipProblem, col0: &[u64], row0: &[u64], a: usize, b: usize, t0: std::time::Instant, time_cap: f64, work_end: (u64, u64), row_counts: &crate::fixhash::HashMap<u64, i64>) -> Option<Vec<usize>> {
    // `ENOMOTO_MIP_HO3_SYMBT` (試作、既定では使わない。analysis/highs_only_20261105/G3.md): 後戻りのある探索 ([`search_bt`])
    if env_str!("ENOMOTO_MIP_HO3_SYMBT").is_some() {
        return search_bt(p, col0, row0, a, b, t0, time_cap, work_end, row_counts);
    }
    let use_shortcut = env_str!("ENOMOTO_MIP_SYM_NO_SHORTCUT").is_none();
    let n = p.n;
    let tp = prof_now();
    let (mut ca, mut ra) = (col0.to_vec(), row0.to_vec());
    let (mut cb, mut rb) = (col0.to_vec(), row0.to_vec());
    prof_t(8, tp);
    let mut level: u64 = 1;
    let indiv = |c: &mut [u64], j: usize, level: u64| c[j] = mix(c[j], 0xA5A5_0000 ^ level);
    indiv(&mut ca, a, level);
    indiv(&mut cb, b, level);
    let inc = env_def!("ENOMOTO_MIP_HO6_SYMREFINE", "1").is_some();
    if inc {
        refine_inc(p, &mut ca, &mut ra, &[a], refine_iters());
        refine_inc(p, &mut cb, &mut rb, &[b], refine_iters());
    } else {
        refine(p, &mut ca, &mut ra, refine_iters());
        refine(p, &mut cb, &mut rb, refine_iters());
    }
    for _ in 0..n {
        if t0.elapsed().as_secs_f64() > time_cap || over(work_end) {
            return None;
        }
        add_work(2 * n);
        SWORK.with(|c| c.set(c.get() + 2 * n as u64));
        LWORK.with(|c| c.set(c.get() + 2 * n as u64));
        prof_n(3, 1);
        // 色ごとの列 (A と B で同じ大きさでなければ失敗)
        let tp = prof_now();
        let mut ma: crate::fixhash::HashMap<u64, Vec<usize>> = crate::fixhash::HashMap::default();
        let mut mb: crate::fixhash::HashMap<u64, Vec<usize>> = crate::fixhash::HashMap::default();
        for j in 0..n {
            ma.entry(ca[j]).or_default().push(j);
            mb.entry(cb[j]).or_default().push(j);
        }
        prof_t(4, tp);
        if ma.len() != mb.len() {
            return None;
        }
        if use_shortcut {
            let tp = prof_now();
            let sp = shortcut_perm(n, &ma, &mb);
            prof_t(6, tp);
            if let Some(perm) = sp {
                if verify(p, &perm, row_counts) {
                    return Some(perm);
                }
            }
        }
        let mut pick: Option<(usize, usize)> = None;
        for (c, va) in &ma {
            let vb = mb.get(c)?;
            if vb.len() != va.len() {
                return None;
            }
            if va.len() >= 2 {
                let x = va[0];
                if pick.is_none_or(|(px, _)| x < px) {
                    // B では同じ列があればそれ (固定)、なければ最小の列
                    let y = if vb.contains(&x) { x } else { vb[0] };
                    pick = Some((x, y));
                }
            }
        }
        let Some((x, y)) = pick else {
            // 全て 1 列ずつ: 色で対応させる
            let mut perm = vec![0usize; n];
            for (c, va) in &ma {
                perm[va[0]] = mb[c][0];
            }
            return Some(perm);
        };
        level += 1;
        indiv(&mut ca, x, level);
        indiv(&mut cb, y, level);
        if inc {
            refine_inc(p, &mut ca, &mut ra, &[x], refine_iters());
            refine_inc(p, &mut cb, &mut rb, &[y], refine_iters());
        } else {
            refine(p, &mut ca, &mut ra, refine_iters());
            refine(p, &mut cb, &mut rb, refine_iters());
        }
    }
    None
}

/// [`search`] の後戻りのある形 (`ENOMOTO_MIP_HO3_SYMBT`、試作)。A 側は今と同じく最小の列 x を個別化し、B 側は x の色の列を
/// 1 本ずつ試す (x と同じ列を先に)。細分化の後に色の数・大きさが合わなければその枝をやめ、全部の色が 1 列になったら確かめて、
/// 合わなければ後戻りする。HiGHS の `HighsSymmetryDetection` は探索木を後戻りしながら辿る。貪欲に 1 本だけ辿る今の探索では、
/// fastxgemm-n2r6s0t2 の生成元が 1 個しか見つからない (HiGHS は 39 個)。1 回の探索の枝の数の上限は
/// `ENOMOTO_T_MIP_HO3_SYMBT_NODES` (既定 2000)
#[allow(clippy::too_many_arguments)]
fn search_bt(p: &MipProblem, col0: &[u64], row0: &[u64], a: usize, b: usize, t0: std::time::Instant, time_cap: f64, work_end: (u64, u64), row_counts: &crate::fixhash::HashMap<u64, i64>) -> Option<Vec<usize>> {
    let use_shortcut = env_str!("ENOMOTO_MIP_SYM_NO_SHORTCUT").is_none();
    let max_nodes = tunable!("ENOMOTO_T_MIP_HO3_SYMBT_NODES", 2000usize, usize);
    let indiv = |c: &mut [u64], j: usize, level: u64| c[j] = mix(c[j], 0xA5A5_0000 ^ level);
    let (mut ca, mut ra) = (col0.to_vec(), row0.to_vec());
    let (mut cb, mut rb) = (col0.to_vec(), row0.to_vec());
    indiv(&mut ca, a, 1);
    indiv(&mut cb, b, 1);
    refine(p, &mut ca, &mut ra, 50);
    refine(p, &mut cb, &mut rb, 50);
    // A 側の列は後戻りしても同じなので、段ごとの (A の色、個別化した列 x) を覚える
    let mut a_stack: Vec<(Vec<u64>, Vec<u64>)> = vec![(ca, ra)];
    let mut nodes = 0usize;
    #[allow(clippy::too_many_arguments)]
    fn rec(
        p: &MipProblem, a_stack: &mut Vec<(Vec<u64>, Vec<u64>)>, depth: usize, cb: &[u64], rb: &[u64], nodes: &mut usize, max_nodes: usize, t0: std::time::Instant, time_cap: f64,
        work_end: (u64, u64), row_counts: &crate::fixhash::HashMap<u64, i64>, use_shortcut: bool,
    ) -> Option<Vec<usize>> {
        let n = p.n;
        *nodes += 1;
        if *nodes > max_nodes || t0.elapsed().as_secs_f64() > time_cap || over(work_end) {
            return None;
        }
        add_work(2 * n);
        SWORK.with(|c| c.set(c.get() + 2 * n as u64));
        LWORK.with(|c| c.set(c.get() + 2 * n as u64));
        let ca = &a_stack[depth].0;
        let mut ma: crate::fixhash::HashMap<u64, Vec<usize>> = crate::fixhash::HashMap::default();
        let mut mb: crate::fixhash::HashMap<u64, Vec<usize>> = crate::fixhash::HashMap::default();
        for j in 0..n {
            ma.entry(ca[j]).or_default().push(j);
            mb.entry(cb[j]).or_default().push(j);
        }
        if ma.len() != mb.len() {
            return None;
        }
        for (c, va) in &ma {
            if mb.get(c).is_none_or(|vb| vb.len() != va.len()) {
                return None;
            }
        }
        if use_shortcut {
            if let Some(perm) = shortcut_perm(n, &ma, &mb) {
                if verify(p, &perm, row_counts) {
                    return Some(perm);
                }
            }
        }
        let mut pick: Option<(usize, u64)> = None;
        for (c, va) in &ma {
            if va.len() >= 2 && pick.is_none_or(|(px, _)| va[0] < px) {
                pick = Some((va[0], *c));
            }
        }
        let Some((x, cx)) = pick else {
            let mut perm = vec![0usize; n];
            for (c, va) in &ma {
                perm[va[0]] = mb[c][0];
            }
            return if verify(p, &perm, row_counts) { Some(perm) } else { None };
        };
        let level = depth as u64 + 2;
        if a_stack.len() <= depth + 1 {
            let (mut ca2, mut ra2) = a_stack[depth].clone();
            ca2[x] = mix(ca2[x], 0xA5A5_0000 ^ level);
            refine(p, &mut ca2, &mut ra2, 50);
            a_stack.push((ca2, ra2));
        }
        let vb = &mb[&cx];
        let mut ys: Vec<usize> = Vec::with_capacity(vb.len());
        if vb.contains(&x) {
            ys.push(x);
        }
        ys.extend(vb.iter().copied().filter(|&y| y != x));
        for y in ys {
            let (mut cb2, mut rb2) = (cb.to_vec(), rb.to_vec());
            cb2[y] = mix(cb2[y], 0xA5A5_0000 ^ level);
            refine(p, &mut cb2, &mut rb2, 50);
            if let Some(perm) = rec(p, a_stack, depth + 1, &cb2, &rb2, nodes, max_nodes, t0, time_cap, work_end, row_counts, use_shortcut) {
                return Some(perm);
            }
            if *nodes > max_nodes || t0.elapsed().as_secs_f64() > time_cap || over(work_end) {
                return None;
            }
        }
        None
    }
    rec(p, &mut a_stack, 0, &cb, &rb, &mut nodes, max_nodes, t0, time_cap, work_end, row_counts, use_shortcut)
}

/// 完全オービトープ: 0-1 列の行列 `vars[行][列]` で、列をどう並べ替えても問題が変わらないもの (列の入れ替えが
/// 全て対称性)。行は最小の列番号の順、列は 1 行目の列番号の順に並べる。
#[derive(Clone, Debug)]
pub struct Orbitope {
    pub vars: Vec<Vec<usize>>,
    /// 全ての行がパッキング・分割の行に含まれる (行の和 <= 1)。
    pub packing: bool,
    /// 行ごとに、パッキング・分割の行に含まれるか (動的な固定で、分枝した行が全てパッキングならパッキング用の固定を使う)。
    pub row_packing: Vec<bool>,
    /// 列の入れ替えの生成元 (列 a, 列 b, 問題全体の置換 `perm[j] = σ(j)`。0-1 でない列も一緒に動かす)。
    pub swaps: Vec<(usize, usize, std::sync::Arc<Vec<usize>>)>,
    /// 列の入れ替えがオービトープの変数だけを動かす (双子の組から作った 1xk、既定、`ENOMOTO_MIP_NO_SYM_TWIN_ORBITOPE` で止める)。`swaps` は
    /// 持たず、[`Self::canonicalize`] は値を直接入れ替える。
    pub local: bool,
    /// `ENOMOTO_MIP_ORBPP` (既定で使う。`=0` で切る) で静的と決めたオービトープ (構築時は偽): このオービトープだけを静的に扱う (全ての行を固定の順で使い、根で x_{i,c} = 0 (c > i) を
    /// 固定し、オービトープの分枝はしない)。パッキング・分割の行が 3 行以上のオービトープに付ける (van Doornmalen・Hojny の 5.1 節、SCIP の orbitope_pp)。
    pub static_pp: bool,
    /// 再スタートの前処理が消した列 ([`Hidden`])。問題の境界は仮の値なので、固定を導くときは境界の代わりに本当の値の範囲を使う。
    pub hidden: std::sync::Arc<crate::fixhash::HashMap<usize, Hidden>>,
}

/// 再スタートの前処理が代入・併合などで消した (または意味を変えた) 列。前処理は消した列の番号を残して仮の値に固定するので、オービトープの固定が
/// 問題の境界をそのまま読むと、本当の値と違う値を信じて正しい解を切る (箱詰め bp59 の 4T で 18 を最適と返した。真の値は 17。
/// analysis/packalns_20261225 の README)。
#[derive(Clone, Debug)]
pub struct Hidden {
    /// 消える前の境界
    lo: f64,
    up: f64,
    /// 代入の式 (`coeff x + sum a_j x_j = rhs`)。ほかの消し方・列の尺度が 1 でないときは `None`
    expr: Option<std::sync::Arc<crate::presolve::colsingleton::Substitution>>,
    /// 平行列の併合で残した列なら、足し込まれた列 (今の値はそれらとの和)
    mates: Vec<usize>,
}

impl Orbitope {
    /// 成分に、再スタートの前処理で消えた・意味の変わった列があるか
    pub(crate) fn has_hidden(&self) -> bool {
        !self.hidden.is_empty() && self.vars.iter().flatten().any(|j| self.hidden.contains_key(j))
    }

    /// 再スタートで列を詰めるとき ([`super::dropmap`]) に残す列 (固定されていても、番号が要る列) に印を付ける: 成分・入れ替えが動かす列と、
    /// それを足し込んだ列。続けて、印の付いた列の式に出る列も (式の中の列がまた消えた列のことがあるので、増えなくなるまで)
    pub(crate) fn mark_cols(&self, need: &mut [bool]) {
        self.vars.iter().flatten().for_each(|&j| need[j] = true);
        for (_, _, perm) in &self.swaps {
            (0..perm.len()).filter(|&j| perm[j] != j).for_each(|j| need[j] = true);
        }
        loop {
            let mut add: Vec<usize> = Vec::new();
            for (&j, h) in self.hidden.iter() {
                if need[j] || h.mates.iter().any(|&k| need[k]) {
                    add.push(j);
                    add.extend(&h.mates);
                    add.extend(h.expr.iter().flat_map(|s| s.terms.iter().map(|t| t.0)));
                }
            }
            add.retain(|&j| !need[j]);
            if add.is_empty() {
                return;
            }
            add.iter().for_each(|&j| need[j] = true);
        }
    }

    /// 詰めた番号に写す (`keep`: 新しい列 -> 元の列、`map`: 元の列 -> 新しい列か `usize::MAX`)。[`Self::mark_cols`] の列は全部残っていること
    pub(crate) fn renumber(&self, keep: &[usize], map: &[usize]) -> Orbitope {
        let hidden = self.hidden.iter().filter(|(&j, _)| map[j] != usize::MAX).map(|(&j, h)| {
            // 入れ替えに関わらない列 ([`Self::mark_cols`] が残さない) は、自分が残っていても式の列・併合の相手が消えていることがある。
            // 式の列が消えていれば式を捨てて消える前の境界を使い (範囲は広がるだけ)、消えた相手は落とす (入れ替えが動かす列ではないので、
            // 「動く列を足し込んだか」の答えは変わらない)
            let expr = h.expr.as_ref().filter(|s| map[s.var] != usize::MAX && s.terms.iter().all(|t| map[t.0] != usize::MAX)).map(|s| {
                let mut s = (**s).clone();
                s.var = map[s.var];
                s.terms.iter_mut().for_each(|t| t.0 = map[t.0]);
                std::sync::Arc::new(s)
            });
            (map[j], Hidden { lo: h.lo, up: h.up, expr, mates: h.mates.iter().map(|&k| map[k]).filter(|&k| k != usize::MAX).collect() })
        });
        Orbitope {
            vars: self.vars.iter().map(|r| r.iter().map(|&j| map[j]).collect()).collect(),
            swaps: self.swaps.iter().map(|(a, b, g)| (*a, *b, std::sync::Arc::new(keep.iter().map(|&j| map[g[j]]).collect()))).collect(),
            hidden: std::sync::Arc::new(hidden.collect()),
            ..self.clone()
        }
    }

    /// 列の入れ替えが動かす列か、動かす列を併合で足し込んだ列のうち、この列での分枝が 1 行の値だけの分枝にならないもの (動的な固定で、分枝した道では
    /// 固定をやめる列)。`moved(j)`: 入れ替えが列 j を動かすか (オービトープの成分を含む)。
    pub(crate) fn merged_cols<'a>(&'a self, moved: impl Fn(usize) -> bool + 'a) -> impl Iterator<Item = usize> + 'a {
        self.hidden.iter().filter(move |(&j, h)| !h.mates.is_empty() && (moved(j) || h.mates.iter().any(|&k| moved(k)))).map(|(&j, _)| j)
    }
}

/// 消えた列 `j` の本当の値の範囲。式があれば、式の列の今の範囲 (その列も消えていればその範囲) から計算して、消える前の境界と合わせる。
fn hidden_range(h: &crate::fixhash::HashMap<usize, Hidden>, j: usize, lo: &[f64], up: &[f64]) -> (f64, f64) {
    let Some(e) = h.get(&j) else { return (lo[j], up[j]) };
    let Some(s) = &e.expr else { return (e.lo, e.up) };
    let (mut a, mut b) = (s.rhs, s.rhs);
    for &(k, v) in &s.terms {
        let (l, u) = hidden_range(h, k, lo, up);
        let (x, y) = if v > 0.0 { (v * u, v * l) } else { (v * l, v * u) };
        a -= x;
        b -= y;
    }
    let (a, b) = if s.coeff > 0.0 { (a / s.coeff, b / s.coeff) } else { (b / s.coeff, a / s.coeff) };
    // 範囲が決まらない (NaN) ときは消える前の境界
    (if a > e.lo { a } else { e.lo }, if b < e.up { b } else { e.up })
}

/// 再スタートの前処理 (`p` から、後処理の段 `steps`・列の尺度 `d`) で消えた列・意味の変わった列を、オービトープに記す。
/// 対象の列がなければ `None` (表はそのまま使える)。
pub(crate) fn hide_eliminated(orbs: &[Orbitope], p: &MipProblem, steps: &[crate::presolve::PostsolveStep], d: &[f64]) -> Option<(Vec<Orbitope>, usize)> {
    use crate::presolve::PostsolveStep;
    let scaled = |j: usize| d.get(j).is_some_and(|&v| v != 1.0);
    // 式の列に出る列も要る (消えた列の式が、さらに消えた列を含みうる) ので、オービトープの外の列も全部入れてから数える
    let mut map: crate::fixhash::HashMap<usize, Hidden> = orbs.iter().flat_map(|o| o.hidden.iter().map(|(&j, h)| (j, h.clone()))).collect();
    // 前の再スタートの式は `p` の列で書かれている。その列の尺度が変わったら式は使えない
    for h in map.values_mut() {
        if h.expr.as_ref().is_some_and(|s| s.terms.iter().any(|&(k, _)| scaled(k))) {
            h.expr = None;
        }
    }
    // 前の再スタートで意味・目盛りが変わったまま残っている列は、式の列としても読めない
    let before: crate::fixhash::HashSet<usize> = map.keys().copied().collect();
    for st in steps {
        for j in st.cols() {
            if j >= p.n || map.contains_key(&j) {
                continue;
            }
            let expr = match st {
                PostsolveStep::Sub(s) if !scaled(j) && s.coeff != 0.0 && s.terms.iter().all(|&(k, _)| k < p.n && !scaled(k) && !before.contains(&k)) => Some(std::sync::Arc::new(s.clone())),
                _ => None,
            };
            map.insert(j, Hidden { lo: p.col_lo[j], up: p.col_up[j], expr, mates: Vec::new() });
        }
    }
    for st in steps {
        if let PostsolveStep::ParallelCol(s) = st {
            // 足し込まれた列がそれまでに足し込んだ列も含める
            let mut add = map.get(&s.var).map_or_else(Vec::new, |h| h.mates.clone());
            add.push(s.var);
            if let Some(h) = map.get_mut(&s.kept) {
                h.mates.extend(add);
            }
        }
    }
    // 平行列の併合で残した列は、併合の前と後で意味が違う (後は 2 列の和)。その列を含む式は範囲を計算できないので使わない
    let merged: crate::fixhash::HashSet<usize> = steps.iter().filter_map(|st| if let PostsolveStep::ParallelCol(s) = st { Some(s.kept) } else { None }).collect();
    if !merged.is_empty() {
        for h in map.values_mut() {
            if h.expr.as_ref().is_some_and(|s| s.terms.iter().any(|(k, _)| merged.contains(k))) {
                h.expr = None;
            }
        }
    }
    // 尺度の変わった列は境界の目盛りが違うので、同じく本当の範囲だけを使う
    for j in orbs.iter().flat_map(|o| o.vars.iter().flatten().copied()) {
        if j < p.n && scaled(j) {
            map.entry(j).or_insert_with(|| Hidden { lo: p.col_lo[j], up: p.col_up[j], expr: None, mates: Vec::new() });
        }
    }
    let mut moved = vec![false; p.n];
    for o in orbs {
        o.vars.iter().flatten().for_each(|&j| moved[j] = true);
        for (_, _, perm) in &o.swaps {
            (0..perm.len().min(p.n)).filter(|&j| perm[j] != j).for_each(|j| moved[j] = true);
        }
    }
    let hit = map.iter().filter(|(&j, h)| moved[j] || h.mates.iter().any(|&k| moved[k])).count();
    if hit == 0 {
        return None;
    }
    let map = std::sync::Arc::new(map);
    Some((orbs.iter().map(|o| Orbitope { hidden: map.clone(), ..o.clone() }).collect(), hit))
}

/// 置換 `perm` (`perm[j] = σ(j)`) で解を写す: `y[σ(j)] = x[j]`。
fn apply_perm(perm: &[usize], x: &mut [f64]) {
    let old = x.to_vec();
    for (j, &k) in perm.iter().enumerate() {
        x[k] = old[j];
    }
}

impl Orbitope {
    /// 行 `rows` (この順) だけからなるオービトープ (動的な orbitopal fixing 用。行の部分集合でも列の入れ替えは
    /// 対称性なので、その順の辞書式で列を並べた解が必ずある)。
    pub fn sub_rows(&self, rows: &[usize]) -> Orbitope {
        Orbitope {
            vars: rows.iter().map(|&i| self.vars[i].clone()).collect(),
            packing: rows.iter().all(|&i| self.row_packing[i]),
            row_packing: rows.iter().map(|&i| self.row_packing[i]).collect(),
            swaps: Vec::new(),
            local: self.local,
            static_pp: self.static_pp,
            hidden: self.hidden.clone(),
        }
    }

    /// 列 `a` と `b` を入れ替える置換 (問題全体)。生成元の列の入れ替えをたどった道 `a = c0 - c1 - ... - ck = b` から、
    /// `(c0 ck) = (c0 c1)(c1 ... ck)(c0 c1)` (共役) で作る。道がなければ `None`。
    pub(crate) fn transposition(&self, a: usize, b: usize) -> Option<Vec<usize>> {
        let s = self.vars[0].len();
        // 列のグラフで幅優先探索 (辺: 生成元の番号)
        let mut prev: Vec<Option<(usize, usize)>> = vec![None; s];
        let mut seen = vec![false; s];
        seen[a] = true;
        let mut queue = std::collections::VecDeque::from([a]);
        while let Some(c) = queue.pop_front() {
            if c == b {
                break;
            }
            for (e, &(x, y, _)) in self.swaps.iter().enumerate() {
                let d = if x == c { y } else if y == c { x } else { continue };
                if !seen[d] {
                    seen[d] = true;
                    prev[d] = Some((c, e));
                    queue.push_back(d);
                }
            }
        }
        if !seen[b] {
            return None;
        }
        // b から a への辺の列 (a に近い順)
        let mut edges: Vec<usize> = Vec::new();
        let mut c = b;
        while c != a {
            let (p, e) = prev[c]?;
            edges.push(e);
            c = p;
        }
        edges.reverse();
        // 最後の辺の入れ替えを、手前の辺で順に共役する: T = g_0 g_1 ... g_{k-1} ... g_1 g_0
        let compose = |f: &[usize], g: &[usize]| -> Vec<usize> { (0..f.len()).map(|j| f[g[j]]).collect() };
        let mut t: Vec<usize> = (*self.swaps[*edges.last()?].2).clone();
        for &e in edges.iter().rev().skip(1) {
            let g = &self.swaps[e].2;
            t = compose(g, &compose(&t, g));
        }
        Some(t)
    }

    /// 解 `x` の列を、オービトープの行で見て辞書式で広義減少に並べ替える (列の入れ替えは対称性なので、得た解も
    /// 実行可能で目的値も同じ)。並べ替えられなければ偽。
    pub fn canonicalize(&self, x: &mut [f64]) -> bool {
        let s = self.vars[0].len();
        let key = |x: &[f64], c: usize| -> Vec<i64> { self.vars.iter().map(|line| x[line[c]].round() as i64).collect() };
        for pos in 0..s {
            let mut best = pos;
            for c in pos + 1..s {
                if key(x, c) > key(x, best) {
                    best = c;
                }
            }
            if best != pos {
                if self.local {
                    for line in &self.vars {
                        x.swap(line[pos], line[best]);
                    }
                    continue;
                }
                let Some(t) = self.transposition(pos, best) else { return false };
                apply_perm(&t, x);
            }
        }
        true
    }
}

/// 既定 (2026-10-29、`ENOMOTO_MIP_NO_ORBITOPE_TWO_COL` で止める): 生成元 1 本の 2 列の入れ替えもオービトープにする ([`find_orbitopes`])。
/// (検出 1 回に 1 度しか呼ばないので値を控えない。単体テストで切り替える)
/// 0.1.7 から既定で止める (束 cand1114 の prune1112)。`ENOMOTO_MIP_NO_ORBITOPE_TWO_COL=0` で使う
pub(crate) fn orbitope_two_col() -> bool {
    matches!(std::env::var("ENOMOTO_MIP_NO_ORBITOPE_TWO_COL").as_deref(), Ok("0") | Ok("off"))
}

/// 生成元のうち、0-1 列の 2-巡回だけからなるもの (列の入れ替え) をまとめて完全オービトープを作る。
/// 戻り値は (オービトープ、オービトープに使った生成元の印)。
///
/// 生成元を、動かす列の軌道 (行) を共有するものどうしでまとめ、各まとまりについて: 全ての行が同じ大きさ `s`、
/// 各生成元がどの行でもちょうど 2 列を入れ替える。1 行目の列を「列」とし、他の行の各列は「それを動かす生成元の組」が
/// 1 行目のどの列と同じかで列を決める。最後に、各生成元がどの行でも同じ 2 列を入れ替えることを確かめる。
pub fn find_orbitopes(p: &MipProblem, sym: &Symmetry) -> (Vec<Orbitope>, Vec<bool>) {
    let n = p.n;
    // 固定された 0-1 列も含める (前処理・プロービングで固定されたものは、固定として扱えばよい)
    let binary = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0;
    let ng = sym.generators.len();
    let mut used = vec![false; ng];
    // 2-巡回だけからなり、0-1 列を動かす生成元。0-1 でない列も一緒に動かしてよい: 列の入れ替えはそれらを含めて対称性
    // なので、0-1 の部分の行列の列を辞書式に並べ替えた解 (0-1 でない列も一緒に入れ替えたもの) が必ずある
    let cand: Vec<usize> = (0..ng)
        .filter(|&k| {
            let g = &sym.generators[k];
            (0..n).all(|j| g[g[j]] == j) && (0..n).any(|j| g[j] != j && binary(j))
        })
        .collect();
    if cand.is_empty() {
        return (Vec::new(), used);
    }
    // 候補の生成元だけでの軌道
    let mut uf: Vec<usize> = (0..n).collect();
    for &k in &cand {
        let g = &sym.generators[k];
        for j in 0..n {
            let (x, y) = (find(&mut uf, j), find(&mut uf, g[j]));
            if x != y {
                uf[x] = y;
            }
        }
    }
    // 生成元を、共有する軌道でまとめる (生成元の union-find)
    let mut guf: Vec<usize> = (0..cand.len()).collect();
    let mut owner: crate::fixhash::HashMap<usize, usize> = crate::fixhash::HashMap::default();
    for (ci, &k) in cand.iter().enumerate() {
        let g = &sym.generators[k];
        for j in 0..n {
            if g[j] != j {
                let r = find(&mut uf, j);
                match owner.get(&r) {
                    Some(&o) => {
                        let (a, b) = (find(&mut guf, ci), find(&mut guf, o));
                        if a != b {
                            guf[a] = b;
                        }
                    }
                    None => {
                        owner.insert(r, ci);
                    }
                }
            }
        }
    }
    let mut clusters: std::collections::BTreeMap<usize, Vec<usize>> = std::collections::BTreeMap::new();
    for ci in 0..cand.len() {
        let r = find(&mut guf, ci);
        clusters.entry(r).or_default().push(cand[ci]);
    }
    let mut out = Vec::new();
    'cl: for gens in clusters.values() {
        // まとまりの行 (軌道) と、その要素
        let mut rows_map: std::collections::BTreeMap<usize, Vec<usize>> = std::collections::BTreeMap::new();
        for &k in gens {
            let g = &sym.generators[k];
            for j in 0..n {
                if g[j] != j && binary(j) {
                    rows_map.entry(find(&mut uf, j)).or_default().push(j);
                }
            }
        }
        let mut rows: Vec<Vec<usize>> = rows_map
            .into_values()
            .map(|mut v| {
                v.sort_unstable();
                v.dedup();
                v
            })
            .collect();
        rows.sort_by_key(|r| r[0]);
        let s = rows[0].len();
        if s < 2 || rows.iter().any(|r| r.len() != s) {
            if env_str!("ENOMOTO_MIP_SYM_DEBUG").is_some() {
                let mut sizes: Vec<usize> = rows.iter().map(|r| r.len()).collect();
                sizes.sort_unstable();
                sizes.dedup();
                eprintln!("SYM orbitope reject: {} gens, {} rows, row sizes {:?}", gens.len(), rows.len(), sizes);
            }
            continue;
        }
        // 各生成元はどの行でもちょうど 2 列を動かす
        for &k in gens {
            let g = &sym.generators[k];
            if rows.iter().any(|r| r.iter().filter(|&&j| g[j] != j).count() != 2) {
                if env_str!("ENOMOTO_MIP_SYM_DEBUG").is_some() {
                    eprintln!("SYM orbitope reject: generator {k} does not move 2 per row ({} rows)", rows.len());
                }
                continue 'cl;
            }
        }
        // 2 列のオービトープ (既定、`ENOMOTO_MIP_NO_ORBITOPE_TWO_COL` で止める): 生成元 1 本が各行の 2 列を入れ替えるだけなら、群は {恒等, g}
        // で、2 列の入れ替えはどの行のどちらを列 0 に置いても g そのもの。下の「動かす生成元の組」では 2 列が同じ組になって区別
        // できず捨てていた (双子の 1x2 と、同じ機械が 2 台の kx2: ns1116954 は 1982x2 が lex-leader の行 1 本だけだった)。
        // 各行を [j, g(j)] と並べる。0-1 でない整数列の組も同じ形で行に加える (下の通常の形と同じ理由)
        if s == 2 && gens.len() == 1 && orbitope_two_col() {
            let k = gens[0];
            let g = &sym.generators[k];
            let mut mat: Vec<Vec<usize>> = rows.iter().map(|r| vec![r[0], g[r[0]]]).collect();
            if env_str!("ENOMOTO_MIP_ORBITOPE_NO_INT_ROWS").is_none() {
                for j in 0..n {
                    if g[j] != j && j < g[j] && p.is_int[j] && !binary(j) {
                        mat.push(vec![j, g[j]]);
                    }
                }
            }
            used[k] = true;
            let nrows = mat.len();
            out.push(Orbitope { vars: mat, packing: false, row_packing: vec![false; nrows], swaps: vec![(0, 1, std::sync::Arc::new(g.clone()))], local: false, static_pp: false, hidden: Default::default() });
            continue;
        }
        // 列 c (1 行目の c 番目) を動かす生成元の組
        let sig = |j: usize| -> Vec<usize> { gens.iter().copied().filter(|&k| sym.generators[k][j] != j).collect() };
        let col_sig: Vec<Vec<usize>> = rows[0].iter().map(|&j| sig(j)).collect();
        {
            let mut cs = col_sig.clone();
            cs.sort();
            cs.dedup();
            if cs.len() != s {
                if env_str!("ENOMOTO_MIP_SYM_DEBUG").is_some() {
                    eprintln!("SYM orbitope reject: columns not distinguishable");
                }
                continue; // 列を区別できない
            }
        }
        let mut mat: Vec<Vec<usize>> = Vec::with_capacity(rows.len());
        for r in &rows {
            let mut line = vec![usize::MAX; s];
            for &j in r {
                let sj = sig(j);
                let Some(c) = col_sig.iter().position(|x| *x == sj) else { continue 'cl };
                if line[c] != usize::MAX {
                    continue 'cl;
                }
                line[c] = j;
            }
            mat.push(line);
        }
        // 各生成元がどの行でも同じ 2 列を入れ替える
        for &k in gens {
            let g = &sym.generators[k];
            let cols: Vec<usize> = (0..s).filter(|&c| g[mat[0][c]] != mat[0][c]).collect();
            if cols.len() != 2 {
                continue 'cl;
            }
            let (a, b) = (cols[0], cols[1]);
            if mat.iter().any(|line| g[line[a]] != line[b] || g[line[b]] != line[a]) {
                continue 'cl;
            }
        }
        let mut swaps = Vec::with_capacity(gens.len());
        for &k in gens {
            used[k] = true;
            let g = &sym.generators[k];
            let cols: Vec<usize> = (0..s).filter(|&c| g[mat[0][c]] != mat[0][c]).collect();
            swaps.push((cols[0], cols[1], std::sync::Arc::new(g.clone())));
        }
        // 生成元が同じ列の対応で動かす、0-1 でない整数列の行もオービトープの行に加える (整数の値で辞書式に比べる)。
        // 加えないと、その列への分枝で道の領域が列の入れ替えで閉じなくなり、動的な固定が最適解を全て外すことがある
        // (rout の一般整数の 3 行)。連続列の行は分枝しないので加えない (`ENOMOTO_MIP_ORBITOPE_NO_INT_ROWS` で加えない)
        if env_str!("ENOMOTO_MIP_ORBITOPE_NO_INT_ROWS").is_none() {
            let inside: crate::fixhash::HashSet<usize> = mat.iter().flatten().copied().collect();
            let mut orows: std::collections::BTreeMap<usize, Vec<usize>> = std::collections::BTreeMap::new();
            for &k in gens {
                let g = &sym.generators[k];
                for j in 0..n {
                    if g[j] != j && !inside.contains(&j) && p.is_int[j] {
                        orows.entry(find(&mut uf, j)).or_default().push(j);
                    }
                }
            }
            for (_, mut v) in orows {
                v.sort_unstable();
                v.dedup();
                if v.len() != s {
                    continue;
                }
                let mut line = vec![usize::MAX; s];
                let mut ok = true;
                for &j in &v {
                    match col_sig.iter().position(|x| *x == sig(j)) {
                        Some(c) if line[c] == usize::MAX => line[c] = j,
                        _ => ok = false,
                    }
                }
                // 各生成元がこの行でも同じ 2 列を入れ替える
                ok = ok
                    && gens.iter().all(|&k| {
                        let g = &sym.generators[k];
                        let (a, b) = {
                            let cols: Vec<usize> = (0..s).filter(|&c| g[mat[0][c]] != mat[0][c]).collect();
                            (cols[0], cols[1])
                        };
                        g[line[a]] == line[b] && g[line[b]] == line[a] && (0..s).all(|c| c == a || c == b || g[line[c]] == line[c])
                    });
                if ok {
                    mat.push(line);
                }
            }
        }
        let nrows = mat.len();
        if env_str!("ENOMOTO_MIP_SYM_DEBUG").is_some() {
            // オービトープの外で生成元が動かす列 (行の形になっているか)
            let inside: crate::fixhash::HashSet<usize> = mat.iter().flatten().copied().collect();
            let mut orows: std::collections::BTreeMap<usize, Vec<usize>> = std::collections::BTreeMap::new();
            for &k in gens {
                let g = &sym.generators[k];
                for j in 0..n {
                    if g[j] != j && !inside.contains(&j) {
                        orows.entry(find(&mut uf, j)).or_default().push(j);
                    }
                }
            }
            for (_, mut v) in orows {
                v.sort_unstable();
                v.dedup();
                let sigs: Vec<Option<usize>> = v.iter().map(|&j| col_sig.iter().position(|x| *x == sig(j))).collect();
                eprintln!("SYM orbitope other row: {} cols {:?} int {:?} col positions {:?}", v.len(), v, v.iter().map(|&j| p.is_int[j]).collect::<Vec<_>>(), sigs);
            }
        }
        out.push(Orbitope { vars: mat, packing: false, row_packing: vec![false; nrows], swaps, local: false, static_pp: false, hidden: Default::default() });
    }
    (out, used)
}

/// `ENOMOTO_MIP_ORBGRP` (2026-12-10 から既定 `m`。親の依頼・利用者の承認、analysis/orbgrp_20261209・analysis/symdef_20261209):
/// 生成元の形に頼らず、群の構造から完全オービトープを見つける ([`find_orbitopes_grp`])。[`find_orbitopes`] が使わなかった成分だけに当てる。
/// `0`・`off` で前の形 (使わない)、`1` で部分の行列なし ([`orbgrp_sub`])。
pub(crate) fn orbgrp() -> bool {
    env_str!("ENOMOTO_MIP_ORBGRP").map_or(true, |v| v != "0" && v != "off")
}

/// `ENOMOTO_MIP_ORBGRP` に `m` (既定 `m`、`=1m` も同じ): 軌道の大きさがそろわない成分でも、一番多い大きさの軌道だけを行にした部分の行列を試す ([`find_orbitopes_grp`])。
pub(crate) fn orbgrp_sub() -> bool {
    env_str!("ENOMOTO_MIP_ORBGRP").unwrap_or("m").contains('m')
}

/// 列 (s 点) の上の置換群の Schreier–Sims (基は 0, 1, ..., s-1)。強い生成元は列の置換と、問題全体の置換 (その列の置換を実現する対称性) の組。
/// 全体の置換は、要るときだけ (余りが出たとき・最後の入れ替え) 作る。
struct ColGroup {
    s: usize,
    /// 強い生成元: (列の置換、問題全体の置換、基の先頭から固定する点の数)
    sg: Vec<(Vec<u16>, std::rc::Rc<Vec<usize>>, usize)>,
    /// 段 i の軌道: 点 → (列の置換 u (u(i) = 点)、親の点、使った強い生成元)。u = sg[k] ∘ T[親]
    tr: Vec<Vec<Option<(Vec<u16>, usize, usize)>>>,
    /// 段 i の全体の置換の控え (点ごと)
    memo: Vec<Vec<Option<std::rc::Rc<Vec<usize>>>>>,
    work: u64,
    /// 列に恒等に働く群の元 (Schreier 生成元のうち篩って列の上で恒等になったものの全体の置換。`want_kernel` のときだけ、高々 `KERNEL_MAX` 本)
    kernel: Vec<Vec<usize>>,
    want_kernel: bool,
    /// 核の元を探した回数 ([`ktry_max`])
    ktry: usize,
}

/// 試作 `ENOMOTO_T_MIP_ORBGRP_KTRY`: [`ColGroup::new`] で核の元を探す試みの回数の上限 (既定は上限なし)
fn ktry_max() -> usize {
    tunable!("ENOMOTO_T_MIP_ORBGRP_KTRY", usize::MAX, usize)
}

const KERNEL_MAX: usize = 32;

impl ColGroup {
    fn comp_c(f: &[u16], g: &[u16]) -> Vec<u16> {
        g.iter().map(|&x| f[x as usize]).collect()
    }
    fn inv_c(f: &[u16]) -> Vec<u16> {
        let mut r = vec![0u16; f.len()];
        for (i, &x) in f.iter().enumerate() {
            r[x as usize] = i as u16;
        }
        r
    }
    fn comp_f(f: &[usize], g: &[usize]) -> Vec<usize> {
        g.iter().map(|&x| f[x]).collect()
    }
    fn inv_f(f: &[usize]) -> Vec<usize> {
        let mut r = vec![0usize; f.len()];
        for (i, &x) in f.iter().enumerate() {
            r[x] = i;
        }
        r
    }
    fn fixlvl(c: &[u16]) -> usize {
        c.iter().enumerate().position(|(i, &x)| x as usize != i).unwrap_or(c.len())
    }
    /// 段 i の軌道と横断を作り直す
    fn build(&mut self, i: usize) {
        let s = self.s;
        let gens: Vec<usize> = (0..self.sg.len()).filter(|&k| self.sg[k].2 >= i).collect();
        let mut t: Vec<Option<(Vec<u16>, usize, usize)>> = vec![None; s];
        t[i] = Some(((0..s as u16).collect(), i, usize::MAX));
        let mut queue = std::collections::VecDeque::from([i]);
        while let Some(q) = queue.pop_front() {
            for &k in &gens {
                let p = self.sg[k].0[q] as usize;
                if t[p].is_none() {
                    let u = Self::comp_c(&self.sg[k].0, &t[q].as_ref().unwrap().0);
                    self.work += s as u64;
                    t[p] = Some((u, q, k));
                    queue.push_back(p);
                }
            }
        }
        self.tr[i] = t;
        self.memo[i] = vec![None; s];
    }
    /// 段 i の点 p の横断の全体の置換
    fn label(&mut self, i: usize, p: usize) -> std::rc::Rc<Vec<usize>> {
        if let Some(l) = &self.memo[i][p] {
            return l.clone();
        }
        let (_, q, k) = self.tr[i][p].as_ref().map(|x| (0, x.1, x.2)).unwrap();
        let l = if k == usize::MAX {
            let n = self.sg.first().map_or(0, |g| g.1.len());
            std::rc::Rc::new((0..n).collect::<Vec<usize>>())
        } else {
            let lq = self.label(i, q);
            self.work += lq.len() as u64;
            std::rc::Rc::new(Self::comp_f(&self.sg[k].1, &lq))
        };
        self.memo[i][p] = Some(l.clone());
        l
    }
    /// 段 from から先へ篩う。戻り値は (余りの列の置換、止まった段、通った (段, 点))
    fn sift(&mut self, mut x: Vec<u16>, from: usize) -> (Vec<u16>, usize, Vec<(usize, usize)>) {
        let mut path = Vec::new();
        for m in from..self.s {
            let q = x[m] as usize;
            let Some((u, _, _)) = self.tr[m][q].as_ref() else { return (x, m, path) };
            x = Self::comp_c(&Self::inv_c(u), &x);
            self.work += 2 * self.s as u64;
            path.push((m, q));
        }
        (x, self.s, path)
    }
    /// 生成元 (列の置換、全体の置換) から群を作る。手間が `cap` を越えたら `None`
    fn new(s: usize, gens: Vec<(Vec<u16>, std::rc::Rc<Vec<usize>>)>, cap: u64, want_kernel: bool) -> Option<ColGroup> {
        let mut g = ColGroup { s, sg: Vec::new(), tr: vec![Vec::new(); s], memo: vec![Vec::new(); s], work: 0, kernel: Vec::new(), want_kernel, ktry: 0 };
        for (c, f) in gens {
            let l = Self::fixlvl(&c);
            if l < s {
                g.sg.push((c, f, l));
            } else if want_kernel && g.kernel.len() < KERNEL_MAX && f.iter().enumerate().any(|(j, &x)| x != j) {
                g.kernel.push((*f).clone());
            }
        }
        if g.sg.is_empty() {
            return Some(g);
        }
        for i in 0..s {
            g.build(i);
        }
        let mut i = s as isize - 1;
        while i >= 0 {
            let iu = i as usize;
            g.build(iu);
            let gens_i: Vec<usize> = (0..g.sg.len()).filter(|&k| g.sg[k].2 >= iu).collect();
            let orbit: Vec<usize> = (0..s).filter(|&p| g.tr[iu][p].is_some()).collect();
            let mut restart = None;
            'p: for &p in &orbit {
                for &k in &gens_i {
                    if g.work > cap {
                        return None;
                    }
                    let gp = g.sg[k].0[p] as usize;
                    let tp = g.tr[iu][p].as_ref().unwrap().0.clone();
                    let tgp = g.tr[iu][gp].as_ref().unwrap().0.clone();
                    let h = Self::comp_c(&Self::inv_c(&tgp), &Self::comp_c(&g.sg[k].0, &tp));
                    g.work += 3 * s as u64;
                    let (res, j, path) = g.sift(h, iu + 1);
                    let nontriv = Self::fixlvl(&res) < s;
                    // 試作 `ENOMOTO_T_MIP_ORBGRP_KTRY` (既定は上限なし、analysis/slow_coll_20261219/neos-826650.md): 核の元を探す試みの回数の上限。
                    // 群が行の外の列に忠実に働くと、恒等に篩えた Schreier 生成元の全体の置換はほとんど恒等で、試みのたびに全体の置換 (列数 n) を
                    // 作る手間だけがかかる (neos-826650: s 32、n 5024 で手間の上限 5e9 を越えた)
                    if !nontriv && g.want_kernel && g.kernel.len() < KERNEL_MAX && g.ktry < ktry_max() {
                        g.ktry += 1;
                        // 列の上で恒等に篩えた Schreier 生成元の全体の置換は、列に恒等に働く群の元 (行の外の列だけを動かしうる)
                        let lp = g.label(iu, p);
                        let lgp = g.label(iu, gp);
                        let mut f = Self::comp_f(&Self::inv_f(&lgp), &Self::comp_f(&g.sg[k].1, &lp));
                        for &(m, q) in &path {
                            let lq = g.label(m, q);
                            f = Self::comp_f(&Self::inv_f(&lq), &f);
                        }
                        g.work += (3 + path.len() as u64) * f.len() as u64;
                        if f.iter().enumerate().any(|(j, &x)| x != j) && !g.kernel.contains(&f) {
                            g.kernel.push(f);
                        }
                    }
                    if nontriv {
                        // 余りの全体の置換: inv(T_path...) ∘ inv(T_i[g p]) ∘ g ∘ T_i[p]
                        let lp = g.label(iu, p);
                        let lgp = g.label(iu, gp);
                        let mut f = Self::comp_f(&Self::inv_f(&lgp), &Self::comp_f(&g.sg[k].1, &lp));
                        for &(m, q) in &path {
                            let lq = g.label(m, q);
                            f = Self::comp_f(&Self::inv_f(&lq), &f);
                        }
                        g.work += (3 + path.len() as u64) * f.len() as u64;
                        let l = Self::fixlvl(&res);
                        debug_assert!(l >= j.min(s));
                        g.sg.push((res, std::rc::Rc::new(f), l));
                        restart = Some(l);
                        break 'p;
                    }
                }
            }
            match restart {
                Some(l) => {
                    // 段 l から下を作り直す (段 l より上は変わらない)
                    for m in (iu + 1..=l.min(s - 1)).rev() {
                        g.build(m);
                    }
                    i = l.min(s - 1) as isize;
                }
                None => i -= 1,
            }
        }
        Some(g)
    }
    /// 群が列の対称群 S_s か (段 i の軌道の大きさが s - i)
    fn is_full(&self) -> bool {
        (0..self.s.saturating_sub(1)).all(|i| self.tr[i].iter().filter(|x| x.is_some()).count() == self.s - i)
    }
    /// 列の置換 t を実現する全体の置換 (群になければ `None`)
    fn realize(&mut self, t: &[u16]) -> Option<Vec<usize>> {
        let (res, _, path) = self.sift(t.to_vec(), 0);
        if Self::fixlvl(&res) < self.s {
            return None;
        }
        // t = T_0[q0] ∘ T_1[q1] ∘ ...
        let mut f: Option<Vec<usize>> = None;
        for &(m, q) in path.iter().rev() {
            let l = self.label(m, q);
            f = Some(match f {
                None => (*l).clone(),
                Some(g) => Self::comp_f(&l, &g),
            });
        }
        f
    }
}

/// 試作 `ENOMOTO_MIP_ORBGRP_SPLIT` (案 A、既定は切): [`find_orbitopes_grp`] で、入れ替えが動かす行の外の列を長さ s の行に分ける
fn orbgrp_split() -> bool {
    env_str!("ENOMOTO_MIP_ORBGRP_SPLIT").is_some_and(|v| v != "0" && v != "off")
}

/// 試作 `ENOMOTO_MIP_ORBGRP_LAZYK` (案 B、既定は切): [`find_orbitopes_grp`] で核の元を最初は探さず、要るときだけ群を作り直して探す。
/// 核の元を探す試みのたびに問題全体の置換 (列数 n) を作るので、s 32・n 5024 (neos-826650) では手間の大半がここにかかっていた。
/// 核を探さない形の手間の上限は `ENOMOTO_T_MIP_ORBGRP_WORK_LAZYK` (既定 2e9。neos-826650 で 1.6 秒ほど)
pub(crate) fn orbgrp_lazyk() -> bool {
    env_str!("ENOMOTO_MIP_ORBGRP_LAZYK").is_some_and(|v| v != "0" && v != "off")
}

/// [`orbgrp_split`]: 入れ替え `fs[c]` (列 c と c+1) が動かす `outside` の列を、長さ s の行 (行の上で `fs[c]` が位置 c と c+1 だけを入れ替える) に分ける。
/// 動く列の全部を分けられれば行を返す (動かない列は行にしない)。分けられない列があれば `None`
fn split_outside(fs: &[Vec<usize>], outside: &[usize], s: usize, work: &mut u64) -> Option<Vec<Vec<usize>>> {
    let out: crate::fixhash::HashSet<usize> = outside.iter().copied().collect();
    let mut done: crate::fixhash::HashSet<usize> = crate::fixhash::HashSet::default();
    let mut lines = Vec::new();
    for &x in outside {
        if done.contains(&x) || fs.iter().all(|f| f[x] == x) {
            continue;
        }
        // 入れ替えの作用での x の軌道
        let mut orb = vec![x];
        let mut seen: crate::fixhash::HashSet<usize> = crate::fixhash::HashSet::from_iter([x]);
        let mut i = 0;
        while i < orb.len() {
            let y = orb[i];
            i += 1;
            for f in fs {
                *work += 1;
                if seen.insert(f[y]) {
                    if !out.contains(&f[y]) || orb.len() >= s {
                        return None;
                    }
                    orb.push(f[y]);
                }
            }
        }
        if orb.len() != s {
            return None;
        }
        // 位置 0: fs[0] だけが動かす列
        let p0 = orb.iter().copied().find(|&y| fs[0][y] != y && fs.iter().skip(1).all(|f| f[y] == y))?;
        let mut line = vec![p0];
        for f in fs {
            let y = f[*line.last().unwrap()];
            line.push(y);
        }
        line.truncate(s);
        // 行の上で fs[c] が位置 c と c+1 だけを入れ替えるか
        for (c, f) in fs.iter().enumerate() {
            for d in 0..s {
                *work += 1;
                if f[line[d]] != line[if d == c { c + 1 } else if d == c + 1 { c } else { d }] {
                    return None;
                }
            }
        }
        done.extend(line.iter().copied());
        lines.push(line);
    }
    Some(lines)
}

/// `f` に、`kernel` の生む群の元 k を後ろから掛けた f∘k で、`outside` の列を全て動かさないものを探す (行の外の列への働きだけで幅優先、高々 4096 通り)。
fn fix_outside(f: Vec<usize>, kernel: &[Vec<usize>], outside: &[usize], work: &mut u64) -> Option<Vec<usize>> {
    if kernel.is_empty() {
        return None;
    }
    let key = |g: &[usize]| -> Vec<usize> { outside.iter().map(|&j| g[j]).collect() };
    let mut seen: crate::fixhash::HashSet<Vec<usize>> = crate::fixhash::HashSet::default();
    let mut queue = std::collections::VecDeque::new();
    seen.insert(key(&f));
    queue.push_back(f);
    while let Some(g) = queue.pop_front() {
        if outside.iter().all(|&j| g[j] == j) {
            return Some(g);
        }
        if seen.len() > 4096 {
            return None;
        }
        for k in kernel {
            let h: Vec<usize> = k.iter().map(|&x| g[x]).collect(); // g ∘ k
            *work += h.len() as u64;
            if seen.insert(key(&h)) {
                queue.push_back(h);
            }
        }
    }
    None
}

/// `ENOMOTO_MIP_ORBGRP` ([`orbgrp`]、既定 `m`): 生成元の取り方に頼らず、群の成分の構造から完全オービトープを作る。
/// [`find_orbitopes`] の印 `used` が付いた生成元を含む成分には触らない。戻り値は (オービトープ、使った生成元の番号)。
///
/// 成分 (動かす列を共有する生成元のまとまり) ごとに:
/// 1. 動く 0-1 列の軌道 (成分の生成元での) を行の候補にする。全て同じ大きさ s (2 以上) でなければ捨てる。
/// 2. 最初の行 O0 (最小の列番号を含む軌道) から各行への写像 φ を、全ての生成元と可換 (g(φ(x)) = φ(g(x))) になるように作る
///    (φ(O0 の最初) の行き先を順に試し、O0 の上を生成元でたどって決める)。作れない行があれば捨てる。0-1 でない整数列の軌道も同じ形で行に加える
///    (加えられなければ捨てる。[`find_orbitopes`] の rout の注意と同じ)。
/// 3. 生成元の列 (O0 の位置) への作用で、列の上の置換群を Schreier–Sims で作り、それが列の対称群 S_s かを確かめる。
/// 4. S_s なら、隣の列の入れ替え (c, c+1) を実現する問題全体の置換 (生成元の積なので対称性) を作り、`swaps` にする。行の上で列を入れ替えるだけかを確かめる。
pub fn find_orbitopes_grp(p: &MipProblem, sym: &Symmetry, used: &[bool], work_cap: u64, max_s: usize) -> (Vec<Orbitope>, Vec<usize>) {
    let n = p.n;
    let binary = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0;
    let dbg = env_str!("ENOMOTO_MIP_SYM_DEBUG").is_some();
    // 成分: 生成元の動かす列で union-find
    let mut uf: Vec<usize> = (0..n).collect();
    for g in &sym.generators {
        let mut first = usize::MAX;
        for j in 0..n {
            if g[j] != j {
                if first == usize::MAX {
                    first = j;
                }
                let (x, y) = (find(&mut uf, j), find(&mut uf, first));
                if x != y {
                    uf[x] = y;
                }
                let (x, y) = (find(&mut uf, j), find(&mut uf, g[j]));
                if x != y {
                    uf[x] = y;
                }
            }
        }
    }
    let mut comps: std::collections::BTreeMap<usize, Vec<usize>> = std::collections::BTreeMap::new();
    for (k, g) in sym.generators.iter().enumerate() {
        if let Some(j) = (0..n).find(|&j| g[j] != j) {
            comps.entry(find(&mut uf, j)).or_default().push(k);
        }
    }
    let mut out = Vec::new();
    let mut used_new = Vec::new();
    let mut work: u64 = 0;
    'comp: for gens in comps.values() {
        if gens.iter().any(|&k| k < used.len() && used[k]) || work > work_cap {
            continue;
        }
        // 成分の軌道 (成分の生成元だけで)
        let mut ouf: Vec<usize> = (0..n).collect();
        let mut moved = vec![false; n];
        for &k in gens {
            let g = &sym.generators[k];
            for j in 0..n {
                if g[j] != j {
                    moved[j] = true;
                    let (x, y) = (find(&mut ouf, j), find(&mut ouf, g[j]));
                    if x != y {
                        ouf[x] = y;
                    }
                }
            }
            work += n as u64;
        }
        let mut orb_map: std::collections::BTreeMap<usize, Vec<usize>> = std::collections::BTreeMap::new();
        let mut int_map: std::collections::BTreeMap<usize, Vec<usize>> = std::collections::BTreeMap::new();
        for j in 0..n {
            if moved[j] {
                if binary(j) {
                    orb_map.entry(find(&mut ouf, j)).or_default().push(j);
                } else if p.is_int[j] {
                    int_map.entry(find(&mut ouf, j)).or_default().push(j);
                }
            }
        }
        if orb_map.is_empty() {
            continue;
        }
        let mut rows: Vec<Vec<usize>> = orb_map.into_values().collect();
        rows.sort_by_key(|r| r[0]);
        let mut irows: Vec<Vec<usize>> = int_map.into_values().collect();
        irows.sort_by_key(|r| r[0]);
        // 部分の行列 (`ENOMOTO_MIP_ORBGRP=m`): 軌道の大きさがそろわない成分で、0-1 列の数が一番多い大きさ s (3 以上) の軌道だけを行にする。
        // 行にしない整数列 (`outside`) は、列の入れ替えを実現する置換がどれも動かさないことを後で確かめる (動かすなら捨てる。rout の注意)
        let mut outside: Vec<usize> = Vec::new();
        if orbgrp_sub() && rows.iter().chain(irows.iter()).any(|r| r.len() != rows[0].len()) {
            let mut tot: std::collections::BTreeMap<usize, usize> = std::collections::BTreeMap::new();
            for r in &rows {
                if r.len() >= 3 {
                    *tot.entry(r.len()).or_insert(0) += r.len();
                }
            }
            if let Some((&sz, _)) = tot.iter().max_by_key(|&(&sz, &t)| (t, sz)) {
                let (keep, out): (Vec<Vec<usize>>, Vec<Vec<usize>>) = rows.into_iter().partition(|r| r.len() == sz);
                rows = keep;
                outside.extend(out.into_iter().flatten());
                let (ikeep, iout): (Vec<Vec<usize>>, Vec<Vec<usize>>) = irows.into_iter().partition(|r| r.len() == sz);
                irows = ikeep;
                outside.extend(iout.into_iter().flatten());
            }
        }
        let s = rows[0].len();
        // 全体の置換の控えは段ごとに高々 s 本 (列 n 本ずつ) なので、s * s * n で記憶を抑える
        let mem_ok = (s as u64) * (s as u64) * (n as u64) <= tunable!("ENOMOTO_T_MIP_ORBGRP_MEM", 10_000_000u64, u64);
        // 2 列 (群 S_2 = 生成元 1 本の対合) は [`find_orbitopes`] と同じく `ENOMOTO_MIP_NO_ORBITOPE_TWO_COL=0` のときだけ (0.1.7 から既定で止めている形)
        crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::ORBGRP_MAXS, s as f64, max_s as f64 + 0.5);
        crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::ORBGRP_MEM, s as f64 * s as f64 * n as f64, tunable!("ENOMOTO_T_MIP_ORBGRP_MEM", 10_000_000u64, u64) as f64 + 0.5);
        if s < 2 || (s == 2 && !orbitope_two_col()) || s > max_s || !mem_ok || rows.iter().chain(irows.iter()).any(|r| r.len() != s) {
            if dbg {
                eprintln!("SYM ORBGRP reject: {} gens, row sizes {:?}", gens.len(), rows.iter().chain(irows.iter()).map(|r| r.len()).collect::<std::collections::BTreeSet<_>>());
            }
            continue;
        }
        let o0 = rows[0].clone();
        let mut pos0 = crate::fixhash::HashMap::with_capacity_and_hasher(s, Default::default());
        for (c, &j) in o0.iter().enumerate() {
            pos0.insert(j, c);
        }
        // 各行への可換な写像 φ (O0 の位置 c → 行の列)
        let mut mat: Vec<Vec<usize>> = Vec::with_capacity(rows.len() + irows.len());
        for r in rows.iter().chain(irows.iter()) {
            let mut found = None;
            for &y0 in r {
                let mut phi = vec![usize::MAX; s];
                phi[0] = y0;
                let mut queue = std::collections::VecDeque::from([0usize]);
                let mut ok = true;
                'bfs: while let Some(c) = queue.pop_front() {
                    for &k in gens {
                        let g = &sym.generators[k];
                        let Some(&c2) = pos0.get(&g[o0[c]]) else {
                            ok = false;
                            break 'bfs;
                        };
                        let y2 = g[phi[c]];
                        work += 1;
                        if phi[c2] == usize::MAX {
                            phi[c2] = y2;
                            queue.push_back(c2);
                        } else if phi[c2] != y2 {
                            ok = false;
                            break 'bfs;
                        }
                    }
                }
                if !ok || phi.iter().any(|&y| y == usize::MAX) {
                    continue;
                }
                // 単射で、行の中に収まる
                let mut v = phi.clone();
                v.sort_unstable();
                v.dedup();
                if v.len() != s || v != *r {
                    continue;
                }
                found = Some(phi);
                break;
            }
            let Some(phi) = found else {
                // 部分の行列では、可換に写せない行は行の外 (`outside`) に回す (0 番の行は恒等で必ず写せる)
                if orbgrp_sub() {
                    outside.extend(r.iter().copied());
                    continue;
                }
                if dbg {
                    eprintln!("SYM ORBGRP reject: {} gens, row {} not equivariant to row 0 (s {s})", gens.len(), r[0]);
                }
                continue 'comp;
            };
            mat.push(phi);
            if work > work_cap {
                continue 'comp;
            }
        }
        // 列の上の群
        let cgens: Vec<(Vec<u16>, std::rc::Rc<Vec<usize>>)> = gens
            .iter()
            .map(|&k| {
                let g = &sym.generators[k];
                (o0.iter().map(|&j| pos0[&g[j]] as u16).collect(), std::rc::Rc::new(g.clone()))
            })
            .collect();
        let Some(mut cg) = ColGroup::new(s, cgens, work_cap.saturating_sub(work), !outside.is_empty() && !orbgrp_lazyk()) else {
            if dbg {
                eprintln!("SYM ORBGRP reject: {} gens, s {s}: Schreier-Sims over the work cap", gens.len());
            }
            work = work_cap + 1;
            continue;
        };
        work += cg.work;
        if !cg.is_full() {
            if dbg {
                let sizes: Vec<usize> = (0..s).map(|i| cg.tr[i].iter().filter(|x| x.is_some()).count()).collect();
                eprintln!("SYM ORBGRP reject: {} gens, s {s}: column group is not S_s (basic orbits {:?})", gens.len(), sizes);
            }
            continue;
        }
        // 隣の列の入れ替えを実現する全体の置換を先に全部作る (試作 `ENOMOTO_MIP_ORBGRP_SPLIT` で行の外の列を行に分けるため)
        let mut fs: Vec<Vec<usize>> = Vec::with_capacity(s - 1);
        for c in 0..s - 1 {
            let mut t: Vec<u16> = (0..s as u16).collect();
            t.swap(c, c + 1);
            let Some(f) = cg.realize(&t) else { continue 'comp };
            work += (s * n) as u64;
            // 行の上で列 c と c+1 だけを入れ替える
            if mat.iter().any(|line| (0..s).any(|d| f[line[d]] != line[if d == c { c + 1 } else if d == c + 1 { c } else { d }])) {
                if dbg {
                    eprintln!("SYM ORBGRP reject: realized transposition does not act as a column swap");
                }
                continue 'comp;
            }
            fs.push(f);
        }
        // 試作 `ENOMOTO_MIP_ORBGRP_SPLIT` (案 A、既定は切、analysis/slow_coll_20261219/neos-826650.md): 入れ替えが行の外の整数列を動かすとき、
        // 動く列を入れ替えの作用で長さ s の行に分けられれば (各行の上で入れ替え c がちょうど列 c と c+1 を入れ替える)、その行を行列に足す
        // (neos-826650: 大きさ 64 の軌道が 32 ずつの 2 行に分かれる)。分けられなければ前の形 (核の元で動きを消す・捨てる) に戻る
        if orbgrp_split() && outside.iter().any(|&j| fs.iter().any(|f| f[j] != j)) {
            if let Some(lines) = split_outside(&fs, &outside, s, &mut work) {
                if dbg {
                    eprintln!("SYM ORBGRP split: {} columns outside the matrix into {} rows of {s}", lines.len() * s, lines.len());
                }
                let inl: crate::fixhash::HashSet<usize> = lines.iter().flatten().copied().collect();
                outside.retain(|j| !inl.contains(j));
                mat.extend(lines);
            } else if dbg {
                eprintln!("SYM ORBGRP split: failed ({}x{s})", mat.len());
            }
        }
        // 試作 `ENOMOTO_MIP_ORBGRP_LAZYK` (案 B): 核の元は、入れ替えが行の外の列を動かすときだけ、群を作り直して探す
        if !cg.want_kernel && outside.iter().any(|&j| fs.iter().any(|f| f[j] != j)) {
            let cgens: Vec<(Vec<u16>, std::rc::Rc<Vec<usize>>)> = gens
                .iter()
                .map(|&k| {
                    let g = &sym.generators[k];
                    (o0.iter().map(|&j| pos0[&g[j]] as u16).collect(), std::rc::Rc::new(g.clone()))
                })
                .collect();
            let Some(cg2) = ColGroup::new(s, cgens, work_cap.saturating_sub(work), true) else {
                if dbg {
                    eprintln!("SYM ORBGRP reject: {} gens, s {s}: Schreier-Sims with the kernel over the work cap", gens.len());
                }
                work = work_cap + 1;
                continue;
            };
            work += cg2.work;
            cg = cg2;
        }
        let mut swaps = Vec::with_capacity(s - 1);
        for (c, f) in fs.into_iter().enumerate() {
            // 行の外の整数列は動かさない (動かすと、それへの分枝で道の領域が列の入れ替えで閉じない)。動かすなら、列に恒等に働く元
            // (`cg.kernel` の生む群) を後ろから掛けて、行の外の動きを消せるか幅優先で探す (行の上の働きは変わらない)
            let f = if outside.iter().any(|&j| f[j] != j) { fix_outside(f, &cg.kernel, &outside, &mut work).unwrap_or_default() } else { f };
            if f.is_empty() || outside.iter().any(|&j| f[j] != j) {
                if dbg {
                    // f が空 (fix_outside が見つけられなかった) なら、動く列の数は数えない (空の f を引くと範囲外になる)
                    let moved = if f.is_empty() { "some".to_string() } else { outside.iter().filter(|&&j| f[j] != j).count().to_string() };
                    eprintln!("SYM ORBGRP reject: {} gens, {}x{s}: the column swap also moves {moved} integer columns outside the matrix", gens.len(), mat.len());
                }
                continue 'comp;
            }
            swaps.push((c, c + 1, std::sync::Arc::new(f)));
        }
        if dbg {
            eprintln!("SYM ORBGRP orbitope: {} rows x {s} cols from {} generators", mat.len(), gens.len());
        }
        let nrows = mat.len();
        used_new.extend(gens.iter().copied());
        out.push(Orbitope { vars: mat, packing: false, row_packing: vec![false; nrows], swaps, local: false, static_pp: false, hidden: Default::default() });
    }
    (out, used_new)
}

/// `w` 以下 (辞書式) で固定 `fix` を満たす最大の 0-1 列ベクトル (`w` が `None` なら上限なし)。なければ `None`。
fn lexmax_le(w: Option<&[u8]>, fix: &[Option<u8>]) -> Option<Vec<u8>> {
    let r = fix.len();
    let Some(w) = w else { return Some(fix.iter().map(|f| f.unwrap_or(1)).collect()) };
    let Some(i) = (0..r).find(|&k| fix[k].is_some_and(|f| f != w[k])) else { return Some(w.to_vec()) };
    let mut v = w.to_vec();
    let cut = if fix[i] == Some(0) {
        // w_i = 1 を 0 にすれば w より小さい
        i
    } else {
        // w_i = 0 だが 1 に固定: それより前で w_j = 1 の自由な行を 0 にする (最も後ろ)
        (0..i).rev().find(|&j| w[j] == 1 && fix[j].is_none())?
    };
    v[cut] = 0;
    for k in cut + 1..r {
        v[k] = fix[k].unwrap_or(1);
    }
    Some(v)
}

/// `w` 以上 (辞書式) で固定 `fix` を満たす最小の 0-1 列ベクトル (`w` が `None` なら下限なし)。なければ `None`。
fn lexmin_ge(w: Option<&[u8]>, fix: &[Option<u8>]) -> Option<Vec<u8>> {
    let r = fix.len();
    let Some(w) = w else { return Some(fix.iter().map(|f| f.unwrap_or(0)).collect()) };
    let Some(i) = (0..r).find(|&k| fix[k].is_some_and(|f| f != w[k])) else { return Some(w.to_vec()) };
    let mut v = w.to_vec();
    let cut = if fix[i] == Some(1) {
        i
    } else {
        (0..i).rev().find(|&j| w[j] == 0 && fix[j].is_none())?
    };
    v[cut] = 1;
    for k in cut + 1..r {
        v[k] = fix[k].unwrap_or(0);
    }
    Some(v)
}

/// 完全オービトープの固定 (orbitopal fixing、Bendotti・Fouilhoux・Rottner 2021): 列が辞書式で広義単調減少
/// (`列 0 >=_lex 列 1 >=_lex ...`) の解だけを残す。今の境界 (`lo`, `up`) から、辞書式で最大の解の列 (左から) と最小の解の
/// 列 (右から) を作り、ある列で最小 > 最大なら実行不能 (`None`)。そうでなければ各列で最大と最小が初めて違う行より上を
/// その値に固定する (`(列番号, 値)` の一覧を返す)。
/// `w` 以下 (辞書式) で `lo <= v <= up` を満たす最大の整数ベクトル (`w` が `None` なら上限なし)。なければ `None`。
fn lexmax_le_int(w: Option<&[f64]>, lo: &[f64], up: &[f64]) -> Option<Vec<f64>> {
    let r = lo.len();
    let Some(w) = w else { return Some(up.to_vec()) };
    let Some(q) = (0..r).find(|&i| w[i] < lo[i] || w[i] > up[i]) else { return Some(w.to_vec()) };
    let mut v = w.to_vec();
    let cut = if w[q] > up[q] {
        v[q] = up[q];
        q
    } else {
        // w_q < lo_q: q より前で 1 下げられる最も後ろの行を下げる
        let p = (0..q).rev().find(|&p| w[p] - 1.0 >= lo[p])?;
        v[p] = w[p] - 1.0;
        p
    };
    v[cut + 1..r].copy_from_slice(&up[cut + 1..r]);
    Some(v)
}

/// `w` 以上 (辞書式) で `lo <= v <= up` を満たす最小の整数ベクトル (`w` が `None` なら下限なし)。なければ `None`。
fn lexmin_ge_int(w: Option<&[f64]>, lo: &[f64], up: &[f64]) -> Option<Vec<f64>> {
    let r = lo.len();
    let Some(w) = w else { return Some(lo.to_vec()) };
    let Some(q) = (0..r).find(|&i| w[i] < lo[i] || w[i] > up[i]) else { return Some(w.to_vec()) };
    let mut v = w.to_vec();
    let cut = if w[q] < lo[q] {
        v[q] = lo[q];
        q
    } else {
        let p = (0..q).rev().find(|&p| w[p] + 1.0 <= up[p])?;
        v[p] = w[p] + 1.0;
        p
    };
    v[cut + 1..r].copy_from_slice(&lo[cut + 1..r]);
    Some(v)
}

/// [`orbitopal_fixing`] の整数の行を含む形: 列ごとの整数ベクトルが辞書式で広義減少の解だけを残す。各列で、辞書式で最大の
/// 解と最小の解が初めて違う行より上はその値に固定し、違う行は [最小, 最大] に締める (`(列番号, 下限, 上限)` の一覧)。
pub fn orbitopal_fixing_int(orb: &Orbitope, lo: &[f64], up: &[f64]) -> Option<Vec<(usize, f64, f64)>> {
    let r = orb.vars.len();
    let s = orb.vars[0].len();
    let dom = |c: usize| -> (Vec<f64>, Vec<f64>) {
        let b: Vec<(f64, f64)> = (0..r).map(|i| hidden_range(&orb.hidden, orb.vars[i][c], lo, up)).collect();
        (b.iter().map(|b| (b.0 - 1e-6).ceil()).collect(), b.iter().map(|b| (b.1 + 1e-6).floor()).collect())
    };
    let doms: Vec<(Vec<f64>, Vec<f64>)> = (0..s).map(dom).collect();
    let mut maxv: Vec<Vec<f64>> = Vec::with_capacity(s);
    for c in 0..s {
        let v = lexmax_le_int(maxv.last().map(|v| v.as_slice()), &doms[c].0, &doms[c].1)?;
        maxv.push(v);
    }
    let mut minv: Vec<Vec<f64>> = vec![Vec::new(); s];
    for c in (0..s).rev() {
        let w = if c + 1 < s { Some(minv[c + 1].as_slice()) } else { None };
        minv[c] = lexmin_ge_int(w, &doms[c].0, &doms[c].1)?;
    }
    let mut out = Vec::new();
    for c in 0..s {
        if minv[c].partial_cmp(&maxv[c]) == Some(std::cmp::Ordering::Greater) {
            return None;
        }
        let first = (0..r).find(|&i| minv[c][i] != maxv[c][i]).unwrap_or(r);
        for i in 0..first.min(r) {
            let v = minv[c][i];
            if v.is_finite() && (doms[c].0[i] < v || doms[c].1[i] > v) {
                out.push((orb.vars[i][c], v, v));
            }
        }
        if first < r {
            let (l, u) = (minv[c][first].max(doms[c].0[first]), maxv[c][first].min(doms[c].1[first]));
            if l > doms[c].0[first] || u < doms[c].1[first] {
                out.push((orb.vars[first][c], l, u));
            }
        }
    }
    // 消えた列への固定は当てる先がない
    out.retain(|f| !orb.hidden.contains_key(&f.0));
    Some(out)
}

pub fn orbitopal_fixing(orb: &Orbitope, lo: &[f64], up: &[f64]) -> Option<Vec<(usize, f64)>> {
    let r = orb.vars.len();
    let s = orb.vars[0].len();
    let fix_of = |c: usize| -> Vec<Option<u8>> {
        (0..r)
            .map(|i| {
                let (l, u) = hidden_range(&orb.hidden, orb.vars[i][c], lo, up);
                if l >= 0.5 {
                    Some(1)
                } else if u <= 0.5 {
                    Some(0)
                } else {
                    None
                }
            })
            .collect()
    };
    let fixes: Vec<Vec<Option<u8>>> = (0..s).map(fix_of).collect();
    let mut maxv: Vec<Vec<u8>> = Vec::with_capacity(s);
    for c in 0..s {
        let v = lexmax_le(maxv.last().map(|v: &Vec<u8>| v.as_slice()), &fixes[c])?;
        maxv.push(v);
    }
    let mut minv: Vec<Vec<u8>> = vec![Vec::new(); s];
    for c in (0..s).rev() {
        let w = if c + 1 < s { Some(minv[c + 1].as_slice()) } else { None };
        minv[c] = lexmin_ge(w, &fixes[c])?;
    }
    let mut out = Vec::new();
    if orb.packing && env_str!("ENOMOTO_MIP_NO_PACKING_FIXING").is_none() {
        out.extend(packing_fixing(orb, &fixes)?);
    }
    for c in 0..s {
        if minv[c] > maxv[c] {
            return None;
        }
        let first = (0..r).find(|&i| minv[c][i] != maxv[c][i]).unwrap_or(r);
        for i in 0..first {
            if fixes[c][i].is_none() {
                out.push((orb.vars[i][c], minv[c][i] as f64));
            }
        }
    }
    // 消えた列への固定は当てる先がない
    out.retain(|f| !orb.hidden.contains_key(&f.0));
    Some(out)
}

/// パッキング・オービトープ (各行の和 <= 1) の固定: 列が辞書式で広義減少なら、0 でない列の最初の 1 の行は列ごとに
/// 真に増え、0 の列は最後に来る。列 c の最初の 1 の行の範囲 `[L_c, U_c]` を、L は左から (前の列の L より後で 0 に
/// 固定されていない最初の行)、U は右から (1 に固定された最初の行、次の列の U - 1) 求める。L > U なら実行不能、L より上は
/// 0、L = U ならその行を 1 に固定する。1 を置ける行がない列は 0 の列なので、それ以降の列も全て 0 にする。
fn packing_fixing(orb: &Orbitope, fixes: &[Vec<Option<u8>>]) -> Option<Vec<(usize, f64)>> {
    let r = orb.vars.len();
    let s = orb.vars[0].len();
    const NONE: usize = usize::MAX;
    let mut lo = vec![NONE; s];
    let mut prev: Option<usize> = None;
    for c in 0..s {
        let start = prev.map_or(0, |p| p + 1);
        lo[c] = (start..r).find(|&i| fixes[c][i] != Some(0)).unwrap_or(NONE);
        if lo[c] == NONE {
            break;
        }
        prev = Some(lo[c]);
    }
    let mut upb = vec![NONE; s];
    for c in (0..s).rev() {
        let own = (0..r).find(|&i| fixes[c][i] == Some(1)).unwrap_or(NONE);
        let next = if c + 1 < s && upb[c + 1] != NONE { upb[c + 1].checked_sub(1)? } else { NONE };
        upb[c] = own.min(next);
    }
    let mut out = Vec::new();
    let mut zero_from = s;
    for c in 0..s {
        if lo[c] == NONE {
            // この列に 1 は置けない: この列と後の列は全て 0。1 に固定された列があれば矛盾
            if upb[c] != NONE {
                return None;
            }
            zero_from = c;
            break;
        }
        if upb[c] != NONE && lo[c] > upb[c] {
            return None;
        }
        for i in 0..lo[c] {
            match fixes[c][i] {
                Some(1) => return None,
                Some(_) => {}
                None => out.push((orb.vars[i][c], 0.0)),
            }
        }
        if upb[c] != NONE && lo[c] == upb[c] && fixes[c][lo[c]].is_none() {
            out.push((orb.vars[lo[c]][c], 1.0));
        }
    }
    for c in zero_from..s {
        for i in 0..r {
            match fixes[c][i] {
                Some(1) => return None,
                Some(_) => {}
                None => out.push((orb.vars[i][c], 0.0)),
            }
        }
    }
    Some(out)
}

/// [`lex_leader_pairs_except`] が使う生成元 (同じ条件で選ぶ)。
pub fn lex_leader_generators_except(sym: &Symmetry, skip: &[bool], orbitope_vars: &[bool]) -> Vec<Vec<usize>> {
    sym.generators.iter().enumerate().filter(|&(k, g)| !skip[k] && !(0..g.len()).any(|j| g[j] != j && orbitope_vars[j])).map(|(_, g)| g.clone()).collect()
}

/// `x` を、生成元 `gens` の群で写して、[`lex_leader_pairs_except`] の行 (同じ生成元から作ったもの) を満たす点にする
/// (`ENOMOTO_MIP_SYM_LEX_CANON`)。写しても元の問題での実行可能性と目的値は変わらない。
/// (2) の行 (`x_{i0} >= x_k`、`k` は `i0` の軌道): 軌道の中で値が最大の列 `k` から `i0` への生成元の道を幅優先で探し、
/// その順に写す。(1) の行 (生成元ごとに `x_i >= x_{σ^{-1}(i)}`): 生成元とその逆で写して辞書式に大きくなる間は写す
/// (辞書式に増えるだけなので `i0` より前は変わらず、`x_{i0}` は減らない)。`max_steps` 回の写しで止める。
/// 行を満たす点にできたら真。
pub fn lex_canonicalize(gens: &[Vec<usize>], x: &mut [f64], max_steps: usize) -> bool {
    let n = x.len();
    if gens.is_empty() {
        return true;
    }
    let inv: Vec<Vec<usize>> = gens
        .iter()
        .map(|g| {
            let mut h = vec![0; n];
            for j in 0..n {
                h[g[j]] = j;
            }
            h
        })
        .collect();
    let mut steps = 0usize;
    // (2): i0 の軌道で値が最大の列を i0 へ
    if let Some(i0) = (0..n).find(|&j| gens.iter().any(|g| g[j] != j)) {
        // i0 から逆向きに辿る: prev[k] = (k から 1 歩で進む先, 使う写し)。写し σ は k の値を σ(k) に移す
        let mut prev: Vec<Option<(usize, usize, bool)>> = vec![None; n];
        let mut seen = vec![false; n];
        seen[i0] = true;
        let mut queue = std::collections::VecDeque::from([i0]);
        let mut orbit = vec![i0];
        while let Some(c) = queue.pop_front() {
            // σ(k) = c となる k: g なら k = g^{-1}(c)、g^{-1} なら k = g(c)
            for (t, g) in gens.iter().enumerate() {
                for (k, fwd) in [(inv[t][c], true), (g[c], false)] {
                    if !seen[k] {
                        seen[k] = true;
                        prev[k] = Some((c, t, fwd));
                        queue.push_back(k);
                        orbit.push(k);
                    }
                }
            }
        }
        let kmax = orbit.iter().copied().fold(i0, |b, k| if x[k] > x[b] + 1e-9 { k } else { b });
        let mut k = kmax;
        while let Some((c, t, fwd)) = prev[k] {
            apply_perm(if fwd { &gens[t] } else { &inv[t] }, x);
            steps += 1;
            k = c;
        }
    }
    // (1): 辞書式に大きくなる写しを繰り返す
    let lex_gt = |a: &[f64], b: &[f64]| -> bool {
        for j in 0..n {
            if a[j] > b[j] + 1e-9 {
                return true;
            }
            if a[j] < b[j] - 1e-9 {
                return false;
            }
        }
        false
    };
    let mut improved = true;
    while improved && steps < max_steps {
        improved = false;
        for t in 0..gens.len() {
            for perm in [&gens[t], &inv[t]] {
                let mut y = x.to_vec();
                apply_perm(perm, &mut y);
                steps += 1;
                if lex_gt(&y, x) {
                    x.copy_from_slice(&y);
                    improved = true;
                }
            }
        }
    }
    !improved
}

/// 対称性を崩す不等式 `x_i - x_k >= 0` の組 `(i, k)` (lex-leader、モジュールの説明を参照)。`skip` の印のある生成元は
/// 使わない (オービトープで扱う)。印のない生成元のうち、オービトープの列を動かすものも使わない (別の順序の対称性の
/// 扱いと混ぜると成り立たないことがある)。
pub fn lex_leader_pairs_except(sym: &Symmetry, skip: &[bool], orbitope_vars: &[bool]) -> Vec<(usize, usize)> {
    let gens: Vec<&Vec<usize>> = sym.generators.iter().enumerate().filter(|&(k, g)| !skip[k] && !(0..g.len()).any(|j| g[j] != j && orbitope_vars[j])).map(|(_, g)| g).collect();
    let n = sym.orbit.len();
    let mut uf: Vec<usize> = (0..n).collect();
    for g in &gens {
        for j in 0..n {
            let (x, y) = (find(&mut uf, j), find(&mut uf, g[j]));
            if x != y {
                uf[x] = y;
            }
        }
    }
    let mut pairs: Vec<(usize, usize)> = Vec::new();
    for g in &gens {
        let Some(i) = (0..g.len()).find(|&j| g[j] != j) else { continue };
        if let Some(k) = (0..g.len()).find(|&k| g[k] == i) {
            pairs.push((i, k));
        }
    }
    if let Some(i0) = (0..n).find(|&j| gens.iter().any(|g| g[j] != j)) {
        let r = find(&mut uf, i0);
        for k in i0 + 1..n {
            if find(&mut uf, k) == r {
                pairs.push((i0, k));
            }
        }
    }
    pairs.sort_unstable();
    pairs.dedup();
    pairs
}

/// 試作 `ENOMOTO_MIP_SYM_SST`: Schreier-Sims の表のカット (SST cuts、Salvagnin 2018・SCIP の `misc/usesymmetry` の 4) の組 `(l, k)`
/// (`x_l - x_k >= 0`)。群 `G_1` = [`lex_leader_pairs_except`] と同じく選んだ生成元の群から始め、各段で
/// - 今の群 `G_t` が動かす最小の番号 `l_t` (leader) をとり、その軌道の全ての列 `k` について `x_{l_t} >= x_k` を足す
/// - `G_{t+1}` = `l_t` の固定部分群 (Schreier の補題の生成元 `u_{s(o)}^{-1} s u_o`、重複と恒等を除き `max_gens` 本まで)
///
/// を群が自明になるまで繰り返す。leader を「動かす最小の番号」にとるので、列の番号の順の辞書式で最大の解 (lex-leader) は
/// 全ての段のカットを満たす (`G_t` の元は `l_t` より前の列を全て固定するので、lex-leader の性質から `x_{l_t} >= x_{h^{-1}(l_t)}`)。
/// なので lex-leader の行・`SYM_LEX_GENS` での並べ替えと矛盾しない。固定部分群の生成元を上限で間引くと部分群になるが、
/// 部分群でも上の議論はそのまま成り立つ (カットが減るだけ)。手間 (置換の合成で触る列の数) が `work_cap` を越えたらそこまでの段で止める
/// `keep_chain` が真なら、行を足した段ごとの leader と生成元 ([`SstLevel`]) も返す (試作 `ENOMOTO_MIP_SYM_SST=x`、[`sst_canonicalize`])。
pub fn sst_pairs_except(sym: &Symmetry, skip: &[bool], orbitope_vars: &[bool], max_gens: usize, work_cap: u64, keep_chain: bool) -> (Vec<(usize, usize)>, usize, Vec<SstLevel>) {
    let n = sym.orbit.len();
    let mut gens: Vec<Vec<usize>> = sym.generators.iter().enumerate().filter(|&(k, g)| !skip[k] && !(0..g.len()).any(|j| g[j] != j && orbitope_vars[j])).map(|(_, g)| g.clone()).collect();
    let mut pairs: Vec<(usize, usize)> = Vec::new();
    let mut work = 0u64;
    let mut levels = 0usize;
    let mut chain: Vec<SstLevel> = Vec::new();
    // 合成 (a∘b)(j) = a[b[j]]
    let compose = |a: &[usize], b: &[usize]| -> Vec<usize> { b.iter().map(|&j| a[j]).collect() };
    let inverse = |a: &[usize]| -> Vec<usize> {
        let mut r = vec![0; a.len()];
        for (j, &t) in a.iter().enumerate() {
            r[t] = j;
        }
        r
    };
    while !gens.is_empty() {
        let Some(l) = (0..n).find(|&j| gens.iter().any(|g| g[j] != j)) else { break };
        // 軌道と遷移 (`trans[o]` は l を o に写す元)
        let mut trans: crate::fixhash::HashMap<usize, Vec<usize>> = crate::fixhash::HashMap::default();
        let mut order = vec![l];
        trans.insert(l, (0..n).collect());
        let mut head = 0;
        while head < order.len() {
            let o = order[head];
            head += 1;
            for g in &gens {
                let t = g[o];
                if !trans.contains_key(&t) {
                    let u = compose(g, &trans[&o]);
                    work += n as u64;
                    trans.insert(t, u);
                    order.push(t);
                }
            }
            if work > work_cap {
                break;
            }
        }
        if work > work_cap {
            break;
        }
        for &k in &order[1..] {
            pairs.push((l, k));
        }
        levels += 1;
        if keep_chain {
            chain.push(SstLevel::new(l, &gens));
        }
        // l の固定部分群の Schreier の生成元
        let mut next: Vec<Vec<usize>> = Vec::new();
        let mut seen: crate::fixhash::HashSet<Vec<usize>> = crate::fixhash::HashSet::default();
        'outer: for &o in &order {
            for g in &gens {
                let so = g[o];
                let Some(us) = trans.get(&so) else { continue };
                // u_{s(o)}^{-1} s u_o
                let h = compose(&inverse(us), &compose(g, &trans[&o]));
                work += 3 * n as u64;
                if (0..n).all(|j| h[j] == j) || seen.contains(&h) {
                    continue;
                }
                seen.insert(h.clone());
                next.push(h);
                if next.len() >= max_gens || work > work_cap {
                    break 'outer;
                }
            }
        }
        gens = next;
    }
    pairs.sort_unstable();
    pairs.dedup();
    (pairs, levels, chain)
}

/// [`sst_pairs_except`] の 1 段: leader `l` と、その段の群 `G_t` の生成元 (動かす列だけの `(j, σ(j))`、`j` の昇順)。
/// `G_t` の元は前の段の leader を全て固定する。
#[derive(Clone, Debug)]
pub struct SstLevel {
    pub leader: usize,
    gens: Vec<Vec<(u32, u32)>>,
}

impl SstLevel {
    /// 段の生成元が動かす列と leader (重なりあり)
    pub(crate) fn moved_cols(&self) -> impl Iterator<Item = usize> + '_ {
        std::iter::once(self.leader).chain(self.gens.iter().flat_map(|g| g.iter().flat_map(|&(a, b)| [a as usize, b as usize])))
    }

    fn new(leader: usize, gens: &[Vec<usize>]) -> Self {
        let gens = gens.iter().map(|g| (0..g.len()).filter(|&j| g[j] != j).map(|j| (j as u32, g[j] as u32)).collect()).collect();
        SstLevel { leader, gens }
    }

    /// 詰めた番号に写す (`map`: 元の列 -> 新しい列)。[`Self::moved_cols`] の列は全部残っていること
    pub(crate) fn renumber(&self, map: &[usize]) -> SstLevel {
        let m = |j: u32| map[j as usize] as u32;
        SstLevel { leader: map[self.leader], gens: self.gens.iter().map(|g| g.iter().map(|&(a, b)| (m(a), m(b))).collect()).collect() }
    }

    /// 置換の長さ (問題の列の数) が `n` 以下か (再スタートで列の数が変わったら使わない)
    pub fn fits(&self, n: usize) -> bool {
        self.leader < n && self.gens.iter().all(|g| g.iter().all(|&(a, b)| (a as usize) < n && (b as usize) < n))
    }
}

/// 試作 `ENOMOTO_MIP_SYM_SST=x`: `x` を SST の段の群の元で写して、[`sst_pairs_except`] の行 `x_l >= x_k` を全て満たす点にする。
/// 段 `t` ごとに、leader `l_t` の軌道 (`G_t` で) の中で値が最大の列 `k` を探し、幅優先の木の道を逆にたどって
/// 生成元の逆で `k` の値を `l_t` へ写す。`G_t` の元は前の段の leader を固定し、前の段の軌道をそれ自身に写す (`G_t ⊂ G_s`、s < t) ので、
/// 前の段の leader の値と軌道の値の集まりは変わらず、前の段の行は満たされたまま。写しは対称性なので、元の問題 (SST の行を
/// 足す前) での実行可能性と目的値は変わらない。写しの回数を返す。
pub fn sst_canonicalize(chain: &[SstLevel], x: &mut [f64]) -> usize {
    let mut moves = 0usize;
    let img = |g: &[(u32, u32)], j: usize| -> usize {
        match g.binary_search_by_key(&(j as u32), |&(a, _)| a) {
            Ok(i) => g[i].1 as usize,
            Err(_) => j,
        }
    };
    for lv in chain {
        let l = lv.leader;
        // prev[t] = (o, 生成元の番号): 生成元 g が o を t に写す
        let mut prev: crate::fixhash::HashMap<usize, (usize, usize)> = crate::fixhash::HashMap::default();
        let mut order = vec![l];
        let mut head = 0;
        while head < order.len() {
            let o = order[head];
            head += 1;
            for (gi, g) in lv.gens.iter().enumerate() {
                let t = img(g, o);
                if t != l && !prev.contains_key(&t) {
                    prev.insert(t, (o, gi));
                    order.push(t);
                }
            }
        }
        let kmax = order.iter().copied().fold(l, |b, k| if x[k] > x[b] + 1e-9 { k } else { b });
        let mut k = kmax;
        while let Some(&(o, gi)) = prev.get(&k) {
            // g^{-1} で写す: 列 b の値を a へ (g は a を b に写す)
            let old: Vec<f64> = lv.gens[gi].iter().map(|&(_, b)| x[b as usize]).collect();
            for (&(a, _), v) in lv.gens[gi].iter().zip(old) {
                x[a as usize] = v;
            }
            moves += 1;
            k = o;
        }
    }
    moves
}

/// 対称性を崩す不等式 `x_i - x_k >= 0` の組 `(i, k)` (lex-leader、モジュールの説明を参照)。
pub fn lex_leader_pairs(sym: &Symmetry) -> Vec<(usize, usize)> {
    let mut pairs: Vec<(usize, usize)> = Vec::new();
    // (1) 生成元ごと: 最初に動かす番号 i と σ^{-1}(i)
    for g in &sym.generators {
        let Some(i) = (0..g.len()).find(|&j| g[j] != j) else { continue };
        // σ^{-1}(i): g[k] == i となる k
        if let Some(k) = (0..g.len()).find(|&k| g[k] == i) {
            pairs.push((i, k));
        }
    }
    // (2) 最初に動かされる番号 i0 の軌道
    if let Some(i0) = (0..sym.orbit.len()).find(|&j| sym.orbit[j] != usize::MAX) {
        let o = sym.orbit[i0];
        for k in i0 + 1..sym.orbit.len() {
            if sym.orbit[k] == o {
                pairs.push((i0, k));
            }
        }
    }
    pairs.sort_unstable();
    pairs.dedup();
    pairs
}

/// 生成元 `gens` のうち、`p` の対称性であるものだけを返す (再スタートの後の問題で orbital fixing の生成元を確かめ直す。
/// 前処理が対称性を崩していれば (片方の列だけを固定・代入、対称でないカットの行など) その生成元は落とす)。
pub fn verify_generators(p: &MipProblem, gens: &[Vec<usize>]) -> Vec<Vec<usize>> {
    if gens.iter().any(|g| g.len() != p.n) {
        return Vec::new();
    }
    let mut row_counts: crate::fixhash::HashMap<u64, i64> = crate::fixhash::HashMap::default();
    let mut tmp: Vec<(usize, f64)> = Vec::new();
    for i in 0..p.m {
        tmp.clear();
        tmp.extend_from_slice(&p.rows[i]);
        *row_counts.entry(row_hash(p.row_lo[i], p.row_up[i], &mut tmp)).or_insert(0) += 1;
    }
    gens.iter().filter(|g| verify(p, g, &row_counts)).cloned().collect()
}

/// orbital fixing (`ENOMOTO_MIP_SYM_OF`、HiGHS の `StabilizerOrbits::orbitalFixing`) に使う生成元と前計算。
/// ノードでは、分枝で 1 にした 0-1 列と分枝した一般整数列を動かさない生成元 (固定群の部分群) の軌道を求め、
/// 軌道のどれかの列が固定されていれば軌道の 0-1 列を全て同じ値に固定する。
#[derive(Clone)]
pub struct OrbitalGens {
    /// 生成元ごとの長さ (問題の列の数)。置換そのものは持たない (1 本が列の数の長さで、木のスレッドごとに持つと大きい。要る所は [`Self::dense`])
    lens: Vec<usize>,
    /// どれかの生成元が動かす列 (昇順)。
    cols: Vec<usize>,
    /// 生成元ごとに、動かす列の (`cols` の中の位置, 行き先の位置)。
    moves: Vec<Vec<(u32, u32)>>,
    /// `cols` の位置ごとに、その列を動かす生成元。
    col_gens: Vec<Vec<u32>>,
}

impl OrbitalGens {
    pub fn new(gens: &[Vec<usize>]) -> Self {
        let mut cols: Vec<usize> = gens.iter().flat_map(|g| (0..g.len()).filter(move |&j| g[j] != j)).collect();
        cols.sort_unstable();
        cols.dedup();
        let pos = |j: usize| cols.binary_search(&j).unwrap() as u32;
        let moves: Vec<Vec<(u32, u32)>> = gens.iter().map(|g| (0..g.len()).filter(|&j| g[j] != j).map(|j| (pos(j), pos(g[j]))).collect()).collect();
        let mut col_gens: Vec<Vec<u32>> = vec![Vec::new(); cols.len()];
        for (k, mv) in moves.iter().enumerate() {
            for &(a, _) in mv {
                col_gens[a as usize].push(k as u32);
            }
        }
        OrbitalGens { lens: gens.iter().map(|g| g.len()).collect(), cols, moves, col_gens }
    }

    /// 生成元の数
    pub fn len(&self) -> usize {
        self.lens.len()
    }

    /// 生成元 `k` が動かす (列, 行き先)。列の昇順
    pub fn moved(&self, k: usize) -> impl Iterator<Item = (usize, usize)> + '_ {
        self.moves[k].iter().map(|&(a, b)| (self.cols[a as usize], self.cols[b as usize]))
    }

    /// 生成元 `k` を問題全体の置換 `perm[j] = σ(j)` にしたもの
    pub fn dense(&self, k: usize) -> Vec<usize> {
        let mut g: Vec<usize> = (0..self.lens[k]).collect();
        self.moved(k).for_each(|(a, b)| g[a] = b);
        g
    }

    /// 長さが `n` で何かを動かす生成元だけ (全部がそうなら同じものを共有する)
    pub fn valid(s: &std::sync::Arc<Self>, n: usize) -> std::sync::Arc<Self> {
        let ok = |k: usize| s.lens[k] == n && !s.moves[k].is_empty();
        if (0..s.len()).all(ok) {
            return s.clone();
        }
        std::sync::Arc::new(Self::new(&(0..s.len()).filter(|&k| ok(k)).map(|k| s.dense(k)).collect::<Vec<_>>()))
    }

    pub fn is_empty(&self) -> bool {
        self.lens.is_empty()
    }

    /// 列 `j` を動かす生成元 (動かすものがなければ空)。
    pub fn gens_moving(&self, j: usize) -> &[u32] {
        match self.cols.binary_search(&j) {
            Ok(q) => &self.col_gens[q],
            Err(_) => &[],
        }
    }

    /// 動かす列の数 (`cols` の長さ。[`Self::base_perms`] などの置換はこの位置の上のもの)。
    pub fn support_len(&self) -> usize {
        self.cols.len()
    }

    /// 列 `j` の `cols` の中の位置 (どの生成元も動かさなければ `None`)。
    pub fn position(&self, j: usize) -> Option<u32> {
        self.cols.binary_search(&j).ok().map(|q| q as u32)
    }

    /// 生成元を `cols` の位置の上の置換にしたもの。
    pub fn base_perms(&self) -> Vec<std::rc::Rc<Vec<u32>>> {
        self.moves
            .iter()
            .map(|mv| {
                let mut g: Vec<u32> = (0..self.cols.len() as u32).collect();
                for &(a, b) in mv {
                    g[a as usize] = b;
                }
                std::rc::Rc::new(g)
            })
            .collect()
    }

    /// 群 `h` (位置の上の置換の生成元) で位置 `q` を固定する部分群の生成元 (Schreier 生成元
    /// `u_{s(x)}^{-1} s u_x`、`u_x` は `q` を軌道の点 `x` に写す元)。軌道が `max_orbit` を超えるときは、`q` を動かさない生成元だけ
    /// (HiGHS と同じ、固定群の部分群)。多くても `max_gens` 本 (`q` を動かさない生成元を先に入れる)。どれも固定群の元なので、
    /// 本数を打ち切っても部分群の生成元として正しい。
    pub fn schreier_stabilizer(h: &[std::rc::Rc<Vec<u32>>], q: u32, max_orbit: usize, max_gens: usize) -> Vec<std::rc::Rc<Vec<u32>>> {
        Self::schreier_stabilizer_n(h, q, max_orbit, max_gens).0
    }

    /// [`Self::schreier_stabilizer`] と同じで、作った軌道の点の数 (写し `u_x` の数。記憶はおよそ点の数 × 置換の長さ × 4 バイト) と、
    /// 新しく作った置換の数 (`h` から写して共有するものを除く) も返す (試作 `ENOMOTO_MIP_SYM_OF_ORBIT_AUTO` の記憶の記録)。
    pub fn schreier_stabilizer_n(h: &[std::rc::Rc<Vec<u32>>], q: u32, max_orbit: usize, max_gens: usize) -> (Vec<std::rc::Rc<Vec<u32>>>, usize, usize) {
        let mut out: Vec<std::rc::Rc<Vec<u32>>> = h.iter().filter(|g| g[q as usize] == q).take(max_gens).cloned().collect();
        // `h` から写した (共有する) 置換の数。これより後ろが新しく作った置換
        let shared = out.len();
        if h.iter().all(|g| g[q as usize] == q) || out.len() >= max_gens {
            return (out, 0, 0);
        }
        let m = h[0].len();
        // 軌道と、各点への写し u_x (q -> x) を幅優先で作る
        let mut u: crate::fixhash::HashMap<u32, std::rc::Rc<Vec<u32>>> = crate::fixhash::HashMap::default();
        let id: std::rc::Rc<Vec<u32>> = std::rc::Rc::new((0..m as u32).collect());
        u.insert(q, id);
        let mut order = vec![q];
        let mut head = 0;
        while head < order.len() {
            let x = order[head];
            head += 1;
            let ux = u[&x].clone();
            for g in h {
                let y = g[x as usize];
                if !u.contains_key(&y) {
                    if u.len() >= max_orbit {
                        return (out, u.len(), 0);
                    }
                    // u_y = g ∘ u_x
                    let uy: Vec<u32> = ux.iter().map(|&t| g[t as usize]).collect();
                    u.insert(y, std::rc::Rc::new(uy));
                    order.push(y);
                }
            }
        }
        let mut seen: crate::fixhash::HashSet<std::rc::Rc<Vec<u32>>> = out.iter().cloned().collect();
        let mut inv = vec![0u32; m];
        for &x in &order {
            let ux = u[&x].clone();
            for s in h {
                let y = s[x as usize];
                if x == q && y == q {
                    continue; // q を動かさない生成元はもう入れた
                }
                let uy = &u[&y];
                for (i, &t) in uy.iter().enumerate() {
                    inv[t as usize] = i as u32;
                }
                // g = u_y^{-1} ∘ s ∘ u_x
                let g: Vec<u32> = ux.iter().map(|&t| inv[s[t as usize] as usize]).collect();
                debug_assert_eq!(g[q as usize], q);
                if g.iter().enumerate().all(|(i, &t)| i as u32 == t) {
                    continue;
                }
                let g = std::rc::Rc::new(g);
                if seen.insert(g.clone()) {
                    out.push(g);
                    if out.len() >= max_gens {
                        let new = out.len() - shared;
                        return (out, order.len(), new);
                    }
                }
            }
        }
        let new = out.len() - shared;
        (out, order.len(), new)
    }

    /// 位置の上の置換 `perms` の軌道のうち、`keep` を満たす列が 2 本以上あるもの (`keep` の列だけ)。
    pub fn orbits_of(&self, perms: &[std::rc::Rc<Vec<u32>>], keep: impl Fn(usize) -> bool) -> Vec<Vec<usize>> {
        let m = self.cols.len();
        let mut uf: Vec<usize> = (0..m).collect();
        for g in perms {
            for (a, &b) in g.iter().enumerate() {
                if a as u32 != b {
                    let (x, y) = (find(&mut uf, a), find(&mut uf, b as usize));
                    if x != y {
                        uf[x] = y;
                    }
                }
            }
        }
        let mut by_root: crate::fixhash::HashMap<usize, Vec<usize>> = crate::fixhash::HashMap::default();
        for q in 0..m {
            let j = self.cols[q];
            if keep(j) {
                by_root.entry(find(&mut uf, q)).or_default().push(j);
            }
        }
        let mut out: Vec<Vec<usize>> = by_root.into_values().filter(|o| o.len() >= 2).collect();
        out.sort_unstable_by_key(|o| o[0]);
        out
    }

    /// 生成元 `excluded` (昇順) を除いた生成元の軌道のうち、`keep` を満たす列が 2 本以上あるもの (`keep` の列だけ)。
    pub fn orbits(&self, excluded: &[u32], keep: impl Fn(usize) -> bool) -> Vec<Vec<usize>> {
        let m = self.cols.len();
        let mut uf: Vec<usize> = (0..m).collect();
        for (k, mv) in self.moves.iter().enumerate() {
            if excluded.binary_search(&(k as u32)).is_ok() {
                continue;
            }
            for &(a, b) in mv {
                let (x, y) = (find(&mut uf, a as usize), find(&mut uf, b as usize));
                if x != y {
                    uf[x] = y;
                }
            }
        }
        let mut by_root: crate::fixhash::HashMap<usize, Vec<usize>> = crate::fixhash::HashMap::default();
        for q in 0..m {
            let j = self.cols[q];
            if keep(j) {
                by_root.entry(find(&mut uf, q)).or_default().push(j);
            }
        }
        let mut out: Vec<Vec<usize>> = by_root.into_values().filter(|o| o.len() >= 2).collect();
        out.sort_unstable_by_key(|o| o[0]);
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn inf() -> f64 {
        f64::INFINITY
    }

    #[test]
    fn packing_orbisacks_keep_a_lex_max_optimum() {
        // Q3 (頂点 0..8、Hamming の距離 1 を辺 x_u + x_v <= 1) の最大独立集合。生成元は平行移動 u -> u ^ e (e = 1, 2, 4)
        let n = 8usize;
        let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
        for u in 0..n {
            for b in [1usize, 2, 4] {
                if u < u ^ b {
                    rows.push(vec![(u, 1.0), (u ^ b, 1.0)]);
                }
            }
        }
        let m = rows.len();
        let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![-1.0; n], 0.0, 1.0, vec![true; n], rows.clone(), vec![-inf(); m], vec![1.0; m]);
        let gens: Vec<Vec<usize>> = [1usize, 2, 4].iter().map(|&b| (0..n).map(|u| u ^ b).collect()).collect();
        let sym = Symmetry::from_generators(n, gens).unwrap();
        let (orbs, used, st) = packing_orbisacks(&p, &sym, &vec![false; sym.generators.len()], &vec![false; n], 100, u64::MAX);
        assert_eq!(st[1], 1);
        assert_eq!(used.len(), 3);
        assert!(orbs.len() >= 3);
        // 各 orbisack は (i, σ(i))、i < σ(i)、i の昇順。x >=_lex σ(x) を全て満たし、根の固定 (1 行目の右の列 = 0) も満たす最適解が残る
        let mut best = 0;
        for mask in 0u32..(1 << n) {
            let x: Vec<u8> = (0..n).map(|j| ((mask >> j) & 1) as u8).collect();
            if rows.iter().any(|r| r.iter().map(|&(j, _)| x[j]).sum::<u8>() > 1) {
                continue;
            }
            let ok = orbs.iter().all(|o| {
                let first = o.vars.iter().find(|l| x[l[0]] != x[l[1]]);
                first.is_none_or(|l| x[l[0]] > x[l[1]]) && x[o.vars[0][1]] == 0
            });
            if ok {
                best = best.max(x.iter().map(|&v| v as usize).sum::<usize>());
            }
        }
        assert_eq!(best, 4);
        for o in &orbs {
            assert!(o.static_pp && o.packing && o.vars.iter().all(|l| l[0] < l[1]));
            assert!(o.vars.windows(2).all(|w| w[0][0] < w[1][0]));
        }
    }

    /// 2 つの色付けが同じ分割か (色の対応が両向きで一意)
    fn same_partition(a: &[u64], b: &[u64]) -> bool {
        let (mut f, mut g) = (crate::fixhash::HashMap::default(), crate::fixhash::HashMap::default());
        a.iter().zip(b).all(|(&x, &y)| *f.entry(x).or_insert(y) == y && *g.entry(y).or_insert(x) == x)
    }

    /// Q3 の最大独立集合 (頂点 0..8、Hamming の距離 1 を辺 x_u + x_v <= 1)
    fn q3() -> MipProblem {
        let n = 8usize;
        let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
        for u in 0..n {
            for b in [1usize, 2, 4] {
                if u < u ^ b {
                    rows.push(vec![(u, 1.0), (u ^ b, 1.0)]);
                }
            }
        }
        let m = rows.len();
        MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![-1.0; n], 0.0, 1.0, vec![true; n], rows, vec![-inf(); m], vec![1.0; m])
    }

    #[test]
    fn refine_pt_matches_refine() {
        // `ENOMOTO_MIP_SYMFAST` の `r`: 分割の細分化 (refine_pt) は、毎回全部を塗り直す形 (refine) と同じ分割に着く。
        // 鎖 (x_0 - x_1 - ... の行、端の列だけ費用が違う) は 1 回に 1 段しか区別が伝わらない形
        let n = 9usize;
        let rows: Vec<Vec<(usize, f64)>> = (0..n - 1).map(|i| vec![(i, 1.0), (i + 1, if i % 3 == 0 { 2.0 } else { 1.0 })]).collect();
        let m = rows.len();
        let mut cost = vec![1.0; n];
        cost[0] = 3.0;
        let chain = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], cost, 0.0, 1.0, vec![true; n], rows, vec![-inf(); m], vec![1.0; m]);
        for p in [q3(), chain] {
            let c0: Vec<u64> = (0..p.n).map(|j| mix(mix(fbits(p.cost[j]), fbits(p.col_lo[j])), mix(fbits(p.col_up[j]), p.is_int[j] as u64))).collect();
            let r0: Vec<u64> = (0..p.m).map(|i| mix(fbits(p.row_lo[i]), fbits(p.row_up[i]))).collect();
            let (mut ca, mut ra) = (c0.clone(), r0.clone());
            refine(&p, &mut ca, &mut ra, 100000);
            let (mut cb, mut rb) = (c0, r0);
            refine_pt(&p, &mut cb, &mut rb);
            assert!(same_partition(&ca, &cb) && same_partition(&ra, &rb));
            // 列と行の色は重ならない (重なると refine_inc が同じ色として数える)
            let cs: crate::fixhash::HashSet<u64> = cb.iter().copied().collect();
            assert!(rb.iter().all(|v| !cs.contains(v)));
        }
    }

    #[test]
    fn search_part_finds_q3_automorphisms() {
        // `ENOMOTO_MIP_SYMFAST` の `p`: 分割の構造の上の探索は、Q3 の頂点 0 を 1・2・4・7 に写す自己同型を見つけ、どれも確かめを通る。
        // 個別化した分割はセルの番号で対応する (同じ形なら同じ番号のセルの大きさが等しい)
        let p = q3();
        let (n, m) = (p.n, p.m);
        let mut col: Vec<u64> = (0..n).map(|j| mix(mix(fbits(p.cost[j]), fbits(p.col_lo[j])), mix(fbits(p.col_up[j]), p.is_int[j] as u64))).collect();
        let mut row: Vec<u64> = (0..m).map(|i| mix(fbits(p.row_lo[i]), fbits(p.row_up[i]))).collect();
        refine_pt(&p, &mut col, &mut row);
        let base = Part::from_colors(&p, &col, &row);
        let mut row_counts: crate::fixhash::HashMap<u64, i64> = crate::fixhash::HashMap::default();
        for i in 0..m {
            let mut t = p.rows[i].clone();
            *row_counts.entry(row_hash(p.row_lo[i], p.row_up[i], &mut t)).or_insert(0) += 1;
        }
        let mut sc = (PartScratch::new(n + m), PartScratch::new(n + m), vec![0u8; n]);
        for b in [1usize, 2, 4, 7] {
            let perm = search_part(&p, &base, &mut sc, 0, b, std::time::Instant::now(), 10.0, (u64::MAX, u64::MAX), &row_counts).unwrap();
            assert_eq!(perm[0], b);
            assert!(verify(&p, &perm, &row_counts));
        }
        let (mut pa, mut pb) = (base.clone(), base.clone());
        indiv_refine(&p, &mut pa, &mut sc.0, 0);
        indiv_refine(&p, &mut pb, &mut sc.1, 5);
        assert!(part_match(&pa, &pb));
        // 確かめの後の scratch は 0 に戻っている (次の呼びで使い回すため)
        assert!(sc.0.acc.iter().all(|&v| v == 0) && sc.0.touched.is_empty());
    }

    /// analysis/stein15inf_crash_20261220: stein15inf (MIPLIB 2017、実行不能) の前処理の後の問題 (15 列・37 行、行は全部係数 1)。
    /// 探索の A と B の分割で、同じ番号のセルが片側は列・片側は行になる形が大きさだけの比べ ([`part_match`]) を通り、近道
    /// ([`shortcut_part`]) が列を行の頂点 (番号 15 以上) に写す置換を作って、確かめ ([`verify_moved`]) が範囲の外を読んで panic した
    #[test]
    fn stein15inf_presolved_detect_keeps_cols_and_rows_apart() {
        let rows: Vec<Vec<(usize, f64)>> = [&[2, 3, 5][..], &[3, 4, 6][..], &[0, 4, 7][..], &[0, 1, 8][..], &[1, 2, 9][..], &[1, 4, 5][..], &[0, 2, 6][..], &[1, 3, 7][..], &[2, 4, 8][..], &[0, 3, 9][..], &[7, 8, 10][..], &[8, 9, 11][..], &[5, 9, 12][..], &[5, 6, 13][..], &[6, 7, 14][..], &[6, 9, 10][..], &[5, 7, 11][..], &[6, 8, 12][..], &[7, 9, 13][..], &[5, 8, 14][..], &[0, 12, 13][..], &[1, 13, 14][..], &[2, 10, 14][..], &[3, 10, 11][..], &[4, 11, 12][..], &[0, 11, 14][..], &[1, 10, 12][..], &[2, 11, 13][..], &[3, 12, 14][..], &[4, 10, 13][..], &[0, 5, 10][..], &[1, 6, 11][..], &[2, 7, 12][..], &[3, 8, 13][..], &[4, 9, 14][..], &[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14][..], &[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14][..]].iter().map(|r| r.iter().map(|&j| (j, 1.0)).collect()).collect();
        let n = 15;
        let mut row_lo = vec![1.0; 35];
        let mut row_up = vec![f64::INFINITY; 35];
        row_lo.extend([7.0, f64::NEG_INFINITY]);
        row_up.extend([f64::INFINITY, 8.0]);
        let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![1.0; n], 0.0, 1.0, vec![true; n], rows, row_lo, row_up);
        let (s, _, _) = detect_seeded(&p, 10.0, 2000, u64::MAX, u64::MAX, &[], None, &[]);
        for g in s.map(|s| s.generators).unwrap_or_default() {
            let mut seen = vec![false; n];
            assert!(g.len() == n && g.iter().all(|&k| k < n && !std::mem::replace(&mut seen[k], true)), "列の置換でない生成元 {g:?}");
        }
    }

    #[test]
    fn detect_seeded_uses_valid_prior_gens() {
        // 前の生成元: 正しいもの (Q3 の平行移動) は最初から群に入り、対称性でない置換と長さの違うものは捨てる
        let p = q3();
        let n = p.n;
        let (s0, _, colors) = detect_seeded(&p, 10.0, 2000, u64::MAX, u64::MAX, &[], None, &[]);
        let s0 = s0.unwrap();
        assert_eq!(colors.len(), n);
        let good: Vec<usize> = (0..n).map(|u| u ^ 1).collect();
        let mut bad: Vec<usize> = (0..n).collect();
        bad.swap(0, 3); // 0 と 3 は距離 2 で、入れ替えると辺が写らない
        let (s1, _, _) = detect_seeded(&p, 10.0, 2000, u64::MAX, u64::MAX, &[], Some(&colors), &[good.clone(), bad.clone(), vec![0, 1]]);
        let s1 = s1.unwrap();
        assert_eq!(s1.generators[0], good);
        assert!(!s1.generators.contains(&bad));
        assert_eq!(s1.num_orbits, s0.num_orbits);
        assert_eq!(s1.orbit, s0.orbit);
    }

    #[test]
    fn orbital_gens_orbits_without_excluded() {
        // 生成元 0: (0 1)(4 5)、生成元 1: (2 3)。列 4, 5 は 0-1 でないとして軌道から外す
        let g0 = vec![1, 0, 2, 3, 5, 4];
        let g1 = vec![0, 1, 3, 2, 4, 5];
        let of = OrbitalGens::new(&[g0, g1]);
        assert_eq!(of.gens_moving(4), &[0]);
        assert_eq!(of.gens_moving(2), &[1]);
        assert!(of.gens_moving(6).is_empty());
        let keep = |j: usize| j < 4;
        assert_eq!(of.orbits(&[], keep), vec![vec![0, 1], vec![2, 3]]);
        assert_eq!(of.orbits(&[0], keep), vec![vec![2, 3]]);
        assert!(of.orbits(&[0, 1], keep).is_empty());
    }

    #[test]
    fn schreier_stabilizer_generates_point_stabilizer() {
        use crate::fixhash::HashSet;
        use std::rc::Rc;
        // 群の全ての元を生成元から作る (小さい群だけ)
        fn closure(gens: &[Rc<Vec<u32>>], m: usize) -> HashSet<Vec<u32>> {
            let id: Vec<u32> = (0..m as u32).collect();
            let mut all: HashSet<Vec<u32>> = HashSet::from_iter([id.clone()]);
            let mut queue = vec![id];
            while let Some(a) = queue.pop() {
                for g in gens {
                    let b: Vec<u32> = a.iter().map(|&t| g[t as usize]).collect();
                    if all.insert(b.clone()) {
                        queue.push(b);
                    }
                }
            }
            all
        }
        let p = |v: Vec<u32>| Rc::new(v);
        // S4 = <(0 1), (0 1 2 3)>、二面体群 D5 = <(0 1 2 3 4), (1 4)(2 3)>、巡回群 C6、S3 x S3 の直積
        let cases: Vec<(Vec<Rc<Vec<u32>>>, usize)> = vec![
            (vec![p(vec![1, 0, 2, 3]), p(vec![1, 2, 3, 0])], 4),
            (vec![p(vec![1, 2, 3, 4, 0]), p(vec![0, 4, 3, 2, 1])], 5),
            (vec![p(vec![1, 2, 3, 4, 5, 0])], 6),
            (vec![p(vec![1, 0, 2, 3, 4, 5]), p(vec![1, 2, 0, 3, 4, 5]), p(vec![0, 1, 2, 4, 3, 5]), p(vec![0, 1, 2, 4, 5, 3])], 6),
        ];
        for (gens, m) in cases {
            let group = closure(&gens, m);
            for q in 0..m as u32 {
                let st = OrbitalGens::schreier_stabilizer(&gens, q, 1000, 1000);
                assert!(st.iter().all(|g| g[q as usize] == q));
                let want: HashSet<Vec<u32>> = group.iter().filter(|g| g[q as usize] == q).cloned().collect();
                assert_eq!(closure(&st, m), want, "q = {q}");
            }
        }
        // 軌道の上限を超えたら q を動かさない生成元だけ (S3 x S3 で q = 0: 後ろの S3 の 2 本)
        let gens = vec![p(vec![1, 0, 2, 3, 4, 5]), p(vec![1, 2, 0, 3, 4, 5]), p(vec![0, 1, 2, 4, 3, 5]), p(vec![0, 1, 2, 4, 5, 3])];
        assert_eq!(OrbitalGens::schreier_stabilizer(&gens, 0, 2, 1000).len(), 2);
    }

    #[test]
    fn twin_classes_needs_same_rows_bounds_and_cost() {
        // 列 0, 1, 3 は同じ (行 0 と 1 に係数 2, 1)。列 2 は係数が違う、列 4 は費用が違う、列 5 は同じ形だが固定、列 6 は行に現れない
        let rows = vec![
            vec![(0, 2.0), (1, 2.0), (2, 3.0), (3, 2.0), (4, 2.0), (5, 2.0)],
            vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0), (4, 1.0), (5, 1.0)],
        ];
        let p = MipProblem::from_rows(
            vec![0.0; 7],
            vec![1.0, 1.0, 1.0, 1.0, 1.0, 0.0, 1.0],
            vec![1.0, 1.0, 1.0, 1.0, 2.0, 1.0, 1.0],
            0.0,
            1.0,
            vec![true; 7],
            rows,
            vec![-inf(); 2],
            vec![3.0, 2.0],
        );
        assert_eq!(twin_classes(&p), vec![vec![0, 1, 3]]);
    }

    #[test]
    fn verify_generators_drops_broken_symmetry() {
        // x0 + x1 <= 1, x2 + x3 <= 1: (0 1) と (2 3) は対称性。x0 の上限を 0 にすると (0 1) は崩れる
        let rows = vec![vec![(0, 1.0), (1, 1.0)], vec![(2, 1.0), (3, 1.0)]];
        let mk = |up0: f64| MipProblem::from_rows(vec![0.0; 4], vec![up0, 1.0, 1.0, 1.0], vec![-1.0; 4], 0.0, 1.0, vec![true; 4], rows.clone(), vec![-inf(); 2], vec![1.0; 2]);
        let gens = vec![vec![1, 0, 2, 3], vec![0, 1, 3, 2]];
        assert_eq!(verify_generators(&mk(1.0), &gens).len(), 2);
        assert_eq!(verify_generators(&mk(0.0), &gens), vec![vec![0, 1, 3, 2]]);
        // 列の数が違う生成元は使えない
        assert!(verify_generators(&mk(1.0), &[vec![1, 0, 2]]).is_empty());
    }

    #[test]
    fn finds_swap_of_identical_machines() {
        // 2 台の同じ機械 m=0,1 に 2 つの仕事 t=0,1 を割り当てる: x_{t,m} (列 2t+m)
        // 各仕事はどれか 1 台: x_{t,0} + x_{t,1} = 1、各機械の容量: 3 x_{0,m} + 2 x_{1,m} <= 4
        let rows = vec![vec![(0, 1.0), (1, 1.0)], vec![(2, 1.0), (3, 1.0)], vec![(0, 3.0), (2, 2.0)], vec![(1, 3.0), (3, 2.0)]];
        let p = MipProblem::from_rows(vec![0.0; 4], vec![1.0; 4], vec![1.0, 1.0, 2.0, 2.0], 0.0, 1.0, vec![true; 4], rows, vec![1.0, 1.0, -inf(), -inf()], vec![1.0, 1.0, 4.0, 4.0]);
        let sym = detect(&p, 10.0, 100, u64::MAX).0.expect("symmetry");
        assert_eq!(sym.generators.len(), 1);
        assert_eq!(sym.generators[0], vec![1, 0, 3, 2]);
        assert_eq!(sym.num_orbits, 2);
        // 0 番の列 (仕事 0 を機械 0 に) を優先: x_0 >= x_1
        assert_eq!(lex_leader_pairs(&sym), vec![(0, 1)]);
    }

    #[test]
    fn finds_orbitope_for_identical_machines() {
        // 3 台の同じ機械 m に 2 つの仕事 t: 列 3t+m。各仕事はどれか 1 台、各機械の容量
        let mut rows = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(3, 1.0), (4, 1.0), (5, 1.0)]];
        for m in 0..3 {
            rows.push(vec![(m, 3.0), (3 + m, 2.0)]);
        }
        let p = MipProblem::from_rows(vec![0.0; 6], vec![1.0; 6], vec![1.0, 1.0, 1.0, 2.0, 2.0, 2.0], 0.0, 1.0, vec![true; 6], rows, vec![1.0, 1.0, -inf(), -inf(), -inf()], vec![1.0, 1.0, 4.0, 4.0, 4.0]);
        let sym = detect(&p, 10.0, 100, u64::MAX).0.expect("symmetry");
        let (orbs, used) = find_orbitopes(&p, &sym);
        assert_eq!(orbs.len(), 1);
        assert_eq!(orbs[0].vars, vec![vec![0, 1, 2], vec![3, 4, 5]]);
        assert!(used.iter().all(|&u| u));
    }

    #[test]
    fn orbgrp_finds_orbitope_from_cycle_generators() {
        // 4 台の同じ機械 m に 2 つの仕事 t: 列 4t+m。生成元を 4-巡回 (m → m+1) と 3-巡回 (0 1 2) にすると、どれも 2-巡回の形でないので
        // find_orbitopes は使えないが、列の上の群は S_4 なので ORBGRP では 2x4 のオービトープになる
        let mut rows = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0)], vec![(4, 1.0), (5, 1.0), (6, 1.0), (7, 1.0)]];
        for m in 0..4 {
            rows.push(vec![(m, 3.0), (4 + m, 2.0)]);
        }
        let mut lo = vec![1.0, 1.0];
        lo.extend(vec![-inf(); 4]);
        let mut up = vec![1.0, 1.0];
        up.extend(vec![4.0; 4]);
        let p = MipProblem::from_rows(vec![0.0; 8], vec![1.0; 8], vec![1.0, 1.0, 1.0, 1.0, 2.0, 2.0, 2.0, 2.0], 0.0, 1.0, vec![true; 8], rows, lo, up);
        let row_perm = |f: &dyn Fn(usize) -> usize| -> Vec<usize> { (0..8).map(|j| 4 * (j / 4) + f(j % 4)).collect() };
        let c4 = row_perm(&|m| (m + 1) % 4);
        let c3 = row_perm(&|m| if m < 3 { (m + 1) % 3 } else { 3 });
        let sym = Symmetry::from_generators(8, vec![c4.clone(), c3]).expect("sym");
        assert!(find_orbitopes(&p, &sym).0.is_empty());
        let (orbs, used) = find_orbitopes_grp(&p, &sym, &[false, false], u64::MAX, 64);
        assert_eq!(orbs.len(), 1);
        assert_eq!(orbs[0].vars, vec![vec![0, 1, 2, 3], vec![4, 5, 6, 7]]);
        assert_eq!(used, vec![0, 1]);
        // 隣の列の入れ替えは、列 c, c+1 をどの行でも入れ替える問題の対称性
        for &(a, b, ref f) in &orbs[0].swaps {
            assert_eq!(b, a + 1);
            for line in &orbs[0].vars {
                assert_eq!(f[line[a]], line[b]);
                assert_eq!(f[line[b]], line[a]);
            }
            assert_eq!(verify_generators(&p, &[(**f).clone()]).len(), 1);
        }
        // 解の列を辞書式で降順に並べ替えられる
        let mut x = vec![0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0];
        assert!(orbs[0].canonicalize(&mut x));
        assert_eq!(x, vec![1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0]);
        // 4-巡回だけ (巡回群 C_4) なら対称群でないのでオービトープにしない
        let sym4 = Symmetry::from_generators(8, vec![c4]).expect("sym");
        assert!(find_orbitopes_grp(&p, &sym4, &[false], u64::MAX, 64).0.is_empty());
        // find_orbitopes が使った生成元を含む成分には触らない
        assert!(find_orbitopes_grp(&p, &sym, &[true, false], u64::MAX, 64).0.is_empty());
    }

    #[test]
    fn local_orbitope_canonicalize_sorts_twins_in_place() {
        // 双子の組 {1, 3, 4} の 1x3 のオービトープ: 値を降順に並べ替え、組の外の列は動かさない
        let orb = Orbitope { vars: vec![vec![1, 3, 4]], packing: false, row_packing: vec![false], swaps: Vec::new(), local: true, static_pp: false, hidden: Default::default() };
        let mut x = vec![7.0, 0.0, 9.0, 1.0, 1.0];
        assert!(orb.canonicalize(&mut x));
        assert_eq!(x, vec![7.0, 1.0, 9.0, 1.0, 0.0]);
        // orbitopal fixing: 先頭の列を 0 にすると、組の残りも 0 に固定される
        let lo = vec![0.0; 5];
        let mut up = vec![1.0; 5];
        up[1] = 0.0;
        let fixes = orbitopal_fixing(&orb, &lo, &up).expect("feasible");
        let mut fixed: Vec<usize> = fixes.iter().filter(|f| f.1 == 0.0).map(|f| f.0).collect();
        fixed.sort_unstable();
        assert_eq!(fixed, vec![3, 4]);
    }

    #[test]
    fn two_column_orbitope_for_two_identical_machines() {
        // 2 台の同じ機械 m に 3 つの仕事 t: 列 2t+m。生成元は 1 本 (0 1)(2 3)(4 5) で、列を区別する生成元の組が同じになる
        let mut rows = vec![vec![(0, 1.0), (1, 1.0)], vec![(2, 1.0), (3, 1.0)], vec![(4, 1.0), (5, 1.0)]];
        for m in 0..2 {
            rows.push(vec![(m, 3.0), (2 + m, 2.0), (4 + m, 4.0)]);
        }
        let p = MipProblem::from_rows(vec![0.0; 6], vec![1.0; 6], vec![1.0, 1.0, 2.0, 2.0, 3.0, 3.0], 0.0, 1.0, vec![true; 6], rows, vec![1.0, 1.0, 1.0, -inf(), -inf()], vec![1.0, 1.0, 1.0, 6.0, 6.0]);
        let sym = detect(&p, 10.0, 100, u64::MAX).0.expect("symmetry");
        assert_eq!(sym.generators.len(), 1);
        std::env::set_var("ENOMOTO_MIP_NO_ORBITOPE_TWO_COL", "1");
        assert!(find_orbitopes(&p, &sym).0.is_empty());
        std::env::set_var("ENOMOTO_MIP_NO_ORBITOPE_TWO_COL", "0");
        let (orbs, used) = find_orbitopes(&p, &sym);
        std::env::remove_var("ENOMOTO_MIP_NO_ORBITOPE_TWO_COL");
        assert_eq!(orbs.len(), 1);
        assert_eq!(orbs[0].vars, vec![vec![0, 1], vec![2, 3], vec![4, 5]]);
        assert!(used[0]);
    }

    #[test]
    fn sst_canonicalize_satisfies_sst_pairs() {
        // S4 (0 1 2 3) の上の (0 1) と (0 1 2 3)、別の巡回 C3 (4 5 6)、動かない列 7
        let gens = vec![vec![1, 0, 2, 3, 4, 5, 6, 7], vec![1, 2, 3, 0, 4, 5, 6, 7], vec![0, 1, 2, 3, 5, 6, 4, 7]];
        let sym = Symmetry { generators: gens.clone(), orbit: vec![0, 0, 0, 0, 1, 1, 1, usize::MAX], num_orbits: 2 };
        let (pairs, levels, chain) = sst_pairs_except(&sym, &[false; 3], &[false; 8], 64, u64::MAX, true);
        assert_eq!(levels, chain.len());
        let mut seed = 7u64;
        for _ in 0..200 {
            let x0: Vec<f64> = (0..8)
                .map(|_| {
                    seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
                    ((seed >> 33) % 3) as f64
                })
                .collect();
            let mut x = x0.clone();
            sst_canonicalize(&chain, &mut x);
            for &(l, k) in &pairs {
                assert!(x[l] >= x[k], "{x0:?} -> {x:?} violates x{l} >= x{k}");
            }
            // 列 0〜3 は並べ替え、4〜6 は巡回 (C3 の像)、7 は不変
            let mut a = x0[0..4].to_vec();
            let mut b = x[0..4].to_vec();
            a.sort_by(|p, q| p.partial_cmp(q).unwrap());
            b.sort_by(|p, q| p.partial_cmp(q).unwrap());
            assert_eq!(a, b);
            assert!((0..3).any(|r| (0..3).all(|i| x[4 + i] == x0[4 + (i + r) % 3])), "{x0:?} -> {x:?} is not a rotation on 4..7");
            assert_eq!(x[7], x0[7]);
        }
    }

    #[test]
    fn lex_canonicalize_satisfies_lex_leader_pairs() {
        // 3 列の巡回 (0 1 2) と、別の 2 列の入れ替え (3 4)
        let gens = vec![vec![1, 2, 0, 3, 4], vec![0, 1, 2, 4, 3]];
        let sym = Symmetry { generators: gens.clone(), orbit: vec![0, 0, 0, 1, 1], num_orbits: 2 };
        let pairs = lex_leader_pairs_except(&sym, &[false, false], &[false; 5]);
        for x0 in [[0.0, 0.0, 1.0, 0.0, 1.0], [0.0, 1.0, 0.0, 1.0, 0.0], [0.0, 1.0, 1.0, 0.0, 1.0]] {
            let mut x = x0.to_vec();
            assert!(lex_canonicalize(&gens, &mut x, 1000));
            for &(i, k) in &pairs {
                assert!(x[i] >= x[k], "{x0:?} -> {x:?} violates x{i} >= x{k}");
            }
            let mut a = x0.to_vec();
            let mut b = x.clone();
            a.sort_by(|p, q| p.partial_cmp(q).unwrap());
            b.sort_by(|p, q| p.partial_cmp(q).unwrap());
            assert_eq!(a, b);
        }
    }

    #[test]
    fn canonicalize_sorts_columns_with_star_generators() {
        // 3 台の同じ機械 (前のテストと同じ問題)。生成元は (列0 列1) と (列0 列2) の形 (星形)
        let mut rows = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(3, 1.0), (4, 1.0), (5, 1.0)]];
        for m in 0..3 {
            rows.push(vec![(m, 3.0), (3 + m, 2.0)]);
        }
        let p = MipProblem::from_rows(vec![0.0; 6], vec![1.0; 6], vec![1.0, 1.0, 1.0, 2.0, 2.0, 2.0], 0.0, 1.0, vec![true; 6], rows, vec![1.0, 1.0, -inf(), -inf(), -inf()], vec![1.0, 1.0, 4.0, 4.0, 4.0]);
        let sym = detect(&p, 10.0, 100, u64::MAX).0.unwrap();
        let (orbs, _) = find_orbitopes(&p, &sym);
        // 仕事 0 を機械 2、仕事 1 を機械 1 に: 列 (0,0) (0,1) (1,0)
        let mut x = vec![0.0, 0.0, 1.0, 0.0, 1.0, 0.0];
        assert!(p.is_feasible(&x, 1e-9));
        assert!(orbs[0].canonicalize(&mut x));
        // 並べ替え後: 列 0 = (1,0)、列 1 = (0,1)、列 2 = (0,0)
        assert_eq!(x, vec![1.0, 0.0, 0.0, 0.0, 1.0, 0.0]);
        assert!(p.is_feasible(&x, 1e-9));
    }

    /// 列を詰めるとき、入れ替えに関わらない列の、消えた併合の相手・消えた列を含む式を持ち越さない (uccase12 の 4 スレッドで、2 度目の
    /// 再スタートが `usize::MAX` の番号を引いて落ちた)。関わる列の相手・式は残る
    #[test]
    fn renumber_drops_removed_mates() {
        let sub = |var: usize, k: usize| Some(std::sync::Arc::new(crate::presolve::colsingleton::Substitution { var, terms: vec![(k, 1.0)], rhs: 1.0, coeff: 1.0, lb: 0.0, ub: 1.0 }));
        let h = |expr, mates: &[usize]| Hidden { lo: 0.0, up: 1.0, expr, mates: mates.to_vec() };
        let mut hidden = crate::fixhash::HashMap::default();
        hidden.insert(0, h(None, &[4])); // 入れ替えに関わる
        hidden.insert(5, h(None, &[6, 7])); // 関わらない: 6 だけ消える
        hidden.insert(8, h(sub(8, 6), &[])); // 関わらない: 式の列 6 が消える
        let orb = Orbitope { vars: vec![vec![0, 1], vec![2, 3]], packing: false, row_packing: vec![false; 2], swaps: Vec::new(), local: false, static_pp: false, hidden: std::sync::Arc::new(hidden) };
        let mut need = vec![false; 9];
        orb.mark_cols(&mut need);
        assert!(need[4] && !need[6]);
        let keep = [0, 1, 2, 3, 4, 5, 7, 8];
        let mut map = vec![usize::MAX; 9];
        keep.iter().enumerate().for_each(|(i, &j)| map[j] = i);
        let q = orb.renumber(&keep, &map);
        assert_eq!(q.hidden[&0].mates, vec![4]);
        assert_eq!(q.hidden[&5].mates, vec![6]);
        assert!(q.hidden[&7].expr.is_none());
        assert!(q.hidden.values().all(|h| h.mates.iter().all(|&k| k < keep.len())));
    }

    #[test]
    fn orbitopal_fixing_small_cases() {
        // 2 行 3 列。何も固定がなければ: 最大 [11,11,11]、最小 [00,00,00] で固定なし
        let orb = Orbitope { vars: vec![vec![0, 1, 2], vec![3, 4, 5]], packing: false, row_packing: vec![false; 2], swaps: Vec::new(), local: false, static_pp: false, hidden: Default::default() };
        let (lo, up) = (vec![0.0; 6], vec![1.0; 6]);
        assert_eq!(orbitopal_fixing(&orb, &lo, &up), Some(vec![]));
        // x_{0,1} = 1 (列 1 の 1 行目): 列 0 >=_lex 列 1 なので x_{0,0} = 1 に固定される
        let mut lo2 = lo.clone();
        lo2[1] = 1.0;
        let f = orbitopal_fixing(&orb, &lo2, &up).unwrap();
        assert!(f.contains(&(0, 1.0)), "{f:?}");
        // x_{0,0} = 0 かつ x_{0,1} = 1 は矛盾 (列 0 <_lex 列 1)
        let mut up3 = up.clone();
        up3[0] = 0.0;
        assert_eq!(orbitopal_fixing(&orb, &lo2, &up3), None);
    }

    /// 乱数の固定で、orbitopal fixing が「列が辞書式で広義減少で固定を満たす 0-1 行列」を 1 つも切らないこと、
    /// 実行不能と言ったときは本当にないことを総当たりで確かめる。
    #[test]
    fn orbitopal_fixing_brute_force() {
        let mut seed = 7u64;
        let mut rnd = || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed >> 11) as f64 / (1u64 << 53) as f64
        };
        for _ in 0..2000 {
            let r = 1 + (rnd() * 3.0) as usize;
            let s = 2 + (rnd() * 2.0) as usize;
            let vars: Vec<Vec<usize>> = (0..r).map(|i| (0..s).map(|c| i * s + c).collect()).collect();
            let orb = Orbitope { vars: vars.clone(), packing: false, row_packing: vec![false; r], swaps: Vec::new(), local: false, static_pp: false, hidden: Default::default() };
            let nv = r * s;
            let mut lo = vec![0.0; nv];
            let mut up = vec![1.0; nv];
            for j in 0..nv {
                let t = rnd();
                if t < 0.2 {
                    lo[j] = 1.0;
                } else if t < 0.4 {
                    up[j] = 0.0;
                }
            }
            // 総当たり: 固定を満たし列が辞書式で広義減少の行列
            let mut sols: Vec<Vec<u8>> = Vec::new();
            for mask in 0..(1u32 << nv) {
                let x: Vec<u8> = (0..nv).map(|j| ((mask >> j) & 1) as u8).collect();
                if (0..nv).any(|j| (x[j] as f64) < lo[j] || (x[j] as f64) > up[j]) {
                    continue;
                }
                let col = |c: usize| -> Vec<u8> { (0..r).map(|i| x[vars[i][c]]).collect() };
                if (0..s - 1).all(|c| col(c) >= col(c + 1)) {
                    sols.push(x);
                }
            }
            match orbitopal_fixing(&orb, &lo, &up) {
                None => assert!(sols.is_empty(), "declared infeasible but {} solutions exist", sols.len()),
                Some(fixes) => {
                    assert!(!sols.is_empty(), "feasible declared but no solution");
                    for x in &sols {
                        for &(j, v) in &fixes {
                            assert_eq!(x[j] as f64, v, "fixing x{j}={v} cuts off a valid matrix");
                        }
                    }
                }
            }
        }
    }

    /// 再スタートの前処理が代入で消した列 (仮の 0 に固定) を、オービトープの固定が本当の値と読まない (bp59 の誤答)
    #[test]
    fn orbitope_ignores_placeholder_of_eliminated_columns() {
        use crate::presolve::{colsingleton::Substitution, PostsolveStep};
        // 行 0: x0 x1 / 行 1: x2 x3、パッキング。外の列 y = x4。x0 = 1 - y で x0 が消えた (仮の 0)
        let vars = vec![vec![0, 1], vec![2, 3]];
        let orb = Orbitope { vars, packing: true, row_packing: vec![true; 2], swaps: Vec::new(), local: false, static_pp: true, hidden: Default::default() };
        let p = MipProblem::from_rows(vec![0.0; 5], vec![1.0; 5], vec![0.0; 5], 0.0, 1.0, vec![true; 5], Vec::new(), Vec::new(), Vec::new());
        let step = |kept: Option<usize>| match kept {
            None => PostsolveStep::Sub(Substitution { var: 0, terms: vec![(4, 1.0)], rhs: 1.0, coeff: 1.0, lb: 0.0, ub: 1.0 }),
            Some(k) => PostsolveStep::ParallelCol(crate::presolve::parallelcols::Substitution { var: 0, kept: k, s: 1.0, var_lb: 0.0, var_ub: 1.0, kept_lb: 0.0 }),
        };
        // x1 = 0 は静的な固定。x2 = 0 (品目 1 は列 1 か外)
        let (lo, mut up) = (vec![0.0; 5], vec![0.0, 0.0, 0.0, 1.0, 1.0]);
        // 印がなければ、列 0 が全部 0 とみて x3 = 0 と誤って固定する
        assert!(orbitopal_fixing(&orb, &lo, &up).unwrap().contains(&(3, 0.0)));
        let (h, hit) = hide_eliminated(std::slice::from_ref(&orb), &p, &[step(None)], &[1.0; 5]).unwrap();
        assert_eq!(hit, 1);
        // y が決まらなければ x3 は残る。y = 0 (x0 = 1) でも残る
        assert!(!orbitopal_fixing(&h[0], &lo, &up).unwrap().iter().any(|f| f.0 == 3 || f.0 == 0));
        up[4] = 0.0;
        assert!(!orbitopal_fixing(&h[0], &lo, &up).unwrap().iter().any(|f| f.0 == 3 || f.0 == 0));
        // y = 1 (x0 = 0) なら正しく x3 = 0
        up[4] = 1.0;
        let lo1 = vec![0.0, 0.0, 0.0, 0.0, 1.0];
        assert!(orbitopal_fixing(&h[0], &lo1, &up).unwrap().contains(&(3, 0.0)));
        // 整数版も同じ
        assert!(!orbitopal_fixing_int(&h[0], &lo, &up).unwrap().iter().any(|f| f.0 == 3 || f.0 == 0));
        assert!(orbitopal_fixing_int(&h[0], &lo1, &up).unwrap().iter().any(|f| f.0 == 3 && f.2 == 0.0));
        // 尺度が 1 でない・併合で意味が変わった列は、式を使わず範囲だけ (y = 1 でも x3 は残る)
        for (steps, d) in [(vec![step(None)], vec![1.0, 1.0, 1.0, 1.0, 2.0]), (vec![step(Some(4)), step(None)], vec![1.0; 5]), (vec![step(None), step(Some(4))], vec![1.0; 5])] {
            let (h, _) = hide_eliminated(std::slice::from_ref(&orb), &p, &steps, &d).unwrap();
            assert!(!orbitopal_fixing(&h[0], &lo1, &up).unwrap().iter().any(|f| f.0 == 3 || f.0 == 0));
        }
        // 動かない列 4 に動く列 0 を足し込んだら、列 4 での分枝は 1 行の値だけの分枝でない
        let (h, _) = hide_eliminated(std::slice::from_ref(&orb), &p, &[step(Some(4))], &[1.0; 5]).unwrap();
        assert_eq!(h[0].merged_cols(|j| j < 4).collect::<Vec<_>>(), vec![4]);
        assert_eq!(h[0].merged_cols(|_| false).count(), 0);
        // オービトープの列が消えていなければ表はそのまま
        assert!(hide_eliminated(std::slice::from_ref(&orb), &p, &[], &[1.0; 5]).is_none());
    }

    /// 試作 `ENOMOTO_MIP_ORBITOPE_STATIC=r` の小さい理由 (src/mip/solver.rs の `orbitope_reason_small`) の正しさ: 行の前の部分 (0..p) と
    /// 連続する列 (c0..c1) だけの部分のオービトープで導いた固定は、「全体の列が辞書式で広義減少 (パッキングなら行の和 <= 1 も)」で、
    /// その部分の中の固定だけを満たす全ての行列で成り立つ (部分の外の固定は使わない)。部分が実行不能と言えば、そういう行列はない。
    #[test]
    fn orbitope_sub_reason_brute_force() {
        let mut seed = 23u64;
        let mut rnd = || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed >> 11) as f64 / (1u64 << 53) as f64
        };
        let mut checked = 0usize;
        for _ in 0..600 {
            let r = 1 + (rnd() * 3.0) as usize;
            let s = 2 + (rnd() * 3.0) as usize;
            let packing = rnd() < 0.5;
            let vars: Vec<Vec<usize>> = (0..r).map(|i| (0..s).map(|c| i * s + c).collect()).collect();
            let nv = r * s;
            let mut lo = vec![0.0; nv];
            let mut up = vec![1.0; nv];
            for j in 0..nv {
                let t = rnd();
                if t < 0.15 {
                    lo[j] = 1.0;
                } else if t < 0.45 {
                    up[j] = 0.0;
                }
            }
            // 全体の制約 (固定なし) を満たす行列
            let mut all: Vec<Vec<u8>> = Vec::new();
            for mask in 0..(1u32 << nv) {
                let x: Vec<u8> = (0..nv).map(|j| ((mask >> j) & 1) as u8).collect();
                if packing && (0..r).any(|i| (0..s).map(|c| x[vars[i][c]] as u32).sum::<u32>() > 1) {
                    continue;
                }
                let col = |c: usize| -> Vec<u8> { (0..r).map(|i| x[vars[i][c]]).collect() };
                if (0..s - 1).all(|c| col(c) >= col(c + 1)) {
                    all.push(x);
                }
            }
            for p in 1..=r {
                for c0 in 0..s {
                    for c1 in c0 + 2..=s {
                        let sv: Vec<Vec<usize>> = (0..p).map(|i| vars[i][c0..c1].to_vec()).collect();
                        let sub = Orbitope { vars: sv.clone(), packing, row_packing: vec![packing; p], swaps: Vec::new(), local: false, static_pp: false, hidden: Default::default() };
                        let inside: Vec<usize> = sv.iter().flatten().copied().collect();
                        let agree = |x: &Vec<u8>| inside.iter().all(|&j| (x[j] as f64) >= lo[j] && (x[j] as f64) <= up[j]);
                        let sols: Vec<&Vec<u8>> = all.iter().filter(|x| agree(x)).collect();
                        match orbitopal_fixing(&sub, &lo, &up) {
                            None => assert!(sols.is_empty(), "sub ({p} rows, cols {c0}..{c1}) declared infeasible but {} matrices agree", sols.len()),
                            Some(fixes) => {
                                for x in &sols {
                                    for &(j, v) in &fixes {
                                        assert_eq!(x[j] as f64, v, "sub ({p} rows, cols {c0}..{c1}) fixing x{j}={v} cuts off a valid matrix");
                                    }
                                }
                                checked += fixes.len();
                            }
                        }
                    }
                }
            }
        }
        assert!(checked > 100, "too few fixings checked: {checked}");
    }

    /// パッキング・オービトープ (行の和 <= 1) でも、固定が「行の和 <= 1、列が辞書式で広義減少、固定を満たす」行列を
    /// 切らないことを総当たりで確かめる。
    #[test]
    fn packing_orbitopal_fixing_brute_force() {
        let mut seed = 11u64;
        let mut rnd = || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed >> 11) as f64 / (1u64 << 53) as f64
        };
        let mut fixed_total = 0;
        for _ in 0..3000 {
            let r = 1 + (rnd() * 4.0) as usize;
            let s = 2 + (rnd() * 2.0) as usize;
            let vars: Vec<Vec<usize>> = (0..r).map(|i| (0..s).map(|c| i * s + c).collect()).collect();
            let orb = Orbitope { vars: vars.clone(), packing: true, row_packing: vec![true; r], swaps: Vec::new(), local: false, static_pp: false, hidden: Default::default() };
            let nv = r * s;
            let mut lo = vec![0.0; nv];
            let mut up = vec![1.0; nv];
            for j in 0..nv {
                let t = rnd();
                if t < 0.1 {
                    lo[j] = 1.0;
                } else if t < 0.3 {
                    up[j] = 0.0;
                }
            }
            let mut sols: Vec<Vec<u8>> = Vec::new();
            for mask in 0..(1u32 << nv) {
                let x: Vec<u8> = (0..nv).map(|j| ((mask >> j) & 1) as u8).collect();
                if (0..nv).any(|j| (x[j] as f64) < lo[j] || (x[j] as f64) > up[j]) {
                    continue;
                }
                if (0..r).any(|i| (0..s).map(|c| x[vars[i][c]] as u32).sum::<u32>() > 1) {
                    continue;
                }
                let col = |c: usize| -> Vec<u8> { (0..r).map(|i| x[vars[i][c]]).collect() };
                if (0..s - 1).all(|c| col(c) >= col(c + 1)) {
                    sols.push(x);
                }
            }
            match orbitopal_fixing(&orb, &lo, &up) {
                None => assert!(sols.is_empty(), "declared infeasible but {} solutions exist (lo {lo:?} up {up:?})", sols.len()),
                Some(fixes) => {
                    fixed_total += fixes.len();
                    for x in &sols {
                        for &(j, v) in &fixes {
                            assert_eq!(x[j] as f64, v, "fixing x{j}={v} cuts off a valid matrix (r {r} s {s} lo {lo:?} up {up:?})");
                        }
                    }
                }
            }
        }
        assert!(fixed_total > 100);
    }

    #[test]
    fn no_symmetry_when_costs_differ() {
        let rows = vec![vec![(0, 1.0), (1, 1.0)]];
        let p = MipProblem::from_rows(vec![0.0; 2], vec![1.0; 2], vec![1.0, 2.0], 0.0, 1.0, vec![true; 2], rows, vec![1.0], vec![1.0]);
        assert!(detect(&p, 10.0, 100, u64::MAX).0.is_none());
    }

    #[test]
    fn rejects_color_equal_but_non_symmetric() {
        // 色の細分化では区別できない (正則なグラフ) が、置換が行を写さない例でも誤った生成元を返さない:
        // 返したなら必ず検証を通っている
        let rows = vec![vec![(0, 1.0), (1, 1.0)], vec![(1, 1.0), (2, 1.0)], vec![(2, 1.0), (3, 1.0)], vec![(3, 1.0), (0, 1.0)]];
        let p = MipProblem::from_rows(vec![0.0; 4], vec![1.0; 4], vec![1.0; 4], 0.0, 1.0, vec![true; 4], rows, vec![-inf(); 4], vec![1.0; 4]);
        if let Some(sym) = detect(&p, 10.0, 100, u64::MAX).0 {
            let mut counts = crate::fixhash::HashMap::default();
            for i in 0..p.m {
                let mut r = p.rows[i].clone();
                *counts.entry(row_hash(p.row_lo[i], p.row_up[i], &mut r)).or_insert(0i64) += 1;
            }
            for g in &sym.generators {
                assert!(verify(&p, g, &counts));
            }
        }
    }

    /// `ENOMOTO_MIP_SYMSIGN`: 同点の行 `-2 <= a + b - c - d <= 2` と `-2 <= -e - f + g + h <= 2` (費用は a, b, e, f が 1、c, d, g, h が 2)。
    /// a -> e, b -> f, c -> g, d -> h は行 1 を行 2 の -1 倍に写す対称性。係数をそのまま比べる検出 (向きのそろえだけ) では
    /// 見つからず、同点の行を -1 倍の行で二重にした写しでは見つかる
    #[test]
    fn symsign_tie_rows_map_with_negation() {
        let rows = vec![vec![(0, 1.0), (1, 1.0), (2, -1.0), (3, -1.0)], vec![(4, -1.0), (5, -1.0), (6, 1.0), (7, 1.0)]];
        let p = MipProblem::from_rows(vec![0.0; 8], vec![1.0; 8], vec![1.0, 1.0, 2.0, 2.0, 1.0, 1.0, 2.0, 2.0], 0.0, 1.0, vec![true; 8], rows, vec![-2.0; 2], vec![2.0; 2]);
        let (q0, [_, _, t0]) = detection_copy(&p, false, false);
        assert_eq!(t0, 0);
        let s0 = detect(&q0, 10.0, 100, u64::MAX).0.expect("symmetry");
        assert_ne!(s0.orbit[0], s0.orbit[4]);
        let (q1, [_, _, t1]) = detection_copy(&p, false, true);
        assert_eq!(t1, 2);
        assert_eq!(q1.m, 4);
        let s1 = detect(&q1, 10.0, 100, u64::MAX).0.expect("symmetry");
        assert_eq!(s1.orbit[0], s1.orbit[4]);
        assert_eq!(s1.orbit[2], s1.orbit[6]);
        assert_ne!(s1.orbit[0], s1.orbit[2]);
        // 生成元は元の問題の行を (+1 倍か -1 倍の) 行に写す
        for g in &s1.generators {
            for i in 0..p.m {
                let mut img: Vec<(usize, f64)> = p.rows[i].iter().map(|&(j, a)| (g[j], a)).collect();
                img.sort_by_key(|t| t.0);
                let neg: Vec<(usize, f64)> = img.iter().map(|&(j, a)| (j, -a)).collect();
                assert!(p.rows.iter().any(|r| *r == img || *r == neg));
            }
        }
    }

    /// 右辺 0 の等式 `a + b - c = 0` と `-d - e + f = 0` (費用 a, b, d, e が 1、c, f が 2): 既定の向きのそろえ (`HO3_SYMNORM`) は
    /// -0.0 < 0.0 で両方を反転して向きがそろわないが、[`detection_copy`] はそろえて a -> d を見つける。
    /// 同点の行 `a + b - c - d = 0` (右辺 0) も同点として二重にする
    #[test]
    fn symzero_orients_zero_rhs_equalities() {
        let rows = vec![vec![(0, 1.0), (1, 1.0), (2, -1.0)], vec![(3, -1.0), (4, -1.0), (5, 1.0)]];
        let p = MipProblem::from_rows(vec![0.0; 6], vec![1.0; 6], vec![1.0, 1.0, 2.0, 1.0, 1.0, 2.0], 0.0, 1.0, vec![true; 6], rows, vec![0.0; 2], vec![0.0; 2]);
        let s0 = detect(&p, 10.0, 100, u64::MAX).0.expect("symmetry");
        assert_ne!(s0.orbit[0], s0.orbit[3]);
        let (q, [flipped, _, ties]) = detection_copy(&p, false, false);
        assert_eq!((flipped, ties), (1, 0));
        let s1 = detect(&q, 10.0, 100, u64::MAX).0.expect("symmetry");
        assert_eq!(s1.orbit[0], s1.orbit[3]);
        let rows = vec![vec![(0, 1.0), (1, 1.0), (2, -1.0), (3, -1.0)]];
        let p = MipProblem::from_rows(vec![0.0; 4], vec![1.0; 4], vec![1.0; 4], 0.0, 1.0, vec![true; 4], rows, vec![0.0], vec![0.0]);
        assert_eq!(detection_copy(&p, false, true).0.m, 2);
        assert!(detection_copy(&p, false, true).0.row_lo.iter().all(|v| v.is_sign_positive()));
    }

    /// `ENOMOTO_MIP_SYMSCALE`: `(1/3) a + (1/3) b <= 1/3` と `c + d <= 1`、`2 e + 2 f <= 2` は正の倍率で同じ形
    #[test]
    fn symscale_rows_map_with_positive_factor() {
        let th = 1.0 / 3.0;
        let rows = vec![vec![(0, th), (1, th)], vec![(2, 1.0), (3, 1.0)], vec![(4, 2.0), (5, 2.0)]];
        let p = MipProblem::from_rows(vec![0.0; 6], vec![1.0; 6], vec![1.0; 6], 0.0, 1.0, vec![true; 6], rows, vec![-f64::INFINITY; 3], vec![th, 1.0, 2.0]);
        let s0 = detect(&detection_copy(&p, false, false).0, 10.0, 100, u64::MAX).0.expect("symmetry");
        assert_ne!(s0.orbit[0], s0.orbit[2]);
        let (q, [_, scaled, _]) = detection_copy(&p, true, false);
        assert_eq!(scaled, 2);
        let s1 = detect(&q, 10.0, 100, u64::MAX).0.expect("symmetry");
        assert_eq!(s1.orbit[0], s1.orbit[2]);
        assert_eq!(s1.orbit[0], s1.orbit[4]);
        assert_eq!(snap40(0.1 * 3.0), snap40(0.3));
    }
}

/// `ENOMOTO_MIP_SYM_PPLEX` (analysis/scipsym_20261120/、2026-11-20 に既定にした。`=0` で切る): SCIP 10 の「詰め込み・分割の orbisack への格上げ」
/// (prop_symmetry.c の `componentPackingPartitioningOrbisackUpgrade`・`tryGenerateInvolutions`) と同じ形。
///
/// 生成元の成分 (動かす列を共有するものどうし) ごとに、生成元と、生成元の対合の組から作った新しい対合 (可換なら `p q`、そうでなければ
/// `p q p` と `q p q`、`max_new` 本まで) を集め、そのうち「動かす列が全て 0-1 列の対合で、各 2-巡回 `(i, σ(i))` が共通の
/// 詰め込み・分割の行 (係数が全て 1、右辺 <= 1、0-1 列だけ) に入る」ものが半分以上なら、その成分を対合ごとの 2 列の静的な
/// 詰め込みオービトープ (行は 2-巡回 `(i, σ(i))`、`i < σ(i)`、`i` の昇順) だけで扱う。これは各対合の lex-leader の制約
/// `x >=_lex σ(x)` (列の番号の順) そのもので、全ての対合で同じ順を使うので互いに矛盾しない (辞書式で最大の解が全てを満たす)。
/// SST (`sst_pairs_except`)・lex-leader の行とも同じ順。orbital fixing (分枝の順) とは混ぜないので、成分の生成元は全て `used` にする。
///
/// 戻り値は (オービトープ、使った生成元の番号、[成分の数, 格上げした成分の数, 作った新しい対合の数])。
pub fn packing_orbisacks(p: &MipProblem, sym: &Symmetry, skip: &[bool], orbitope_vars: &[bool], max_new: usize, work_cap: u64) -> (Vec<Orbitope>, Vec<usize>, [usize; 3]) {
    let n = p.n;
    let binary = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0;
    let cand: Vec<usize> = (0..sym.generators.len()).filter(|&k| !skip[k] && !(0..n).any(|j| sym.generators[k][j] != j && orbitope_vars[j])).collect();
    let mut stats = [0usize; 3];
    if cand.is_empty() {
        return (Vec::new(), Vec::new(), stats);
    }
    // 成分 (動かす列の union-find)
    let mut parent: Vec<usize> = (0..n).collect();
    fn find(parent: &mut [usize], mut a: usize) -> usize {
        while parent[a] != a {
            parent[a] = parent[parent[a]];
            a = parent[a];
        }
        a
    }
    for &k in &cand {
        let g = &sym.generators[k];
        let mut first = None;
        for j in 0..n {
            if g[j] != j {
                match first {
                    None => first = Some(j),
                    Some(f) => {
                        let (a, b) = (find(&mut parent, f), find(&mut parent, j));
                        parent[a] = b;
                    }
                }
            }
        }
    }
    let mut comps: std::collections::BTreeMap<usize, Vec<usize>> = std::collections::BTreeMap::new();
    for &k in &cand {
        let g = &sym.generators[k];
        let Some(f) = (0..n).find(|&j| g[j] != j) else { continue };
        let r = find(&mut parent, f);
        comps.entry(r).or_default().push(k);
    }
    stats[0] = comps.len();
    // 列ごとの詰め込み・分割の行 (番号の昇順)
    let mut pack: Vec<Vec<u32>> = vec![Vec::new(); n];
    for i in 0..p.m {
        let r = &p.rows[i];
        if r.len() >= 2 && p.row_up[i] <= 1.0 + 1e-9 && r.iter().all(|&(j, a)| a == 1.0 && binary(j)) {
            for &(j, _) in r {
                pack[j].push(i as u32);
            }
        }
    }
    let share = |a: usize, b: usize| -> bool {
        let (x, y) = (&pack[a], &pack[b]);
        let (mut s, mut t) = (0, 0);
        while s < x.len() && t < y.len() {
            match x[s].cmp(&y[t]) {
                std::cmp::Ordering::Less => s += 1,
                std::cmp::Ordering::Greater => t += 1,
                std::cmp::Ordering::Equal => return true,
            }
        }
        false
    };
    // 対合か (と、2 点だけを動かす互換か)
    let invol = |g: &[usize]| -> (bool, bool) {
        let mut sup = 0usize;
        for j in 0..g.len() {
            if g[g[j]] != j {
                return (false, false);
            }
            if g[j] != j {
                sup += 1;
            }
        }
        (true, sup == 2)
    };
    let mut work = 0u64;
    let mut out: Vec<Orbitope> = Vec::new();
    let mut used: Vec<usize> = Vec::new();
    for (_, gens) in comps {
        let mut perms: Vec<Vec<usize>> = gens.iter().map(|&k| sym.generators[k].clone()).collect();
        // 新しい対合 (SCIP の tryGenerateInvolutions と同じ組み合わせ方)
        let mut known: crate::fixhash::HashSet<Vec<usize>> = perms.iter().cloned().collect();
        let base: Vec<usize> = (0..perms.len()).filter(|&a| invol(&perms[a]) == (true, false)).collect();
        work += (perms.len() * n) as u64;
        let mut nnew = 0usize;
        'pairs: for (ia, &a) in base.iter().enumerate() {
            for &b in &base[ia + 1..] {
                if nnew >= max_new || work > work_cap {
                    break 'pairs;
                }
                let (pa, pb) = (&perms[a], &perms[b]);
                let commute = (0..n).all(|j| pa[pb[j]] == pb[pa[j]]);
                work += 2 * n as u64;
                let cands: Vec<Vec<usize>> = if commute {
                    vec![(0..n).map(|j| pa[pb[j]]).collect()]
                } else {
                    vec![(0..n).map(|j| pa[pb[pa[j]]]).collect(), (0..n).map(|j| pb[pa[pb[j]]]).collect()]
                };
                for c in cands {
                    work += n as u64;
                    if nnew < max_new && !(0..n).all(|j| c[j] == j) && known.insert(c.clone()) {
                        perms.push(c);
                        nnew += 1;
                    }
                }
            }
        }
        stats[2] += nnew;
        // 格上げできる対合
        let mut ok: Vec<(Vec<(usize, usize)>, usize)> = Vec::new();
        for (t, g) in perms.iter().enumerate() {
            work += n as u64;
            if invol(g).0 {
                let cyc: Vec<(usize, usize)> = (0..n).filter(|&j| g[j] > j).map(|j| (j, g[j])).collect();
                if !cyc.is_empty() && cyc.iter().all(|&(i, j)| binary(i) && binary(j) && share(i, j)) {
                    ok.push((cyc, t));
                }
            }
        }
        if ok.is_empty() || 2 * ok.len() < perms.len() {
            continue;
        }
        stats[1] += 1;
        used.extend(gens.iter().copied());
        for (cyc, t) in ok {
            let k = cyc.len();
            out.push(Orbitope {
                vars: cyc.iter().map(|&(i, j)| vec![i, j]).collect(),
                packing: true,
                row_packing: vec![true; k],
                swaps: vec![(0, 1, std::sync::Arc::new(perms[t].clone()))],
                local: false,
                static_pp: true,
                hidden: Default::default(),
            });
        }
    }
    (out, used, stats)
}
