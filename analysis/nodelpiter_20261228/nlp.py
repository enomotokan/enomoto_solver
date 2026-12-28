"""HiGHS の NLP の行のまとめ (主の MIP だけ): python3 nlp.py ログ.gz"""
import gzip, statistics as st, sys
L = []
for l in gzip.open(sys.argv[1], "rt", errors="replace"):
    i = l.find("NLP d ")
    if i >= 0:
        t = l[i:].split(); L.append(dict(zip(t[1::2], t[2::2])))
L = [d for d in L if d.get("sub") == "0"]
for nm, f in (("木", lambda d: d["heur"] == "0" and d["rec"] == "0"), ("解き直し", lambda d: d["heur"] == "0" and d["rec"] != "0"), ("解探しの潜り", lambda d: d["heur"] != "0")):
    M = [d for d in L if f(d)]
    if not M: continue
    a = lambda k: sum(float(d[k]) for d in M) / len(M)
    print(f"  {nm} n {len(M)} 反復/LP {a('it'):.1f} 中央 {st.median(int(d['it']) for d in M)} 最大 {max(int(d['it']) for d in M)} ms {1e3*a('secs'):.1f} 行 {M[-1]['rows']} 深さ {a('d'):.1f} 実行不能の列 {a('pinf'):.1f} 固定 {a('fix'):.0f}/{M[-1]['ncol']}")
