"""9 節: scanpre.jsonl の集計。腕ごとに、既定より前処理の後の行・列・非零が減った問題の数、増えた問題の数、減りの割合 (幾何平均と最大) を出す。
python3 tabpre.py scanpre.jsonl [P58 の一覧 json]"""
import json, sys, math, collections
R = collections.defaultdict(dict)
for l in open(sys.argv[1]):
    r = json.loads(l)
    if r["status"] == "ok" and r["last"]: R[r["problem"]][r["arm"]] = r
p58 = None
if len(sys.argv) > 2: p58 = {p[0] for p in json.load(open(sys.argv[2]))["pairs"]}
for sub, sel in (("全部", lambda p: True), ("P58", lambda p: p58 is None or p in p58)):
    if sub == "P58" and p58 is None: continue
    print(f"== {sub}")
    for a in ("isa", "fmr", "both"):
        ps = [p for p in R if "def" in R[p] and a in R[p] and sel(p)]
        st = {k: [0, 0, []] for k in ("行", "列", "非零")}
        fm = sum(1 for p in ps if R[p][a]["fm"][0] > 0)
        big = []
        for p in ps:
            d = R[p]["def"]["last"]; x = R[p][a]["last"]
            for k, i in (("行", 1), ("列", 3), ("非零", 5)):
                if x[i] < d[i]: st[k][0] += 1
                elif x[i] > d[i]: st[k][1] += 1
                if d[i] > 0: st[k][2].append(x[i] / d[i])
            if d[5] > 0 and x[5] / d[5] < 0.97: big.append((round(x[5] / d[5], 3), p))
        print(f"  {a}: 問題 {len(ps)}、FM が列を消した問題 {fm}")
        for k, (dn, up, rs) in st.items():
            g = math.exp(sum(math.log(max(v, 1e-9)) for v in rs) / len(rs)) if rs else 1
            print(f"    {k}: 減 {dn} 問・増 {up} 問、比の幾何平均 {g:.4f}、最小 {min(rs) if rs else 1:.3f}")
        print("    非零が 3% 以上減った問題:", sorted(big)[:15])
