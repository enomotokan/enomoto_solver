//! 試作 `ENOMOTO_MIP_HYBRID` (既定では使わない、analysis/hybrid_20261202): CP-SAT 型の「役」を、LP の分枝限定法の木と時間を分けて回す。
//! 値の文字:
//! - `l`: 局所探索の役 (FJ + Local-MIP、[`super::t1primal`] の補助のスレッド) を、スレッド数によらず木の間も回す。
//!   1 スレッドの試作 `ENOMOTO_MIP_T1PRIMAL` と同じ時分けを、主と従の木のスレッドがそれぞれ自分の分として持つ。
//!   そのため、局所探索に回る CPU の割合はスレッド数によらず取り分 s になる。
//!   木の暫定解が変わったら補助のスレッドに渡し、Local-MIP はそこから探し直す。
//! - `r`: 局所探索の役を、根のカットのラウンドの合間にも回す (`l` と同じ時分け・同じ補助のスレッド)。60 秒で木に入らない問題が多いため
//!   (analysis/hybrid_20261202 10 節)。4 スレッド以上の根では FJ のスレッドが回っている間は回さない (その分が役に当たる)。
//! - `a`: ALNS-CP の役 (FnawUU の [`super::solver::Solver::alns_cp_timed`]) を、根のカットのラウンドの合間に回す。最初の暫定解が出た直後から
//!   LNS を回すため (60 秒で ALNS-CP が一度も呼ばれない問題が多い、analysis/cuopt_20261202 §5)。貯えは役ごとの [`Bank`] で、取り分は下と同じ式。
//! - `t`: 役の配分を、取り分の式 (下の s) でなく Thompson 抽出にする (README 14 節)。木も 1 本の腕とみなし、呼び口に来るたびに
//!   腕ごとに θ ~ Beta(当たり + 1, 外れ + 1) を引いて、最大の腕を 1 回回す ([`Thompson`])。0.25 も (f + g)/2 も使わない。
//!   木の 1 回は前回の選びからの時間の窓で、当たりは「その窓の間に暫定解か全体の下界の値が変わった」。役の 1 回の長さはその窓の長さ。
//! - `p`: 1 スレッドの根の LP の反復の合間にも局所探索の腕を回す (`t` の Thompson 抽出で、根の LP を木の腕とみなす。README 16 節)。
//! - `e`: 前処理と並べて、元の問題で FJ + Local-MIP の副の流れを回す ([`super::sideflow`]、README 17 節)。
//! - `g`: LCG の探索役 ([`super::lcg::Engine`]) を `t` の腕にする (根のカットの合間と木のノード。根の定義域から始めた 1 つを持ち続けて続きから回す。
//!   当たりは暫定解の改善か閉じたこと。閉じたら木は根に戻るたびに矛盾で終わる。主のスレッドの外側の求解だけ。analysis/lcg_20261202)
//! - `k`: 局所探索の補助のスレッド ([`super::t1primal::spawn_mix`]) の時計を手間にし、FJ・Local-MIP の止まる点と切れ端の長さを手間で数える。
//!   `e` の LCG の探索役も手間の予算で止める (壁時計は期限の安全網だけ)。1 スレッドの副の流れを決定的にする (README 23 節)。
//! - `u`: `t` の役の 1 回を、その役の自然な単位にする (局所探索は FJ の 1 回か Local-MIP の 1 切れ、LCG は次の再スタートまで)。窓の秒は上限だけ。
//!   根の直後の窓は根のカットのループの長さ (17〜22 秒) になり、役の 1 回が 13 秒あまり続いて木に入るのが遅れていた (README 25・26 節)。
//!   ALNS-CP・shaving・LP の潜りは、もともと 1 回が自然な単位である。
//! - `w`: `t` の役の 1 回の長さを、窓の秒 × (その役の当たりの率の事後の平均 / 木の当たりの率の事後の平均) にする ([`Thompson::mean`])。
//!   当たり続ける役は窓より長く、外れ続ける役は短く回す (木と同じ率なら窓と同じ長さ)。定数なし。窓と同じ長さだと、当たり続ける役でも時間の
//!   約半分しか取れなかった (bnatt500 1T: LCG の腕は 37 回すべて当たりで 119 秒、木は 0/37 で 132 秒、analysis/lcg_20261202 18 節)。
//!   自然な単位の役 (ALNS-CP・shaving・LP の潜り) では上限が伸び縮みするだけ。
//! - `f`: `t` の木の窓と役の 1 回の当たりに、「その間に大域的な境界が締まった」(大域的な固定・境界の締め: LCG の単位節、木の根の被約費用による
//!   固定など) を足す。どの腕も同じ定義 ([`super::solver::Solver::global_sig`] の要約が変わったか)。何本締めたかは数えない (当たりか外れかだけ)。
//!   閉じるまで暫定解も下界も出さない役 (bnatt500 の LCG) の進みを、二重に数えずに当たりにする (親の判断、analysis/lcg_20261202 18.6 節)。
//! - `n`: `g` の LCG の腕を、根のカットのラウンドの合間 (hook 0) では出さない (木のノードだけ)。根のカットのループはカットの質を決める段で、
//!   そこで LCG を回すと根の LP とカットの溜めが変わる (neos-662469 1T、analysis/hybrid_20261202 32.2 節。親の依頼 (A))。
//! - `h`: `t` の呼び口を、根のヒューリスティクスの 1 本ごとにも置く (根のカットの合間と同じ扱い。カットのループは終わっているので `n` でも
//!   LCG の腕を出す)。根のヒューリスティクスの間は呼び口がなく、木の最初のノードまで数十秒選ばれないことがあった (chromaticindex512 1T:
//!   根のカットの最後の呼び口 19 秒から木の最初の呼び口 99 秒まで。木の腕の 1 回は、根のヒューリスティクスの 1 本という自然な単位になる。
//!   analysis/lcg_20261202 22 節)
//! - `s`: 目的値の shaving の役 (試作 `ENOMOTO_MIP_OBJSHAVE` の [`super::solver`] の `ShaveShared::try_once`) を、主の木のスレッドが時分けで回す。
//!   貯えは取り分 s × 木のスレッドの数 × 木に入ってからの秒で数え、全 CPU の手間の s の割合を当てる (スレッド数によらない)。
//!
//! 取り分はどちらも s = 役の割合の上限 × h × (f + g) / 2 (T1PRIMAL の 5 版目の形)。違いは h の事前だけ:
//! - h = (当たった回 + 2 p0) / (回した回 + 2)。p0 は整数の部分の割合 ([`p0`])。p0 = 1/2 なら T1PRIMAL の h と同じになる。
//!   README の w = σ(logit p0 + logit 実績) は p0 = 1 (連続のない問題) で 1 に張り付き、外れが続いても下がらない。
//!   そこで、事前の平均 p0・重み 2 のベータ分布の事後平均にした。連続のない問題では当たる前提から始め、外れが続けば 2/(n + 2) で下がる。
//!   連続の多い問題では 0 に近い所から始まり、ほとんど回らない。
//! - f・g は T1PRIMAL と同じ「要る度合い」。f は改善の止まった時間の割合、g はギャップ。どちらも回数 n でならす。
//!
//! 新しい閾値は置かない。役の割合の上限は既存の `ENOMOTO_T_MIP_HEUR_ROLE_FRAC` (0.25) で、4 スレッドのヒューリスティクス役と同じ。

use super::problem::MipProblem;

/// `ENOMOTO_MIP_HYBRID` に文字 `c` が含まれるか
pub(super) fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_HYBRID").is_some_and(|v| v.contains(c))
}

/// 整数の部分の割合 p0 (0〜1)。
/// - 目的に連続列が入らない問題: 整数列の数 / 全列の数。
/// - 目的に連続列が入る問題: 目的の係数の絶対値で数えた整数列の割合を、さらに掛ける (整数を固めても目的の多くが連続で決まる問題では下がる)。
pub(super) fn p0(p: &MipProblem) -> f64 {
    if p.n == 0 {
        return 0.0;
    }
    let nint = (p.is_int.iter().filter(|&&b| b).count() + p.lost_int) as f64;
    let share = nint / p.n_full() as f64;
    let (ci, ca) = (0..p.n).fold((0.0, 0.0), |(ci, ca), j| {
        let a = p.cost[j].abs();
        if p.is_int[j] {
            (ci + a, ca + a)
        } else {
            (ci, ca + a)
        }
    });
    if ca > 0.0 && ci < ca {
        share * ci / ca
    } else {
        share
    }
}

/// 当たる見込み h = (当たった回 + 2 p0) / (回した回 + 2)。事前の平均 p0・重み 2 のベータ分布の事後平均
pub(super) fn hit_rate(hits: f64, n: f64, p0: f64) -> f64 {
    (hits + 2.0 * p0.clamp(0.0, 1.0)) / (n + 2.0)
}

/// 役ごとの時間の貯え (`a` の役が使う。`l`・`r` は [`super::t1primal`]、`s` は solver の `HyShave` が同じ形を持つ)。
/// 貯え = 取り分 s × 求解の始めからの秒 − 使った秒。s = 役の割合の上限 × h × (f + g)/2 (h は [`hit_rate`]、f は改善の止まった時間の割合、
/// g はギャップ。f・g は回数でならす)
#[derive(Default)]
pub(super) struct Bank {
    pub(super) spent: f64,
    pub(super) slices: u32,
    pub(super) hits: u32,
    last_z: Option<f64>,
    last_imp: f64,
    /// 直前の 1 回が実際に使った秒 (呼べなかった回は、その試しに掛かった秒)。次の 1 回は貯えがこれ以上たまってから回す
    last_used: f64,
}

impl Bank {
    pub(super) fn new(now: f64, z: Option<f64>) -> Self {
        Bank { last_z: z, last_imp: if z.is_some() { now } else { 0.0 }, ..Default::default() }
    }

    /// 取り分 (s, h, f, g)。`z` は今の暫定解の値、`gap` はそのギャップの割合 (0〜1、暫定解なしなら 1)
    pub(super) fn share(&mut self, now: f64, z: Option<f64>, p0: f64, gap: f64) -> (f64, f64, f64, f64) {
        if z != self.last_z {
            self.last_z = z;
            self.last_imp = now;
        }
        let n = self.slices as f64;
        let h = hit_rate(self.hits as f64, n, p0);
        let f = super::adapt::laplace(if now > 0.0 { (now - self.last_imp) / now } else { 1.0 }, n);
        let g = super::adapt::laplace(gap, n);
        let s = tunable!("ENOMOTO_T_MIP_HEUR_ROLE_FRAC", 0.25, f64) * h * 0.5 * (f + g);
        (s, h, f, g)
    }

    /// 今回せる秒: min(貯え, 残り時間の半分)。貯えが正で、直前の 1 回が実際に使った秒以上たまっている時だけ回す
    /// (最短の秒を定数で置かない。1 回の長さは役そのものの手間から決まり、最初の 1 回はたまった分だけで回す)
    pub(super) fn due(&self, now: f64, s: f64, secs_left: f64) -> Option<f64> {
        let bank = s * now - self.spent;
        let secs = bank.min(0.5 * secs_left);
        (bank > 0.0 && secs > 0.0 && bank >= self.last_used).then_some(secs)
    }

    /// 1 回回した結果を記録する
    pub(super) fn record(&mut self, used: f64, hit: bool) {
        self.spent += used;
        self.last_used = used;
        self.slices += 1;
        self.hits += hit as u32;
    }

    /// 呼べなかった (近傍が作れない等): 試しに掛かった秒を使ったとして数える (同じ所で空回りしない)
    pub(super) fn charge(&mut self, secs: f64) {
        self.spent += secs;
        self.last_used = secs;
    }
}

/// 腕ごとの (当たり, 回数)。Thompson 抽出 ([`thompson_pick`]) の統計 (HJZ2 の案 3 と共有する形)
#[derive(Default, Clone, Copy, Debug)]
pub(super) struct ArmStats {
    pub(super) hits: f64,
    pub(super) n: f64,
}

impl ArmStats {
    pub(super) fn record(&mut self, hit: bool) {
        self.n += 1.0;
        self.hits += hit as u32 as f64;
    }
}

/// 診断の切り分け `ENOMOTO_MIP_LCGGIVE` (既定は空 = 全部渡す。analysis/lcggive_20261211、親の依頼・利用者の承認): LCG から木へ渡すものを 1 つずつ止める。
/// LCG (4T の専用スレッド、1T の LCGBANK・根の LP の合間の LCG) は今までどおり回す。
/// - `n`: 学んだ節を木に渡さない (長さ 1 の節 = 大域の境界の締めも渡さない)。
/// - `s`: 見つけた解を木に渡さない。1T の LCG は木の刈りの上限の下で探すので、閉じた・学んだ節はそのまま正しい。根の LP の合間の LCG は
///   自分の打ち切り値を持つので、`s` では自分の解で締めない。4T の専用スレッドは自分の解で締めるが、木の上限より締まった打ち切り値の下の
///   節と閉じた印は、段 0b の守り (`ENOMOTO_MIP_KNOWGUARD`、既定) が捨てる。
/// - `c`: 「閉じた」(打ち切り値より良い解がない) を木に知らせない (木は自分で閉じるまで探す)。
/// 試作 `ENOMOTO_MIP_TREEGIVE` (既定は空 = 渡さない。analysis/lcggive_20261211 の B、親の依頼・利用者の承認): 木から LCG へ知識を渡す。
/// - `g`: 木の 0 番のスレッドが学んだ長さ 2 の 0-1 の節 (衝突の組) のうち、Global と確かめたものを LCG の専用スレッド (LCGTHREAD) の
///   含意の表に足す。確かめは送る側でする: 2 つの文字を立てて、木の問題の境界 (この求解の問題の境界、Global) と問題の行だけで伝播し、
///   矛盾すれば Global (行と境界だけから出る)。目的と打ち切り値の行・学んだ節・大域の境界の締め (Below のものがある) は使わないので、
///   確かめに通った組はどの打ち切り値の下でも正しい。通らない組は送らない (取りこぼすが安全な側)。長さ 3 以上は送らない (閾値ではなく形)
pub(crate) fn treegive(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_TREEGIVE").unwrap_or("").to_string()).contains(c)
}

pub(crate) fn lcg_give_stop(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGGIVE").unwrap_or("").to_string()).contains(c)
}

/// `ENOMOTO_MIP_LCGBANK` (既定 `pieqo6R` (2026-12-11 から、利用者の判断、analysis/lcgbank1t_20261210。`pieqo` で前の既定 (2026-12-06 から、38 節)、`pi` でその前)、`0`・`off` で切。利用者の発案・親の依頼、analysis/lcg_20261202 24・25 節): LCG の探索役だけを、木が行き詰まっている兆しで
/// 決めた取り分で回す (`HYBRID` の腕の Thompson も、最初に各腕を 1 回ずつ引く段も使わない)。値の文字:
/// - `p`: q = f · d · c (既定の `pi` はこれに `i` を足したもの)。`m`: q = f · max(d, c)。
/// - f は改善 (暫定解か全体の下界) の止まった時間の割合 (根の後から、LCG を引いた回数でならす。T1PRIMAL の f と同じ量)。
/// - d は双対退化の度合い (`r` なら根の LP だけ、既定は木の途中も含む平均、[`lcggap`] の `d`・`t`)。
/// - c は閉じたノードのうち実行不能で閉じた割合。`p` では w と同じならし方 (実行不能で閉じた葉 + 1) / (閉じた葉 + 2) で、
///   葉が 0 枚でも 0.5 として掛ける (25 節)。そのノードで目的・打ち切り値を使った推論 (目的の伝播、目的の行の乗った双対証明、
///   局所の被約費用固定) が境界を締めたか刈った葉は、実行不能ではなく打ち切りの側に数える。`m` では [`lcggap`] の `c` のまま (葉がなければ除く)。
/// - `e` (試作、既定に含めない。利用者の方針・親の依頼、analysis/lcg_20261202 35 節): 取り分を成果 (効率) だけで決める ([`LcgBank::eff_share`])。
///   成果は実質の残りの重み (開いたノードの Σ 0.5^深さ − 下界が刈りの上限以上か分枝の境界が大域の境界と矛盾するノードの重み) の減り。
///   LCG は (a) 1 回の前後の減り (Closed・大域の境界・暫定解) と (b) 木の窓の中で LCG の節が矛盾・締めに効いたノードの区切りでの開いた重みの減り
///   (窓の木の減りを上限に、二重に数えない)、木は窓の減りの残り。`q` を足すと、成果が溜まるまでの事前に q を使う (なければ 1/2)
///   `h` を足すと、(b) を区切りごとに按分する: 開いた重みの減り × (LCG の節が矛盾・締めに使われた数 / (木の定義域の境界を変えた数 + 1))
///   (+ 1 はノードを閉じたこと (LP の実行不能・刈り) そのものを 1 つの推論として数える。1 を超えたら 1)。
///   `o` を足すと、ならしを腕ごとの自分の成果だけにする (成果 / 秒、両腕の平均を足さない)。
///   `k` を足すと、(b) を LCG の節が矛盾を示した区切りだけにする (締めだけでは数えない。mzzv42z で木の進みの大半が (b) に付いた)
///   `u` を足すと (`k` とは併せない、39 節)、(b) は閉じたノードの枝で使われた LCG の節だけで数える: 区切り (ノードを取り出して LP を通った後) の
///   今のノード自身はまだ閉じていない (分枝へ進む) ので、そのノードで使われた LCG の節 (矛盾・締め) は数えず、前の区切りから今のノードを
///   取り出すまで (前のノードの残りと、その間に取り出して閉じたノード) に使われたものだけを見る。
///   `s` を足すと (`o` と併せる、39 節)、状態 (暫定解か大域の境界) が変わったとき、成果が 0 の腕のならし (成果と秒) を戻して 1 回だけ試し直す:
///   LCG の腕なら、次の区切りで貯えを見ずに、前の LCG の後からの木の秒だけ回す (最初の段の「最初の LCG は木の秒以下」と同じ形)。
///   木の腕なら、前の LCG の 1 回と同じ秒だけ木に回してから次の LCG を回す (その窓で木の成果を測り直す)。
///   `j` を足すと (試作、既定に含めない、analysis/lcgbank1t_20261210)、(b) (木の窓で LCG の節が効いた減り) を木と LCG の共同の成果として
///   半分ずつ両腕に付ける (2 者の協力の Shapley 値)。全部を LCG に付けると、木の成果が 0 のまま取り分が 1 に張り付き、木が測り直されない
///   (noswot 種 1・net12 種 1・wachplan 種 2・rocI-4-11 種 2 の 1T で、LCG が時間の 8〜9 割)。
///   `x` を足すと (試作、同上)、(b) をどちらの腕にも付けない (LCGTHREAD の `g` と同じ扱い)。bnatt500 のように LCG の成果がほぼ (b) だけの問題で LCG が回らなくなる。
///   `d` を足すと (試作、analysis/lcgbank1t_20261210。LCGTHREAD の e の試し直しと同じ仕組み)、取り分が 0 か 1 に張り付いた (成果 0 の腕が
///   締め出された) とき、締め出した時刻 (根の後からの秒) からの経過がその時刻を越えるか暫定解が変わったら (待ちは倍々)、締め出された腕を
///   1 区切り試し直す (LCG は最初の 1 回と同じ秒、木は前の LCG の 1 回と同じ秒だけ LCG を止める)。
///   `n` を足すと (試作、`o` と併せる、analysis/lcgbank1t_20261210)、腕ごとの速さを、両腕を合わせた速さ R を事前の値として 1 区切り
///   (その腕の 1 窓の平均の秒 u) 分だけ混ぜて見積もる: (自分の成果 + R·u) / (自分の秒 + u)。成果の小さい腕の取り分が 0 近くに張り付かない。
///   ノード単位の手柄 `H`・`K`・`3`・`4` は [`super::solver::NodeLcg`] を参照。
///   `R` を足すと (試作、`o` と併せる、analysis/lcgbank1t_20261210。閾値なし)、取り分の大きさによらず、どちらの腕も、前にその腕が 1 区切りを
///   丸ごともらってから、もう一方の腕が使った秒が 待ち × 1 区切り (前の LCG の 1 回の秒) を超えたら、1 区切りを丸ごと与えて測り直す
///   (木は同じ秒だけ LCG を止める)。待ちは初め 1 区切りで、前の測り直しからの窓でその腕の効率 (成果の増え / 秒の増え) がもう一方以上なら
///   1 に戻し、下なら 2 倍 (成果が少し増えただけでは戻さない。rocI-4-11 種 2 で、木の窓から LCG に付くわずかな成果で待ちが戻り続けた)。
///   `g` を足すと (`s` と併せる、41 節)、成果が 0 の腕を戻すのは、その腕の試し直しに使った秒の累計が事前の取り分 × 根の後からの秒
///   (LCG は事前 (`q` なら q、なければ 1/2)、木は 1 − 事前) を下回るときだけにする (z がよく変わる問題で成果の出ない試し直しが続かないように)。
///   `v` を足すと (`o` と併せる、40 節)、両腕の効率の差が区別できる間だけ取り分を動かし、区別できない間は前の取り分 (初めは事前) を保つ。
///   区別は比の推定 R = Σ成果 / Σ秒 の分散 (窓を 1 つの標本として n/(n−1)·Σ(成果 − R·秒)² / (Σ秒)²) で見て、
///   (R_L − R_T)² が両腕の分散の和を超えたときだけ区別できるとする (標本が 2 つ未満の腕の分散は無限)。
///   成果の出た窓が 1 つだけの腕は、秒が揃っていれば差の 2 乗と分散がちょうど等しくなり、区別できない側に入る (1 回のたまたまで寄せない)。
/// - `i`: q に整数の部分の割合 p0 ([`p0`]) も掛ける (連続変数の多い問題では LCG が効きにくい。決定で値が決まらず、行の伝播が弱く、最後は LP が要る)。
/// - 決まらない指標は除く (積では 1 と同じ。max では残りの方だけ)。
/// 貯えは [`Bank`] と同じ数え方: LCG の使った秒が q × w × (根の後からの秒) を下回り、その差が直前の 1 回の秒以上のときだけ回す。
/// w は `HYBRID` の `w` と同じ比 (LCG の当たりの率の事後の平均 / 木の窓の当たりの率の事後の平均、どちらも一様の事前)。役の割合の上限 (0.25) は使わない。
/// 1 回は再スタートの区切りごとに見て、貯えの秒に届くまで続ける (少なくとも 1 区切り)
pub(super) fn lcgbank(c: char) -> bool {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    // 既定は `pieqo6R` (2026-12-11 から。r3 + LCG 由来の印のノード単位の手柄と、窓の効率で戻す倍々の試し直し。利用者の判断、
    // analysis/lcgbank1t_20261210)。`pieqo` で前の既定 (2026-12-06 から、38 節)、`pi` でその前 (25 節)、`0`・`off` で切、空は既定と同じ
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_LCGBANK") {
        Some("0") | Some("off") => None,
        Some(v) if !v.is_empty() => Some(v.to_string()),
        _ => Some("pieqo6R".to_string()),
    })
    .as_deref()
    .is_some_and(|v| c == '*' || v.contains(c))
        // 試作 `ENOMOTO_MIP_UTRY` の試しの中では、LCG は終わりの段だけで回す
        && super::utry::kid().is_none()
}

/// 試作 `ENOMOTO_MIP_LCGBANK_RESET` (既定では切。`1` で入。HEAD5 の依頼・利用者の了承 2026-12-23、analysis/net12_t1t4_20261223.md):
/// [`lcgbank`] の `R` (倍々の試し直し) の LCG の待ちの指数を、暫定解が良くなった (打ち切り値が変わった) ら初め (指数 0・まだ測り直していない) に戻す。
/// 打ち切り値が変わると LCG の解く問題 (打ち切り値より良い解があるか) が変わるので、前の打ち切り値での外れは次を予測しない
/// (FJLCG が新しい暫定解で統計を事前に戻すのと同じ考え)。新しい値は足さない。木の待ちには触らない。
/// net12 1T では、214 の暫定解が出た 58 秒の後に待ちが 2^7 → 2^9 と伸び続け、LCG に回ったのは 0.19 秒を 2 回だけで、4T の LCG のスレッドが
/// 証明に使った 2.15 秒に届かなかった。LCG の探索役 (`hy_lcg` の [`super::lcg::Engine`]) は切れをまたいで持ち越すので、短い切れでも積み重なる
pub(super) fn lcgbank_reset() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGBANK_RESET").is_some_and(|v| !(v.is_empty() || v == "0" || v == "off")))
}

/// `ENOMOTO_MIP_LCGBANK_Q0` (2026-12-30 から既定 `1`、`0`・`off` で前の形。利用者の承認。`p`・`s` は試作のまま。HEAD5 の依頼、analysis/boundtry_20261229 の 9.2・10 節): 目的が連続列だけの問題では
/// [`p0`] = 0 で [`lcgbank`] の事前の取り分 q = f·d·c·p0 がちょうど 0 になり、成果の式も `R` の測り直しも LCG が 1 回回った後でしか
/// 働かないので、LCG が最後まで一度も呼ばれない (waihi 1T)。事前の見込みは最初の試しの大きさだけを決め、試し 0 回のまま締め出さないようにする。
/// - `1`: 木に入った最初の区切りで、p0 を除いた q (f·d·c) × それまでの手間を 1 回だけ渡す。後は成果の比と `R` (1 区切り = その 1 回の秒) に任せる。
/// - `p`: p0 = 0 を決まらない指標とみて除く (積では 1 と同じ)。根の間も f·d·c の取り分で回る。
/// - `s` (利用者の指摘、HEAD5 の依頼): 事前の取り分 q (f・d・c・p0) を全部の問題で使わず、純粋に成果で配る。最初の試しは再スタート 1 区切りだけ
///   (それまでの手間を上限に)。その後は成果の比と `R` に任せ、成果 0 の試しの次は大きさを 2 倍にする。`R` の待ちは 2^k × 前の試しの秒なので、
///   成果 0 が続く間の LCG の累計は、木の手間のおよそ平方根でしか増えない。根の LP の合間 (成果を測れない) では回さない。
/// `1`・`p` は p0 > 0 の問題の道筋を変えない。取り分の記録は求解ごとに作り直すので、前処理のかけ直し・根の再スタートの後には、この 1 回がまた与えられる。
/// 複数スレッドでは LCG の専用のスレッドが代わりに働き、この取り分は使わない。新しい固定値はない
pub(super) fn lcgbank_q0() -> Option<char> {
    static V: std::sync::OnceLock<Option<char>> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_LCGBANK_Q0", "1").and_then(|v| v.chars().next()).filter(|c| matches!(c, '1' | 'p' | 's')))
}

/// [`lcgbank`] の取り分に掛ける p0 (`mode` は [`lcgbank_q0`]。`p` なら 0 を 1 に)
pub(super) fn bank_p0(p0: f64, mode: Option<char>) -> f64 {
    if mode == Some('p') && p0 <= 0.0 { 1.0 } else { p0 }
}

/// [`lcgbank_q0`] の `1`: 最初の試しに渡す秒。`runs` は LCG を回した回数、`q` は p0 を除いた事前の取り分、`el` は求解の始めからの秒
pub(super) fn q0_first(mode: Option<char>, p0: f64, runs: f64, in_tree: bool, q: f64, el: f64) -> Option<f64> {
    (mode == Some('1') && p0 <= 0.0 && runs == 0.0 && in_tree && q * el > 0.0).then_some(q.min(1.0) * el)
}

/// [`lcgbank_reset`] の `2` (`ENOMOTO_MIP_LCGBANK_RESET=2`、HEAD5 の案 2026-12-23): 戻すのは、初めの 1 回と、前に戻してから LCG の区切りが
/// 成果を出していたとき (LCGBANK の `e` が LCG の成果として数える `e_pl` が、前に戻したときより増えた) だけ。成果がなければ戻さず、今の待ちを続ける。
/// `1` (改善のたびに戻す) は、暫定解がよく良くなる問題 (qiu・rout) で LCG に区切りが回り続けて遅くなった (analysis/net12_t1t4_20261223.md の 4.2 節)
pub(super) fn lcgbank_reset_gain() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGBANK_RESET").is_some_and(|v| v == "2"))
}

/// `ENOMOTO_MIP_LCGBANK_FIX` (2026-12-05 から既定 `ac`、2026-12-20 に利用者の判断で `b` も既定化して既定 `abc` (根拠は
/// analysis/wachplan_20261219/README.md の 6 節・6.5 節)、2026-12-22 に利用者の判断で `b` を外して既定 `ac` に戻した (根拠は
/// analysis/lcgbankb_20261222/README.md: P58 1T で `abc` との差は 0.5% でばらつきの中、30n20b8 で 2 倍前後・supportcase33 で時間切れ 1 つが消える)。
/// `0`・`off` で 2026-12-05 より前の形。利用者の判断、analysis/speedup_20261204 の 10・11 節、
/// analysis/lcg_20261202): [`lcgbank`] の直し。値の文字:
/// - `a`: LCG の取り分 q × w を 1 までにする (1 は全部の時間)。貯えは q × w × (根の後からの秒) なので、q × w が 1 を超えると許す秒が
///   使った秒より速く増え、LCG が時間を食い尽くす (fhnw-binpack4-4 は実行不能で q × w ≒ 1.6〜1.7、300 秒のうち 293.8 秒が LCG)。
/// - `c`: 木の窓の当たりに証明の進みも数える。窓の間に開いたノードの重み (Σ 0.5^深さ、木の完了率 1 − 重み) が減ったら当たり
///   (暫定解・下界の改善と同じく、残りの仕事が減ったことを当たりとする。実行不能かどうかは終わるまで分からないので、いつも数える)。
///   実行不能な問題では、暫定解も下界も最後まで動かず、木の窓が当たらないので w が LCG の 1 回の当たりで 2 に張り付いていた
/// - `w` (守りの試作、既定に含めない。親の依頼、analysis/regress_20261205/rocI-4-11.md、analysis/lcg_20261202 33 節): w を上げる LCG の当たりを、
///   当たりで閉じた開いたノードの重みで決める。LCG の 1 回の前後で、閉じたと分かるノード (下界が刈りの上限以上、または分枝の境界が
///   大域的な境界と矛盾) の重み Σ 0.5^深さ の増え ΔW を測り、ΔW > 0 かつ ΔW / LCG の秒 が直前の木の窓の重みの減り / 窓の秒 以上のときだけ当たりとする
///   (木と同じ速さで残りの仕事を減らしたか。決まった値なし)。
/// - `t` (守りの試作、既定に含めない。同上): 1 回の LCG に配る秒を、最初の 1 回の秒 + それまでに当たった回の秒の累計までにする
///   (当たったことのない長さの回をいきなり配らない。最初の 1 回をならしの 1 回として数える)
/// - `k` (試作、既定に含めない、analysis/diveint_20261226、HEAD5 の依頼): 1 回の LCG に配る秒を、前の 1 回の秒 × max(2, 直前の窓の
///   LCG の効率 / 木の効率) までにする (固定の上限は置かない。成果のない間は倍々でしか伸びない)。貯えは捨てない
/// - `h` (試作、`k` と併せる、既定に含めない、同上): `k` の上限を、最初の 1 回の秒 + 当たった回の秒の累計 (`t` の上限) より下げない
///   (当たったことのある長さの回は抑えない)。`ENOMOTO_MIP_LCGBANK_FIX=achk` で入れる
/// - `z` (試作、既定に含めない、analysis/diveint_20261226、HEAD5 の案): LCGBANK の `R` の測り直しで、前の測り直しからの窓に LCG の成果も
///   木の成果 (開いたノードの重みの減り・大域の下界の上がり) も 0 だったら、待ちを倍々にせず初め (1 区切り) に戻す。どちらも成果 0 なら優劣がつかないので、
///   両者に同じ手間 (1 区切りずつ) を配る。どちらかに成果が出た窓では今の規則のまま。新しい固定値はない。`ENOMOTO_MIP_LCGBANK_FIX=acz` で入れる
/// - `y` (試作、`z` と併せる、既定に含めない、同上、HEAD5 の案): `z` の「成果 0」を、窓の成果の速さのままでは残りの時間に終わらない
///   (閉じた重みの速さ × 残りの秒 < 残りの開いた重み、下界の上がりの速さ × 残りの秒 < 暫定解との差) まで広げる。net12 のように
///   木が少しずつしか進まない間も、LCG の待ちを倍々にしない。新しい固定値はない。`ENOMOTO_MIP_LCGBANK_FIX=aczy` で入れる
/// - `i` (試作、`z` と併せる、既定に含めない、同上、HEAD5 の案 (b')): `z` で LCG の待ちを戻した後、戻した番からの窓に LCG の成果も
///   LCG による暫定解の改善もなければ、次に `z` で戻すときの待ちを倍にする (初めではなく 2^回数 に戻す)。どちらかがあれば初めに戻す。
///   暫定解の改善は、この戻しの判断にだけ数える (取り分の成果には入れない)。新しい固定値はない。`ENOMOTO_MIP_LCGBANK_FIX=aczi` で入れる
/// - `b` (不採用、2026-12-23 にコードを消した。analysis/lcgbankb_20261222・analysis/cleanup_20261223): 貯えを一度に使う形をやめる直し
///   (1 回の上限・当たりの率を掛ける・外れの後の貯えを捨てる)。`b` を付けても今は何もしない
pub(super) fn lcgbank_fix(c: char) -> bool {
    env_def!("ENOMOTO_MIP_LCGBANK_FIX", "ac").is_some_and(|v| v.contains(c))
}

/// 診断 `ENOMOTO_MIP_DIAG_LCGB` (既定は切。解き方は変えない、analysis/lcgbankb_20261222): [`lcgbank`] の LCG の 1 回ごとに
/// `LCGB {...}` の 1 行 (根の後からの秒・配った秒・使った秒・当たり・取り分・使った秒の累計・回数・当たりの数) を標準エラーに出す
pub(super) fn diag_lcgb() -> bool {
    static F: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *F.get_or_init(|| env_str!("ENOMOTO_MIP_DIAG_LCGB").is_some_and(|v| v != "0"))
}

/// 試作 `ENOMOTO_MIP_LCGSHARE` (既定オフ、親の依頼・利用者の承認、analysis/lcg_20261202 の 29 節): 全体の LCG の探索役 (`hybrid_lcg_run` の
/// [`super::lcg::Engine`]) と木で学んだことを双方向に共有する (今は LCG → 木の節だけ)。LCG を呼ぶたびに、呼ぶ前に木から渡す。値の文字:
/// - `c`: 木の衝突のプールの節 (大域的に正しいもの) のうち、前回から増えた分を LCG の学んだ節のプールに足す ([`super::lcg::Engine::import_clauses`])
/// - `b`: 木の大域的な境界が変わっていれば、LCG の写しの始めを木の根の定義域に置き直す ([`super::lcg::Engine::reset_domain`])
/// - `p`: 木の双対証明の行を、LCG の伝播の行として置き直す ([`super::lcg::Engine::set_rows`]。木の証明のプールの整理をそのまま使う)
/// - `F` (確かめ用): 取り分によらず、木のノードごとに LCG を短く (0.002 秒) 回す (fuzz の小さな問題でも共有の道を通す)
/// 渡すのは大域的に正しいものだけ (木の衝突のプール・双対証明・大域的な境界は、木がどのノードでも使う大域のもの。打ち切り値に頼るものは
/// LCG も同じ打ち切り値で使う)。LCG から入れた節は木から返さない
pub(super) fn lcgshare(c: char) -> bool {
    env_str!("ENOMOTO_MIP_LCGSHARE").is_some_and(|v| v.contains(c))
}

/// 試作 `ENOMOTO_MIP_LCGSHARE` の診断 `ENOMOTO_MIP_LCGSHARE_DIAG` (既定オフ、解き方は変えない): 一番外の求解の終わりに、LCG に回った秒・当たり・
/// 木から渡した数と LCG で効いた数を出す ([`LCGSHARE_STATS`])
pub(crate) fn lcgshare_diag() -> bool {
    env_str!("ENOMOTO_MIP_LCGSHARE_DIAG").is_some()
}

/// [`lcgshare_diag`] の数 (主のスレッドの最後の値): [LCG の秒 × 1000, LCG を引いた回数, 当たり, 渡した節, 置き直した回数, 渡した行 (最後),
/// 渡した節が効いた (矛盾), 同 (締め付け), 渡した行が効いた (矛盾), 同 (締めた数), LCG の通算の衝突, LCG が閉じた (1),
/// 目的と打ち切りの行が矛盾した回数, 同 (締めた数)]
pub(crate) static LCGSHARE_STATS: [std::sync::atomic::AtomicU64; 14] = [const { std::sync::atomic::AtomicU64::new(0) }; 14];

/// 試作 `ENOMOTO_MIP_LCGNODE` (既定オフ、利用者の案・親の依頼、analysis/lcg_20261202 28 節): [`lcgbank`] の LCG を、取り分がたまったときの
/// ノードの下で回す。持ち続ける探索役 (根の定義域から作る `hy_lcg`) に、ノードの整数列の境界のうち大域の境界より締まったものを仮定として渡し
/// (`Engine::solve_under`)、仮定の下で矛盾すればノードを刈る (core が空なら木全体を閉じる)。解は暫定解として渡す。学んだ節は今までどおり木に渡す
/// (解析で作った節だけ。仮定は決定として入るので大域的に正しい)。時間の会計は `LCGBANK` の取り分をそのまま使う。値の文字:
/// - `n`: 取り分の LCG をノードの下だけで回す (根からの探索役の続きは回さない)。
/// - `b`: ノードの下で回し、決着 (刈った・解) で早く終われば、残りの秒を今までどおり根からの探索役の続きに回す。
/// - `l`: 診断。呼ぶたびにノードの特徴と結果を 1 行 (`MIP: LCGNODE:`) 出す (道筋は変えない)。`q` なら待ち行列のノードの特徴の分布も出す。
pub(super) fn lcgnode(c: char) -> bool {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGNODE").filter(|v| !v.is_empty() && *v != "0" && *v != "off").map(|v| v.to_string())).as_deref().is_some_and(|v| c == '*' || v.contains(c))
}

/// 試作 `ENOMOTO_MIP_LCGLITE` (既定オフ、利用者の承認・親の依頼、analysis/lcglite_20261206、docs/backlog.md の「LCG と分枝限定の融合」の (A)):
/// 木のノードで、伝播の後・LP の前に、ノードの下の LCG ([`lcgnode`] と同じ探索役と仮定の渡し方) を軽く回す。仮定の下で矛盾すれば
/// ノードを刈り (LP を省く)、解は暫定解、学んだ大域の節は木の節の溜めへ (汚れの扱いは `LCGNODE` と同じ)。1 回の長さは秒で、
/// このスレッドの直前のノードの LP の秒 × 成果の割合 (当たった回 + 1) / (呼んだ回 + 2) (手間 (ticks) は LP と LCG で単位が揃わないので秒)。当たりは、刈れた・暫定解が良くなった・
/// その回に学んだ節が次の回までに木で効いた (矛盾・締め付けに使われた) のどれか。決め打ちの値は置かない。値の文字:
/// - `1` (など何でも): 使う。
/// - `l`: 診断。呼ぶたびに 1 行 (`MIP: LCGLITE:`) 出す (道筋は変えない)。
pub(super) fn lcglite(c: char) -> bool {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGLITE").filter(|v| !v.is_empty() && *v != "0" && *v != "off").map(|v| v.to_string())).as_deref().is_some_and(|v| c == '*' || v.contains(c))
}

/// 診断 `ENOMOTO_MIP_LCGMEM` (既定オフ、解き方は変えない。analysis/lcg_20261202 34 節): LCGBANK の 1 回の前後で、RSS と、
/// LCG の溜め・定義域の記録・理由の表、木の衝突のプール、待ち行列の大きさを出す
pub(super) fn lcgmem() -> bool {
    env_def!("ENOMOTO_MIP_LCGMEM", "0").is_some_and(|v| v == "1")
}

/// 診断 `ENOMOTO_MIP_DIAG_LEAFOVER=1` (既定オフ、解き方は変えない。analysis/objub_20261226 の README 12.29 節): 葉の LP 1 本の手間 `work` が、
/// その回 (専用スレッドでは区切り) に渡した枠 `budget` の全部を超えたら 1 行出す。枠が手間で決まっていない回 (0 や無限大) は数えない
pub(super) fn leafover(side: &str, work: f64, budget: f64, secs: f64, how: &str) {
    static F: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if work > budget && budget > 0.0 && *F.get_or_init(|| env_str!("ENOMOTO_MIP_DIAG_LEAFOVER").is_some_and(|v| v == "1")) {
        eprintln!("MIP: LEAFOVER {side} work {work:.3e} budget {budget:.3e} secs {secs:.3} {how}");
    }
}

/// 試作 `ENOMOTO_MIP_ROOTLCG` (**未設定は `lo` で既定で使う** (2026-12-10)、`=0` で前の形。親の依頼・利用者の承認、analysis/rootprof_20261206 の候補 1、analysis/rootlcg_20261206): LCGBANK の取り分の時計を
/// 木に入ったときでなく求解の始め (前処理の後) から数え、根の呼び口 (根の LP の前・根の LP の後・カットのラウンドの合間・根の発見法の後) でも
/// 木のノードの区切りと同じ勘定 ([`super::solver::Solver`] の `lcg_bank_tick`) で全体の LCG を回す。根で閉じたら下界を刈りの上限にして根の残りを飛ばす。
/// 取り分の式は今の既定のまま
/// 値の文字 `l`: 1 スレッドの根の LP の反復の合間にも回す ([`rootlcg_has`])。`t` (`l` と一緒に): LP の合間の区切りを木の窓として数えない。`s` (同): LP の合間の LCG は閉じたときだけ当たりにする (解を見つけただけでは数えない)。`o` (同): 取り分を LP の合間の LCG 以外の秒に掛ける (取り分 1 でも LCG は LP と同じ秒まで。mzzv42z の損の直し、analysis/prelcgeff_20261209)
/// **未設定は `lo` で既定で使う** (2026-12-10、親の依頼・利用者の承認、analysis/prelcgeff_20261209)。`0`・`off`・空で切る (前の既定の形)
pub(super) fn rootlcg() -> bool {
    rootlcg_value().is_some()
}

fn rootlcg_value() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_ROOTLCG", "lo").filter(|v| !v.is_empty() && super::utry::kid().is_none())
}

/// [`rootlcg`] の値に文字 `c` があるか
pub(super) fn rootlcg_has(c: char) -> bool {
    rootlcg_value().is_some_and(|v| v.contains(c))
}

/// 試作 `ENOMOTO_MIP_LCGSYM` (既定オフ、親の依頼・利用者の承認、analysis/lcg_20261202 31 節): 全体の LCG (根の定義域から作る `hy_lcg`) に
/// 対称性を入れる ([`super::lcg::Engine::set_symmetry`])。ノードの下の LCG (`LCGNODE`) では使わない。値の文字:
/// - `l`: π (LCG が初めて決めた順の列の並び) の辞書式の約束を伝播する。約束に頼る節は印を付けて LCG の中だけで使う。
/// - `i`: 印のない学んだ節を生成元で写した節も足す (木にも渡す)。
/// - `f`: `l` の葉の形。約束で決まった値を解析でさかのぼらず、決定と同じ葉として節に残す (木の解析が対称性の固定を扱うのと同じ)。
///   学んだ節は印なしで木に渡せる (節は少し長くなる)。約束の矛盾そのものから学ぶ節だけは印付き。
/// - `d`: `l` の二本立て。衝突ごとに解析を 2 通り行い、LCG の中ではさかのぼった強い節 (印付き) を使い、木には葉の形の節を渡す
///   (印付きの節ごとに大域的に正しい対の節を持ち、木に渡す側の解析はそれでさかのぼる)。`f` と一緒なら `f`。
pub(super) fn lcgsym(c: char) -> bool {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGSYM").filter(|v| !v.is_empty() && *v != "0" && *v != "off").map(|v| v.to_string())).as_deref().is_some_and(|v| c == '*' || v.contains(c))
}

/// 試作 `ENOMOTO_MIP_LCGFJ` (既定オフ、親の依頼・利用者の承認、analysis/lcg_20261202 32 節): 全体の LCG の決定を 0-1 列から先にし、
/// 0-1 列を全部決め切った点で残り (0-1 でない整数列・連続列) を局所探索で探す ([`super::lcg::Engine::set_fj01`])。値の文字:
/// - `b`: 0-1 列を先に決めるだけ (探さない)。
/// - `f`: `b` に加えて、決め切った点で一度、FJ と Local-MIP で残りを探す。見つかった解は暫定解の候補にする。見つからなくても節は学ばず、
///   0-1 でない整数列の決定へ進む。探す秒は前に探してから LCG が使った秒までで、LCGBANK の取り分の中に入る。
pub(super) fn lcgfj(c: char) -> bool {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGFJ").filter(|v| !v.is_empty() && *v != "0" && *v != "off").map(|v| v.to_string())).as_deref().is_some_and(|v| c == '*' || v.contains(c))
}

/// [`lcgbank`] の状態 (主のスレッドの外側の求解だけ)
#[derive(Debug, Clone, Default)]
pub(super) struct LcgBank {
    /// 根の後の始まりの秒
    pub(super) t0: f64,
    /// 最後に暫定解か全体の下界が良くなった秒
    pub(super) last_imp: f64,
    pub(super) z: Option<f64>,
    pub(super) lb: f64,
    /// LCG の使った秒・直前の 1 回の秒・回数
    pub(super) spent: f64,
    pub(super) last_used: f64,
    /// LCG の 1 回の当たりと、木の窓 (LCG を引く間の木の時間) の当たり
    pub(super) lcg: ArmStats,
    pub(super) tree: ArmStats,
    /// 木の窓の始めの暫定解・下界・大域的な境界の要約
    pub(super) win_z: Option<f64>,
    pub(super) win_lb: f64,
    pub(super) win_sig: (usize, usize, f64),
    /// 試作 `ENOMOTO_MIP_PRELCG`: 木の窓の始めの、LCG の節が矛盾・締め付けに使われた回数 (`lcg_stats[0] + lcg_stats[1]`)
    pub(super) win_lcgc: u64,
    /// [`lcgbank_fix`] の `c`: 木の窓の始めの開いたノードの重み (Σ 0.5^深さ、全てのスレッドと共有の待ち行列)
    pub(super) win_w: f64,
    /// 整数の部分の割合 p0 ([`p0`]、作るときに 1 回)
    pub(super) p0: f64,
    /// [`lcgbank_fix`] の `w`: 木の窓の始めの秒
    pub(super) win_t: f64,
    /// [`lcgbank_fix`] の `t`: 最初の 1 回の秒と、当たった回の秒の累計
    pub(super) first_used: Option<f64>,
    pub(super) hit_secs: f64,
    /// [`lcgbank_fix`] の `k` (試作): 直前の窓の LCG の効率 / 木の効率 (成果がなければ 0、木が進まず LCG だけ進めば無限大)
    pub(super) k_ratio: f64,
    /// [`lcgbank`] の `e` (成果で配る): 成果 (実質の残りの重みの減り、根 = 1) と秒と回数。LCG は (a) 直接 + (b) 木で LCG の節が効いて閉じた分
    pub(super) e_pl: f64,
    pub(super) e_tl: f64,
    pub(super) e_pt: f64,
    pub(super) e_tt: f64,
    pub(super) e_n: f64,
    /// 診断: (a)・(b) の累計
    pub(super) e_a: f64,
    pub(super) e_b: f64,
    /// 木の窓の中で、LCG の節が効いた (矛盾・締め) ノードの区切りで減った開いた重みの和
    pub(super) e_bwin: f64,
    /// 前のノードの区切りの開いた重みと、木の衝突のプールの LCG の節の使われた数
    pub(super) e_prev_w: f64,
    pub(super) e_cnt: u64,
    /// `d`: LCG・木の腕を締め出した (取り分 0・1 に張り付いた) 根の後からの秒とそのときの暫定解の値、木に回す窓の終わり (秒)
    pub(super) d_park_l: Option<(f64, Option<f64>)>,
    pub(super) d_park_t: Option<(f64, Option<f64>)>,
    pub(super) d_hold: f64,
    /// `R`: LCG・木の待ちの指数 (待ち = 2^指数 区切り)、測り直したか、木の待ちの数え始めの LCG の秒、測り直しの回数
    pub(super) r_le: i32,
    pub(super) r_te: i32,
    /// 前の測り直しの時の [LCG の成果, LCG の秒, 木の成果, 木の秒]
    pub(super) r_mark_l: [f64; 4],
    pub(super) r_mark_t: [f64; 4],
    /// 試作 `z`: 前の測り直しの時の大域の下界 [LCG の, 木の]
    pub(super) r_mark_lb: [f64; 2],
    /// 試作 `i` (`z` と併せる): 暫定解を良くした LCG の回の数、前の測り直しの時のその数、z で戻した後の LCG の待ちの指数、
    /// 前の LCG の測り直しで z が待ちを戻したか
    pub(super) r_linc: u64,
    pub(super) r_mark_linc: u64,
    pub(super) r_zexp: i32,
    pub(super) r_zback: bool,
    pub(super) r_lforced: bool,
    pub(super) r_tforced: bool,
    pub(super) r_tspent: f64,
    /// 試作 `ENOMOTO_MIP_LCGBANK_RESET` ([`lcgbank_reset`]): 前に LCG の待ちを戻したときの暫定解の値 (初めは `None` = 暫定解なし)
    pub(super) r_reset_z: Option<f64>,
    /// [`lcgbank_reset`]: 待ちを戻した回数 (診断)
    pub(super) r_resets: u32,
    /// [`lcgbank_reset`] の `2`: 前に待ちを戻したときの LCG の成果の累計 (`e_pl`)。戻していなければ `None`
    pub(super) r_reset_pl: Option<f64>,
    pub(super) r_nl: u32,
    pub(super) r_nt: u32,
    /// 前の LCG の 1 回の後の実質の残り (開いた重み − 閉じたと分かる重み)
    pub(super) e_weff: f64,
    /// `h`: 前の区切りの木の定義域の境界を変えた回数
    pub(super) e_set: u64,
    /// `u`: 今のノードを取り出したときの、木の衝突のプールの LCG の節の使われた数 (矛盾 + 締め)
    pub(super) e_node0: u64,
    /// `s`: 状態 (暫定解・大域の境界) を最後に見たときの値 (大域の境界は `Solver::global_sig` の値)
    pub(super) e_z: Option<f64>,
    pub(super) e_sig: (usize, usize, f64),
    /// `v`: 腕ごとの窓の数と (Σ成果², Σ成果·秒, Σ秒²) (`s` で腕を戻すときは一緒に戻す)、区別できた最後の取り分
    pub(super) e_nl: f64,
    pub(super) e_nt: f64,
    pub(super) e_ql: [f64; 3],
    pub(super) e_qt: [f64; 3],
    pub(super) e_keep: Option<f64>,
    /// `g`: 状態が変わった印 (事前が分かってから戻すかを決める) と、腕ごとの試し直しに使った秒の累計
    pub(super) e_chg: bool,
    pub(super) e_rl: f64,
    pub(super) e_rt: f64,
}

impl LcgBank {
    /// [`lcgbank`] の `e`: LCG の取り分 = 効率の比 e_L / (e_L + e_T)、効率 e = (成果 + π) / (秒 + τ)。
    /// π・τ は両方の腕の 1 回あたりの平均の成果・秒 (腕を合わせた事前。(当たり + 1)/(回数 + 2) と同じならし方で、決め打ちの値なし)。
    /// LCG をまだ 1 回も回していないか、どちらの腕も成果がまだないときは、`prior` (`q` の文字なら今の q、なければ 1/2 = LCG に木と同じ秒)
    /// `R`: 前の測り直し (`lcg` なら LCG の、でなければ木の) からの窓で、その腕の効率 (成果の増え / 秒の増え) がもう一方の腕以上だったか
    /// (秒の増えがない腕は比べられないので負けとする)
    pub(super) fn r_win_won(&self, lcg: bool) -> bool {
        let m = if lcg { self.r_mark_l } else { self.r_mark_t };
        let (dpl, dtl, dpt, dtt) = (self.e_pl - m[0], self.e_tl - m[1], self.e_pt - m[2], self.e_tt - m[3]);
        if dtl <= 0.0 || dtt <= 0.0 {
            return false;
        }
        let (el, et) = (dpl / dtl, dpt / dtt);
        if lcg { el > 0.0 && el >= et } else { et > 0.0 && et >= el }
    }

    /// 試作 `z` ([`lcgbank_fix`]): 前の測り直しからの窓で、LCG の成果も木の成果 (閉じた重み・大域の下界の上がり) も 0 だったか
    /// (どちらも成果がなく優劣がつかない)。`lb` は今の大域の下界、`z` は暫定解の値
    /// 試作 `y` (`z` と併せる): 窓の成果の速さのままでは残りの時間 `rem` に終わらない成果は 0 とみなす。閉じた重みなら
    /// 速さ × `rem` が残りの重み (前の窓の終わりの実質の開いた重み) に、下界の上がりなら暫定解との差に届かないとき (暫定解がなければ見ない)
    pub(super) fn r_win_idle(&self, lcg: bool, lb: f64, z: Option<f64>, rem: f64) -> bool {
        let m = if lcg { self.r_mark_l } else { self.r_mark_t };
        let lb0 = self.r_mark_lb[usize::from(!lcg)];
        let (dpl, dtl, dpt, dtt) = (self.e_pl - m[0], self.e_tl - m[1], self.e_pt - m[2], self.e_tt - m[3]);
        if !lcgbank_fix('y') {
            return dpl <= 0.0 && dpt <= 0.0 && lb <= lb0;
        }
        // 速さ (成果 / 秒) × 残りの秒が、要る量に届くか。秒の増えがないのに成果があれば、届くとみなす
        let enough = |dp: f64, dt: f64, need: f64| dp > 0.0 && (dt <= 0.0 || dp / dt * rem >= need);
        let w = self.e_weff.max(0.0);
        let lb_ok = lb > lb0 && z.is_none_or(|z| dtt <= 0.0 || (lb - lb0) / dtt * rem >= z - lb);
        !enough(dpl, dtl, w) && !enough(dpt, dtt, w) && !lb_ok
    }

    pub(super) fn eff_share(&self, prior: f64) -> f64 {
        let ptot = self.e_pl + self.e_pt;
        if self.e_n == 0.0 || ptot <= 0.0 {
            return prior;
        }
        // `o`: 腕ごとに自分の成果だけで (両腕の平均でならさない)。成果のない腕は 0
        if lcgbank('o') {
            // `s`: 状態が変わって成果のない腕のならしを戻した (秒が 0) ときは、その腕を試し直すまで事前に戻す
            if self.e_tl <= 0.0 || self.e_tt <= 0.0 {
                return prior;
            }
            if lcgbank('v') {
                return self.eff_dist().unwrap_or(self.e_keep.unwrap_or(prior));
            }
            // `n` (試作、analysis/lcgbank1t_20261210): 両腕を合わせた速さ R を事前の値として、1 区切り (その腕の 1 窓の平均の秒 u) 分だけ混ぜる:
            // 見積りの速さ = (自分の成果 + R·u) / (自分の秒 + u) (全体の速さの窓を 1 つ足したのと同じ。重みは 1 / (窓の数 + 1))。
            // 成果の小さい腕も 0 にならず、窓が増えるほど自分の成果に寄る
            let (ul, ut) = if lcgbank('n') { (self.e_tl / self.e_n, self.e_tt / self.e_n) } else { (0.0, 0.0) };
            let r = ptot / (self.e_tl + self.e_tt);
            let el = (self.e_pl + r * ul) / (self.e_tl + ul).max(f64::MIN_POSITIVE);
            let et = (self.e_pt + r * ut) / (self.e_tt + ut).max(f64::MIN_POSITIVE);
            return el / (el + et);
        }
        let pi = ptot / (2.0 * self.e_n + 2.0);
        let tau = (self.e_tl + self.e_tt) / (2.0 * self.e_n + 2.0);
        let el = (self.e_pl + pi) / (self.e_tl + tau);
        let et = (self.e_pt + pi) / (self.e_tt + tau);
        el / (el + et)
    }

    /// `v`: 両腕の効率 R = Σ成果 / Σ秒 の差が区別できれば取り分 R_L / (R_L + R_T)、できなければ `None`
    pub(super) fn eff_dist(&self) -> Option<f64> {
        if self.e_tl <= 0.0 || self.e_tt <= 0.0 || self.e_pl + self.e_pt <= 0.0 {
            return None;
        }
        // 比の推定の分散 n/(n−1)·Σ(p − R t)² / T²。標本が 2 つ未満なら無限
        let var = |n: f64, p: f64, t: f64, q: &[f64; 3]| {
            if n < 2.0 {
                return f64::INFINITY;
            }
            let r = p / t;
            let ss = (q[0] - 2.0 * r * q[1] + r * r * q[2]).max(0.0);
            n / (n - 1.0) * ss / (t * t)
        };
        let rl = self.e_pl / self.e_tl;
        let rt = self.e_pt / self.e_tt;
        let v = var(self.e_nl, self.e_pl, self.e_tl, &self.e_ql) + var(self.e_nt, self.e_pt, self.e_tt, &self.e_qt);
        ((rl - rt) * (rl - rt) > v).then(|| rl / (rl + rt))
    }

    /// 取り分の比 w = (LCG の当たり + 1)/(回数 + 2) ÷ (木の窓の当たり + 1)/(回数 + 2)
    pub(super) fn ratio(&self) -> f64 {
        ((self.lcg.hits + 1.0) / (self.lcg.n + 2.0)) / ((self.tree.hits + 1.0) / (self.tree.n + 2.0))
    }
}

/// 決まった種からの乱数 (splitmix64)。1 スレッドの選びを決定的にする
pub(super) fn next_u64(state: &mut u64) -> u64 {
    *state = state.wrapping_add(0x9E37_79B9_7F4A_7C15);
    let mut z = *state;
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

fn unif(state: &mut u64) -> f64 {
    ((next_u64(state) >> 11) as f64 + 0.5) / (1u64 << 53) as f64
}

/// Gamma(k, 1) (k ≥ 1、Marsaglia–Tsang)
fn gamma(k: f64, state: &mut u64) -> f64 {
    let d = k - 1.0 / 3.0;
    let c = 1.0 / (9.0 * d).sqrt();
    loop {
        // 標準正規 (Box–Muller)
        let (u1, u2) = (unif(state), unif(state));
        let x = (-2.0 * u1.ln()).sqrt() * (std::f64::consts::TAU * u2).cos();
        let v = 1.0 + c * x;
        if v <= 0.0 {
            continue;
        }
        let v = v * v * v;
        let u = unif(state);
        if u.ln() < 0.5 * x * x + d - d * v + d * v.ln() {
            return d * v;
        }
    }
}

/// θ ~ Beta(当たり + 1, 外れ + 1) (一様な事前、母数なし)
pub(super) fn beta_draw(a: &ArmStats, state: &mut u64) -> f64 {
    let x = gamma(a.hits + 1.0, state);
    let y = gamma(a.n - a.hits + 1.0, state);
    x / (x + y)
}

/// θ ~ Beta(当たり + a0, 外れ + b0) (事前 Beta(a0, b0)。a0, b0 ≥ 1)
pub(super) fn beta_draw_prior(a: &ArmStats, a0: f64, b0: f64, state: &mut u64) -> f64 {
    let x = gamma(a.hits + a0, state);
    let y = gamma(a.n - a.hits + b0, state);
    x / (x + y)
}

/// 腕ごとの事前 `prior[i] = (a0, b0)` で θ を引き、最大の腕の番号を返す ([`thompson_pick`] の事前つきの版)
pub(super) fn thompson_pick_prior(arms: &[ArmStats], prior: &[(f64, f64)], state: &mut u64) -> usize {
    let mut best = (0usize, f64::NEG_INFINITY);
    for (i, a) in arms.iter().enumerate() {
        let (a0, b0) = prior.get(i).copied().unwrap_or((1.0, 1.0));
        let t = beta_draw_prior(a, a0, b0, state);
        if t > best.1 {
            best = (i, t);
        }
    }
    best.0
}

/// 試作 `ENOMOTO_MIP_LCGGAP` (既定オフ、利用者の発案、analysis/lcg_20261202 13 節): `t` の LCG の腕の事前をギャップで偏らせる。
/// 値の文字: `l` (`1` も) = LCG の腕だけ Beta(1 + g, 2 − g)、`s` = 木の腕も対称に Beta(2 − g, 1 + g)。g は相対ギャップ ([`rel_gap01`])。
/// `u` (`l`・`s` と一緒に、親の依頼 (B)): ギャップが決まらない (暫定解がない・下界が有限でない) ときは g = 1 にせず、一様な Beta(1, 1) にする
/// (暫定解がないことは LP が弱いことを意味しない)。
/// 指標の文字 `d`・`t`・`c` (利用者の発案、analysis/lcg_20261202 21 節。どれか 1 つ): 指標 x で偏らせる。
/// - `d`: 根の LP の双対退化の度合い (非基底の列のうち被約費用が 0 のものの割合)。
/// - `t`: 木の途中も含む双対退化の度合い (これまでに解いた LP の単純な平均)。
/// - `c`: 閉じたノードのうち実行不能 (伝播・衝突・LP) で閉じた割合 (木の累計)。
/// q = x。`m` も付ければ q = 1 − (1 − g)(1 − x) (g が決まらなければ q = x、x が決まらなければ q = g、どちらもなければ一様)。
/// LCG の腕は Beta(1 + q, 2 − q)、木の腕は Beta(2 − q, 1 + q)。指標の文字があれば `l`・`s`・`u` より先に効く
pub(super) fn lcggap(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGGAP").map(|v| if v == "1" { "l".to_string() } else { v.to_string() }).unwrap_or_default()).contains(c)
}

/// 相対ギャップ |上界 − 下界| / max(|上界|, |下界|) を 0〜1 に (暫定解がない・下界が有限でないなら 1、両方 0 なら 0)。定数なし
pub(super) fn rel_gap01(z: Option<f64>, lb: f64) -> f64 {
    rel_gap01_opt(z, lb).unwrap_or(1.0)
}

/// [`rel_gap01`] と同じだが、ギャップが決まらない (暫定解がない・上界か下界が有限でない) なら `None`
pub(super) fn rel_gap01_opt(z: Option<f64>, lb: f64) -> Option<f64> {
    let z = z?;
    if !lb.is_finite() || !z.is_finite() {
        return None;
    }
    let m = z.abs().max(lb.abs());
    if m == 0.0 {
        return Some(0.0);
    }
    Some(((z - lb).abs() / m).clamp(0.0, 1.0))
}

/// 腕ごとに θ を 1 つずつ引き、最大の腕の番号を返す (Thompson 抽出)
pub(super) fn thompson_pick(arms: &[ArmStats], state: &mut u64) -> usize {
    let mut best = (0usize, f64::NEG_INFINITY);
    for (i, a) in arms.iter().enumerate() {
        let t = beta_draw(a, state);
        if t > best.1 {
            best = (i, t);
        }
    }
    best.0
}

/// 役の番号 (`t` の腕。0 は木)
pub(super) const ARM_TREE: usize = 0;
pub(super) const ARM_LS: usize = 1;
pub(super) const ARM_ALNS: usize = 2;
pub(super) const ARM_SHAVE: usize = 3;
/// LP の潜り (HJZ2 の試作 `ENOMOTO_MIP_NODEROLE` の `c`、根のカットのラウンドの合間だけ。[`super::solver::noderole`])
pub(super) const ARM_DIVE: usize = 4;
/// LCG の探索役 (`g`、根の定義域から始めて持ち続け、続きから回す。[`super::lcg::Engine`])
pub(super) const ARM_LCG: usize = 5;
/// core の役 (試作 `ENOMOTO_MIP_CORE`、[`super::corerole::CoreRole`]。根の定義域から始めて持ち続け、続きから回す)
pub(super) const ARM_CORE: usize = 6;
pub(super) const ARM_NAMES: [&str; 7] = ["tree", "LS", "ALNS-CP", "shave", "LP dive", "LCG", "core"];

/// `t` の状態 (Solver ごと)
pub(super) struct Thompson {
    pub(super) rng: u64,
    pub(super) arms: [ArmStats; 7],
    /// 腕ごとの事前 Beta(a0, b0) (既定は一様 (1, 1)。呼び手が選ぶ前に置く。試作 [`lcggap`])
    pub(super) prior: [(f64, f64); 7],
    /// 腕ごとの使った秒
    pub(super) secs: [f64; 7],
    /// 前回選んだ時刻 (求解の始めからの秒)。木の窓はここから
    pub(super) last_pick: f64,
    /// 直前の役の 1 回が使った秒 (木の窓はこれ以上になってから選ぶ。0 なら次の呼び口ですぐ選ぶ)
    pub(super) len: f64,
    /// 前回選んだ時の暫定解の値と全体の下界 (木の当たりの判定)
    pub(super) z0: Option<f64>,
    pub(super) lb0: f64,
}

impl Thompson {
    pub(super) fn new(seed: u64, z: Option<f64>, lb: f64) -> Self {
        Thompson { rng: seed ^ 0xD1B5_4A32_D192_ED03, arms: [ArmStats::default(); 7], prior: [(1.0, 1.0); 7], secs: [0.0; 7], last_pick: 0.0, len: 0.0, z0: z, lb0: lb }
    }

    /// 腕 `i` の当たりの率の事後の平均 (当たり + a0) / (回数 + a0 + b0) (事前 [`Self::prior`] つき。一様なら (h + 1) / (n + 2))
    pub(super) fn mean(&self, i: usize) -> f64 {
        let (a0, b0) = self.prior[i];
        (self.arms[i].hits + a0) / (self.arms[i].n + a0 + b0)
    }

    /// 呼び口で: 木の窓が `len` 以上なら木の 1 回を記録し、木と `avail` の役から 1 つ選ぶ。役を選んだら Some((役, 窓の秒))
    pub(super) fn decide(&mut self, now: f64, z: Option<f64>, lb: f64, avail: &[usize]) -> Option<(usize, f64)> {
        let w = now - self.last_pick;
        if w <= 0.0 || w < self.len || avail.is_empty() {
            return None;
        }
        let hit = z != self.z0 || lb > self.lb0;
        self.decide_hit(now, hit, z, lb, avail)
    }

    /// [`Self::decide`] の、木の窓の当たり `hit` を呼び手が決める形 (副の流れの前処理の腕: 前処理の効率で決める)。窓の長さの確かめは呼び手がする
    pub(super) fn decide_hit(&mut self, now: f64, hit: bool, z: Option<f64>, lb: f64, avail: &[usize]) -> Option<(usize, f64)> {
        let w = now - self.last_pick;
        self.arms[ARM_TREE].record(hit);
        self.secs[ARM_TREE] += w;
        let cand: Vec<usize> = std::iter::once(ARM_TREE).chain(avail.iter().copied()).collect();
        // 多腕バンディットの普通の始め方: 抽出を始める前に、まだ 1 回も引いていない腕をそれぞれ 1 回ずつ引く
        // (木の腕は今の窓で 1 回引いたので、残りの役の腕から)。未引きの腕が複数あれば、候補の順でなく乱数で等しい確率で選ぶ
        // (未引きの腕どうしは Beta(1, 1) で区別がないので、抽出と同じ。新しい母数はない)。候補の順で引くと、合間が 1 回しかない問題で
        // 先頭の腕 (LS・ALNS) が必ずその 1 回を取り、後ろの腕 (LP の潜り) が回らなかった (supportcase6 1T、analysis/cpsatab_20261202 の 6 節)。
        // LCG の 1 回目の上限は LS の 1 回 (`max_pull`) で決まるので、LS が候補にあって未引きの間は LCG を先に引かない (副の流れの hook)
        let untried: Vec<usize> = cand
            .iter()
            .copied()
            .filter(|&i| i != ARM_TREE && self.arms[i].n == 0.0)
            .filter(|&i| !(i == ARM_LCG && cand.contains(&ARM_LS) && self.arms[ARM_LS].n == 0.0))
            .collect();
        let first = match untried.len() {
            0 => None,
            1 => Some(untried[0]),
            l => Some(untried[(next_u64(&mut self.rng) % l as u64) as usize]),
        };
        let k = match first {
            Some(i) => i,
            None => {
                let stats: Vec<ArmStats> = cand.iter().map(|&i| self.arms[i]).collect();
                if cand.iter().any(|&i| self.prior[i] != (1.0, 1.0)) {
                    let pr: Vec<(f64, f64)> = cand.iter().map(|&i| self.prior[i]).collect();
                    cand[thompson_pick_prior(&stats, &pr, &mut self.rng)]
                } else {
                    cand[thompson_pick(&stats, &mut self.rng)]
                }
            }
        };
        self.last_pick = now;
        self.z0 = z;
        self.lb0 = lb;
        if self.len <= 0.0 {
            self.len = w;
        }
        (k != ARM_TREE).then_some((k, w))
    }

    /// 役を回した後: 結果を記録し、窓を回した後から数え直す
    pub(super) fn after(&mut self, arm: usize, used: f64, hit: bool, now: f64, z: Option<f64>, lb: f64) {
        self.arms[arm].record(hit);
        self.secs[arm] += used;
        self.len = used;
        self.last_pick = now;
        self.z0 = z;
        self.lb0 = lb;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hit_rate_prior() {
        // p0 = 1/2 なら T1PRIMAL の (hits + 1) / (n + 2) と同じ
        assert_eq!(hit_rate(3.0, 7.0, 0.5), 4.0 / 9.0);
        // 連続のない問題 (p0 = 1) は 1 から始まり、外れが続けば 2/(n + 2) で下がる
        assert_eq!(hit_rate(0.0, 0.0, 1.0), 1.0);
        assert!((hit_rate(0.0, 8.0, 1.0) - 0.2).abs() < 1e-12);
        // 連続ばかりの問題 (p0 = 0) は 0 から始まる
        assert_eq!(hit_rate(0.0, 0.0, 0.0), 0.0);
    }

    #[test]
    fn thompson_prefers_hits() {
        let mut st = 7u64;
        let arms = [ArmStats { hits: 1.0, n: 20.0 }, ArmStats { hits: 15.0, n: 20.0 }];
        let wins = (0..1000).filter(|_| thompson_pick(&arms, &mut st) == 1).count();
        assert!(wins > 950, "{wins}");
        // 統計なしは半々
        let arms = [ArmStats::default(), ArmStats::default()];
        let wins = (0..4000).filter(|_| thompson_pick(&arms, &mut st) == 1).count();
        assert!((1800..2200).contains(&wins), "{wins}");
    }

    #[test]
    fn bank_due() {
        let mut b = Bank::new(0.0, None);
        // 暫定解なし: h = p0 = 1、f = g = 1/2 (n = 0) → s = 0.25 × 1 × 1/2
        let (s, ..) = b.share(10.0, None, 1.0, 1.0);
        assert!((s - 0.125).abs() < 1e-12);
        assert_eq!(b.due(10.0, s, 100.0), Some(1.25));
        b.record(1.0, false);
        // 貯え 0.25 < 直前の 1 回 1.0 秒: まだ回さない
        assert_eq!(b.due(10.0, s, 100.0), None);
        // 20 秒: 貯え 2.5 − 1.0 = 1.5 ≥ 1.0
        assert_eq!(b.due(20.0, s, 100.0), Some(1.5));
        b.charge(0.01);
        assert!((b.spent - 1.01).abs() < 1e-12);
    }
}

#[cfg(test)]
mod q0_tests {
    use super::{bank_p0, q0_first};

    #[test]
    fn q0_first_trial() {
        // 切なら何も変えない
        assert_eq!(bank_p0(0.0, None), 0.0);
        assert_eq!(q0_first(None, 0.0, 0.0, true, 0.4, 10.0), None);
        // `1`: p0 = 0 の木の最初の区切りで 1 回だけ。根・2 回目・p0 > 0 では渡さない
        assert_eq!(q0_first(Some('1'), 0.0, 0.0, true, 0.5, 10.0), Some(5.0));
        assert_eq!(q0_first(Some('1'), 0.0, 0.0, false, 0.5, 10.0), None);
        assert_eq!(q0_first(Some('1'), 0.0, 1.0, true, 0.5, 10.0), None);
        assert_eq!(q0_first(Some('1'), 0.3, 0.0, true, 0.5, 10.0), None);
        // `p`: 0 だけを 1 に
        assert_eq!(bank_p0(0.0, Some('p')), 1.0);
        assert_eq!(bank_p0(0.3, Some('p')), 0.3);
        assert_eq!(q0_first(Some('p'), 1.0, 0.0, true, 0.5, 10.0), None);
    }
}
