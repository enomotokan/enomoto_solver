# cp_root.sh の結果のまとめ: 問題ごとに 既定 / a / r の周の秒 (FACETIME root を再始動をまたいで足す)・LP の秒・根で止めたときの限界。
import re, sys, json, glob, os, math
D = sys.argv[1]; TH = sys.argv[2]
probs = sorted({os.path.basename(f).rsplit(f"_t{TH}_", 1)[0] for f in glob.glob(f"{D}/*_t{TH}_*.log")})
tot = {v: [0.0, 0.0] for v in "0ar"}; lr = {"a": [], "r": []}
print(f"{'問題':22s} " + " | ".join(f"{v}: 周 LP 限界" for v in "0ar"))
for p in probs:
    row = {}
    for v in "0ar":
        f = f"{D}/{p}_t{TH}_{v}.log"
        if not os.path.exists(f): continue
        txt = open(f, errors="replace").read()
        loop = sum(float(m) for m in re.findall(r"FACETIME root .*loop ([\d.]+)s", txt))
        lp = sum(float(m) for m in re.findall(r"FACETIME root .* LP ([\d.]+)s", txt))
        js = [l for l in txt.splitlines() if l.startswith("{")]
        bd = json.loads(js[-1])["bound"] if js else None
        row[v] = (loop, lp, bd)
    if len(row) < 3: continue
    for v in "0ar": tot[v][0] += row[v][0]; tot[v][1] += row[v][1]
    for v in "ar":
        if row["0"][0] > 0.05 and row[v][0] > 0.05: lr[v].append(math.log(row[v][0] / row["0"][0]))
    print(f"{p:22s} " + " | ".join(f"{row[v][0]:6.2f} {row[v][1]:6.2f} {row[v][2]!s:>14.14s}" for v in "0ar"))
print("合計 周/LP: " + ", ".join(f"{v} {tot[v][0]:.1f}/{tot[v][1]:.1f}" for v in "0ar"))
for v in "ar":
    if lr[v]: print(f"{v}: 周の比 (対既定) 幾何平均 {math.exp(sum(lr[v])/len(lr[v])):.3f} ({len(lr[v])} 問)")
