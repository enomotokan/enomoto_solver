//! 診断 `ENOMOTO_MIP_DYNCOUNT=1` の `POOLCNT` の行 (候補 AD、analysis/dynparam_20261223/poolcuts.md): 待ち行列から取り出したノードで
//! カットのプールから戻すラウンド ([`super::Solver::pool_cut_round`]、本数の上限 `ENOMOTO_T_MIP_POOL_CUTS_PER_NODE`) の成果の数え。道筋・手間の時計は変えない。
//! 上限で切ったカットは LP に入れないので張り付くかは直接には見えない。代わりに、上限までのカットで解き直した LP の点でまだ破れているかを見る
//! (破れていなければ、その点を保ったまま足せるので下界を伸ばさない)。主の木の 1 スレッドだけ (4T では手伝いの分も足される)。

use std::cell::RefCell;

/// ラウンドの組: (ノードで 1 回目 / 2 回目) × (上限に届かない / 上限で切った)
const NC: usize = 4;
const NF: usize = 19;
const NAMES: [&str; NF] = [
    "rounds", "viol", "ret_a", "tight_a", "ret_b", "tight_b", // a = 効き目の順の前半 (上限の半分まで)、b = 後半
    "left", "left_dbl", // 上限で切った本数 / そのうち上限を 2 倍にすれば戻す分
    "still", "still_dbl", "still_rounds", // 解き直した点でまだ破れている数 / 2 倍で戻す分 / 1 本でもあるラウンド
    "pruned", "gain_rounds", "gain_rel", // LP で切れたラウンド / 下界が伸びた / 伸び ÷ (打ち切り値 − 前の値) の和 (切れたら 1)
    "ticks", "next_viol", "next_rounds", // 戻してから解き直しまでの手間 / 解き直した点で破れるプールの全カット / あるラウンド
    "gained_still", "missing", // 伸びて、まだ破れているものがあるラウンド / 解き直しの前に外れた行
];

struct Pend {
    class: usize,
    half: usize,
    obj: f64,
    tk: f64,
    id0: u64,
    left: Left,
}

/// (係数, 右辺, ノルム)、効き目の順
type Left = Vec<(Vec<(usize, f64)>, f64, f64)>;

#[derive(Default)]
struct St {
    /// 直前のラウンドで破れていた数、上限、切ったカット
    cap: Option<(usize, usize, Left)>,
    pend: Option<Pend>,
    c: [[f64; NF]; NC],
}

thread_local! {
    static ST: RefCell<St> = RefCell::new(St::default());
}

/// プールのラウンドの中で: 破れていたカットの全部 (並べる前) から、上限で切る分を控える
pub(crate) fn capture<'a>(viol: &[(f64, usize)], max_cuts: usize, row: impl Fn(usize) -> (&'a [(usize, f64)], f64, f64)) {
    let mut v = viol.to_vec();
    v.sort_unstable_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
    let left = v.iter().skip(max_cuts).map(|&(_, k)| row(k)).map(|(c, r, n)| (c.to_vec(), r, n)).collect();
    ST.with(|s| s.borrow_mut().cap = Some((viol.len(), max_cuts, left)));
}

/// カットを加えたラウンドの始め (`round` はこのノードで何回目か、0 から)
pub(crate) fn begin(round: usize, obj: f64, tk: f64, id0: u64) {
    ST.with(|s| {
        let s = &mut *s.borrow_mut();
        let Some((nv, max, left)) = s.cap.take() else { return };
        let class = 2 * round.min(1) + usize::from(!left.is_empty());
        let c = &mut s.c[class];
        c[0] += 1.0;
        c[1] += nv as f64;
        c[6] += left.len() as f64;
        c[7] += left.len().min(max) as f64;
        s.pend = Some(Pend { class, half: max / 2, obj, tk, id0, left });
    });
}

pub(crate) fn pending() -> bool {
    ST.with(|s| s.borrow().pend.is_some())
}

/// 解き直した後。`tight` は加えた行の (番号, 張り付いているか) の並び、`next` はこの点で破れるプールのカットの数、`max` は上限
pub(crate) fn observe(x: &[f64], obj: f64, limit: f64, tk: f64, tight: &[(u64, bool)], next: usize) {
    ST.with(|s| {
        let s = &mut *s.borrow_mut();
        let Some(p) = s.pend.take() else { return };
        let c = &mut s.c[p.class];
        for &(id, t) in tight.iter().filter(|e| e.0 >= p.id0) {
            let b = usize::from((id - p.id0) as usize >= p.half);
            c[2 + 2 * b] += 1.0;
            c[3 + 2 * b] += f64::from(u8::from(t));
        }
        let mut still = 0;
        for (k, (a, r, n)) in p.left.iter().enumerate() {
            let act: f64 = a.iter().map(|&(j, v)| v * x[j]).sum();
            // [`super::Solver::pool_violated`] と同じ判定
            if (act - r) / n.max(1e-12) > 1e-4 && act - r > 1e-6 * (1.0 + r.abs()) {
                still += 1;
                c[8] += 1.0;
                c[9] += f64::from(u8::from(k < 2 * p.half));
            }
        }
        c[10] += f64::from(u8::from(still > 0));
        let gained = obj > p.obj + 1e-6 * (1.0 + p.obj.abs());
        if gained {
            c[12] += 1.0;
            c[17] += f64::from(u8::from(still > 0));
            if limit.is_finite() && limit > p.obj {
                c[13] += ((obj - p.obj) / (limit - p.obj)).min(1.0);
            }
        }
        c[14] += (tk - p.tk).max(0.0);
        c[15] += next as f64;
        c[16] += f64::from(u8::from(next > 0));
        c[18] += f64::from(u8::from(tight.iter().all(|e| e.0 < p.id0)));
    });
}

/// 解き直しで LP が切れた
pub(crate) fn pruned(tk: f64) {
    ST.with(|s| {
        let s = &mut *s.borrow_mut();
        let Some(p) = s.pend.take() else { return };
        let c = &mut s.c[p.class];
        c[11] += 1.0;
        c[13] += 1.0;
        c[14] += (tk - p.tk).max(0.0);
    });
}

/// 終わりの行 (組ごとに 1 つ)。出した後は 0 に戻す
pub(crate) fn report(nodes: u64) {
    ST.with(|s| {
        let s = std::mem::take(&mut *s.borrow_mut());
        let body: Vec<String> = ["r1", "r1cap", "r2", "r2cap"]
            .iter()
            .zip(s.c.iter())
            .map(|(k, c)| format!("\"{k}\":{{{}}}", NAMES.iter().zip(c).map(|(n, v)| format!("\"{n}\":{v:.6}")).collect::<Vec<_>>().join(",")))
            .collect();
        eprintln!("POOLCNT {{\"nodes\":{nodes},\"clock\":{:.0},{}}}", crate::ticks::total(), body.join(","));
    });
}
