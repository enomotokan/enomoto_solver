"""LIFTSPP の行の長さ 64 の上限を外した走と既定の走のログの照合: 時間を消した行の共通の頭の長さを出す (python3 lift_ana.py)"""
import gzip, re, glob
for f in sorted(glob.glob("logs/lift_def_*_s1_ours.log.gz")):
    def rd(g):
        o = []
        for l in gzip.open(g, "rt", errors="replace"):
            l = re.sub(r"[-+]?\d+\.?\d*(e[-+]?\d+)?\s?(ms|s)\b|T=\S+|(time|secs?|rate)\S*[ =]\S+", "#", l)
            o.append(l.rstrip())
        return o
    a, b = rd(f), rd(f.replace("lift_def", "lift_off"))
    k = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
    print("##", f.split("lift_def_")[1][:20], len(a), len(b), "違う行", len(k), "最初", k[:1])
    for i in k[:3]: print("  A", a[i][:260]); print("  B", b[i][:260])
