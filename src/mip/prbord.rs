//! 試作 `ENOMOTO_MIP_PRBORD` (既定は切、analysis/prbord_20261209): プロービングの候補 (0-1 列) を、成果の出そうな列から試す並べ方。
//! 普通のプロービング ([`super::probe`]) と、LCG のプロービング (`PRELCG` の `P`) の両方から呼べる形にする。
//!
//! 値の文字で部品を選ぶ (`1` = `sdpl`):
//! - `s` (静的な目安): 列ごとに (1) クリーク・衝突の組の次数 (0-1 の詰め込みの行に一緒に出る列の数 + `conflict_edges` の本数)、
//!   (2) 両向きのロックの少ない方 (上げると破れうる行の数と下げると破れうる行の数の小さい方。片方が 0 の列は試しても片側しか動かない)、
//!   (3) 短い行への出現 (Σ 1 / 行の長さ)、(4) 等式への出現の数 を測り、目安ごとの順位 (大きい方が上、同点は平均の順位) の和の小さい順に並べる
//!   (決め打ちの重みは置かない。どの列も同じ値の目安は順位の和を変えない)。同点は今の並び (行の多い順) のまま。
//! - `d` (成果に合わせた並べ直し): 試した列で固定・締め付けが出たら、その列と同じ行に出る列 (まだ試していない列) を残りの先頭へ出す。
//!   何も出なかった列と同じ行に出る列は「冷えた」印を付け、残りの並びで順番が来たら後ろの列 (冷えた列だけの列) へ回す。
//! - `p` (前の回の成果): 同じ求解 (再スタートを含む) で前にプロービングをしたとき、成果の出た列とその行の列を目安 (5) として足す。
//! - `l` (LCG の活動度): 前処理の LCG の回で衝突によく出た列 ([`note_lcg_activity`] で受け取る) を目安 (6) として足す。
use super::problem::MipProblem;
use std::cell::RefCell;

/// 値 (`1` は `sdpl`)
fn val() -> &'static str {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_PRBORD") {
        None | Some("0") | Some("off") => String::new(),
        Some("1") => "sdpl".to_string(),
        Some(v) => v.to_string(),
    })
}

/// 文字 `c` を使うか
pub(crate) fn has(c: char) -> bool {
    val().contains(c)
}

/// どれかの部品を使うか
pub(crate) fn on() -> bool {
    !val().is_empty()
}

thread_local! {
    /// `p`: 前の回のプロービングで成果の出た列の重み (列の数, 列ごとの成果)。外側の求解の始めに消す ([`reset`])
    static PREV: RefCell<Option<(usize, Vec<f64>)>> = const { RefCell::new(None) };
    /// `l`: 前処理の LCG の活動度 (列の数, 列ごと)
    static LCG_ACT: RefCell<Option<(usize, Vec<f64>)>> = const { RefCell::new(None) };
}

/// 数え (全スレッドの和): [0] 並べた回, [1] 並べた候補の数, [2] 前へ出した列, [3] 冷えた印で後ろへ回した列, [4] 前の回の成果を使った回,
/// [5] LCG の活動度を使った回
pub(crate) static STATS: [std::sync::atomic::AtomicU64; 6] = [const { std::sync::atomic::AtomicU64::new(0) }; 6];

fn add(k: usize, v: u64) {
    STATS[k].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
}

/// 外側の求解の始めに呼ぶ
pub(crate) fn reset() {
    PREV.with(|p| *p.borrow_mut() = None);
    LCG_ACT.with(|p| *p.borrow_mut() = None);
    for a in &STATS {
        a.store(0, std::sync::atomic::Ordering::Relaxed);
    }
}

/// `l`: 前処理の LCG の回の終わりに、列ごとの活動度 (衝突に出た重み) を渡す (列の数 `n`)
pub(crate) fn note_lcg_activity(n: usize, act: &[(usize, f64)]) {
    if !has('l') {
        return;
    }
    LCG_ACT.with(|p| {
        let mut p = p.borrow_mut();
        let v = match p.as_mut() {
            Some((m, v)) if *m == n => v,
            _ => {
                *p = Some((n, vec![0.0; n]));
                &mut p.as_mut().unwrap().1
            }
        };
        for &(j, a) in act {
            if j < n {
                v[j] = a;
            }
        }
    });
}

/// 0-1 の詰め込みの行 (0-1 の整数列だけで、係数が全て 1、上限 1 以下) か
fn packing(prob: &MipProblem, i: usize) -> bool {
    prob.row_up[i] <= 1.0 + 1e-9 && prob.rows[i].iter().all(|&(k, a)| a == 1.0 && prob.is_int[k] && prob.col_lo[k] >= 0.0 && prob.col_up[k] <= 1.0)
}

/// 値の大きい方を上とした順位 (0 から。同点は平均の順位)
fn ranks(v: &[f64]) -> Vec<f64> {
    let mut idx: Vec<usize> = (0..v.len()).collect();
    idx.sort_by(|&a, &b| v[b].total_cmp(&v[a]));
    let mut r = vec![0.0; v.len()];
    let mut i = 0;
    while i < idx.len() {
        let mut k = i;
        while k + 1 < idx.len() && v[idx[k + 1]] == v[idx[i]] {
            k += 1;
        }
        let avg = (i + k) as f64 / 2.0;
        for &t in &idx[i..=k] {
            r[t] = avg;
        }
        i = k + 1;
    }
    r
}

/// 候補 `cands` (今の並び。同点はこの順) を目安の順位の和で並べ替える (`s`・`p`・`l` のどれかがあるとき)
pub(crate) fn order(prob: &MipProblem, cands: &mut Vec<usize>) {
    if cands.len() < 2 || !(has('s') || has('p') || has('l')) {
        return;
    }
    add(0, 1);
    add(1, cands.len() as u64);
    let n = prob.n;
    let mut keys: Vec<Vec<f64>> = Vec::new();
    if has('s') {
        // 衝突の組の本数 (文字 2j・2j+1 のどちらか)
        let mut ce = vec![0.0f64; n];
        for &(a, b) in &prob.conflict_edges {
            for l in [a, b] {
                if let Some(x) = ce.get_mut((l / 2) as usize) {
                    *x += 1.0;
                }
            }
        }
        let mut deg = Vec::with_capacity(cands.len());
        let mut lock = Vec::with_capacity(cands.len());
        let mut short = Vec::with_capacity(cands.len());
        let mut eq = Vec::with_capacity(cands.len());
        for &j in cands.iter() {
            let (mut d, mut lu, mut ld, mut s, mut e) = (ce[j], 0.0f64, 0.0f64, 0.0f64, 0.0f64);
            for &(i, a) in &prob.cols[j] {
                let len = prob.rows[i].len().max(1) as f64;
                if packing(prob, i) {
                    d += len - 1.0;
                }
                let (fl, fu) = (prob.row_lo[i].is_finite(), prob.row_up[i].is_finite());
                // 上げると破れうる: a > 0 で上限あり、a < 0 で下限あり
                if (a > 0.0 && fu) || (a < 0.0 && fl) {
                    lu += 1.0;
                }
                if (a > 0.0 && fl) || (a < 0.0 && fu) {
                    ld += 1.0;
                }
                s += 1.0 / len;
                if fl && fu && prob.row_lo[i] == prob.row_up[i] {
                    e += 1.0;
                }
            }
            deg.push(d);
            lock.push(lu.min(ld));
            short.push(s);
            eq.push(e);
        }
        keys.extend([deg, lock, short, eq]);
    }
    if has('p') {
        if let Some(v) = PREV.with(|p| p.borrow().as_ref().filter(|(m, _)| *m == n).map(|(_, v)| cands.iter().map(|&j| v[j]).collect::<Vec<f64>>())) {
            add(4, 1);
            keys.push(v);
        }
    }
    if has('l') {
        if let Some(v) = LCG_ACT.with(|p| p.borrow().as_ref().filter(|(m, _)| *m == n).map(|(_, v)| cands.iter().map(|&j| v[j]).collect::<Vec<f64>>())) {
            add(5, 1);
            keys.push(v);
        }
    }
    if keys.is_empty() {
        return;
    }
    let mut sum = vec![0.0f64; cands.len()];
    for k in &keys {
        for (s, r) in sum.iter_mut().zip(ranks(k)) {
            *s += r;
        }
    }
    let mut idx: Vec<usize> = (0..cands.len()).collect();
    idx.sort_by(|&a, &b| sum[a].total_cmp(&sum[b]).then(a.cmp(&b)));
    *cands = idx.into_iter().map(|i| cands[i]).collect();
}

/// `d`: 候補の残りを持ち、試した結果で並べ直す。`next` で次の列を取り出す
pub(crate) struct Queue {
    /// 並びの本体 (前から使う)
    main: Vec<usize>,
    pos: usize,
    /// 前へ出した列 (先に使う)
    front: std::collections::VecDeque<usize>,
    /// 冷えた印の列を、本体を使い切った後に使う
    cold_tail: Vec<usize>,
    cold_pos: usize,
    /// 列ごとの状態: 0 = 未、1 = 前へ出した、2 = 取り出した、3 = 冷えた (本体で順番が来たら後ろへ)
    st: Vec<u8>,
    dyn_on: bool,
    /// 前の回の成果の記録 (`p`)
    gain: Vec<f64>,
}

impl Queue {
    pub(crate) fn new(n: usize, cands: Vec<usize>) -> Self {
        // 候補でない列 (0-1 でない・固定済み) は取り出し済みの印にして、前へ出さない
        let mut st = vec![2u8; n];
        for &j in &cands {
            if j < n {
                st[j] = 0;
            }
        }
        Queue { main: cands, pos: 0, front: std::collections::VecDeque::new(), cold_tail: Vec::new(), cold_pos: 0, st, dyn_on: has('d'), gain: if has('p') { vec![0.0; n] } else { Vec::new() } }
    }

    /// 次に試す列 (なければ `None`)
    pub(crate) fn next(&mut self) -> Option<usize> {
        while let Some(j) = self.front.pop_front() {
            if self.st[j] == 1 {
                self.st[j] = 2;
                return Some(j);
            }
        }
        while self.pos < self.main.len() {
            let j = self.main[self.pos];
            self.pos += 1;
            match self.st[j] {
                0 => {
                    self.st[j] = 2;
                    return Some(j);
                }
                3 => {
                    self.cold_tail.push(j);
                    add(3, 1);
                }
                _ => {}
            }
        }
        while self.cold_pos < self.cold_tail.len() {
            let j = self.cold_tail[self.cold_pos];
            self.cold_pos += 1;
            if self.st[j] == 3 {
                self.st[j] = 2;
                return Some(j);
            }
        }
        None
    }

    /// これから取り出す残りの列を、`k` 本まで前から並べて返す (先読みの窓用。並びは変えない)
    pub(crate) fn peek(&self, k: usize) -> Vec<usize> {
        let mut out = Vec::with_capacity(k);
        let mut seen = std::collections::HashSet::new();
        for &j in &self.front {
            if out.len() >= k {
                return out;
            }
            if self.st[j] == 1 && seen.insert(j) {
                out.push(j);
            }
        }
        for &j in &self.main[self.pos..] {
            if out.len() >= k {
                return out;
            }
            if self.st[j] == 0 && seen.insert(j) {
                out.push(j);
            }
        }
        out
    }

    /// 列 `j` を試した結果: `gain` (固定・締め付けの数)。`d` なら同じ行の列を前へ (成果あり)・冷えた印 (成果なし)
    pub(crate) fn note(&mut self, prob: &MipProblem, j: usize, gain: usize) {
        if !self.gain.is_empty() && gain > 0 {
            self.gain[j] += gain as f64;
            for &(i, _) in &prob.cols[j] {
                for &(k, _) in &prob.rows[i] {
                    self.gain[k] += gain as f64 / prob.rows[i].len().max(1) as f64;
                }
            }
        }
        if !self.dyn_on {
            return;
        }
        for &(i, _) in &prob.cols[j] {
            for &(k, _) in &prob.rows[i] {
                if k >= self.st.len() {
                    continue;
                }
                if gain > 0 {
                    if self.st[k] == 0 || self.st[k] == 3 {
                        self.st[k] = 1;
                        self.front.push_back(k);
                        add(2, 1);
                    }
                } else if self.st[k] == 0 {
                    self.st[k] = 3;
                }
            }
        }
    }

    /// `p`: この回の成果を次の回へ残す
    pub(crate) fn finish(self, n: usize) {
        if self.gain.is_empty() {
            return;
        }
        PREV.with(|p| {
            let mut p = p.borrow_mut();
            match p.as_mut() {
                Some((m, v)) if *m == n => {
                    for (a, b) in v.iter_mut().zip(&self.gain) {
                        *a += b;
                    }
                }
                _ => *p = Some((n, self.gain)),
            }
        });
    }
}

/// 診断: 数えの 1 行
pub(crate) fn report() -> String {
    let v: Vec<u64> = STATS.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
    format!("PRBORD: orders {} candidates {} moved_front {} moved_back {} prev_used {} lcg_used {}", v[0], v[1], v[2], v[3], v[4], v[5])
}
