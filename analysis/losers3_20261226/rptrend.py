"""なぞりで両者とも分枝したノードを HiGHS の処理順に区切り、LP 値・固定数・固定の理由を並べる: python3 rptrend.py <replay.txt> <当方のログ.gz> [一般整数の列の番号のファイル (道筋に含むノードを除く)]"""
import gzip, re, statistics as st, sys
G = set(open(sys.argv[3]).read().split()) if len(sys.argv) > 3 else set(); H = {}
def why(t): return {x[0]: int(x[1:]) for x in next((y for y in t if y[0] == "#"), "#")[1:].split(",") if x}
for l in open(sys.argv[1]):
    t = l.split(); H[int(t[0])] = (t[1], float(t[4]), int(t[5]), int(t[6]), why(t[7:]))
R = []
for l in gzip.open(sys.argv[2], "rt"):
    m = re.search(r" ER (.*)", l)
    if m:
        t = m[1].split(); s = int(t[1])
        if any(re.match(r"\d+", x).group() in G for x in t[12:] if x[0] != "#"): continue
        if s >= 0 and t[3] == "br" and H[s][0] == "5": R.append((s, float(t[5]), int(t[7]), int(t[8]), why(t[12:]), H[s]))
R.sort(key=lambda r: r[0]); n = 10; med = lambda v: round(st.median(v), 1)
print("区間 件数 深さ | LP 当方 HiGHS | 固定 当方 HiGHS | 大域分 (固定 - 変更の数) 当方 HiGHS | 当方の理由の平均 | HiGHS の理由の平均")
av = lambda ds: " ".join(f"{k}{st.mean(d.get(k, 0) for d in ds):.0f}" for k in dict.fromkeys(k for d in ds for k in d) if st.mean(d.get(k, 0) for d in ds) >= .5)
for i in range(n):
    r = R[len(R) * i // n:len(R) * (i + 1) // n]
    if not r: continue
    print(r[0][0], len(r), med([x[5][3] for x in r]), "|", med([x[1] for x in r]), med([x[5][1] for x in r]), "|", med([x[2] for x in r]), med([x[5][2] for x in r]), "|",
          med([x[2] - sum(x[4].values()) for x in r]), med([x[5][2] - sum(x[5][4].values()) for x in r]), "|", av([x[4] for x in r]), "|", av([x[5][4] for x in r]))
