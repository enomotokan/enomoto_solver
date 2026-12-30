"""進みの判定の診断 (ENOMOTO_MIP_DIAG_CUTPROG=1) のログから、案 F (段階 B で下界 -inf が続けて n 回なら「進みなし」) の発火を数える"""
import gzip,glob,re,collections
R=re.compile(r"CUTPROG: iter (\d+) stage_b (\w+) bound (\S+) last (\S+) start (\S+) window (\d+)")
print("| 問題 | 判定のある LP | うち -inf が出た LP | 段階 B で -inf 2 回続き | その LP の後の成り行き (止める反復 → 実際に最後に見た反復) |\n|---|---|---|---|---|")
T=collections.Counter(); files=0; ev=0
for f in sorted(glob.glob("F_*.gz")):
    files+=1; lps=[]; last=None
    for l in gzip.open(f,"rt",errors="replace"):
        m=R.search(l)
        if not m: last=None; continue
        it=int(m[1])
        if last is None or it<=last: lps.append([])
        lps[-1].append((it,m[2]=="true",m[3],int(m[6]))); last=it
    ev+=bool(lps); ni=[x for x in lps if any(b=="-inf" for _,_,b,_ in x)]; fire=[]
    for x in lps:
        run=0
        for it,sb,b,w in x:
            run=run+1 if sb and b=="-inf" else 0
            if run==2: fire.append((it,x[-1][0],x[-1][2])); break
    T["lp"]+=len(lps);T["inf"]+=len(ni);T["fire"]+=len(fire);T["fp"]+=bool(fire)
    if ni: print(f"| {f[2:-7]} | {len(lps)} | {len(ni)} | {len(fire)} | {'、'.join(f'{a}→{b}' for a,b,c in fire[:6])} |")
print(f"\n走 {files}、判定のあった走 {ev}、判定のある LP {T['lp']}、-inf の出た LP {T['inf']}、発火 {T['fire']} 本 ({T['fp']} 走)")
