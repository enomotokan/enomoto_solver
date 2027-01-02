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
//! `ENOMOTO_MIP_MEMGUARD_PRE` (既定 `mk`。2026-12-06 に `m`・`k` を既定にした (利用者の承認)。`=0`・`off` で文字なし。ほかの文字は既定オフの試作。2026-12-03、analysis/reg4t_20261202 §7。square47 の 4 スレッドで根の LP の同時実行の写しを持てず、
//! 根の LP が 600 秒で終わらなかった件):
//! - `s`: 外側の求解の前処理の後で、写し 1 つの見積り `s` を前処理の後の問題の大きさで置き直す ([`set_copy`])。[`begin`] は前処理の前に
//!   呼ばれるので、`s` は元の問題の大きさ (square47: 行 61591・非零 2733 万で 8.10 GB) のままだったが、写しを作る並列はどれも前処理の後の
//!   問題 (同じく行 2294・非零 847 万で 2.90 GB) を写す。木の従のスレッドのために取っておく分 (起こす予定の本数 × `s`) が 3 × 8.10 GB と
//!   上限 14.34 GB を越え、優先度の低い写しはすべて持てなかった。
//! - `a`: 根の LP の同時実行の内点法側の写しの見積りを、中身から積み上げる: KKT 系 ([`est_ipm`]) に、内点法側が持つ問題の写しと
//!   クロスオーバーの分 ([`est_lp`]) と、同じ間に主の根の LP (二段解法) の LU・作業の配列が育つ分 ([`est_lp`]) を足す
//!   ([`race_bytes`])。今までは KKT 系だけを数えていた。
//! - `b`: 実測の確かめ。同時実行の内点法側 ([`factor_check_scope`] の中) で KKT 系の記号分解が済んだ後、数値分解の前に今の使用量を読み、
//!   今の使用量 + 因子の大きさ (記号分解で決まる因子の非零 × (値 8 + 行の番号 8 バイト)) が上限を越えるなら、内点法をやめて
//!   二段解法だけで続ける ([`factor_room`])。
//! - `c`: 木の従のスレッドのために、外側の求解の始めにまとめて取っておかない。従のスレッドを起こす時点 (根の LP が終わり、同時実行の
//!   写しを返した後) で、そのときの今の使用量と `s` の見積りから起こせる本数を決める (木の従のスレッドの [`acquire_n`] がそのまま
//!   それをする)。
//! - `x`: 根の LP の同時実行の写し ([`Kind::Race`]) にだけ、木の従のスレッドの取り置きを当てない。その代わり、同時実行の内点法側では
//!   `b` の実測の確かめ (数値分解の前) とクロスオーバーの前の確かめ ([`room_for_lp`]) を必ず通し、越えるなら内点法をやめて二段解法だけで続ける。
//!   (`b` なしで取り置きだけを外した前の `r` は、neos-3402454-bohle の 4 スレッドで OOM になった。`c` (取り置きを始めに取らない) も
//!   bohle の 4 スレッドで OOM になった。§7)
//! - `y`: 同時実行の内点法側の各段の前に実測の確かめ ([`room_for`]) を置く: 縮めた問題を作る前・内点法に入る前・KKT 系を組み立てる前・
//!   並べ替えの前 (と `b` の数値分解の前・クロスオーバーの前)。段の大きさはその段で作るデータの構造のバイト数だけで出す
//!   (倍率は置かない)。今の使用量 + 段の大きさが上限を越えるならやめ、二段解法だけで続ける。また、待つのをやめた並べ替えが
//!   まだ回っている間は、同時実行の内点法側の写しを持たない (`ENOMOTO_IPM_ORDER_BUSY` と同じ判定を写しを持つ前にも見る)。
//!   bohle の 4 スレッドの実測 (§7): 同時実行の内点法側は記号分解の前までに約 8.5 GB 育ち、止めた並べ替えは別スレッドで回り続けて
//!   領域を返さなかった
//! - `q` (2026-12-04、親 HEAD5 の依頼、reg4t §9): 根の LP の同時実行の写しを持てなかったとき、二段解法だけで解くのでなく、1 スレッドと
//!   同じ順 (`ENOMOTO_MIP_G5SEQ`: 二段解法を反復の上限まで回し、結論が出なければ同じスレッドで内点法 + クロスオーバー) に落とす
//!   ([`seq_fallback`])。内点法は二段解法を止めてから始めるので写しは持たず、見積りの勘定 ([`acquire`]) の代わりに、内点法に入る前と
//!   各段の前に `y` と同じ実測の確かめ ([`room_for`]・[`factor_room`]・[`room_for_lp`]) を通す。越えるなら内点法をやめて二段解法を続ける。
//! - `m` (既定、2026-12-05、親 HEAD5 の依頼、nosol 候補 3、analysis/memest_20261205): 写し 1 つの見積りを実測に合わせる。外側の求解の
//!   前処理の後 ([`set_copy`]、主のスレッドから呼ばれたときだけ) で、主が始めから実際に育った分 (今の使用量 − 始めたときの使用量) を
//!   写し 1 つの大きさ `s` とする (前処理の後の問題の [`est_lp`] から [`est_copy`] の間に収める)。その `s` と式 [`est_copy`] の比を、
//!   それ以後の写しの見積り ([`est_copy`]: FJ・木の従のスレッド・サブ MIP・解発見など) すべてに掛ける。木の従のスレッドの取り置きも
//!   この `s` で数える (`s` の文字の置き直しを含む)。式 [`est_copy`] は 1 スレッドの求解全体の育ち (前処理の作業・元の問題を含む) に
//!   当てはめたもので、写しには大きすぎた (square47 の FJ の写し: 見積り 2.90 GB、実際 1.2 GB。supportcase19: 4.06 GB、実際 1.2 GB)。
//!   主は前処理の後も根の LP などで育つので、写しを 1 つも持っていない間の [`acquire`] のたびに測り直し、大きくなっていれば `s` と比を
//!   上げる (下げない)。写しを持っている間は、主の分と写しの分を分けられないので測らない。
//! - `k` (既定、`m` と使う): 根の LP の同時実行・内点法の写し ([`Kind::Race`]・[`Kind::Ipm`]) の取り置きは、`m` で測り直す前の `s` (式の値) で
//!   数える。`m` だけでは取り置きが小さくなって同時実行の写しを持てるようになり、kasavu・temuka・square41 の 4 スレッドで根の LP が
//!   遅くなった (§8 の sabxy と同じ形)。
//!   新しい閾値・倍率は置かない (比は求解ごとの実測で決まる)。

use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex, OnceLock};

/// `ENOMOTO_MIP_MEMGUARD_PRE` (既定 `mk`、2026-12-06 から。`=0`・`off` で文字なし = 前の既定) の文字 `c` を含むか
fn pre_has(c: char) -> bool {
    static V: OnceLock<String> = OnceLock::new();
    V.get_or_init(|| env_def!("ENOMOTO_MIP_MEMGUARD_PRE", "mk").unwrap_or("").to_string()).contains(c)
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
    /// [`begin`] を呼んだスレッド (主)。`m` の実測はこのスレッドからの [`set_copy`] だけで行う (FJ の写しの前処理などは別のスレッドで同じ道を通る)
    main_thread: std::thread::ThreadId,
    /// 試作 `m`: 前処理の後の問題での式 [`est_copy`] の値 (`s` の上限。0 なら `m` の実測はまだ)
    f: u64,
    /// 試作 `m`: `s` の下限 (前処理の後の問題の [`est_lp`])
    lo: u64,
    /// 試作 `k`: `m` で測り直す前の `s` (式の値。同時実行・内点法の写しの取り置きはこれで数える)
    s_formula: u64,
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
    let b = est_copy_formula(m, n, nnz);
    // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `m`: 外側の求解で測った比 (実測の `s` / 式の `s`、1 以下) を掛ける
    let r = f64::from_bits(COPY_SCALE.load(Ordering::Relaxed));
    if r < 1.0 {
        (b as f64 * r) as u64
    } else {
        b
    }
}

/// [`est_copy`] の式そのもの (`m` の比を掛ける前)
fn est_copy_formula(m: usize, n: usize, nnz: usize) -> u64 {
    let (m, n, nnz) = (m as u64, n as u64, nnz as u64);
    270 * nnz + 1700 * (m + n) + 450_000_000
}

/// 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `m`: [`est_copy`] に掛ける比 (f64 のビット。既定 1.0 = 掛けない)。[`begin`]・[`end`] で 1.0 に戻す
static COPY_SCALE: AtomicU64 = AtomicU64::new(0x3FF0_0000_0000_0000);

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

/// 根の LP の同時実行の内点法側を持つ大きさの見積り (バイト)。既定は KKT 系だけ ([`est_ipm`])。試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `a` では、
/// 内点法側が持つ問題の写しとクロスオーバーの分 ([`est_lp`]) と、同じ間に主の根の LP が育つ分 ([`est_lp`]) を足す
pub fn race_bytes(m: usize, n: usize, nnz: usize) -> u64 {
    let k = est_ipm(m, n, nnz);
    if on() && pre_has('a') {
        k + 2 * est_lp(m, n, nnz)
    } else {
        k
    }
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `b`: このスレッドで内点法の数値分解の前に実測の確かめをするか ([`factor_check_scope`])
    static FACTOR_CHECK: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `b`: `f` の間、このスレッドの内点法の数値分解の前に実測の確かめ ([`factor_room`]) をする
/// (`b` でなければそのまま `f` を呼ぶ)
pub fn factor_check_scope<R>(f: impl FnOnce() -> R) -> R {
    if !(on() && (pre_has('b') || pre_has('x') || pre_has('y') || pre_has('q'))) {
        return f();
    }
    let prev = FACTOR_CHECK.with(|c| c.replace(true));
    let r = f();
    FACTOR_CHECK.with(|c| c.set(prev));
    r
}

/// 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `b`: 因子の非零 `nnz_l` の数値分解をする余地があるか。今の使用量 + 因子の大きさ (非零 × (値 8 +
/// 行の番号 8 バイト)) が上限以下なら真。[`factor_check_scope`] の外・読めないときは常に真。持てなかったら同時実行の写しとして数える
pub fn factor_room(nnz_l: usize) -> bool {
    if !FACTOR_CHECK.with(|c| c.get()) {
        return true;
    }
    let (Some(lim), Some(cur)) = (limit(), current()) else { return true };
    let need = 16 * nnz_l as u64;
    let ok = cur.saturating_add(need) <= lim;
    if !ok {
        SKIPS[Kind::Race as usize].fetch_add(1, Ordering::Relaxed);
        if env_str!("ENOMOTO_MIP_MEMGUARD_LOG").is_some() {
            eprintln!("MEMGUARD: race IPM factorization skipped (factor {:.2} GB, in use {:.2} GB, limit {:.2} GB)", need as f64 / 1e9, cur as f64 / 1e9, lim as f64 / 1e9);
        }
    }
    ok
}

/// 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `b`・`x`: 同時実行の内点法側で、クロスオーバー (LP の写し 1 つ分、[`est_lp`]) を始める余地があるか。
/// 今の使用量 + 見積りが上限以下なら真。[`factor_check_scope`] の外・読めないときは常に真
pub fn room_for_lp(m: usize, n: usize, nnz: usize) -> bool {
    if !FACTOR_CHECK.with(|c| c.get()) {
        return true;
    }
    let (Some(lim), Some(cur)) = (limit(), current()) else { return true };
    let need = est_lp(m, n, nnz);
    let ok = cur.saturating_add(need) <= lim;
    if !ok {
        SKIPS[Kind::Race as usize].fetch_add(1, Ordering::Relaxed);
        if env_str!("ENOMOTO_MIP_MEMGUARD_LOG").is_some() {
            eprintln!("MEMGUARD: race crossover skipped (LP copy {:.2} GB, in use {:.2} GB, limit {:.2} GB)", need as f64 / 1e9, cur as f64 / 1e9, lim as f64 / 1e9);
        }
    }
    ok
}

/// 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `y`: 同時実行の内点法側 ([`factor_check_scope`] の中) で、段 `tag` (作るデータの構造の大きさ
/// `bytes` バイト) を始める余地があるか。今の使用量 + `bytes` が上限以下なら真。`y`・`q` でない・範囲の外・読めないときは常に真
/// (`q` では順に落とした内点法 ([`seq_fallback`]) の各段にも使う)
pub fn room_for(tag: &str, bytes: u64) -> bool {
    if !(pre_has('y') || pre_has('q')) || !FACTOR_CHECK.with(|c| c.get()) {
        return true;
    }
    let (Some(lim), Some(cur)) = (limit(), current()) else { return true };
    let ok = cur.saturating_add(bytes) <= lim;
    if !ok {
        SKIPS[Kind::Race as usize].fetch_add(1, Ordering::Relaxed);
        if env_str!("ENOMOTO_MIP_MEMGUARD_LOG").is_some() {
            eprintln!("MEMGUARD: race IPM stopped before {tag} ({:.2} GB, in use {:.2} GB, limit {:.2} GB)", bytes as f64 / 1e9, cur as f64 / 1e9, lim as f64 / 1e9);
        }
    }
    ok
}

/// 今の使用量 + `bytes` が上限以下か。答えが同じ 2 つの計算の仕方 (速いが多く使う・遅いが少ない) を選ぶためだけに使う
/// (どちらでも道筋は変わらない)。見張りが切・読めないときは真
pub fn fits(bytes: u64) -> bool {
    if !on() {
        return true;
    }
    let (Some(lim), Some(cur)) = (limit(), current()) else { return true };
    let ok = cur.saturating_add(bytes) <= lim;
    trace(&format!("fits {:.2} GB: {ok} (in use {:.2} GB, limit {:.2} GB)", bytes as f64 / 1e9, cur as f64 / 1e9, lim as f64 / 1e9));
    ok
}

/// 今から使える大きさ (バイト): 上限 ([`limit`]、cgroup も見る) − 今の使用量 ([`current`]) と、機械全体の空き (`MemAvailable`、ほかのプロセスの
/// 分も引かれている) の小さい方。見張りが切・読めないときは `None`
pub fn free_now() -> Option<u64> {
    if !on() {
        return None;
    }
    let own = limit()?.saturating_sub(current()?);
    Some(stat_field("/proc/meminfo", "MemAvailable:").map_or(own, |k| own.min(k * 1024)))
}

/// 試作 `ENOMOTO_IPM_FACTOR_FIT` (既定オフ、analysis/lpcap_20270102): 内点法の因子の大きさの上限を、固定の個数
/// ([`crate::params::interior_point::MAX_FACTOR_NNZ`]) でなく空きメモリで決めるか
pub fn factor_fit() -> bool {
    env_def!("ENOMOTO_IPM_FACTOR_FIT", "0").is_some_and(|v| v == "1")
}

/// 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `y`: 同時実行の内点法側の写しを持つ前に、待つのをやめた並べ替えがまだ回っているか
/// ([`crate::interior_point::kkt::ordering_abandoned`])。回っていれば持たない
pub fn race_blocked() -> bool {
    on() && pre_has('y') && crate::interior_point::kkt::ordering_abandoned()
}

/// 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `q`: 根の LP の同時実行の写しを持てなかったとき、1 スレッドと同じ順 (二段解法 → 内点法 +
/// クロスオーバー) に落とすか
pub fn seq_fallback() -> bool {
    on() && pre_has('q')
}

/// 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `q`: 待つのをやめた並べ替えがまだ回っているか (回っていれば順に落とした内点法にも入らない)
pub fn ordering_busy() -> bool {
    crate::interior_point::kkt::ordering_abandoned()
}

// ---- 診断 `ENOMOTO_MIP_MEMGUARD_TRACE` (既定では出さない、動きは変えない) ----

fn trace_on() -> bool {
    static V: OnceLock<bool> = OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_MEMGUARD_TRACE").is_some())
}

fn trace_t0() -> std::time::Instant {
    static T: OnceLock<std::time::Instant> = OnceLock::new();
    *T.get_or_init(std::time::Instant::now)
}

/// 診断 `ENOMOTO_MIP_MEMGUARD_TRACE`: 段の印 `tag` を、経過秒・今の使用量・スレッドの名とともに出す (reg4t §7、bohle の race の育ちの実測)
pub fn trace(tag: &str) {
    if !trace_on() {
        return;
    }
    let th = std::thread::current();
    eprintln!("MEMTRACE {:.2}s {:.3} GB [{}] {tag}", trace_t0().elapsed().as_secs_f64(), current().unwrap_or(0) as f64 / 1e9, th.name().unwrap_or("?"));
}

/// 診断 `ENOMOTO_MIP_MEMGUARD_TRACE`: 0.5 秒ごとに今の使用量を出すスレッドを 1 本起こす (1 回だけ)
fn trace_sampler() {
    static STARTED: OnceLock<()> = OnceLock::new();
    if !trace_on() || STARTED.set(()).is_err() {
        return;
    }
    let _ = trace_t0();
    let _ = std::thread::Builder::new().name("enomoto-memtrace".into()).spawn(|| loop {
        eprintln!("MEMTRACE {:.2}s {:.3} GB [sample]", trace_t0().elapsed().as_secs_f64(), current().unwrap_or(0) as f64 / 1e9);
        std::thread::sleep(std::time::Duration::from_millis(500));
    });
}

/// 返却済みの領域を OS に返す (glibc の `malloc_trim`。ほかの環境では何もしない)。`ENOMOTO_MIP_TRIM=0` で切る。
/// 4KB 以上の確保は glibc が持ち、スレッドごとの置き場 (64 MB の塊) の途中の空きは、返却しても OS に戻らない。splice1k1 の 4T では木の段の
/// 最大 RSS 4.8 GB のうち 1.1〜1.5 GB がこの空きだった (1 回 0.05〜0.28 秒。analysis/memtree_20261224 の 5.14 節)。道筋は変わらない
pub fn trim() {
    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    {
        extern "C" {
            fn malloc_trim(pad: usize) -> i32;
        }
        static V: OnceLock<bool> = OnceLock::new();
        if !*V.get_or_init(|| env_def!("ENOMOTO_MIP_TRIM", "1").is_some_and(|v| v != "0" && v != "off")) {
            return;
        }
        let (t0, r0) = (std::time::Instant::now(), trace_on().then(current).flatten());
        // SAFETY: 引数は残す余白の大きさだけで、使っている領域には触らない。どのスレッドから呼んでもよい
        unsafe { malloc_trim(0) };
        if let Some(r0) = r0 {
            trace(&format!("malloc_trim: {:.3} GB before, {:.4}s", r0 as f64 / 1e9, t0.elapsed().as_secs_f64()));
        }
    }
}

/// 大きい確保 (境目 `ENOMOTO_T_MIP_MMAP_MB`、既定 8 MB 以上) を 1 つずつ mmap に回す (glibc の `mallopt`。ほかの環境では何もしない)。0 で切る。
/// プロセスで 1 回だけ効く。glibc は mmap した配列が返されるたびに境目を最大 32 MB まで引き上げるので、数 MB〜32 MB の配列がスレッドごとの置き場
/// (64 MB の塊) に入り、返した後の隙間が残る。境目を止めると、返した配列はすぐ OS に戻る (4T の最大 RSS は bohle で 14 % 減。
/// analysis/bohlemem_20261228)。先頭の空きを返す境目は、glibc の動く決め方と同じく 2 倍に置く。小さい問題ではページを取り直す手間の方が目立つので、
/// 使用量が育った求解だけで呼ぶ (呼んだ後は、同じプロセスのほかの確保にも効き続ける)。道筋は変わらない
pub fn mmap_large() {
    #[cfg(all(target_os = "linux", target_env = "gnu"))]
    {
        extern "C" {
            fn mallopt(param: i32, value: i32) -> i32;
        }
        const M_TRIM_THRESHOLD: i32 = -1;
        const M_MMAP_THRESHOLD: i32 = -3;
        static DONE: OnceLock<()> = OnceLock::new();
        DONE.get_or_init(|| {
            // 上限は glibc の受け付ける最大 (32 MB)
            let mb = tunable!("ENOMOTO_T_MIP_MMAP_MB", crate::params::alloc::MMAP_LARGE_MB, i32).min(32);
            // 利用者が環境変数で決めているときは触らない
            if mb <= 0 || std::env::var_os("MALLOC_MMAP_THRESHOLD_").is_some() {
                return;
            }
            // SAFETY: どちらも確保の置き場を決める整数を書くだけで、使っている領域には触らない。同じ整数は glibc 自身も `free` の中で
            // 錠なしに書き換えている (読む側は新旧どちらの値でも正しく動く)
            let ok = unsafe { mallopt(M_MMAP_THRESHOLD, mb << 20) == 1 && mallopt(M_TRIM_THRESHOLD, mb << 21) == 1 };
            trace(&format!("mallopt: mmap from {mb} MB: {ok}"));
        });
    }
}

// ---- 勘定 ----

/// 外側の求解を始める (前処理の前): 写し 1 つの見積りと、木の従のスレッドの予定の本数 `tree` を置く。入れ子の求解では呼ばない
pub fn begin(m: usize, n: usize, nnz: usize, tree: usize) {
    trace_sampler();
    if !on() {
        return;
    }
    COPY_SCALE.store(1.0f64.to_bits(), Ordering::Relaxed);
    let s = est_copy(m, n, nnz);
    let base = current().unwrap_or(0);
    // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `c`: 木の従のスレッドのために始めに取っておかない (起こす時点の空きで本数を決める)
    let tree = if pre_has('c') { 0 } else { tree };
    *STATE.lock().unwrap_or_else(|e| e.into_inner()) = Some(State { s, base, tree_reserve: tree, held: Arc::new(AtomicU64::new(0)), main_thread: std::thread::current().id(), f: 0, lo: 0, s_formula: s });
}

/// 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `s`: 外側の求解の前処理の後の問題 (行 `m`・列 `n`・非零 `nnz`) で、写し 1 つの見積りを置き直す
/// (勘定がない・`s` でも `m` でもないなら何もしない)。`m` では、式の代わりに主が始めから育った分の実測を使い、その比を以後の [`est_copy`] に掛ける
pub fn set_copy(m: usize, n: usize, nnz: usize) {
    let meas = pre_has('m');
    if !on() || !(pre_has('s') || meas) {
        return;
    }
    if let Some(st) = STATE.lock().unwrap_or_else(|e| e.into_inner()).as_mut() {
        let log = env_str!("ENOMOTO_MIP_MEMGUARD_LOG").is_some();
        let f = est_copy_formula(m, n, nnz);
        let s = if meas {
            // `m`: 主のスレッドからの呼び出しだけで測る (別のスレッドの前処理なら何もしない)
            if std::thread::current().id() != st.main_thread {
                return;
            }
            let Some(cur) = current() else { return };
            let grown = cur.saturating_sub(st.base);
            st.f = f;
            if pre_has('s') {
                st.s_formula = f;
            }
            st.lo = est_lp(m, n, nnz).min(f);
            let s = grown.clamp(st.lo, f);
            COPY_SCALE.store((s as f64 / f as f64).to_bits(), Ordering::Relaxed);
            if log {
                eprintln!("MEMGUARD: measured copy size: grown {:.2} GB since the start (in use {:.2} GB), formula {:.2} GB -> s {:.2} GB (scale {:.3})", grown as f64 / 1e9, cur as f64 / 1e9, f as f64 / 1e9, s as f64 / 1e9, s as f64 / f as f64);
            }
            s
        } else {
            f
        };
        if log {
            eprintln!("MEMGUARD: copy size s {:.2} GB -> {:.2} GB (presolved: rows {m}, columns {n}, nonzeros {nnz})", st.s as f64 / 1e9, s as f64 / 1e9);
        }
        st.s = s;
    }
}

/// 写し 1 つの見積り ([`set_copy`] が置くもの) の控え。軽い前処理の空回し (`mip::EstimateGuard`) が元の問題の大きさで上書きしたまま
/// 抜けると、4 スレッドでだけ、写しを持つ並列を許すかの判定が変わっていた
pub struct CopySize(Option<[u64; 4]>, u64);

/// 今の見積りを控える
pub fn copy_size() -> CopySize {
    let g = STATE.lock().unwrap_or_else(|e| e.into_inner());
    CopySize(g.as_ref().map(|st| [st.s, st.f, st.lo, st.s_formula]), COPY_SCALE.load(Ordering::Relaxed))
}

/// 控えた見積りに戻す (勘定がなければ何もしない)
pub fn restore_copy_size(c: &CopySize) {
    if let (Some(st), Some([s, f, lo, sf])) = (STATE.lock().unwrap_or_else(|e| e.into_inner()).as_mut(), c.0) {
        (st.s, st.f, st.lo, st.s_formula) = (s, f, lo, sf);
        COPY_SCALE.store(c.1, Ordering::Relaxed);
    }
}

/// 外側の求解を終える
pub fn end() {
    COPY_SCALE.store(1.0f64.to_bits(), Ordering::Relaxed);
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
fn free_bytes(kind: Kind) -> Option<(u64, u64, Arc<AtomicU64>, f64)> {
    let prio = prio_of(kind);
    let mut g = STATE.lock().unwrap_or_else(|e| e.into_inner());
    let st = g.as_mut()?;
    let (lim, cur) = (limit()?, current()?);
    let held = st.held.load(Ordering::Acquire);
    // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `m`: 写しを 1 つも持っていない間は、主が始めから育った分を測り直し、前より大きければ `s` と
    // [`est_copy`] の比を上げる (主は前処理の後も根の LP などで育つ。写しを持っている間は主の分と分けられないので測らない)。
    // 返す 4 つめは、この呼び出しの前に [`est_copy`] で出した見積りに掛ける直し (比の新旧の商。上げなければ 1)
    let mut rescale = 1.0;
    if pre_has('m') && st.f > 0 && held == 0 {
        let s2 = cur.saturating_sub(st.base).clamp(st.lo, st.f);
        if s2 > st.s {
            rescale = s2 as f64 / st.s.max(1) as f64;
            if env_str!("ENOMOTO_MIP_MEMGUARD_LOG").is_some() {
                eprintln!("MEMGUARD: measured copy size: s {:.2} GB -> {:.2} GB (in use {:.2} GB)", st.s as f64 / 1e9, s2 as f64 / 1e9, cur as f64 / 1e9);
            }
            st.s = s2;
            COPY_SCALE.store((s2 as f64 / st.f as f64).to_bits(), Ordering::Relaxed);
        }
    }
    // 主の今の使用量: 全体の使用量から、持たれている写しを育った大きさで引いたもの (始めたときより小さくはしない)
    let main = cur.saturating_sub(held).max(st.base);
    // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `x`: 根の LP の同時実行の写しには取り置きを当てない (実測の確かめを必ず通すので)
    let race_free = matches!(kind, Kind::Race) && pre_has('x');
    // 試作 `k` (`m` と使う): 同時実行・内点法の写しの取り置きは、`m` で測り直す前の `s` で数える (`m` で取り置きが小さくなると、
    // 同時実行の写しを持てるようになり、kasavu・temuka・square41 の 4 スレッドで根の LP が遅くなった。analysis/memest_20261205)
    let s_res = if pre_has('k') && matches!(kind, Kind::Race | Kind::Ipm) { st.s_formula } else { st.s };
    let reserve = if prio > Prio::Tree && !race_free { st.tree_reserve as u64 * s_res } else { 0 };
    Some((lim.saturating_sub(main).saturating_sub(held).saturating_sub(reserve), st.s, st.held.clone(), rescale))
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
    let Some((free, s, held, rescale)) = free_bytes(kind) else { return (0..n).map(|_| Token(0, None)).collect() };
    // 試作 `m`: 写しの見積り ([`est_copy`] で出す種類) は、この呼び出しで比を上げた分を掛ける
    let copy_kind = matches!(kind, Kind::TreeWorker | Kind::SubMip | Kind::SubMipThread | Kind::Worker | Kind::Fj);
    let bytes = if copy_kind && rescale > 1.0 { (bytes as f64 * rescale) as u64 } else { bytes };
    let u = bytes.max(1);
    let t = ((free / u) as usize).min(n);
    // 診断 `ENOMOTO_MIP_MEMGUARD_TRACE`: 写しを持つ所の印 (見積りと実際の育ちを比べる。nosol 候補 3)
    if trace_on() {
        trace(&format!("acquire {} {t} of {n} (est {:.3} GB each, free {:.3} GB)", NAMES[kind as usize], u as f64 / 1e9, free as f64 / 1e9));
    }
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
    diag_log!("MIP: memory guard: copies not made: {} (limit {:.2} GB)", parts.join(", "), limit().map_or(f64::NAN, |v| v as f64 / 1e9));
}
