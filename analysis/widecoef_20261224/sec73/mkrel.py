import re,subprocess
S='/tmp/claude-0/s/690987479085/scratchpad/'; Q=S+'wtq/'; N=S+'wtn/'
rd=lambda p:open(p).read()
def wr(p,s): open(p,'w').write(s)
def ci(m): subprocess.run(['git','add','-A'],cwd=Q,check=True); subprocess.run(['git','commit','-qm',m],cwd=Q,check=True)
def sub(s,a,b,n=1):
    assert s.count(a)==n,(s.count(a),a[:80]); return s.replace(a,b)
def grab(t,start,end='\n}\n'):
    i=t.index(start); return t[i:t.index(end,i)+len(end)]
M,V=Q+'src/mip/mod.rs',Q+'src/mip/solver.rs'; nm,nv=rd(N+'src/mip/mod.rs'),rd(N+'src/mip/solver.rs')
# 1 係数の締めの桁落ち
v=rd(V); dd=grab(nv,'/// 倍々精度の数')
anchor='fn farkas_ratio<L: MipLp>'; k=v.index(anchor) if anchor in v else v.index('\nfn lp_farkas_ratio')+1
# 直前の doc コメントの前へ
def before(s,k):
    k=s.rfind('\n',0,k)+1
    while True:
        j=s.rfind('\n',0,k-1)+1
        if not s[j:k].startswith(('///','#[')): return k
        k=j
p=before(v,k); wr(V,v[:p]+dd+'\n'+v[p:])
m=rd(M); a=m.index('\nfn tighten_coefficients('); e=m.index('\n}\n',a)+3; f=m[a:e]
f=sub(f,'    let mut count = 0;\n','    let mut count = 0;\n    // 縮めた項の (行の中の位置, 元の係数)\n    let mut old: Vec<(usize, f64)> = Vec::new();\n')
f=sub(f,'        for e in rows[i].iter_mut() {\n','        let b0 = b;\n        old.clear();\n        for (t, e) in rows[i].iter_mut().enumerate() {\n')
f=sub(f,'                    e.1 = sg * (a - d);','                    old.push((t, e.1));\n                    e.1 = sg * (a - d);')
f=sub(f,'                    e.1 = sg * (a + d);','                    old.push((t, e.1));\n                    e.1 = sg * (a + d);')
f=sub(f,'        if changed {\n','        if changed {\n            if tunable!("ENOMOTO_T_COEF_TIGHTEN_EXACT", 1usize, usize) != 0 {\n                b = tightened_exactly(&mut rows[i], &old, sg, b0, b, lo, up);\n            }\n')
wr(M,m[:a]+f+'\n'+grab(nm,'/// [`tighten_coefficients`] で縮めた行の係数と右辺の桁落ち')+m[e:]); ci('1: 係数の締めの桁落ち (COEF_TIGHTEN_EXACT)')
# 2 強制行の 2 項等式
m=rd(M); g=grab(nm,'/// [`tree2_forceq_rows`]・[`forceq_int_rows`] で、行の活動の端')
k=before(m,m.index('fn forceq_row_err(')); m=m[:k]+g+'\n'+m[k:]
s='        let err = forceq_row_err(r);\n'; m=sub(m,s,'        if forceq_inexact(gap, mag) {\n            continue;\n        }\n'+s,2); wr(M,m); ci('2: 強制行の 2 項等式 (FORCEQ_EXACT)')
# 3 小さい項 (先端と同じ全部入り)
C=Q+'src/mip/cuts.rs'; c=rd(C); c=sub(c,'tunable!("ENOMOTO_T_SMALL_TERM_RELAX", 0usize, usize)','tunable!("ENOMOTO_T_SMALL_TERM_RELAX", 63usize, usize)')
i=c.index('/// 右辺を緩めずに小さい項を落とす所を直したか'); j=c.index('/// 1 = 経路・網の集約',i)
c=c[:i]+'''/// 右辺を緩めずに小さい項を落とす所を直したか (analysis/widecoef_20261224 29・73 節)。`ENOMOTO_T_SMALL_TERM_RELAX` のビット (既定は全部入り、0 で 0.3.8 の動き。
/// 0 では、big-M の問題で 1・8・16 の所がそれぞれ最適解を切り、別の値を最適と返した):
'''+c[j:]
i=c.index('        // カットの側はこの版では既定で切 (`ENOMOTO_T_SMALL_TERM_RELAX=0`)'); j=c.index('            return;\n        }\n',i)+len('            return;\n        }\n'); c=c[:i]+c[j:]
wr(C,c); ci('3: カットの計算で小さい項を右辺に移す (SMALL_TERM_RELAX=63)')
# 4 葉の守り
o=rd(Q+'src/mip/origchk.rs'); g=grab(rd(N+'src/mip/origchk.rs'),'/// `ENOMOTO_T_MIP_FEASABS`: 受け取られなかった葉の点').replace('ENOMOTO_T_MIP_FEASABS','ENOMOTO_T_MIP_LEAF_RECHECK')
k=before(o,o.index('fn check_inner(')); wr(Q+'src/mip/origchk.rs',o[:k]+g+'\n'+o[k:])
dbg=lambda t:t.replace('ENOMOTO_DEBUG_FEASABS','ENOMOTO_DEBUG_LEAF_RECHECK').replace('FEASABS: ','LEAF_RECHECK: ').replace('ENOMOTO_T_MIP_FEASABS','ENOMOTO_T_MIP_LEAF_RECHECK')
m=rd(M); g=dbg(grab(nm,'/// 整数の組を決めた問題の解き直し ([`refine_fixed`]) の結論')+'\n'+grab(nm,'/// `ENOMOTO_T_MIP_FEASABS` の葉の解き直し'))
i=nm.index('fn infeasible_certified('); g+='\n'+nm[before(nm,i):nm.index('\n}\n',i)+3]
k=before(m,m.index('fn tol_leak_bound(')); wr(M,m[:k]+g+'\n'+m[k:])
v=rd(V); g=grab(nv,'/// 行の重み `y` が実行不能の証明になるかを、丸めを外向きに取って'); k=before(v,v.index('struct Dd(')) ; v=v[:k]+g+'\n'+v[k:]
g=dbg(grab(nv,'    /// 整数列を今の定義域の値 (`x`) に固定した葉を','\n    }\n')); x='    /// 診断用 (`ENOMOTO_MIP_DEBUG_LPINF`): ノードの LP が実行不能'; v=sub(v,x,g+'\n'+x)
i=nv.index('                    // `ENOMOTO_T_MIP_FEASABS`: 整数が全部固定された葉の LP 解を'); j=nv.index('                    if self.dbg_on {',i)
g=dbg(nv[i:j]).replace('super::problem::feas_abs_on()','tunable!("ENOMOTO_T_MIP_LEAF_RECHECK", 1usize, usize) != 0')
z='                    if self.dbg_on {\n                        let (fx, ox, oxr) ='; v=sub(v,z,g+z); wr(V,v); ci('4: 受け取れなかった葉を解き直してから閉じる (LEAF_RECHECK)')
