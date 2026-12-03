//! メモリの見張り (`ENOMOTO_MIP_MEMGUARD`、既定オン、2026-11-30、`0` か `off` で使わない。analysis/hang_20261129 の 8 節)。
//!
//! 問題の写し 1 つの大きさの見積り `s` ([`est_copy`]) と機械のメモリの上限 `L` ([`limit`]) から、同時に持てる写しの数
//! `k = floor((L − 主の今の使用量) / s)` を求め、写しを作る並列 (木の従のスレッド・並列の強分枝・サブ MIP・背景のカット・解発見・
//! 同時実行の内点法など) が同時に持つ写しの数の合計を `k` までに抑える ([`acquire`])。`k` が 0 なら主だけで解く。新しい閾値は置かない
//! (`L` と `s` だけで決まる)。写しが後で育つ分は、育った大きさ `s` で数えることで受ける。
//!
//! どの並列から減らすか ([`Prio`]): 効き目の小さいもの (背景のカット・同時実行の内点法・解発見・FJ の写し) から減らし、木の従のスレッドを
//! 最後に残す。木の従のスレッドをまだ起こしていない間は、起こす予定の本数 ([`begin`] の `tree`) を木の従のスレッドのために取っておき、
//! それより低い優先度の写しはその残りだけを使う。
//!
//! neos-3402454-bohle (288 万行・2904 列・非零 890 万) の 4 スレッドでは、同時実行の内点法の拡大系・FJ・背景のカット・RENS・別スレッドの
//! サブ MIP・並列の強分枝・木の従のスレッドの写しが重なって約 14 GB の上限を越え、OOM で殺されていた。
//!
//! 写しを持てなかった回数は種類ごとに数え、[`summary`] で出す (`ENOMOTO_MIP_LOG`)。`ENOMOTO_MIP_MEMGUARD_LOG` で 1 回ごとに出す。
//!
//! 試作 `ENOMOTO_MIP_MEMGUARD_PRE` (既定オフ、2026-12-03、analysis/reg4t_20261202 §7。square47 の 4 スレッドで根の LP の同時実行の写しを持てず、
//! 根の LP が 600 秒で終わらなかった件):
//! - `s`: 外側の求解の前処理の後で、写し 1 つの見積り `s` を前処理の後の問題の大きさで置き直す ([`set_copy`])。[`begin`] は前処理の前に
//!   呼ばれるので、`s` は元の問題の大きさ (square47: 行 61591・非零 2733 万で 8.10 GB) のままだったが、写しを作る並列はどれも前処理の後の
//!   問題 (同じく行 2294・非零 847 万で 2.90 GB) を写す。木の従のスレッドのために取っておく分 (起こす予定の本数 × `s`) が 3 × 8.10 GB と
//!   上限 14.34 GB を越え、優先度の低い写しはすべて持てなかった。
//! - `r`: 根の LP の同時実行の写し ([`Kind::Race`]) には、木の従のスレッドのために取っておく分を当てない。同時実行の写しは根の LP を
//!   解き終えたところで返し、木の従のスレッドは根の後に起こすので、同じ時に持たれない。今の空き (上限 − 主の使用量 − 持たれている写し) は
//!   今までどおり見るので、本当に足りない台では持たない。

use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex, OnceLock};

/// 試作 `ENOMOTO_MIP_MEMGUARD_PRE` (既定オフ) の文字 `c` を含むか
fn pre_has(c: char) -> bool {
    static V: OnceLock<String> = OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_MEMGUARD_PRE").unwrap_or("").to_string()).contains(c)
}

/// 見張りを使うか
pub fn on() -> bool {
    static V: OnceLock<bool> = OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_MEMGUARD", "1").is_some())
}

/// 写しの種類 (数え分け)
#[derive(Clone, Copy, Debug)]
pub enum Kind {
    /// 木の探索の従のスレッド
    TreeWorker = 0,
    /// 並列の強分枝の作業のスレッド (LP の写し)
    Sb = 1,
    /// サブ MIP (同じスレッドで解く RENS など)
    SubMip = 2,
    /// 別スレッドで解くサブ MIP
    SubMipThread = 3,
    /// 木の写しを別スレッドで解く仕事 (解発見・背景のカット・手伝い)
    Worker = 4,
    /// Feasibility Jump 用の問題の写し
    Fj = 5,
    /// 内点法 (KKT 系)
    Ipm = 6,
    /// 同時実行 (二段解法と内点法 + クロスオーバー) の内点法側
    Race = 7,
}

const NK: usize = 8;
const NAMES: [&str; NK] = ["tree worker", "strong branching", "sub-MIP", "sub-MIP thread", "worker", "FJ", "IPM", "race"];

/// 減らす順の優先度 (大きいほど先に減らす)
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Prio {
    /// 木の従のスレッド (最後に残す)
    Tree = 0,
    /// 並列の強分枝・サブ MIP
    Mid = 1,
    /// 背景のカット・解発見・手伝い・同時実行の内点法・FJ の写し・ヒューリスティクスの内点法
    Low = 2,
}

fn prio_of(k: Kind) -> Prio {
    match k {
        Kind::TreeWorker => Prio::Tree,
        Kind::Sb | Kind::SubMip | Kind::SubMipThread => Prio::Mid,
        Kind::Worker | Kind::Fj | Kind::Ipm | Kind::Race => Prio::Low,
    }
}

static SKIPS: [AtomicU64; NK] = [const { AtomicU64::new(0) }; NK];

/// 外側の求解 1 つの写しの勘定
struct State {
    /// 写し 1 つの見積り (バイト)
    s: u64,
    /// 始めたときの主の使用量 (バイト)
    base: u64,
    /// 木の従のスレッドのために取っておく写しの数 (起こす前)
    tree_reserve: usize,
    /// 今持たれている写しの大きさの合計 (バイト。この勘定の [`Token`] が返す)
    held: Arc<AtomicU64>,
}

static STATE: Mutex<Option<State>> = Mutex::new(None);

// ---- 上限と使用量の読み方 ----

enum Cg {
    V2(Vec<String>),
    V1(Vec<String>),
    None,
}

fn cgroup() -> &'static Cg {
    static C: OnceLock<Cg> = OnceLock::new();
    C.get_or_init(|| {
        let Ok(s) = std::fs::read_to_string("/proc/self/cgroup") else { return Cg::None };
        let chain = |base: &str, path: &str, probe: &str| -> Vec<String> {
            let mut out = Vec::new();
            let mut p = path.trim_end_matches('/').to_string();
            loop {
                let d = format!("{base}{p}");
                if std::path::Path::new(&format!("{d}/{probe}")).exists() {
                    out.push(d);
                }
                if p.is_empty() || p == "/" {
                    break;
                }
                match p.rfind('/') {
                    Some(i) => p.truncate(i),
                    None => break,
                }
            }
            out
        };
        // v1 の memory の行 (`4:memory:/path`) を先に見る (v1 と v2 が混ざった機械では v2 の `0::/` に中身がない)
        for l in s.lines() {
            let mut it = l.splitn(3, ':');
            let (_, ctl, path) = (it.next(), it.next().unwrap_or(""), it.next().unwrap_or(""));
            if ctl.split(',').any(|c| c == "memory") {
                let c = chain("/sys/fs/cgroup/memory", path, "memory.limit_in_bytes");
                if !c.is_empty() {
                    return Cg::V1(c);
                }
            }
        }
        for l in s.lines() {
            if let Some(path) = l.strip_prefix("0::") {
                let c = chain("/sys/fs/cgroup", path, "memory.max");
                if !c.is_empty() {
                    return Cg::V2(c);
                }
            }
        }
        Cg::None
    })
}

fn read_u64(f: &str) -> Option<u64> {
    std::fs::read_to_string(f).ok()?.trim().parse().ok()
}

fn stat_field(f: &str, key: &str) -> Option<u64> {
    let s = std::fs::read_to_string(f).ok()?;
    s.lines().find_map(|l| {
        let mut it = l.split_whitespace();
        (it.next() == Some(key)).then(|| it.next().and_then(|v| v.parse().ok())).flatten()
    })
}

/// メモリの上限 `L` (バイト): cgroup の上限 (階層の最小) と `MemTotal` の小さい方。読めなければ `None`
pub fn limit() -> Option<u64> {
    static L: OnceLock<Option<u64>> = OnceLock::new();
    *L.get_or_init(|| {
        // 試験用 `ENOMOTO_T_MIP_MEMGUARD_LIMIT` (バイト): 上限をこの値にする (fuzz で写しを作らない道を通すため)
        if let Some(v) = env_str!("ENOMOTO_T_MIP_MEMGUARD_LIMIT").and_then(|v| v.parse::<u64>().ok()) {
            return Some(v);
        }
        let cg = match cgroup() {
            Cg::V2(c) => c.iter().filter_map(|d| read_u64(&format!("{d}/memory.max"))).min(),
            Cg::V1(c) => c.iter().filter_map(|d| read_u64(&format!("{d}/memory.limit_in_bytes"))).filter(|&v| v < (1u64 << 60)).min(),
            Cg::None => None,
        };
        let total = stat_field("/proc/meminfo", "MemTotal:").map(|k| k * 1024);
        match (cg, total) {
            (Some(a), Some(b)) => Some(a.min(b)),
            (a, b) => a.or(b),
        }
    })
}

/// 今の使用量 (バイト): cgroup の無名ページ (ページキャッシュは返せるので数えない) とこのプロセスの RSS の大きい方
pub fn current() -> Option<u64> {
    let cg = match cgroup() {
        Cg::V2(c) => c.first().and_then(|d| stat_field(&format!("{d}/memory.stat"), "anon")),
        Cg::V1(c) => c.first().and_then(|d| stat_field(&format!("{d}/memory.stat"), "total_rss")),
        Cg::None => None,
    };
    let rss = std::fs::read_to_string("/proc/self/statm").ok().and_then(|s| s.split_whitespace().nth(1)?.parse::<u64>().ok()).map(|p| p * 4096);
    match (cg, rss) {
        (Some(a), Some(b)) => Some(a.max(b)),
        (a, b) => a.or(b),
    }
}

// ---- 見積り ----

/// 問題 (行 `m`・列 `n`・非零 `nnz`) を解く写し 1 つ (問題の行列・前処理の写し・LP・カットのプール・ノード・作業領域) の大きさの
/// 見積り `s` (バイト) = 非零 270 + 行・列 1700 + 450 MB。24 問 (行 100〜290 万・非零 20 万〜900 万) の 1 スレッドの求解 (120 秒) で、
/// 読み込みの後から最大までの RSS の増え方を最小二乗で当てはめた値 (非零 214・行と列 1348・定数 0.36 GB) の 1.25 倍
/// (analysis/hang_20261129 の 8 節)。行・列ごとの分が大きいのは、行・列ごとの並び (行と列の両方の向き・前処理・LP・定義域・擬費用など) の
/// 頭と小さな確保が多いため
pub fn est_copy(m: usize, n: usize, nnz: usize) -> u64 {
    let (m, n, nnz) = (m as u64, n as u64, nnz as u64);
    270 * nnz + 1700 * (m + n) + 450_000_000
}

/// LP の写し 1 つの大きさの見積り (バイト): 行と列の並び (非零 1 つ 16 バイト × 2)、標準形の行と列 (同じく × 2)、行・列ごとの
/// 境界・値・基底・並びの頭 (80 バイト)
pub fn est_lp(m: usize, n: usize, nnz: usize) -> u64 {
    64 * nnz as u64 + 80 * (m + n) as u64
}

/// 内点法の KKT 系 (拡大系の次元 `m + n`、非零 `nnz + m + n`) を組み立てて並べ替え・分解する分の見積り (バイト)。非零 1 つあたり、
/// 組み立ての位置 (16 バイト)・値 (8 バイト)・記号の形・並べ替え (AMD・METIS) の作業領域・因子を合わせて 450 バイト
/// (bohle の拡大系 (次元 288 万、非零 1180 万) の組み立てで RSS が約 5 GB 増えた)
pub fn est_ipm(m: usize, n: usize, nnz: usize) -> u64 {
    450 * (nnz + m + n) as u64
}

// ---- 勘定 ----

/// 外側の求解を始める (前処理の前): 写し 1 つの見積りと、木の従のスレッドの予定の本数 `tree` を置く。入れ子の求解では呼ばない
pub fn begin(m: usize, n: usize, nnz: usize, tree: usize) {
    if !on() {
        return;
    }
    let s = est_copy(m, n, nnz);
    let base = current().unwrap_or(0);
    *STATE.lock().unwrap_or_else(|e| e.into_inner()) = Some(State { s, base, tree_reserve: tree, held: Arc::new(AtomicU64::new(0)) });
}

/// 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `s`: 外側の求解の前処理の後の問題 (行 `m`・列 `n`・非零 `nnz`) で、写し 1 つの見積りを置き直す
/// (勘定がない・`s` でないなら何もしない)
pub fn set_copy(m: usize, n: usize, nnz: usize) {
    if !on() || !pre_has('s') {
        return;
    }
    if let Some(st) = STATE.lock().unwrap_or_else(|e| e.into_inner()).as_mut() {
        let s = est_copy(m, n, nnz);
        if env_str!("ENOMOTO_MIP_MEMGUARD_LOG").is_some() {
            eprintln!("MEMGUARD: copy size s {:.2} GB -> {:.2} GB (presolved: rows {m}, columns {n}, nonzeros {nnz})", st.s as f64 / 1e9, s as f64 / 1e9);
        }
        st.s = s;
    }
}

/// 外側の求解を終える
pub fn end() {
    *STATE.lock().unwrap_or_else(|e| e.into_inner()) = None;
}

/// 木の従のスレッドを起こした (取っておいた分をやめる)
pub fn tree_started() {
    if let Some(st) = STATE.lock().unwrap_or_else(|e| e.into_inner()).as_mut() {
        st.tree_reserve = 0;
    }
}

/// 持った写し (落とすと、持った勘定に大きさを返す)
#[derive(Debug)]
pub struct Token(u64, Option<Arc<AtomicU64>>);

impl Drop for Token {
    fn drop(&mut self) {
        if let Some(h) = &self.1 {
            h.fetch_sub(self.0, Ordering::AcqRel);
        }
    }
}

/// 今持てる写しの大きさ (バイト): `(L − 主の今の使用量) − 持たれている大きさ − 取っておく分`。写し 1 つの大きさ `s` で割れば
/// `k − 持たれている数 − 取っておく数`。勘定がない (見張りなし・外側の求解で始めていない・読めない) なら `None` (制限なし)
fn free_bytes(kind: Kind) -> Option<(u64, u64, Arc<AtomicU64>)> {
    let prio = prio_of(kind);
    let g = STATE.lock().unwrap_or_else(|e| e.into_inner());
    let st = g.as_ref()?;
    let (lim, cur) = (limit()?, current()?);
    let held = st.held.load(Ordering::Acquire);
    // 主の今の使用量: 全体の使用量から、持たれている写しを育った大きさで引いたもの (始めたときより小さくはしない)
    let main = cur.saturating_sub(held).max(st.base);
    // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `r`: 根の LP の同時実行の写しは木の従のスレッドと同じ時に持たれないので、取っておく分を当てない
    let race_free = matches!(kind, Kind::Race) && pre_has('r');
    let reserve = if prio > Prio::Tree && !race_free { st.tree_reserve as u64 * st.s } else { 0 };
    Some((lim.saturating_sub(main).saturating_sub(held).saturating_sub(reserve), st.s, st.held.clone()))
}

/// 大きさ `bytes` の写しを 1 つ持つ (持てなければ `None`、数える)。勘定がなければ常に持てる
pub fn acquire(kind: Kind, bytes: u64) -> Option<Token> {
    acquire_n(kind, bytes, 1).pop()
}

/// 大きさ `bytes` の写しを `n` 個まで持つ (持てた分を返す。持てなかった分は数える)。勘定がなければ `n` 個
pub fn acquire_n(kind: Kind, bytes: u64, n: usize) -> Vec<Token> {
    if !on() || n == 0 {
        return (0..n).map(|_| Token(0, None)).collect();
    }
    let Some((free, s, held)) = free_bytes(kind) else { return (0..n).map(|_| Token(0, None)).collect() };
    let u = bytes.max(1);
    let t = ((free / u) as usize).min(n);
    if t > 0 {
        held.fetch_add(t as u64 * u, Ordering::AcqRel);
    }
    if t < n {
        DENIED.with(|d| d.set(true));
        SKIPS[kind as usize].fetch_add((n - t) as u64, Ordering::Relaxed);
        if env_str!("ENOMOTO_MIP_MEMGUARD_LOG").is_some() {
            eprintln!(
                "MEMGUARD: {t} of {n} {} copies ({:.2} GB each; free {:.2} GB, copy size s {:.2} GB, in use {:.2} GB, limit {:.2} GB)",
                NAMES[kind as usize],
                u as f64 / 1e9,
                free as f64 / 1e9,
                s as f64 / 1e9,
                current().unwrap_or(0) as f64 / 1e9,
                limit().unwrap_or(0) as f64 / 1e9
            );
        }
    }
    (0..t).map(|_| Token(u, Some(held.clone()))).collect()
}

thread_local! {
    /// このスレッドで直前に写しを持てなかったか ([`take_denied`])
    static DENIED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// このスレッドで、前に読んでから写しを持てなかったことがあったか (読むと消す)。持てるまで繰り返す呼び手 (ALNS など) が、
/// 持てなかったときに止めるのに使う
pub fn take_denied() -> bool {
    DENIED.with(|d| d.replace(false))
}

/// 持てなかった回数を 1 行で出す (1 回もなければ出さない)
pub fn summary() {
    let s: Vec<u64> = (0..NK).map(|k| SKIPS[k].load(Ordering::Relaxed)).collect();
    if s.iter().all(|&v| v == 0) {
        return;
    }
    let parts: Vec<String> = (0..NK).filter(|&k| s[k] > 0).map(|k| format!("{} {}", NAMES[k], s[k])).collect();
    eprintln!("MIP: memory guard: copies not made: {} (limit {:.2} GB)", parts.join(", "), limit().map_or(f64::NAN, |v| v as f64 / 1e9));
}
