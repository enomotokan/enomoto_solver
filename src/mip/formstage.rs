//! 試作 `ENOMOTO_MIP_FORMSTAGE` (既定は切、記録は analysis/formstage_20261229): 元の行の構造だけから出る「定式化を強めるカット」だけの段を、
//! 根のカットのループの外側 (前・後) に置く。
//!
//! - 族: [`super::separation`] の `separate` のうち、LP の基底も行の集約も使わないもの (クリーク・implied bound・IBAGG)。
//!   ほかの試作 (`ENOMOTO_MIP_MTZ`・`PSPLIT`・`BIGMCYC`・`SMS` のカットなど、元の行のカットの分離より前に候補を出すもの) は、
//!   それぞれの環境変数を立てればこの段にも入る。PSPLIT はこの段だけで出す (ループの中では分が悪かった、reform_20261229/3_psplit の 7 節)。
//!   FLOWSPLIT は LP を重ねて解く形で `separate` の外にあり、まだ入っていない。VALLINK は前処理で行を書き換えるので、段とは関係なく両方に効く
//! - 値の文字: `f` = ループの前、`e` = ループの後 (下界が伸びたらループに戻る)。`0` は切で、根の終わりの下界と手間だけをログに出す (比べ用)。`x` = 最初の根のカットの終わりで求解を終える (数え用)。
//!   `S` (`x` と) = 終える前に、今の c-MIR とクリークを全部の行から素直に足す繰り返しを `ENOMOTO_T_MIP_BOUNDTRY_SECS` 秒まで回す (数え用、同)。
//!   `L` (`x` と) = 終える前に、そこまでと同じ秒だけ全体の LCG を回す (数え用、analysis/boundtry_20261229)
//! - 段の止め方: 最初の根の LP の手間を 1 口とし、1 口使うごとに下界の伸びを見て、停滞の判定 (ループと同じ相対 1e-4) を越えていれば次の 1 口へ。
//!   足すカットがなくなっても終わり。1 回の LP の手間は、そこまでの求解の手間まで (越えたら足した行を外して段を終える)
//! - 戻した後の伸び ÷ 手間が前の周より悪ければ、そこで終わり

fn val() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_FORMSTAGE")
}

/// `c` = `f` (前) か `e` (後) の段を使うか (`x` = 根で終えるか)
pub(super) fn at(c: char) -> bool {
    val().is_some_and(|v| v.contains(c))
}

pub(super) fn on() -> bool {
    at('f') || at('e')
}

/// 根の終わりの下界と手間をログに出すか (切の腕でも)
pub(super) fn log() -> bool {
    val().is_some()
}
