# 型 C の根だけの調べ: ログからラウンドの数・足したカット・候補・止まった理由を拾う
import gzip,re,glob,sys
P="physiciansched3-3 netdiversion leo1 germanrr uccase9 neos-2746589-doon bab2 neos-5195221-niemur supportcase40".split()
rr=re.compile(r"MIP: cut round (\d+): (\d+) cuts \(of (\d+), sep ([\d.]+)s, LP (\d+) iters\).*obj ([-\d.e+]+) \(([\d.]+)s\)")
for p in P:
    for a in sys.argv[1:] or ["def","par05","stall","both"]:
        f=f"logs/{p}_ours_{a}.log.gz"
        L=gzip.open(f,'rt',errors='replace').read().splitlines()
        R=[m.groups() for m in map(rr.search,L) if m]
        stop=[l for l in L if re.search(r"cut loop.*stop|cutstop|; stop", l)]
        if not R: print(p,a,"ラウンドなし",stop[-1:] ); continue
        n=len(R); cuts=sum(int(x[1]) for x in R); cand=sum(int(x[2]) for x in R)
        t0=float(R[0][6]); t1=float(R[-1][6])
        print(f"{p:20s} {a:6s} rounds {n:3d} cuts {cuts:5d} (候補 {cand:6d}, 1 ラウンド平均 {cuts/n:6.1f}) 時刻 {t0:.1f}->{t1:.1f}s | {stop[-1][:110] if stop else '-'}")
