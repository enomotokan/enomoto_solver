import sys
p=sys.argv[1]+'/src/mip/separation.rs'; t=open(p).read()
def sub(t,a,b,n=1):
    assert t.count(a)==n,(t.count(a),a[:90]); return t.replace(a,b)
t=sub(t,'let ok = wmax / wnz_min <= 1e6 && !(tab_budget && base.len() <= 1);','let ok = wmax / wnz_min <= 1e6 && !(tab_budget && base.len() <= 1) && !cut_rows_amplified(&w[..mr], wmin_keep, self.p.m);')
t=sub(t,'''                if wmax / wnz_min > 1e6 || (tab_budget && base.len() <= 1) {
                    ok = false;''','''                if wmax / wnz_min > 1e6 || (tab_budget && base.len() <= 1) || cut_rows_amplified(&w[..mr], wmin_keep, self.p.m) {
                    ok = false;''')
a='/// tableau の行の [`keep_tiny`]\n'
t=sub(t,a,'''/// tableau の行の重み `w` が、LP に足したカットの行 (元の行 `m0` 本の後ろ) を大きく使っていて、カットの右辺の丸めが整数の丸めに効きうるか。
/// カットの右辺の丸めは、残す係数の 1e-7 倍以下なら緩めない ([`super::cuts::sum_noise`]) ので、最大係数 1 のカットの右辺は 1e-7 ほど厳しすぎることがある。
/// `Σ |w_i| 1e-7` が `ENOMOTO_T_MIP_TAB_CUT_AMP` (既定 1e-3、0 で確かめない) を超える行からはカットを作らない。
/// fuzz_switch の種 76486 (analysis/widecoef_20261224 の 73 節): 右辺が 1.5e-9 厳しいカットを 1.1e8 倍で使い、0-1 列の下限を 1 に上げていた
fn cut_rows_amplified(w: &[f64], keep: f64, m0: usize) -> bool {
    let lim = tunable!("ENOMOTO_T_MIP_TAB_CUT_AMP", 1e-3, f64);
    lim > 0.0 && w.iter().skip(m0).map(|v| v.abs()).filter(|&v| v > keep).sum::<f64>() * 1e-7 > lim
}

'''+a)
open(p,'w').write(t)
