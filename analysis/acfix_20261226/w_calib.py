"""再スタートの見込み W (木の手間) の各案を、再スタートしなかった走の「判定の後に実際にかかった秒」と比べる。python3 w_calib.py ログ...
案: now = 今の式 (RR2FIX の下限こみ、ログの値)、all = 根のカット全体の伸びの率、half = カットの時間の後ろ半分の率、left = 残り時間。率が 0 なら残り時間。"""
import gzip, math, re, sys
R = []
for f in sys.argv[1:]:
    t = gzip.open(f, "rt", errors="ignore").read()
    if re.search(r"^MIP: restart \d+ \(", t, re.M): continue
    e = re.search(r"solve returned (\w+) after ([\d.]+)s \(time limit ([\d.]+)s", t)
    d = re.findall(r"tree work: ([\d.]+)s \((.*?); root LP (\S+), root bound (\S+), incumbent (\S+), cut loop (\S+)s, left ([\d.]+)s\)", t)
    if not e or not d: continue
    w, why, lp, lb, ub, cs, left = d[-1]; lp, lb, ub, cs, left, w = map(float, (lp, lb, ub, cs, left, w)); end, tl = float(e[2]), float(e[3])
    act = end - (tl - left); G = ub - lb
    if not math.isfinite(G) or G <= 0 or act < 0.05: continue
    r = [(float(b), float(a)) for a, b in re.findall(r"MIP: cut round \d+: \d+ cuts .*?obj (\S+) \(([\d.]+)s\)", t)]
    al = min(left, cs * G / (lb - lp)) if lb > lp and cs > 0 else left
    ha = float("nan")
    if len(r) >= 3:
        T, L = r[-1]; m = (r[0][0] + T) / 2; k = max(i for i, x in enumerate(r) if x[0] <= m + 1e-9); dl = L - r[k][1]
        ha = min(left, G * (T - r[k][0]) / dl) if dl > 1e-9 * max(1, abs(L)) else left
    R.append((f.split("/")[-1].split(".log")[0], e[1], act, w, al, ha, left, why.split(":")[0]))
print(f"{'走':40} {'終':10} {'実際':>7} {'now':>7} {'all':>7} {'half':>7} {'left':>7} 理由")
for r in sorted(R, key=lambda r: r[2]): print(f"{r[0][:40]:40} {r[1][:10]:10} " + " ".join(f"{v:7.1f}" for v in r[2:7]) + " " + r[7])
S = [r for r in R if r[1] == "Optimal"]
for n, k in (("now", 3), ("all", 4), ("half", 5), ("left", 6)):
    v = [math.log((r[k] + .1) / (r[2] + .1)) for r in S if math.isfinite(r[k])]
    v.sort()
    if v: print(f"{n:5} n={len(v)} log(見込み/実際) 中央値 {math.exp(v[len(v)//2]):.2f} 倍、|log| の平均 {math.exp(sum(map(abs, v))/len(v)):.2f} 倍、大きすぎ (3 倍超) {sum(x > math.log(3) for x in v)}、小さすぎ (1/3 未満) {sum(x < -math.log(3) for x in v)}")
