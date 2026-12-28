import sys,re
W=sys.argv[1]; p=W+'/src/mip/separation.rs'; t=open(p).read()
def sub(t,a,b,n=1):
    assert t.count(a)==n,(t.count(a),a[:90]); return t.replace(a,b)
a='''    let amin = base.iter().filter(|&&(k, a)| k < n && vars.lo[k] != vars.up[k] && a.abs() > 1e-6).fold(f64::INFINITY, |m, &(_, a)| m.min(a.abs()));
'''
b='''    let all = super::cuts::small_term_all();
    let keep = |k: usize, a: f64| vars.lo[k] != vars.up[k] && if all { a != 0.0 } else { k < n && a.abs() > 1e-6 };
    let amin = base.iter().filter(|&&(k, a)| keep(k, a)).fold(if all { wmin } else { f64::INFINITY }, |m, &(_, a)| m.min(a.abs()));
'''
t=sub(t,a,b)
t=sub(t,'fn keep_tiny(base: &mut Vec<(usize, f64)>, tiny: &mut Vec<(usize, f64)>, n: usize, vars: &super::cuts::CutVars, mags','fn keep_tiny(base: &mut Vec<(usize, f64)>, tiny: &mut Vec<(usize, f64)>, n: usize, wmin: f64, vars: &super::cuts::CutVars, mags')
t=sub(t,'''        keep_tiny(base, tiny, n, vars, mags);''','''        keep_tiny(base, tiny, n, f64::INFINITY, vars, mags);''')
t=sub(t,'''        keep_tiny(&mut base, &mut tiny, n, vars, mags);''','''        keep_tiny(&mut base, &mut tiny, n, wmin, vars, mags);''')
t=sub(t,'fn base_terms(touched: &[usize], agg: &[f64], n: usize, vars:','fn base_terms(touched: &[usize], agg: &[f64], n: usize, wmin: f64, vars:')
t=t.replace('base_terms(&touched, &agg, n, vars, |g| touched','base_terms(&touched, &agg, n, f64::INFINITY, vars, |g| touched')
wm='.iter().fold(f64::INFINITY, |m, t| m.min(t.1.abs()))'
t=sub(t,'base_terms(&touched, &agg, n, vars, |g| weights','base_terms(&touched, &agg, n, weights'+wm+', vars, |g| weights')
t=sub(t,'base_terms(&touched, &agg, n, &vars, |g| wts','base_terms(&touched, &agg, n, wts'+wm+', &vars, |g| wts')
t=t.replace('1.0e-13], 4, &vars','1.0e-13], 4, f64::INFINITY, &vars').replace('keep_tiny(&mut base, &mut tiny, 5, &vars','keep_tiny(&mut base, &mut tiny, 5, f64::INFINITY, &vars')
a='/// 効きうる項があるときだけ `mags` で計る\n'
t=sub(t,a,a+'''/// 「残す係数」には行の余裕と 1e-6 以下の係数も入れる ([`super::cuts::small_term_all`])。整数列の係数がカットの中で打ち消し合うと小さい係数だけが
/// 残り、仕上げが最大係数を 1 に広げるので、大きい係数だけと比べて落とした項が効いてしまう。`wmin` は、この後で足す行の余裕の |係数| の最小
''')
open(p,'w').write(t)
p=W+'/src/mip/cuts.rs'; t=open(p).read()
a='filter(|t| t.1.abs() > 1e-6).fold(f64::INFINITY, |m, t| m.min(t.1.abs()))'
if 'get_or_insert_with(|| row.iter().'+a in t:
    t=sub(t,'get_or_insert_with(|| row.iter().'+a+')','get_or_insert_with(|| {\n            let lim = if small_term_all() { 1e-12 } else { 1e-6 };\n            row.iter().filter(|t| t.1.abs() > lim).fold(f64::INFINITY, |m, t| m.min(t.1.abs()))\n        })')
else:
    t=sub(t,'let amin = row.iter().'+a,'let lim = if small_term_all() { 1e-12 } else { 1e-6 };\n    let amin = row.iter().filter(|t| t.1.abs() > lim).fold(f64::INFINITY, |m, t| m.min(t.1.abs()))')
a='/// 列の打ち消しの残りを丸めの誤差とみなす幅'
t=sub(t,a,'''/// 集約した行の小さい項を落としてよいかを、1e-6 以下の係数と行の余裕も含めた「残す係数」の最小と比べるか (既定 1、0 で以前の動き: 1e-6 より大きい構造列の
/// 係数とだけ比べる)。big-M の行 (1e7) を 1e-7 倍した集約で、7.28e-12 x を落とした後に整数列の係数が打ち消し合い、残った 1e-7 を 1 に広げて
/// カットが最適解を 7.3e-5 切っていた (fuzz_switch の種 79987。analysis/widecoef_20261224 の 73 節)
pub(crate) fn small_term_all() -> bool {
    tunable!("ENOMOTO_T_SMALL_TERM_ALL", 1usize, usize) != 0
}

'''+a)
open(p,'w').write(t)
