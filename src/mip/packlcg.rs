//! 診断 `ENOMOTO_MIP_DEBUG_PACKLCG=1` (既定は切、解き方は変えない。analysis/packlcg_20261229): 箱詰め型の専用の判定 (箱 1 つの部分和、
//! 全体の L2・DFF) を LCG の伝播に入れたら、今の LCG が見逃している矛盾・固定がどれだけ出るかを影で数える。
//!
//! - 調べるのは、LCG の伝播が全部固定点に着いた節点だけ。定義域は変えない。だから出たものは全部、今の LCG の伝播にない情報。
//! - 構造: 品物の行 Σ (文字) = 1 と箱の行 Σ w (品物の文字) + (ほかの列) ≤ r。容量は節点ごとに r − (ほかの列の今の最小活動量)。検出の決まりは
//!   [`super::packcut`] と同じで、容量の要る判定 (効かない行を落とすなど) だけを節点に回す。
//! - 全体の判定: 箱の組 J と双対実行可能関数 f で、決まっていない品物 i の必要量 φ_i = min_(残った列 c) Σ_(J の箱 b) f_b(w_cb) の和が
//!   Σ_J (1 − f_b(決まった量)) を越えれば矛盾。f が DFF なら、箱 b に入る品物と決まった量の塊の f の和は 1 以下なので正しい。
//!   見方は 2 つ: 決まった量を塊にして容量で割る (小さい箱は塊に足して同じ大きさにそろえる。Shaw 2004) か、残りの容量で割る。
//!   J は箱全部から始め、抜くと得になる箱を抜いていく。
//! - 種類は簡単な証明から順に clq・vol・l2・dff・sub (README の 1 節)。clq で示せるものは clq にだけ数える。
//! - 手間は種類ごとの秒。影の秒が LCG の秒に着いた種類は、下回るまで休む。別のスレッドで回す仕事 (解析・連鎖) は手間の時計に入らない。
use super::conflict_pool::Lit;
use super::domain::Domain;
use super::packcut::{params, Dff};
use super::problem::MipProblem;
use crate::fixhash::HashMap;
use std::time::Instant;

pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_DEBUG_PACKLCG").is_some_and(|v| !matches!(v, "" | "0" | "off")))
}

pub(crate) const CLQ: usize = 0;
const VOL: usize = 1;
const L2: usize = 2;
const DFF: usize = 3;
const SUB: usize = 4;
const NT: usize = 5;
/// 部分和の表の大きさ (ビット) と、前後の表の合計 (64 ビットの語) の上限。越える箱は飛ばして数える (診断のメモリのため)
const BITS: i64 = 1 << 17;
const WORDS: usize = 1 << 22;
const TOL: f64 = 1e-6;

/// 文字 (列, 補変数か): `comp` なら x = 0 のとき成り立つ
#[derive(Clone, Copy, PartialEq, Debug)]
enum Val {
    Free,
    One,
    Zero,
}

struct Lt {
    col: u32,
    comp: bool,
    item: u32,
    /// 入っている箱の行と重み
    bins: Vec<(u32, i64)>,
}

impl Lt {
    fn val(&self, d: &Domain) -> Val {
        let c = self.col as usize;
        if d.lo[c] != d.up[c] {
            Val::Free
        } else if (d.lo[c] > 0.5) != self.comp {
            Val::One
        } else {
            Val::Zero
        }
    }
    /// 「成り立つ」(`one`)・「成り立たない」を表す境界の文字
    fn lit(&self, one: bool) -> Lit {
        let v = one != self.comp;
        (self.col as usize, !v, f64::from(u8::from(v)))
    }
}

struct Bin {
    /// (文字の番号, 重み, 組)。同じ組の文字は高々 1 つ
    lits: Vec<(u32, i64, u32)>,
    /// 品物でない列 (≤ の向きの係数)
    oth: Vec<(u32, f64)>,
    /// どの 2 つも同時に 1 にならない負の係数の 0-1 列 (箱の開閉・容量の段)
    ys: Vec<(u32, f64)>,
    rhs: f64,
    /// 同じ向きの下側 (なければ −inf)
    low: f64,
    s: f64,
    exact: bool,
}

struct Fam {
    bins: Vec<u32>,
    items: Vec<u32>,
    /// 重みの単位が全部同じ (塊を足して大きさをそろえられる)
    same: bool,
}

pub(crate) struct Pk {
    lits: Vec<Lt>,
    items: Vec<Vec<u32>>,
    bins: Vec<Bin>,
    fams: Vec<Fam>,
    col_bins: Vec<Vec<u32>>,
    bin_fams: Vec<Vec<u32>>,
}

/// 行の形だけで構造を見つける (条件は [`super::packcut`] の `detect` と同じ。容量に頼る条件だけ除く)
pub(crate) fn detect(p: &MipProblem) -> Option<Pk> {
    let fixed = |j: usize| p.col_lo[j] == p.col_up[j];
    let bin = |j: usize| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
    let mut parts: Vec<Vec<(u32, bool)>> = Vec::new();
    for i in 0..p.m {
        if p.row_lo[i] != p.row_up[i] {
            continue;
        }
        let mut b = p.row_up[i];
        let mut v = Vec::new();
        let ok = p.rows[i].iter().all(|&(j, a)| {
            if a == 0.0 {
                true
            } else if fixed(j) {
                b -= a * p.col_lo[j];
                true
            } else if bin(j) && a.abs() == 1.0 {
                v.push((j as u32, a < 0.0));
                b += f64::from(u8::from(a < 0.0));
                true
            } else {
                false
            }
        });
        if ok && v.len() >= 2 && (b - 1.0).abs() <= 1e-9 {
            parts.push(v);
        }
    }
    if parts.len() < 2 {
        return None;
    }
    let mut inp: Vec<Vec<(u32, bool)>> = vec![Vec::new(); p.n];
    for (k, v) in parts.iter().enumerate() {
        for t in v {
            inp[t.0 as usize].push((k as u32, t.1));
        }
    }
    let excl = |a: usize, b: usize| inp[a].iter().any(|t| !t.1 && inp[b].contains(t));
    let mut bins: Vec<Bin> = Vec::new();
    let mut lits: Vec<Lt> = Vec::new();
    let mut lid: HashMap<(u32, bool), u32> = HashMap::default();
    for i in 0..p.m {
        for (sg, r0, l0) in [(1.0, p.row_up[i], p.row_lo[i]), (-1.0, -p.row_lo[i], -p.row_up[i])] {
            if !r0.is_finite() {
                continue;
            }
            let ncol: Vec<usize> = p.rows[i].iter().filter(|t| sg * t.1 < 0.0 && !fixed(t.0) && bin(t.0)).map(|t| t.0).collect();
            let as_y = ncol.len() <= 200 && (0..ncol.len()).all(|a| (0..a).all(|b| excl(ncol[a], ncol[b])));
            let (mut r, mut l) = (r0, l0);
            let (mut its, mut oth, mut ys): (Vec<(u32, bool, f64)>, Vec<(u32, f64)>, Vec<(u32, f64)>) = Default::default();
            for &(j, a0) in &p.rows[i] {
                let a = sg * a0;
                if a == 0.0 {
                } else if fixed(j) {
                    r -= a * p.col_lo[j];
                    l -= a * p.col_lo[j];
                } else if !bin(j) {
                    oth.push((j as u32, a));
                } else if a > 0.0 {
                    its.push((j as u32, false, a));
                } else if as_y {
                    ys.push((j as u32, a));
                } else if inp[j].iter().any(|t| t.1) {
                    r -= a;
                    l -= a;
                    its.push((j as u32, true, -a));
                } else {
                    oth.push((j as u32, a));
                }
            }
            if its.iter().filter(|t| inp[t.0 as usize].iter().any(|q| q.1 == t.1)).count() < 2 || its.iter().all(|t| t.2 == its[0].2) {
                continue;
            }
            let ws: Vec<f64> = its.iter().map(|t| t.2).collect();
            let big = ws.iter().fold(0.0f64, |a, &b| a.max(b));
            let (s, exact) = match super::cuts::int_scalar(&ws) {
                Some(s) if big * s < 1e9 => (s, true),
                _ => (1e9 / big, false),
            };
            // 組分け: この箱の列を一番多く含む品物の行から順に、まだ組のない列を 1 つの組にする
            let mut mem: std::collections::BTreeMap<u32, Vec<u32>> = Default::default();
            for (k, t) in its.iter().enumerate() {
                for q in inp[t.0 as usize].iter().filter(|q| q.1 == t.1) {
                    mem.entry(q.0).or_default().push(k as u32);
                }
            }
            let mut heap: std::collections::BinaryHeap<(usize, std::cmp::Reverse<u32>)> = mem.iter().map(|(&k, v)| (v.len(), std::cmp::Reverse(k))).collect();
            let mut grp = vec![u32::MAX; its.len()];
            let mut ng = 0u32;
            while let Some((c, std::cmp::Reverse(k))) = heap.pop() {
                let v: Vec<u32> = mem[&k].iter().copied().filter(|&q| grp[q as usize] == u32::MAX).collect();
                if v.len() < c {
                    if !v.is_empty() {
                        heap.push((v.len(), std::cmp::Reverse(k)));
                    }
                    continue;
                }
                v.iter().for_each(|&q| grp[q as usize] = ng);
                ng += 1;
            }
            if ng < 2 {
                continue;
            }
            for g in grp.iter_mut().filter(|g| **g == u32::MAX) {
                *g = ng;
                ng += 1;
            }
            let k = bins.len() as u32;
            let mut bl = Vec::new();
            for (t, g) in its.iter().zip(grp) {
                let w = if exact { (t.2 * s).round() } else { (t.2 * s).floor() } as i64;
                if w > 0 {
                    let id = *lid.entry((t.0, t.1)).or_insert_with(|| {
                        lits.push(Lt { col: t.0, comp: t.1, item: u32::MAX, bins: Vec::new() });
                        lits.len() as u32 - 1
                    });
                    lits[id as usize].bins.push((k, w));
                    bl.push((id, w, g));
                }
            }
            bins.push(Bin { lits: bl, oth, ys, rhs: r, low: l, s, exact });
        }
    }
    if bins.len() < 2 {
        return None;
    }
    // 全体の判定で使う品物: 箱の列の重ならない品物の行を、箱の列に入る回数の多い順に選ぶ (列を 2 度数えないため)
    let mut hit = vec![0u64; p.n];
    for l in &lits {
        hit[l.col as usize] += l.bins.len() as u64;
    }
    let mut ord: Vec<(u64, usize)> = parts.iter().enumerate().map(|(k, v)| (v.iter().map(|t| hit[t.0 as usize]).sum(), k)).filter(|t| t.0 > 0).collect();
    ord.sort_by(|a, b| b.0.cmp(&a.0).then(a.1.cmp(&b.1)));
    let mut used = vec![false; p.n];
    let mut items: Vec<Vec<u32>> = Vec::new();
    for (_, k) in ord {
        let v = &parts[k];
        if v.iter().any(|t| used[t.0 as usize]) {
            continue;
        }
        let mut it = Vec::new();
        for t in v {
            used[t.0 as usize] = hit[t.0 as usize] > 0;
            let id = *lid.entry(*t).or_insert_with(|| {
                lits.push(Lt { col: t.0, comp: t.1, item: u32::MAX, bins: Vec::new() });
                lits.len() as u32 - 1
            });
            // 箱に入らない列は、ほかの品物と共有しうるので持ち主を付けない
            if hit[t.0 as usize] > 0 {
                lits[id as usize].item = items.len() as u32;
            }
            it.push(id);
        }
        items.push(it);
    }
    // 箱の組: 品物でつながる箱の全部と、列の重なりがあれば、列の重ならない箱を品物を分け合う順に集めた組
    let nb = bins.len();
    let mut uf: Vec<u32> = (0..nb as u32).collect();
    fn root(uf: &mut [u32], mut a: u32) -> u32 {
        while uf[a as usize] != a {
            uf[a as usize] = uf[uf[a as usize] as usize];
            a = uf[a as usize];
        }
        a
    }
    let mut item_bins: Vec<Vec<u32>> = vec![Vec::new(); items.len()];
    for (i, it) in items.iter().enumerate() {
        let mut v: Vec<u32> = it.iter().flat_map(|&l| lits[l as usize].bins.iter().map(|b| b.0)).collect();
        v.sort_unstable();
        v.dedup();
        for w in v.windows(2) {
            let (a, b) = (root(&mut uf, w[0]), root(&mut uf, w[1]));
            uf[a.max(b) as usize] = a.min(b);
        }
        item_bins[i] = v;
    }
    let mut comp: std::collections::BTreeMap<u32, Vec<u32>> = Default::default();
    for b in 0..nb as u32 {
        comp.entry(root(&mut uf, b)).or_default().push(b);
    }
    let mut sets: std::collections::BTreeSet<Vec<u32>> = Default::default();
    for v in comp.values() {
        sets.insert(v.clone());
        if !v.iter().any(|&b| bins[b as usize].lits.iter().any(|t| lits[t.0 as usize].bins.len() > 1)) {
            continue;
        }
        let mut seen: std::collections::BTreeSet<u32> = Default::default();
        for &s0 in v {
            if seen.contains(&s0) {
                continue;
            }
            let mut cols: std::collections::HashSet<u32> = Default::default();
            let mut share: std::collections::BTreeMap<u32, u32> = Default::default();
            let mut its: std::collections::HashSet<u32> = Default::default();
            let (mut j, mut nx) = (Vec::new(), Some(s0));
            while let Some(b) = nx {
                j.push(b);
                share.remove(&b);
                for t in &bins[b as usize].lits {
                    let l = &lits[t.0 as usize];
                    cols.insert(l.col);
                    if l.item != u32::MAX && its.insert(l.item) {
                        for &q in &item_bins[l.item as usize] {
                            if !j.contains(&q) {
                                *share.entry(q).or_insert(0) += 1;
                            }
                        }
                    }
                }
                share.retain(|&q, _| bins[q as usize].lits.iter().all(|t| !cols.contains(&lits[t.0 as usize].col)));
                nx = share.iter().max_by_key(|e| (*e.1, std::cmp::Reverse(*e.0))).map(|e| *e.0);
            }
            j.sort_unstable();
            seen.extend(&j);
            sets.insert(j);
        }
    }
    let mut fams = Vec::new();
    let mut bin_fams = vec![Vec::new(); nb];
    for v in sets {
        let mut its: Vec<u32> = v.iter().flat_map(|&b| bins[b as usize].lits.iter().map(|t| lits[t.0 as usize].item)).filter(|&i| i != u32::MAX).collect();
        its.sort_unstable();
        its.dedup();
        v.iter().for_each(|&b| bin_fams[b as usize].push(fams.len() as u32));
        let s = bins[v[0] as usize].s;
        let same = v.iter().all(|&b| bins[b as usize].exact && bins[b as usize].s == s);
        fams.push(Fam { bins: v, items: its, same });
    }
    let mut col_bins = vec![Vec::new(); p.n];
    for (k, b) in bins.iter().enumerate() {
        b.lits.iter().map(|t| lits[t.0 as usize].col).chain(b.oth.iter().chain(&b.ys).map(|t| t.0)).for_each(|c| col_bins[c as usize].push(k as u32));
    }
    // 箱に入らない列も、品物の残りの列なので触れたら見る
    for (i, it) in items.iter().enumerate() {
        for &l in it.iter().filter(|&&l| lits[l as usize].bins.is_empty()) {
            col_bins[lits[l as usize].col as usize].extend(item_bins[i].first());
        }
    }
    Some(Pk { lits, items, bins, fams, col_bins, bin_fams })
}

/// 容量の見方と関数
#[derive(Clone, Copy, Debug)]
enum F {
    /// 重みそのまま (単位が同じ箱の組だけ)
    Raw,
    /// 容量で割る
    Cap(Dff),
    /// 残りの容量で割る
    Rest(Dff),
}

/// 節点での箱の組の写し
struct Ev<'a> {
    pk: &'a Pk,
    fam: &'a Fam,
    /// 箱ごと: 使えるか (容量が有限)、容量、決まった量、そろえた容量、足した塊、残り
    usable: Vec<bool>,
    a: Vec<i64>,
    cc: Vec<i64>,
    pad: Vec<i64>,
    r: Vec<i64>,
    /// 閉じれば何も入らなくなる、まだ決まっていない開閉の列
    close: Vec<Option<u32>>,
    /// 決まっていない品物: 文字の始まり、文字、文字ごとの (箱, 重み) の始まり
    item: Vec<u32>,
    ip: Vec<u32>,
    lid: Vec<u32>,
    lp: Vec<u32>,
    eb: Vec<u32>,
    ew: Vec<i64>,
}

/// 箱の組 J を選んだ結果
struct Best {
    g: f64,
    act: Vec<bool>,
    phi: Vec<f64>,
    v: Vec<f64>,
}

pub(crate) struct Found {
    /// `None` なら矛盾、`Some` なら成り立つべき文字
    pub fix: Option<Lit>,
    /// 理由の文字 (今の定義域で全部成り立つ)
    pub why: Option<Vec<Lit>>,
}

/// 調べる種類と、理由を作るか
#[derive(Clone, Copy)]
struct Ask {
    tier: usize,
    /// 固定の理由は、始めの何個まで作るか
    why_fix: usize,
}

impl Bin {
    /// 今の境界での容量 (整数に直した重みの単位)。無限なら `None`
    fn cap(&self, d: &Domain) -> Option<i64> {
        let mut r = self.rhs;
        for &(j, a) in &self.oth {
            r -= a * if a > 0.0 { d.lo[j as usize] } else { d.up[j as usize] };
        }
        r += self.ys.iter().map(|&(j, a)| -a * d.up[j as usize]).fold(0.0, f64::max);
        if !r.is_finite() || r.abs() * self.s > 1e15 {
            return None;
        }
        let v = (r + TOL * (1.0 + r.abs() * 1e-3)) * self.s;
        Some((if self.exact { (v + 1e-9).floor() } else { v.ceil() } as i64).max(0))
    }
    /// 容量を決めている、始めの境界と違うかもしれない境界
    fn cap_lits(&self, d: &Domain, p: &MipProblem, out: &mut Vec<Lit>) {
        for &(j, a) in &self.oth {
            let j = j as usize;
            if a > 0.0 && d.lo[j] > p.col_lo[j] {
                out.push((j, false, d.lo[j]));
            } else if a < 0.0 && d.up[j] < p.col_up[j] {
                out.push((j, true, d.up[j]));
            }
        }
        out.extend(self.ys.iter().filter(|y| d.up[y.0 as usize] == 0.0).map(|y| (y.0 as usize, true, 0.0)));
    }
}

impl Bin {
    /// 行の下側を決めている (ほかの列の最大活動量の) 境界
    fn low_lits(&self, d: &Domain, p: &MipProblem, out: &mut Vec<Lit>) {
        for &(j, a) in self.oth.iter().chain(&self.ys) {
            let j = j as usize;
            if a > 0.0 && d.up[j] < p.col_up[j] {
                out.push((j, true, d.up[j]));
            } else if a < 0.0 && d.lo[j] > p.col_lo[j] {
                out.push((j, false, d.lo[j]));
            }
        }
    }
}

fn fmap(f: Dff, w: i64, c: i64) -> f64 {
    if c <= 0 {
        return f64::from(u8::from(w > 0));
    }
    f.map(w.min(c), c) as f64 / f.top(c).unwrap_or(1) as f64
}

impl<'a> Ev<'a> {
    fn new(pk: &'a Pk, fam: &'a Fam, d: &Domain) -> Ev<'a> {
        let n = fam.bins.len();
        let mut e = Ev { pk, fam, usable: vec![false; n], a: vec![0; n], cc: vec![0; n], pad: vec![0; n], r: vec![0; n], close: vec![None; n], item: vec![], ip: vec![0], lid: vec![], lp: vec![0], eb: vec![], ew: vec![] };
        let mut at: HashMap<u32, u32> = HashMap::default();
        for (k, &b) in fam.bins.iter().enumerate() {
            at.insert(b, k as u32);
            let q = &pk.bins[b as usize];
            let Some(c) = q.cap(d) else { continue };
            e.usable[k] = true;
            let mut wmin = i64::MAX;
            for &(l, w, _) in &q.lits {
                // 閉じた箱に何も入らないことは、今は消えている列も含めて言う (理由に入れないため)
                wmin = wmin.min(w);
                if pk.lits[l as usize].val(d) == Val::One {
                    e.a[k] += w;
                }
            }
            e.cc[k] = c.max(e.a[k]);
            e.r[k] = e.cc[k] - e.a[k];
            let yl: Vec<&(u32, f64)> = q.ys.iter().filter(|y| d.up[y.0 as usize] > 0.0).collect();
            if let [y] = yl[..] {
                if d.lo[y.0 as usize] == 0.0 && e.a[k] == 0 && (e.cc[k] as f64) + y.1 * q.s < wmin as f64 - 1e-3 && e.r[k] > 0 {
                    e.close[k] = Some(y.0);
                }
            }
        }
        if fam.same {
            let m = (0..n).filter(|&k| e.usable[k]).map(|k| e.cc[k]).max().unwrap_or(0);
            for k in 0..n {
                e.pad[k] = m - e.cc[k];
                e.cc[k] = m;
            }
        }
        for &i in &fam.items {
            let (l0, e0) = (e.lid.len(), e.eb.len());
            let mut one = false;
            for &l in &pk.items[i as usize] {
                let t = &pk.lits[l as usize];
                match t.val(d) {
                    Val::One => {
                        one = true;
                        break;
                    }
                    Val::Zero => {}
                    Val::Free => {
                        e.lid.push(l);
                        for (b, w) in &t.bins {
                            if let Some(&k) = at.get(b) {
                                e.eb.push(k);
                                e.ew.push(*w);
                            }
                        }
                        e.lp.push(e.eb.len() as u32);
                    }
                }
            }
            if one || e.lid.len() == l0 {
                e.lid.truncate(l0);
                e.lp.truncate(l0 + 1);
                e.eb.truncate(e0);
                e.ew.truncate(e0);
                continue;
            }
            e.item.push(i);
            e.ip.push(e.lid.len() as u32);
        }
        e
    }

    fn fv(&self, f: F, k: usize, w: i64) -> f64 {
        match f {
            F::Raw => w as f64,
            F::Cap(q) => fmap(q, w, self.cc[k]),
            F::Rest(q) => fmap(q, w, self.r[k]),
        }
    }
    /// 決まった量が `a` のときの、箱 k の余り
    fn cap(&self, f: F, k: usize, a: i64) -> f64 {
        match f {
            F::Raw => (self.r[k] + self.a[k] - a) as f64,
            F::Cap(q) => if self.cc[k] <= 0 { 0.0 } else { 1.0 - if a + self.pad[k] > 0 { fmap(q, a + self.pad[k], self.cc[k]) } else { 0.0 } },
            F::Rest(_) => f64::from(u8::from(self.r[k] > 0)),
        }
    }
    fn tol(f: F) -> f64 {
        if matches!(f, F::Raw) { 0.5 } else { TOL }
    }

    /// 抜くと得になる箱を抜きながら、必要量 − 余り が一番大きい箱の組を探す
    fn best(&self, val: &[f64], cap: &[f64], tol: f64) -> Best {
        let nb = cap.len();
        let mut act = self.usable.clone();
        let mut b: Option<Best> = None;
        let mut m = vec![f64::INFINITY; nb];
        loop {
            let v: Vec<f64> = (0..self.lid.len()).map(|l| (self.lp[l] as usize..self.lp[l + 1] as usize).filter(|&e| act[self.eb[e] as usize]).map(|e| val[e]).sum()).collect();
            let phi: Vec<f64> = (0..self.item.len()).map(|i| v[self.ip[i] as usize..self.ip[i + 1] as usize].iter().fold(f64::INFINITY, |a, &b| a.min(b))).collect();
            let g = phi.iter().sum::<f64>() - (0..nb).filter(|&k| act[k]).map(|k| cap[k]).sum::<f64>();
            if b.as_ref().is_some_and(|q| g <= q.g + 1e-9) {
                return b.unwrap();
            }
            let mut loss = vec![0.0f64; nb];
            let mut tl: Vec<u32> = Vec::new();
            for i in (0..self.item.len()).filter(|&i| phi[i] > 0.0) {
                for l in self.ip[i] as usize..self.ip[i + 1] as usize {
                    for e in self.lp[l] as usize..self.lp[l + 1] as usize {
                        let k = self.eb[e] as usize;
                        if act[k] {
                            if m[k] == f64::INFINITY {
                                tl.push(k as u32);
                            }
                            m[k] = m[k].min(v[l] - val[e]);
                        }
                    }
                }
                for k in tl.drain(..) {
                    loss[k as usize] += (phi[i] - m[k as usize]).max(0.0);
                    m[k as usize] = f64::INFINITY;
                }
            }
            let rm: Vec<usize> = (0..nb).filter(|&k| act[k] && cap[k] - loss[k] > 1e-9).collect();
            let done = g > tol || rm.is_empty();
            b = Some(Best { g, act: act.clone(), phi, v });
            if done {
                return b.unwrap();
            }
            rm.iter().for_each(|&k| act[k] = false);
        }
    }

    fn vals(&self, f: F) -> (Vec<f64>, Vec<f64>) {
        (self.eb.iter().zip(&self.ew).map(|(&k, &w)| self.fv(f, k as usize, w)).collect(), (0..self.r.len()).map(|k| if self.usable[k] { self.cap(f, k, self.a[k]) } else { 0.0 }).collect())
    }

    /// 関数 `f` で矛盾・固定を探す
    fn run(&self, f: F, d: &Domain, p: &MipProblem, ask: Ask, out: &mut Vec<Found>, obj: &[(usize, f64)], slack: f64) -> bool {
        let (val, cap) = self.vals(f);
        let tol = Self::tol(f);
        // 開閉の列に費用があれば、箱全部で足りない分を開ける費用
        if slack.is_finite() && self.close.iter().any(|y| y.is_some_and(|y| p.cost[y as usize] > 0.0)) {
            if let Some(why) = self.cover(f, &val, &cap, d, p, obj, slack) {
                out.push(Found { fix: None, why });
                return true;
            }
        }
        let b = self.best(&val, &cap, tol);
        if b.g > tol {
            out.push(Found { fix: None, why: Some(self.explain(f, &b, b.g - tol, None, d, p)) });
            return true;
        }
        self.fixes(&b, &cap, tol, ask, out, &|b, s, i| Some(self.explain(f, b, s, i, d, p)));
        false
    }

    #[allow(clippy::type_complexity)]
    fn fixes(&self, b: &Best, cap: &[f64], tol: f64, ask: Ask, out: &mut Vec<Found>, why: &dyn Fn(&Best, f64, Option<usize>) -> Option<Vec<Lit>>) {
        let mut n = 0;
        let mut w = |s: f64, i: Option<usize>| {
            n += 1;
            if n <= ask.why_fix { why(b, s, i) } else { None }
        };
        for i in 0..self.item.len() {
            for l in self.ip[i] as usize..self.ip[i + 1] as usize {
                let s = b.g + b.v[l] - b.phi[i];
                if s > tol {
                    out.push(Found { fix: Some(self.pk.lits[self.lid[l] as usize].lit(false)), why: w(s - tol, Some(i)) });
                }
            }
        }
        for (k, y) in self.close.iter().enumerate() {
            if let Some(y) = y.filter(|_| b.act[k] && b.g + cap[k] > tol) {
                out.push(Found { fix: Some((y as usize, false, 1.0)), why: w(b.g + cap[k] - tol, None) });
            }
        }
    }

    /// 開いていない箱を開ける費用の下限が、目的の余り `slack` を越えるか。越えれば理由
    #[allow(clippy::too_many_arguments)]
    fn cover(&self, f: F, val: &[f64], cap: &[f64], d: &Domain, p: &MipProblem, obj: &[(usize, f64)], slack: f64) -> Option<Option<Vec<Lit>>> {
        let v: Vec<f64> = (0..self.lid.len()).map(|l| (self.lp[l] as usize..self.lp[l + 1] as usize).filter(|&e| self.usable[self.eb[e] as usize]).map(|e| val[e]).sum()).collect();
        let phi: Vec<f64> = (0..self.item.len()).map(|i| v[self.ip[i] as usize..self.ip[i + 1] as usize].iter().fold(f64::INFINITY, |a, &b| a.min(b))).collect();
        let mut y: std::collections::BTreeMap<u32, f64> = Default::default();
        let mut open = 0.0;
        for k in (0..cap.len()).filter(|&k| self.usable[k]) {
            match self.close[k].filter(|&y| p.cost[y as usize] > 0.0) {
                Some(j) => *y.entry(j).or_insert(0.0) += cap[k],
                None => open += cap[k],
            }
        }
        let need = phi.iter().sum::<f64>() - open - Self::tol(f);
        if need <= 0.0 {
            return None;
        }
        let mut q: Vec<(f64, f64)> = y.iter().filter(|e| *e.1 > 0.0).map(|(&j, &c)| (p.cost[j as usize], c)).collect();
        // 分数の被覆
        q.sort_by(|a, b| (a.0 * b.1).total_cmp(&(b.0 * a.1)));
        let (mut left, mut c1) = (need, 0.0);
        for &(c, a) in &q {
            let t = (left / a).min(1.0);
            c1 += c * t;
            left -= a * t;
            if left <= 1e-12 {
                break;
            }
        }
        // 本数の下限 × 安い順
        q.sort_by(|a, b| b.1.total_cmp(&a.1));
        let mut s = 0.0;
        let k = q.iter().take_while(|t| { let g = s < need; s += t.1; g }).count();
        let mut cs: Vec<f64> = q.iter().map(|t| t.0).collect();
        cs.sort_by(f64::total_cmp);
        let c2: f64 = cs[..k].iter().sum();
        if left > 1e-9 {
            // 全部開けても足りない (普通の矛盾。下の `best` が見る)
            return None;
        }
        (c1.max(c2) > slack).then(|| {
            let b = Best { g: 0.0, act: self.usable.clone(), phi, v };
            let mut w = self.explain(f, &b, 0.0, None, d, p);
            for &(j, c) in obj {
                if c > 0.0 && d.lo[j] > p.col_lo[j] {
                    w.push((j, false, d.lo[j]));
                } else if c < 0.0 && d.up[j] < p.col_up[j] {
                    w.push((j, true, d.up[j]));
                }
            }
            Some(dedup(w, d))
        })
    }

    /// 矛盾 (余り `sl` だけ緩めてよい) の理由。`skip` の品物は 1 つの列に決めたとみなすので、その残りの列は理由に入れない
    fn explain(&self, f: F, b: &Best, sl: f64, skip: Option<usize>, d: &Domain, p: &MipProblem) -> Vec<Lit> {
        let pk = self.pk;
        let at: HashMap<u32, usize> = self.fam.bins.iter().enumerate().filter(|e| b.act[e.0]).map(|(k, &g)| (g, k)).collect();
        let mut caps: Vec<Lit> = Vec::new();
        // そろえた容量は使える箱全部の最大で決まるが、足した塊は箱ごとの容量で決まるので、理由は J の箱の容量だけでよい (大きさは大きくしても正しい)
        let mut ones: Vec<u32> = Vec::new();
        let keep = matches!(f, F::Rest(_));
        let mut seen: HashMap<u32, ()> = HashMap::default();
        for &g in at.keys() {
            pk.bins[g as usize].cap_lits(d, p, &mut caps);
            for &(l, _, _) in &pk.bins[g as usize].lits {
                if pk.lits[l as usize].val(d) == Val::One && seen.insert(l, ()).is_none() {
                    ones.push(l);
                }
            }
        }
        // 品物ごとの、消えた列のうち必要量より小さいもの
        let mut dead: Vec<(usize, u32, f64)> = Vec::new();
        for (i, &it) in self.item.iter().enumerate() {
            if skip == Some(i) || b.phi[i] <= 0.0 {
                continue;
            }
            for &l in &pk.items[it as usize] {
                let t = &pk.lits[l as usize];
                if t.val(d) == Val::Zero {
                    let v: f64 = t.bins.iter().filter_map(|(g, w)| at.get(g).map(|&k| self.fv(f, k, *w))).sum();
                    if v < b.phi[i] - 1e-12 {
                        dead.push((i, l, v));
                    }
                }
            }
        }
        // 始めから成り立つ文字を除く
        let mut ls: Vec<Lit> = ones.iter().map(|o| pk.lits[*o as usize].lit(true)).collect();
        ls.extend(dead.iter().map(|t| pk.lits[t.1 as usize].lit(false)));
        let lv = d.lit_pos_levels(&ls);
        let no = ones.len();
        let mut sl = sl.max(0.0);
        // 決まった品物: 塊から外して余りで払えるものを、損の小さい順に外す
        let mut com: HashMap<usize, i64> = at.values().map(|&k| (k, self.a[k])).collect();
        let mut out = caps;
        let loss1 = |l: u32, com: &HashMap<usize, i64>| -> f64 {
            pk.lits[l as usize].bins.iter().filter_map(|(g, w)| at.get(g).map(|k| (*k, *w))).map(|(k, w)| self.cap(f, k, com[&k] - w) - self.cap(f, k, com[&k])).sum()
        };
        let mut o: Vec<(f64, u32)> = ones.iter().enumerate().filter(|e| lv[e.0].1 > 0).map(|(_, &t)| (loss1(t, &com), t)).collect();
        o.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        for (_, l) in o {
            let c = loss1(l, &com);
            if !keep && c <= sl {
                sl -= c.max(0.0);
                for (g, w) in &pk.lits[l as usize].bins {
                    if let Some(k) = at.get(g) {
                        *com.get_mut(k).unwrap() -= w;
                    }
                }
            } else {
                out.push(pk.lits[l as usize].lit(true));
            }
        }
        // 消えた列: 品物ごとに、v の大きい順に外す。全部外せる品物から
        let mut by: std::collections::BTreeMap<usize, Vec<(f64, u32)>> = Default::default();
        for (q, t) in dead.iter().enumerate() {
            if lv[no + q].1 > 0 {
                by.entry(t.0).or_default().push((t.2, t.1));
            }
        }
        let mut g: Vec<(f64, usize)> = by.iter().map(|(&i, v)| ((b.phi[i] - v.iter().fold(f64::INFINITY, |a, t| a.min(t.0))) / v.len() as f64, i)).collect();
        g.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        for (_, i) in g {
            let mut v = by.remove(&i).unwrap();
            v.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
            let k = v.iter().take_while(|t| b.phi[i] - t.0 <= sl).count();
            if k > 0 {
                sl -= b.phi[i] - v[k - 1].0;
            }
            out.extend(v[k..].iter().map(|t| pk.lits[t.1 as usize].lit(false)));
        }
        dedup(out, d)
    }

    /// 部分和 (種類 `sub`)。返すのは矛盾したか。飛ばした箱の数を `skip` に足す
    fn sub(&self, d: &Domain, p: &MipProblem, ask: Ask, out: &mut Vec<Found>, skip: &mut u64) -> bool {
        let pk = self.pk;
        let nb = self.r.len();
        // 箱ごとの、入りうる品物 (組, 重み, 文字)
        let mut fr: Vec<Vec<(u32, i64, u32)>> = Vec::with_capacity(nb);
        let mut top = self.r.clone();
        let mut gs = vec![0i64; nb];
        for k in 0..nb {
            let q = &pk.bins[self.fam.bins[k] as usize];
            let mut v: Vec<(u32, i64, u32)> = if self.usable[k] { q.lits.iter().filter(|t| t.1 <= self.r[k] && pk.lits[t.0 as usize].val(d) == Val::Free).map(|t| (t.2, t.1, t.0)).collect() } else { Vec::new() };
            v.sort_unstable();
            let mut mx = 0i64;
            for c in v.chunk_by(|a, b| a.0 == b.0) {
                mx += c.last().unwrap().1;
            }
            gs[k] = v.iter().fold(0, |a, t| gcd(a, t.1));
            if !self.usable[k] || v.is_empty() {
                top[k] = 0;
            } else if mx <= self.r[k] {
                top[k] = mx;
            } else if self.r[k] / gs[k] >= BITS {
                *skip += 1;
            } else {
                let n = (self.r[k] / gs[k]) as usize;
                let mut s = Bits::one(n);
                for c in v.chunk_by(|a, b| a.0 == b.0) {
                    s = s.step(c.iter().map(|t| (t.1 / gs[k]) as usize));
                }
                top[k] = s.last_le(n).unwrap() as i64 * gs[k];
            }
            fr.push(v);
        }
        let whole = |act: &[bool], own: Option<usize>| -> Vec<Lit> {
            let mut w = Vec::new();
            if let Some(k) = own {
                pk.bins[self.fam.bins[k] as usize].low_lits(d, p, &mut w);
            }
            for k in (0..nb).filter(|&k| act[k]) {
                let q = &pk.bins[self.fam.bins[k] as usize];
                q.cap_lits(d, p, &mut w);
                for t in &q.lits {
                    let l = &pk.lits[t.0 as usize];
                    match l.val(d) {
                        Val::One => w.push(l.lit(true)),
                        Val::Zero => w.push(l.lit(false)),
                        Val::Free => {}
                    }
                }
            }
            for &i in &self.item {
                w.extend(pk.items[i as usize].iter().map(|&l| &pk.lits[l as usize]).filter(|l| l.val(d) == Val::Zero).map(|l| l.lit(false)));
            }
            dedup(w, d)
        };
        let mut lb = vec![0i64; nb];
        let mut act = vec![false; nb];
        if self.fam.same {
            let val: Vec<f64> = self.ew.iter().map(|&w| w as f64).collect();
            let cap: Vec<f64> = top.iter().map(|&u| u as f64).collect();
            let b = self.best(&val, &cap, 0.5);
            if b.g > 0.5 {
                out.push(Found { fix: None, why: Some(whole(&b.act, None)) });
                return true;
            }
            self.fixes(&b, &cap, 0.5, ask, out, &|b, _, _| Some(whole(&b.act, None)));
            for k in (0..nb).filter(|&k| b.act[k]) {
                lb[k] = (top[k] as f64 + b.g - 0.5).ceil() as i64;
            }
            act = b.act;
        }
        for k in (0..nb).filter(|&k| self.usable[k] && !fr[k].is_empty()) {
            let q = &pk.bins[self.fam.bins[k] as usize];
            let mut own = false;
            if q.low.is_finite() && q.exact {
                // 行の下側: ほかの列の最大活動量を引いた残り
                let m: f64 = q.oth.iter().chain(&q.ys).map(|&(j, a)| a * if a > 0.0 { d.up[j as usize] } else { d.lo[j as usize] }).sum();
                let l = (q.low - m) * q.s - TOL * (1.0 + q.low.abs()) * q.s;
                if l.is_finite() {
                    let l = l.ceil() as i64 - self.a[k];
                    own = l > lb[k];
                    lb[k] = lb[k].max(l);
                }
            }
            if lb[k] <= 0 {
                continue;
            }
            let g = gs[k];
            if self.r[k] / g >= BITS {
                continue;
            }
            // 容量は入りうる和の最大まで見ればよい
            let mx: i64 = fr[k].chunk_by(|a, b| a.0 == b.0).map(|c| c.last().unwrap().1).sum();
            let n = (self.r[k].min(mx) / g) as usize;
            let l = ((lb[k] + g - 1) / g) as usize;
            let grp: Vec<&[(u32, i64, u32)]> = fr[k].chunk_by(|a, b| a.0 == b.0).collect();
            if (grp.len() + 1) * (n / 64 + 1) > WORDS {
                *skip += 1;
                continue;
            }
            let mut a2 = act.clone();
            a2[k] = true;
            let why = |on: bool| {
                on.then(|| if own { whole(&(0..nb).map(|b| b == k).collect::<Vec<_>>(), Some(k)) } else { whole(&a2, None) })
            };
            // 後ろからの表
            let mut suf = vec![Bits::one(n)];
            for c in grp.iter().rev() {
                let s = suf.last().unwrap().step(c.iter().map(|t| (t.1 / g) as usize));
                suf.push(s);
            }
            if l > n || suf.last().unwrap().last_le(n).is_none_or(|t| t < l) {
                out.push(Found { fix: None, why: why(true) });
                return true;
            }
            let mut pre = Bits::one(n);
            let mut nf = 0;
            for (gi, c) in grp.iter().enumerate() {
                let sf = &suf[grp.len() - 1 - gi];
                // 前の和 s と重み w に対し、[l − s − w, n − s − w] に後ろの和があるか
                let any = |w: usize| pre.iter().take_while(|s| s + w <= n).any(|s| sf.last_le(n - s - w).is_some_and(|t| t + s + w >= l));
                let mut fix = |lit: Lit| {
                    nf += 1;
                    out.push(Found { fix: Some(lit), why: why(nf <= ask.why_fix) });
                };
                if let [t] = c {
                    if !any(0) {
                        fix(pk.lits[t.2 as usize].lit(true));
                    }
                }
                let mut last: Option<(i64, bool)> = None;
                for t in c.iter() {
                    let ok = match last {
                        Some((w, ok)) if w == t.1 => ok,
                        _ => any((t.1 / g) as usize),
                    };
                    last = Some((t.1, ok));
                    if !ok {
                        fix(pk.lits[t.2 as usize].lit(false));
                    }
                }
                pre = pre.step(c.iter().map(|t| (t.1 / g) as usize));
            }
        }
        false
    }

    /// 種類ごとの関数の並び
    fn funcs(&self, tier: usize) -> Vec<F> {
        let cm = (0..self.cc.len()).filter(|&k| self.usable[k]).map(|k| self.cc[k]).max().unwrap_or(0);
        if cm <= 0 {
            return if tier == VOL { vec![F::Rest(Dff::Id)] } else { Vec::new() };
        }
        match tier {
            CLQ => vec![F::Rest(Dff::U(1))],
            VOL => vec![if self.fam.same { F::Raw } else { F::Cap(Dff::Id) }, F::Rest(Dff::Id)],
            _ => {
                let mut ws: Vec<i64> = self.ew.clone();
                ws.extend((0..self.a.len()).filter(|&k| self.usable[k]).map(|k| self.a[k] + self.pad[k]).filter(|&a| a > 0));
                ws.retain(|&w| w < cm);
                ws.sort_unstable();
                ws.dedup();
                // 重みの種類が多すぎれば等間隔に間引く ([`super::packcut`] のまとめた丸めと同じ)
                let st = ws.len().div_ceil(60).max(1);
                let ws: Vec<i64> = ws.into_iter().step_by(st).collect();
                let all = params(&ws, cm, 20, 4);
                if tier == L2 {
                    return all.into_iter().filter(|f| matches!(f, Dff::Mt(..))).map(F::Cap).collect();
                }
                let mut v: Vec<F> = all.into_iter().filter(|f| matches!(f, Dff::U(_) | Dff::Phi(..) | Dff::Ccm(..))).map(F::Cap).collect();
                v.extend((2..=20).map(Dff::U).chain((2..=12).flat_map(|m| [Dff::Mt(1, m), Dff::Phi(1, m), Dff::Ccm(1, m)])).map(F::Rest));
                v
            }
        }
    }

    /// DFF の値は重みの割合の 2 倍を越えないので、2 倍の重みでも足りる組なら l2・dff は調べなくてよい
    fn hopeless(&self) -> bool {
        let nb = self.r.len();
        [true, false].iter().all(|&c| {
            let f = if c { F::Cap(Dff::Id) } else { F::Rest(Dff::Id) };
            let (val, _) = self.vals(f);
            let val: Vec<f64> = val.iter().map(|v| 2.0 * v).collect();
            let cap: Vec<f64> = (0..nb).map(|k| if !self.usable[k] { 0.0 } else if c { if self.cc[k] > 0 { 1.0 - 2.0 * (self.a[k] + self.pad[k]) as f64 / self.cc[k] as f64 } else { 0.0 } } else { self.cap(f, k, self.a[k]) }).collect();
            let b = self.best(&val, &cap, f64::INFINITY);
            let mx = (0..self.item.len()).flat_map(|i| (self.ip[i] as usize..self.ip[i + 1] as usize).map(move |l| (i, l))).map(|(i, l)| b.v[l] - b.phi[i]).fold(1.0, f64::max);
            b.g + mx <= 0.0
        })
    }

    fn tier(&self, ask: Ask, d: &Domain, p: &MipProblem, obj: &[(usize, f64)], slack: f64, out: &mut Vec<Found>, skip: &mut u64) -> bool {
        if ask.tier == SUB {
            return self.sub(d, p, ask, out, skip);
        }
        if matches!(ask.tier, L2 | DFF) && self.hopeless() {
            return false;
        }
        self.funcs(ask.tier).into_iter().any(|f| self.run(f, d, p, ask, out, obj, slack))
    }
}

/// 同じ文字と、始めから (決定の前から) 成り立つ文字を除く
fn dedup(mut v: Vec<Lit>, d: &Domain) -> Vec<Lit> {
    v.sort_by(|a, b| (a.0, a.1).cmp(&(b.0, b.1)));
    v.dedup_by(|a, b| (a.0, a.1) == (b.0, b.1));
    let lv = d.lit_pos_levels(&v);
    v.into_iter().zip(lv).filter(|e| e.1 .1 > 0).map(|e| e.0).collect()
}

fn gcd(a: i64, b: i64) -> i64 {
    if b == 0 { a } else { gcd(b, a % b) }
}

/// 0..=n の和の集まり
struct Bits {
    w: Vec<u64>,
    n: usize,
}

impl Bits {
    fn one(n: usize) -> Bits {
        let mut w = vec![0; n / 64 + 1];
        w[0] = 1;
        Bits { w, n }
    }
    /// 重みのどれか 1 つを足すか、足さない
    fn step(&self, ws: impl Iterator<Item = usize>) -> Bits {
        let mut o = self.w.clone();
        let mut last = usize::MAX;
        for s in ws {
            if s == last || s > self.n {
                continue;
            }
            last = s;
            let (q, r) = (s / 64, s % 64);
            for i in q..o.len() {
                let mut v = self.w[i - q] << r;
                if r > 0 && i > q {
                    v |= self.w[i - q - 1] >> (64 - r);
                }
                o[i] |= v;
            }
        }
        let x = self.n % 64;
        if x < 63 {
            *o.last_mut().unwrap() &= (1u64 << (x + 1)) - 1;
        }
        Bits { w: o, n: self.n }
    }
    fn last_le(&self, m: usize) -> Option<usize> {
        let m = m.min(self.n);
        let mut i = m / 64;
        let mut v = self.w[i] & (u64::MAX >> (63 - m % 64));
        loop {
            if v != 0 {
                return Some(i * 64 + 63 - v.leading_zeros() as usize);
            }
            if i == 0 {
                return None;
            }
            i -= 1;
            v = self.w[i];
        }
    }
    fn iter(&self) -> impl Iterator<Item = usize> + '_ {
        self.w.iter().enumerate().flat_map(|(i, &w)| {
            let mut v = w;
            std::iter::from_fn(move || {
                (v != 0).then(|| {
                    let b = v.trailing_zeros() as usize;
                    v &= v - 1;
                    i * 64 + b
                })
            })
        })
    }
}

/// 影の矛盾の下にいる印: 位置、種類、そのときの LCG の秒 (ナノ秒) と衝突の数
#[derive(Clone, Copy)]
struct Dead {
    at: usize,
    tier: usize,
    t0: u64,
    c0: u64,
}

#[derive(Default)]
struct St {
    det_ns: u64,
    runs: u64,
    run_ns: u64,
    /// 今の LCG の衝突、固定点の節点、箱の触れた節点、影の矛盾の下の節点、秒の上限で休んだ節点 (種類ごと)
    conf: u64,
    fix: u64,
    touch: u64,
    dead_fix: u64,
    rest: [u64; NT],
    eval: [u64; NT],
    skip: u64,
    /// 種類ごと: 影の矛盾、うち決定の前 (下界を上げる役では仮定だけの段) のもの、固定 (0-1 列を 0 に・1 に)、固定が出た節点
    sc: [u64; NT],
    sc0: [u64; NT],
    st: [[u64; 2]; NT],
    st_fix: [u64; NT],
    /// 最初の「決定の前の矛盾」の (種類, 始めからの秒, 打ち切り値)
    first0: Option<(usize, f64, f64)>,
    /// 手間 (ナノ秒): 構造の写し、種類ごと、解析、連鎖
    base_ns: u64,
    ns: [u64; NT],
    ana_ns: u64,
    cas_ns: u64,
    /// 影の矛盾の下で LCG が使った秒 (ナノ秒) と衝突、連鎖の矛盾の下の同じもの
    dead_ns: [u64; NT],
    dead_conf: [u64; NT],
    cas: u64,
    cas_conf: u64,
    cdead_ns: u64,
    cdead_conf: u64,
    /// 説明 (clq を除く影の矛盾): 数、理由の文字の数、理由の段の数、決定の深さ、解析した数、1-UIP の節の長さ・段の数、決定だけの組の長さ、上限を越えた数
    ex: [u64; 9],
    /// 固定の理由 (節点で最初の 1 つ): 数、文字、段、深さ
    fx: [u64; 4],
    /// 今の道の学んだ節: 数、長さ、段の数
    cl: [u64; 3],
    bad_sol: u64,
    ok_sol: u64,
    /// ほかの知識 (学んだ節・学んだ線形の行) の手間 (数) と成果
    others: [u64; 2],
}

/// 探索役が持つ影の数え
pub(crate) struct PackLcg {
    pk: Option<Pk>,
    key: (usize, usize, usize),
    pos: usize,
    dead: Option<Dead>,
    cdead: Option<Dead>,
    memo: HashMap<(usize, bool), (usize, f64)>,
    undo: Vec<(usize, (usize, bool))>,
    stamp: Vec<u64>,
    now: u64,
    u: f64,
    /// 打ち切り値が締まってから全部を調べた位置 (そこより上へ戻ったら、また全部を調べる)
    u_at: Option<usize>,
    t_run: Option<Instant>,
    born: Instant,
    s: St,
}

/// 解析にかける影の矛盾
pub(crate) struct Shadow {
    pub why: Vec<Lit>,
}

impl PackLcg {
    pub(crate) fn make() -> Option<Box<PackLcg>> {
        // 後戻りの印 ([`Domain::take_low_water_lr`]) を [`super::leafrow`] と分け合うので、一緒には回さない
        (on() && super::leafrow::every() == 0 && super::leafrow::mode().is_none()).then(|| {
            Box::new(PackLcg { pk: None, key: (0, 0, 0), pos: 0, dead: None, cdead: None, memo: Default::default(), undo: Vec::new(), stamp: Vec::new(), now: 0, u: f64::INFINITY, u_at: None, t_run: None, born: Instant::now(), s: St::default() })
        })
    }

    fn shadow_ns(&self) -> u64 {
        self.s.base_ns + self.s.ns.iter().sum::<u64>() + self.s.ana_ns + self.s.cas_ns
    }
    /// LCG が使ったナノ秒 (影を除く)
    fn clock(&self) -> u64 {
        (self.s.run_ns + self.t_run.map_or(0, |t| t.elapsed().as_nanos() as u64)).saturating_sub(self.shadow_ns())
    }

    pub(crate) fn begin_run(&mut self, p: &MipProblem) {
        let k = (p as *const MipProblem as usize, p.n, p.m);
        if self.key != k {
            self.end_dead(true);
            self.end_dead(false);
            self.key = k;
            self.pos = 0;
            self.memo.clear();
            self.undo.clear();
            let t = Instant::now();
            self.pk = detect(p);
            self.s.det_ns += t.elapsed().as_nanos() as u64;
            if let Some(q) = self.pk.as_ref().filter(|_| self.s.runs == 0) {
                eprintln!(
                    "PACKLCG: detect who {} n {} m {} items {} bins {} ys {} fams {} famitems {} lits {} exact {}",
                    std::thread::current().name().unwrap_or("?"), p.n, p.m, q.items.len(), q.bins.len(), q.bins.iter().filter(|b| !b.ys.is_empty()).count(), q.fams.len(), q.fams.iter().map(|f| f.items.len()).max().unwrap_or(0), q.lits.len(), q.bins.iter().filter(|b| b.exact).count()
                );
            }
        }
        self.s.runs += 1;
        self.t_run = Some(Instant::now());
    }

    pub(crate) fn end_run(&mut self, work: u64, gain: u64) {
        if let Some(t) = self.t_run.take() {
            self.s.run_ns += t.elapsed().as_nanos() as u64;
        }
        self.s.others[0] += work;
        self.s.others[1] = gain;
    }

    fn end_dead(&mut self, main: bool) {
        let (t, c) = (self.clock(), self.s.conf);
        if let Some(q) = if main { self.dead.take() } else { self.cdead.take() } {
            let (ns, cf) = (t.saturating_sub(q.t0), c - q.c0);
            if main {
                self.s.dead_ns[q.tier] += ns;
                self.s.dead_conf[q.tier] += cf;
            } else {
                self.s.cdead_ns += ns;
                self.s.cdead_conf += cf;
            }
        }
    }

    fn sync(&mut self, d: &mut Domain) {
        let low = d.take_low_water_lr();
        self.pos = self.pos.min(low);
        if self.u_at.is_some_and(|a| a > low) {
            self.pos = 0;
        }
        if self.dead.is_some_and(|q| q.at > low) {
            self.end_dead(true);
        }
        if self.cdead.is_some_and(|q| q.at > low) {
            self.end_dead(false);
        }
        while self.undo.last().is_some_and(|e| e.0 > low) {
            let (_, k) = self.undo.pop().unwrap();
            self.memo.remove(&k);
        }
    }

    pub(crate) fn on_conflict(&mut self, d: &mut Domain) {
        self.sync(d);
        self.s.conf += 1;
    }

    /// 打ち切り値より良い解 `x` が出た: 影の矛盾の下でないこと、影の固定を破っていないことを見張る
    pub(crate) fn on_sol(&mut self, d: &mut Domain, x: &[f64]) {
        self.sync(d);
        let bad = self.dead.is_some() || self.cdead.is_some() || self.memo.iter().any(|(&(j, up), &(_, v))| if up { x[j] > v + 0.5 } else { x[j] < v - 0.5 });
        self.s.bad_sol += u64::from(bad);
        self.s.ok_sol += u64::from(!bad);
    }

    pub(crate) fn note_learned(&mut self, len: u64, lbd: u64) {
        for (a, b) in self.s.cl.iter_mut().zip([1, len, lbd]) {
            *a += b;
        }
    }

    /// 今の道の伝播が固定点に着いた節点 (矛盾なし) で判定を走らせる。解析にかける影の矛盾があれば返す
    pub(crate) fn check(&mut self, d: &mut Domain, p: &MipProblem, obj: &[(usize, f64)], u: f64, dep: usize, pre: bool) -> Option<Shadow> {
        self.sync(d);
        self.s.fix += 1;
        self.pk.as_ref()?;
        if self.dead.is_some() {
            self.s.dead_fix += 1;
            return None;
        }
        let t0 = Instant::now();
        let clock = self.clock();
        let pk = self.pk.take().unwrap();
        self.now += 1;
        let now = self.now;
        self.stamp.resize(pk.fams.len(), 0);
        let mut fams: Vec<u32> = Vec::new();
        let mut push = |f: u32| {
            if self.stamp[f as usize] != now {
                self.stamp[f as usize] = now;
                fams.push(f);
            }
        };
        let at = d.stack_len();
        if u < self.u || self.pos == 0 {
            self.u_at = Some(at);
            self.u = u;
            (0..pk.fams.len() as u32).for_each(&mut push);
        } else {
            for (j, _, _) in d.changes_since(self.pos) {
                pk.col_bins[j].iter().flat_map(|&b| &pk.bin_fams[b as usize]).for_each(|&f| push(f));
            }
        }
        self.pos = at;
        if fams.is_empty() {
            self.s.base_ns += t0.elapsed().as_nanos() as u64;
            self.pk = Some(pk);
            return None;
        }
        self.s.touch += 1;
        if self.s.base_ns > clock || self.s.ns[CLQ] > clock {
            self.s.rest[CLQ] += 1;
            self.s.base_ns += t0.elapsed().as_nanos() as u64;
            self.pk = Some(pk);
            return None;
        }
        let slack = if u.is_finite() {
            let m: f64 = obj.iter().map(|&(j, c)| c * if c > 0.0 { d.lo[j] } else { d.up[j] }).sum();
            u - m + TOL * (1.0 + u.abs())
        } else {
            f64::INFINITY
        };
        let evs: Vec<Ev> = fams.iter().map(|&f| Ev::new(&pk, &pk.fams[f as usize], d)).collect();
        self.s.base_ns += t0.elapsed().as_nanos() as u64;
        let mut hit: Option<(usize, Vec<Lit>)> = None;
        let mut any = false;
        'tier: for t in 0..NT {
            if t != CLQ && self.s.ns[t] > clock {
                self.s.rest[t] += 1;
                continue;
            }
            self.s.eval[t] += 1;
            let t1 = Instant::now();
            let mut out: Vec<Found> = Vec::new();
            let bad = evs.iter().any(|e| e.tier(Ask { tier: t, why_fix: usize::from(t != CLQ) }, d, p, obj, slack, &mut out, &mut self.s.skip));
            self.s.ns[t] += t1.elapsed().as_nanos() as u64;
            if bad {
                hit = Some((t, out.pop().and_then(|f| f.why).unwrap_or_default()));
                break 'tier;
            }
            let mut new = false;
            for f in out {
                let (j, up, v) = f.fix.unwrap();
                if self.memo.contains_key(&(j, up)) {
                    continue;
                }
                self.memo.insert((j, up), (t, v));
                self.undo.push((at, (j, up)));
                self.s.st[t][usize::from(!up)] += 1;
                if let Some(w) = f.why.filter(|_| !new && t != CLQ) {
                    for (a, b) in self.s.fx.iter_mut().zip([1, w.len() as u64, levels(d, &w), dep as u64]) {
                        *a += b;
                    }
                }
                new = true;
            }
            self.s.st_fix[t] += u64::from(new);
            any |= new && t != CLQ;
        }
        drop(evs);
        self.pk = Some(pk);
        if let Some((t, why)) = hit {
            self.s.sc[t] += 1;
            if pre {
                self.s.sc0[t] += 1;
                if t != CLQ && self.s.first0.is_none() {
                    self.s.first0 = Some((t, self.born.elapsed().as_secs_f64(), u));
                }
            }
            self.dead = Some(Dead { at, tier: t, t0: self.clock(), c0: self.s.conf });
            if t == CLQ {
                return None;
            }
            for (a, b) in self.s.ex.iter_mut().zip([1, why.len() as u64, levels(d, &why), dep as u64]) {
                *a += b;
            }
            return (dep > 0 && self.s.ana_ns * 10 <= self.clock() && !why.is_empty()).then_some(Shadow { why });
        }
        // 連鎖: 影の固定を写しに入れて行の伝播をし、矛盾するか (LCG の秒の 1 割まで)
        if any && self.cdead.is_none() && self.s.cas_ns * 10 <= self.clock() {
            let t = Instant::now();
            let mut d2 = d.clone();
            let mut m: Vec<(usize, bool, f64)> = self.memo.iter().filter(|e| e.1 .0 != CLQ).map(|(&(j, up), &(_, v))| (j, up, v)).collect();
            m.sort_by(|a, b| (a.0, a.1).cmp(&(b.0, b.1)));
            let f = super::domain::own(move || {
                d2.set_external(true);
                for (j, up, v) in m {
                    if up {
                        d2.tighten_upper(p, j, v);
                    } else {
                        d2.tighten_lower(p, j, v);
                    }
                }
                d2.infeasible || !d2.propagate(p)
            });
            let bad = std::thread::scope(|s| s.spawn(f).join().unwrap_or(false));
            self.s.cas += 1;
            self.s.cas_ns += t.elapsed().as_nanos() as u64;
            if bad {
                self.s.cas_conf += 1;
                self.cdead = Some(Dead { at, tier: 0, t0: self.clock(), c0: self.s.conf });
            }
        }
        None
    }

    /// 影の矛盾を解析した: 1-UIP の節の (長さ, 段の数) と決定だけの組の長さ (上限を越えたら `None`)
    pub(crate) fn note_shadow(&mut self, r: Option<(u64, u64, u64)>, ns: u64) {
        self.s.ana_ns += ns;
        match r {
            Some((l, b, c)) => {
                for (a, b) in self.s.ex[4..].iter_mut().zip([1, l, b, c]) {
                    *a += b;
                }
            }
            None => self.s.ex[8] += 1,
        }
    }

    pub(crate) fn report(&mut self) {
        self.end_dead(true);
        self.end_dead(false);
        if self.pk.is_none() || self.s.fix == 0 {
            return;
        }
        let q = self.pk.as_ref().unwrap();
        let s = &self.s;
        let sec = |v: u64| v as f64 * 1e-9;
        let f0 = s.first0.map_or("null".to_string(), |f| format!("[{}, {:.2}, {}]", f.0, f.1, if f.2.is_finite() { format!("{:.9e}", f.2) } else { "null".into() }));
        eprintln!(
            "PACKLCG: {{\"who\": \"{}\", \"items\": {}, \"bins\": {}, \"fams\": {}, \"runs\": {}, \"det_secs\": {:.4}, \"run_secs\": {:.4}, \"conf\": {}, \"fix\": {}, \"touch\": {}, \"dead_fix\": {}, \"rest\": {:?}, \"eval\": {:?}, \"skip\": {}, \"sc\": {:?}, \"sc0\": {:?}, \"st\": {:?}, \"st_fix\": {:?}, \"first0\": {f0}, \"base_secs\": {:.4}, \"secs\": {:.4?}, \"ana_secs\": {:.4}, \"cas_secs\": {:.4}, \"dead_secs\": {:.4?}, \"dead_conf\": {:?}, \"cas\": [{}, {}, {:.4}, {}], \"ex\": {:?}, \"fx\": {:?}, \"cl\": {:?}, \"bad_sol\": {}, \"ok_sol\": {}, \"others\": {:?}}}",
            std::thread::current().name().unwrap_or("?"), q.items.len(), q.bins.len(), q.fams.len(), s.runs, sec(s.det_ns), sec(s.run_ns), s.conf, s.fix, s.touch, s.dead_fix, s.rest, s.eval, s.skip, s.sc, s.sc0, s.st, s.st_fix,
            sec(s.base_ns), s.ns.map(sec), sec(s.ana_ns), sec(s.cas_ns), s.dead_ns.map(sec), s.dead_conf, s.cas, s.cas_conf, sec(s.cdead_ns), s.cdead_conf, s.ex, s.fx, s.cl, s.bad_sol, s.ok_sol, s.others
        );
    }
}

/// 文字の組が触れる決定の段の数
fn levels(d: &Domain, v: &[Lit]) -> u64 {
    let mut l: Vec<u32> = d.lit_pos_levels(v).iter().map(|e| e.1).filter(|&l| l > 0).collect();
    l.sort_unstable();
    l.dedup();
    l.len() as u64
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Rng(u64);
    impl Rng {
        fn below(&mut self, k: u64) -> u64 {
            self.0 = self.0.wrapping_add(0x9e37_79b9_7f4a_7c15);
            let mut z = self.0;
            z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
            z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
            (z ^ (z >> 31)) % k
        }
        fn of(&mut self, a: i64, b: i64) -> i64 {
            a + self.below((b - a + 1) as u64) as i64
        }
    }

    /// 小さい箱詰め型の問題と、目的の打ち切り値以下の実行可能解の全部 (量の列は最小の値で代表させる)
    fn make(g: &mut Rng) -> (MipProblem, Vec<Vec<f64>>, Option<usize>) {
        let (ni, nb) = (g.of(3, 7) as usize, g.of(2, 4) as usize);
        let kind = g.below(4);
        let cmax = [6, 10, 30, 100][g.below(4) as usize];
        let eq_cap = g.below(2) == 0;
        let c0 = g.of(cmax / 2 + 1, cmax);
        let caps: Vec<i64> = (0..nb).map(|_| if eq_cap { c0 } else { g.of(cmax / 2, cmax) }).collect();
        let half = g.below(3) == 0;
        let w: Vec<i64> = (0..ni).map(|_| if half { g.of(c0 / 3, (2 * c0 / 3).max(c0 / 3)) } else { g.of(1, (c0 * 2 / 3).max(1)) }.max(1)).collect();
        // 列: 品物 i、箱の集まり (帯の型では続いた何本か)、重みの倍率 (箱ごとに違う型)
        let mut cols: Vec<(usize, Vec<(usize, i64)>)> = Vec::new();
        for (i, &wi) in w.iter().enumerate() {
            let n0 = cols.len();
            if kind == 3 {
                let len = g.of(1, 2.min(nb as i64)) as usize;
                for b in 0..=nb - len {
                    cols.push((i, (b..b + len).map(|b| (b, wi)).collect()));
                }
            } else {
                for b in 0..nb {
                    if g.below(5) > 0 {
                        cols.push((i, vec![(b, if kind == 2 { (wi + g.of(-1, 1)).max(1) } else { wi })]));
                    }
                }
            }
            if g.below(8) == 0 || cols.len() < n0 + 2 {
                cols.push((i, vec![]));
                cols.push((i, vec![(0, wi)]));
            }
        }
        let nx = cols.len();
        // 容量の形: 0 決まった値、1 開閉の列 (費用つき)、2 量の最大の列、3 両側のある行
        let form = g.below(4);
        let sc = [1.0, 0.5, 0.1][g.below(3) as usize];
        let n = nx + if form == 1 { nb } else { usize::from(form == 2) };
        let mut cost = vec![0.0; n];
        let mut is_int = vec![true; n];
        let (lo, mut up) = (vec![0.0; n], vec![1.0; n]);
        for c in cost.iter_mut().take(nx) {
            *c = if g.below(3) == 0 { g.of(0, 3) as f64 } else { 0.0 };
        }
        if form == 1 {
            cost[nx..].iter_mut().for_each(|c| *c = g.of(1, 5) as f64);
        } else if form == 2 {
            cost[nx] = 1.0;
            is_int[nx] = false;
            up[nx] = 1e3;
        }
        let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
        let (mut rlo, mut rup) = (Vec::new(), Vec::new());
        for i in 0..ni {
            rows.push((0..nx).filter(|&c| cols[c].0 == i).map(|c| (c, 1.0)).collect());
            rlo.push(1.0);
            rup.push(1.0);
        }
        let neg = g.below(3) == 0;
        for b in 0..nb {
            let mut r: Vec<(usize, f64)> = (0..nx).filter_map(|c| cols[c].1.iter().find(|t| t.0 == b).map(|t| (c, t.1 as f64 * sc))).collect();
            if r.is_empty() {
                continue;
            }
            let c = caps[b] as f64 * sc;
            let (mut l, mut u) = (f64::NEG_INFINITY, c);
            match form {
                1 => { r.push((nx + b, -c)); u = 0.0; }
                2 => { r.push((nx, -1.0)); u = 0.0; }
                3 => l = c - g.of(0, caps[b] / 2) as f64 * sc,
                _ => {}
            }
            if neg {
                r.iter_mut().for_each(|t| t.1 = -t.1);
                (l, u) = (-u, -l);
            }
            rows.push(r);
            rlo.push(l);
            rup.push(u);
        }
        let p = MipProblem::from_rows(lo, up, cost, 0.0, 1.0, is_int, rows, rlo, rup);
        // 全列挙
        let mut sols = Vec::new();
        let of: Vec<Vec<usize>> = (0..ni).map(|i| (0..nx).filter(|&c| cols[c].0 == i).collect()).collect();
        let mut k = vec![0usize; ni];
        'all: loop {
            let mut load = vec![0i64; nb];
            let mut x = vec![0.0; n];
            for i in 0..ni {
                let c = of[i][k[i]];
                x[c] = 1.0;
                cols[c].1.iter().for_each(|t| load[t.0] += t.1);
            }
            if form == 2 {
                x[nx] = *load.iter().max().unwrap() as f64 * sc;
                sols.push(x);
            } else {
                for ys in 0..if form == 1 { 1usize << nb } else { 1 } {
                    if form == 1 {
                        (0..nb).for_each(|b| x[nx + b] = (ys >> b & 1) as f64);
                    }
                    if p.is_feasible(&x, 1e-9) {
                        sols.push(x.clone());
                    }
                }
            }
            for i in 0..ni {
                k[i] += 1;
                if k[i] < of[i].len() {
                    continue 'all;
                }
                k[i] = 0;
            }
            break;
        }
        (p, sols, (form == 2).then_some(nx))
    }

    fn holds(x: &[f64], l: &Lit) -> bool {
        if l.1 { x[l.0] <= l.2 + 1e-7 } else { x[l.0] >= l.2 - 1e-7 }
    }

    /// 影の矛盾の節点に解がなく、影の固定がどの解でも成り立ち、理由の文字だけからも同じことが言える (全列挙)
    #[test]
    fn shadow_findings_hold_for_every_solution() {
        let n: u64 = std::env::var("PACKLCG_FUZZ").ok().and_then(|v| v.parse().ok()).unwrap_or(600);
        let s0: u64 = std::env::var("PACKLCG_SEED").ok().and_then(|v| v.parse().ok()).unwrap_or(0);
        let (mut nc, mut nf, mut nodes, mut cov) = ([0u64; NT], [0u64; NT], 0u64, 0u64);
        for seed in s0..s0 + n {
            let mut g = Rng(seed);
            let (p, sols, h) = make(&mut g);
            let Some(pk) = detect(&p) else { continue };
            // 打ち切り値: 目的の値のどれか、またはその少し下
            let mut zs: Vec<f64> = sols.iter().map(|x| p.objective(x)).collect();
            zs.sort_by(f64::total_cmp);
            let u = if g.below(4) == 0 || zs.is_empty() { f64::INFINITY } else { zs[(g.below(zs.len() as u64) as usize).min(g.below(zs.len() as u64) as usize)] - [0.0, 0.5, 1.0][g.below(3) as usize] };
            let sols: Vec<&Vec<f64>> = sols.iter().filter(|x| p.objective(x) <= u + 1e-9).collect();
            let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
            for _ in 0..6 {
                let mut d = Domain::new(&p);
                // 量の上限は、始めから (打ち切り値) か、決定 (下界を上げる役の仮定) として置く
                let late = g.below(2) == 0;
                if let Some(h) = h.filter(|_| u.is_finite()) {
                    d.set_external(!late);
                    d.tighten_upper(&p, h, u);
                    d.set_external(false);
                }
                if d.infeasible || !d.propagate(&p) {
                    continue;
                }
                for _ in 0..g.below(6) {
                    nodes += 1;
                    let cons: Vec<&&Vec<f64>> = sols.iter().filter(|x| (0..p.n).all(|j| x[j] >= d.lo[j] - 1e-7 && (x[j] <= d.up[j] + 1e-7))).collect();
                    let slack = if u.is_finite() { u + 1e-6 - obj.iter().map(|&(j, c)| c * if c > 0.0 { d.lo[j] } else { d.up[j] }).sum::<f64>() } else { f64::INFINITY };
                    for f in &pk.fams {
                        let e = Ev::new(&pk, f, &d);
                        for t in 0..NT {
                            let mut out = Vec::new();
                            let mut sk = 0;
                            e.tier(Ask { tier: t, why_fix: usize::MAX }, &d, &p, &obj, slack, &mut out, &mut sk);
                            for q in out {
                                let why = q.why.expect("理由");
                                assert!(why.iter().all(|l| if l.1 { d.up[l.0] <= l.2 + 1e-9 } else { d.lo[l.0] >= l.2 - 1e-9 }), "種 {seed} 種類 {t}: 理由が今の定義域で成り立たない");
                                match q.fix {
                                    None => {
                                        nc[t] += 1;
                                        cov += u64::from(slack.is_finite() && t < SUB);
                                        assert!(cons.is_empty(), "種 {seed} 種類 {t}: 解のある節点で矛盾");
                                        assert!(!sols.iter().any(|x| why.iter().all(|l| holds(x, l))), "種 {seed} 種類 {t}: 理由 {why:?} を満たす解がある");
                                    }
                                    Some(l) => {
                                        nf[t] += 1;
                                        assert!(cons.iter().all(|x| holds(x, &l)), "種 {seed} 種類 {t}: 固定 {l:?} を破る解がある");
                                        assert!(sols.iter().all(|x| holds(x, &l) || !why.iter().all(|w| holds(x, w))), "種 {seed} 種類 {t}: 固定 {l:?} の理由 {why:?} が足りない");
                                    }
                                }
                            }
                        }
                    }
                    let fr: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j] && d.lo[j] < d.up[j]).collect();
                    if fr.is_empty() {
                        break;
                    }
                    let j = fr[g.below(fr.len() as u64) as usize];
                    if g.below(2) == 0 {
                        d.tighten_lower(&p, j, 1.0);
                    } else {
                        d.tighten_upper(&p, j, 0.0);
                    }
                    if d.infeasible || !d.propagate(&p) {
                        break;
                    }
                }
            }
        }
        eprintln!("節点 {nodes}、矛盾 {nc:?} (打ち切り値つき {cov})、固定 {nf:?}");
        assert!(nc.iter().zip(&nf).all(|(a, b)| a + b > 0));
    }
}
