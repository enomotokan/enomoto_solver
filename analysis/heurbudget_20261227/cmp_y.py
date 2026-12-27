"""7 問の双対の段の手間÷CPU を、既定 (tk2)・y・z・yz で並べる。python3 cmp_y.py"""
import gzip, json, re, os
W = [3.48, 9063, 2.11, 2.11]; IX = [0, 6, 7, 8]
print("| 問題 | 腕 | CPU | 手間 | 手間÷CPU | lp | 反復 | lu | lum |\n|---|---|---|---|---|---|---|---|---|")
for p in ("uccase12", "neos-5049753-cuanza", "snp-02-004-104", "netdiversion", "sing44", "splice1k1", "k1mushroom"):
    for a in ("tk2", "tk2z", "tk2y", "tk2yz"):
        f = f"logs/{a}_{p}_s1.log.gz"
        if not os.path.exists(f): continue
        m = re.findall(r"^TKSCAN (\{.*\})", gzip.open(f, "rt").read(), re.M)
        v = max((json.loads(z)["dual"] for z in m if '"dual"' in z), key=lambda e: e[1])
        q = [v[5][i] * w * 1e-9 for i, w in zip(IX, W)]
        print(f"| {p} | {a[3:] or '既定'} | {v[1]:.1f} | {sum(q):.1f} | {sum(q)/v[1]:.2f} | " + " | ".join(f"{x:.1f}" for x in q) + " |")
