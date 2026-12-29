"""kind.py の出力 (logs/) から当方と HiGHS の段ごとの表: python3 kindtab.py"""
import gzip,re
from pathlib import Path
D=str(Path(__file__).resolve().parent)+"/logs/"
for p in ["ns1760995","ns1644855","savsched1","neos-2075418-temuka"]:
    try: k=gzip.open(D+p+"_kind_k.log.gz","rt").read(); h=gzip.open(D+p+"_kind_h.log.gz","rt").read()
    except Exception as e: print(p,e); continue
    it=int(re.search(r"main_loop_iters=(\d+)",k)[1]); H=int(re.search(r"ITERS (\d+)",h)[1])
    o={m[0].strip():float(m[1]) for m in re.findall(r"^  (\S+) +[\d.]+ms +[\d.]+% of wall +([\d.]+)us/iter",k,re.M)}
    hs={m[0]:float(m[1])/H*1e6 for m in re.findall(r"SimplexInner-time  (\w+) +: +([\d.e+-]+) \(",h)}; hc={m[0]:(int(m[1]),float(m[2])*1e6) for m in re.findall(r"SimplexInner-time  (\w+) +: .*?\): +(\d+) +([\d.e+-]+)",h)}
    print("==",p,"反復",it,H,"us/反復",re.search(r"\(([\d.]+)us/iter\) accounted=([\d.]+)",k).groups(),round(sum(hs.values())))
    pr=[("btran(rho_p)",["BTRAN"]),("price",["PRICE"]),("chuzr",["CHUZR_DUAL"]),("chuzc1",["CHUZC0","CHUZC1","CHUZC2","CHUZC3","CHUZC4","CHUZC5"]),("bfrt",["FTRAN_BFRT"]),("ftran",["FTRAN","FTRAN_DSE"]),("xb_update",["UPDATE_PRIMAL"]),("dse_update",["UPDATE_DSE_WEIGHT"]),("dual_update",["UPDATE_DUAL"]),("ft_update",["UPDATE_FACTOR","UPDATE_MATRIX","UPDATE_PIVOTS"]),("refactor",["INVERT","COMPUTE_DUAL","CORRECT_DUAL","COMPUTE_PRIMAL","COMPUTE_PR_IFS","COLLECT_PR_IFS","COMPUTE_DU_IFS","COMPUTE_DU_OBJ"])]
    for a,b in pr:
        x=o[a]; y=sum(hs.get(z,0) for z in b); print(f"  {a:14s} {x:8.1f} {y:8.1f}  差 {x-y:8.1f}  比 {x/max(y,1e-9):.2f}")
    print("  1 回の us: FTRAN",hc["FTRAN"],"DSE",hc["FTRAN_DSE"],"BFRT",hc["FTRAN_BFRT"],"INVERT",hc["INVERT"], "再分解", re.search(r"refactor_count=(\d+)",k)[1])
    print("\n".join("  "+l for l in k.split("\n") if l.startswith("FTRANKIND") or "xb_alpha" in l)); print("  HiGHS 結果の密度",re.findall(r"(FTRAN\S*(?: \w+)?) +performed.*?density of result \((\d+)",h,re.S))
