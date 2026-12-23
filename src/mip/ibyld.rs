//! 試作 `ENOMOTO_MIP_IBYLD=文字` (既定では使わない。analysis/nodesep_20261222 の 5.20 節の設計、利用者の承認済みの HEAD5 の依頼 2026-12-22):
//! 含意から作る implied bound カット (implbd) の採り方を、根のカットのループで測った成果で決める。含意の側は
//! `ENOMOTO_MIP_PRBSIMPLE=fn` か `ENOMOTO_MIP_PRBIMPL=1` と組で使う (既定の含意は連続列への含意を残さないので implbd がほとんど出ない)。
//!
//! - 数え (どの文字でも): 根のラウンドで足したカットを族 ([`super::separation::sepprof`] の分離器の番号) ごとに覚え、次のラウンドの
//!   分離の前 (LP を解き直した後) に、その行が張り付いている (論理変数が非基底) かを数える。次の LP の前に外された行は張り付いていないと数える。
//!   あわせて、足してから次の分離までの LP の値の伸びと手間 (手間の時計 [`crate::ticks::total`]) を、そのラウンドで足した本数の割合で族に分ける。
//!   詳しい表示のとき、根の終わりに `MIP: IBYLD` の行で族ごとに出す。
//! - `s` (設計の 2): implbd の張り付いた割合 (それまでの根のラウンドの合計) が、他の族を合わせた張り付いた割合を下回ったら、
//!   次のラウンドから implbd を `forced` にせず、他の族と同じ選び (質の閾値・平行度・本数の上限) で競らせる。上回れば `forced` に戻す。
//!   比べる相手は他の族なので、新しい決め打ちの値はない。最初のラウンド (まだ数えがない) と、implbd か他の族のどちらかがまだ
//!   1 本も足されていない間は、今の既定のとおり `forced` で始める。
//! - `q` (HEAD5 の依頼 2026-12-23、`s` では pg5_34 で 2442 → 2181 本しか減らなかったため): implbd を `forced` のまま、本数に枠を付ける。
//!   次のラウンドの枠 = 前のラウンドで足した implbd のうち、LP を解き直した後に張り付いていた本数。前のラウンドで足した implbd が
//!   全部張り付いていれば枠を外す (実績で広げる)。違反の大きい順に枠まで採る。最初のラウンドは成果がないので枠なし (今のとおり)。
//!   決め打ちの値はない。`s` と一緒に使うと、`s` の判定で選びに通すときも同じ枠を掛ける。
//! - `h` (HEAD5 の依頼 2026-12-23): 根では、implbd の候補に HiGHS 流の選び ([`super::Solver::select_cuts_highs`] と同じ形、点数 = 違反 /
//!   (動いている非零 × ノルム) が最良 × 係数以上、既に選んだ implbd との平行度 0.1 以下) を implbd の中だけで当て、残ったものを `forced` で入れる。
//!   落ちた候補も、違反が残れば次のラウンドでまた候補になる (HiGHS のプールで毎ラウンド選び直すのに近い)。選びの状態 (最良の点数・係数) は
//!   implbd 用に別に持つ (他の族の選びに響かない)。0.1 は HiGHS の値 (`HighsCutPool::separate` の `maxpar`)。pg5_34 の根の 1 ラウンド目で
//!   956 本 → 55 本、pg で 1288 本 → 69 本 (平行度を見なければ 478 本・644 本)。
//! - `c` (`h` と組で使う。HEAD5 の承認 2026-12-23): `h` の選びに掛けるのを、相手が連続列の implbd (非零に連続列を含むもの) だけにする。
//!   一般整数列・0-1 列への implbd は今のとおり `forced` で全部入れる (`h` だけだと P58 1T で mzzv42z 40.7 → 74.6 秒など。
//!   mzzv42z は根のカットの 8 割が一般整数列への implbd)。詳しい表示のとき、ラウンドごとに `MIP: IBYLD h` の行 (連続列の分の候補・残した数、他の分の数)。
//! - 詳しい表示のとき、ラウンドごとに `MIP: IBYLD round` の行 (LP の行の数、前のラウンドで足した implbd と他の族の本数・張り付いた本数・
//!   次の LP までに LP から外れた本数、次の枠)。
//! - `r` (設計の 3): 根のカットのループの終わりに、implbd から足した行のうち今の LP で張り付いていない (論理変数が基底で活動が右辺より小さい)
//!   ものを LP から外す (木に持ち込まない。外し方は [`super::Solver::remove_inactive_cuts`] と同じ形で、まとめたカットの行は外さない)。
//! - サブ MIP では使わない。手間は手間の時計で数えるので、1 スレッドで同じ種なら結果は決まる。

use super::separation::sepprof::{NSRC, SRC_FACE, SRC_IMPLBD};
use std::collections::HashSet;

/// `ENOMOTO_MIP_IBYLD` に文字 `c` が含まれるか (未設定・`0`・`off` なら使わない)
pub(super) fn has(c: char) -> bool {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_IBYLD").filter(|v| *v != "0" && *v != "off").map(|v| v.to_string()))
        .as_deref()
        .is_some_and(|v| v.contains(c))
}

/// 試作を使うか (どれかの文字があれば数える)
pub(super) fn on() -> bool {
    has('s') || has('r') || has('q') || has('h')
}

/// 根のカットのループの間の数え ([`super::separation::SepState`] に置く)
#[derive(Clone, Default)]
pub(super) struct IbYield {
    /// 前のラウンドで足したカットの番号と族
    last: Vec<(u64, u8)>,
    /// 前のラウンドで足す直前の LP の値と手間の時計
    last_obj: f64,
    last_ticks: f64,
    /// 族ごとの、足した本数・次の LP で張り付いていた本数・伸びの按分・手間の按分
    added: [u64; NSRC],
    tight: [u64; NSRC],
    gain: [f64; NSRC],
    work: [f64; NSRC],
    /// implbd から足したカットの番号 (`r` で外す対象)
    pub(super) implbd_ids: HashSet<u64>,
    /// `s`: 今 implbd を選びに通しているか
    pub(super) unforced: bool,
    /// `s`: forced をやめた回数・戻した回数
    switches: [u32; 2],
    /// 表示するか・今の LP の行の数 (表示用。[`Self::observe`] の前に入れる)
    pub(super) verbose: bool,
    pub(super) lp_rows: usize,
    /// `q`: 次のラウンドの implbd の本数の枠 (`None` は枠なし)
    pub(super) quota: Option<usize>,
    /// 数えたラウンドの数
    rounds: u32,
    /// `h`: implbd 用の選びの状態 (最良の点数、係数。始めは HiGHS のプールと同じ 0 と 0.9)
    pub(super) hsel: Option<(f64, f64)>,
}

/// 族の番号 (面の頂点の印を除く)
pub(super) fn family(src: u8) -> u8 {
    src % SRC_FACE
}

impl IbYield {
    /// 足す直前に呼ぶ: 足す行の族と、今の LP の値・手間の時計を覚える
    pub(super) fn before_add(&mut self, fams: Vec<u8>, obj: f64, first_id: u64) {
        self.last = fams.into_iter().enumerate().map(|(k, f)| (first_id + k as u64, f)).collect();
        for &(id, f) in &self.last {
            if f == SRC_IMPLBD {
                self.implbd_ids.insert(id);
            }
        }
        self.last_obj = obj;
        self.last_ticks = crate::ticks::total();
    }

    /// 次の分離の前に呼ぶ: 前のラウンドで足した行が張り付いているかを数え、`s` の判定を更新する。
    /// `tight_of(id)` は、その番号の行が LP にあって張り付いていれば `Some(true)`、緩んでいれば `Some(false)`、もうなければ `None`
    pub(super) fn observe(&mut self, obj: f64, tight_of: impl Fn(u64) -> Option<bool>) {
        if self.last.is_empty() {
            return;
        }
        let dg = if obj.is_finite() && self.last_obj.is_finite() { (obj - self.last_obj).max(0.0) } else { 0.0 };
        let dw = (crate::ticks::total() - self.last_ticks).max(0.0);
        let share = 1.0 / self.last.len() as f64;
        // このラウンドの数え: [implbd, 他の族] × [足した, 張り付いた, 外れた]
        let mut rd = [[0usize; 3]; 2];
        for &(id, f) in &self.last {
            let f = f as usize;
            if f >= NSRC {
                continue;
            }
            let g = (f != SRC_IMPLBD as usize) as usize;
            rd[g][0] += 1;
            self.added[f] += 1;
            match tight_of(id) {
                Some(true) => {
                    self.tight[f] += 1;
                    rd[g][1] += 1;
                }
                Some(false) => {}
                None => rd[g][2] += 1,
            }
            self.gain[f] += dg * share;
            self.work[f] += dw * share;
        }
        self.last.clear();
        self.rounds += 1;
        if has('q') && rd[0][0] > 0 {
            // 足した implbd が全部張り付いていれば枠を外す。そうでなければ張り付いた本数を次の枠にする
            self.quota = if rd[0][1] >= rd[0][0] { None } else { Some(rd[0][1]) };
        }
        if self.verbose {
            eprintln!(
                "MIP: IBYLD round {}: lp rows {}, implbd added {} tight {} gone {}, others added {} tight {} gone {}, gain {:.4e}, work {:.3e}, next quota {}",
                self.rounds, self.lp_rows, rd[0][0], rd[0][1], rd[0][2], rd[1][0], rd[1][1], rd[1][2], dg, dw,
                self.quota.map_or("none".to_string(), |q| q.to_string())
            );
        }
        if has('s') {
            let ib = SRC_IMPLBD as usize;
            let (ot, oa) = (0..NSRC).filter(|&f| f != ib).fold((0u64, 0u64), |(t, a), f| (t + self.tight[f], a + self.added[f]));
            if self.added[ib] > 0 && oa > 0 {
                // 張り付いた割合の比べ: tight_ib / added_ib < ot / oa (掛け算で比べる)
                let unf = (self.tight[ib] as u128) * (oa as u128) < (ot as u128) * (self.added[ib] as u128);
                if unf != self.unforced {
                    self.switches[unf as usize ^ 1] += 1;
                    self.unforced = unf;
                }
            }
        }
    }

    /// 詳しい表示の行 (根の終わり)
    pub(super) fn summary(&self) -> String {
        let names = super::separation::sepprof::SRC_NAMES;
        let mut s = String::new();
        for f in 0..NSRC {
            if self.added[f] > 0 {
                s.push_str(&format!(
                    " {} {}/{} gain {:.4e} work {:.3e}",
                    names[f], self.tight[f], self.added[f], self.gain[f], self.work[f]
                ));
            }
        }
        format!(
            "MIP: IBYLD: tight/added by family:{s}; implbd forced {} (unforced {} times, back {} times), last quota {}",
            !self.unforced, self.switches[0], self.switches[1], self.quota.map_or("none".to_string(), |q| q.to_string())
        )
    }
}
