"""根のカットのループが止まった所で、続ける値打ちがあったかを机上で見る: python3 loopend.py [K=8]。logs/*_{ours,sol}.log.gz から。
ループごとに、最後の K 回の伸びの速さ v (/秒)、残りのギャップ G = 暫定解 - 下界、閉じる見込み G/v 秒、残り時間、止まった理由。
G/v が残り時間より短ければ「続ける」。暫定解はそのループの終わりの前で最後に出たもの。"""
import glob, gzip, os, re, sys
K = int(sys.argv[1]) if len(sys.argv) > 1 else 8; D = os.path.dirname(os.path.abspath(__file__))
R = re.compile(r"cut round (\d+): .*obj (-?[\d.e+-]+) \(([\d.]+)s\)"); B = re.compile(r"rounds so far \[(.*?)\]"); I = re.compile(r"incumbent (-?[\d.]+e[+-]?\d+)")
WHY = (("phase 2 time cap reached", "第2段の時間"), ("root cut time cap check", "根の時間 60 秒"), ("root cut work cap check", "手間の上限"))
print("| 問題 | 並び | 腕 | ループ | 回数 | 下界 始め → 終わり | 終わりの秒 | v (/秒) | G | G/v (秒) | 残り (秒) | 机上の判定 | 止まった理由 |\n|---|---|---|---|---:|---|---:|---:|---:|---:|---:|---|---|")
for f in sorted(glob.glob(D + "/logs/*_ours.log.gz") + glob.glob(D + "/logs/*_sol.log.gz")):
    p, q, w = os.path.basename(f)[:-7].rsplit("_", 2); ub = float("inf"); cur = []; why = ""; stall = False; out = []; off = 0.0; last = 0.0
    def end(tag):
        global cur, why, stall
        if len(cur) > 1:
            a = cur[max(0, len(cur) - 1 - K)]; b = cur[-1]; v = (b[1] - a[1]) / max(b[0] - a[0], 1e-9); G = ub - b[1]; left = 600 - b[0] - off
            t = G / v if v > 1e-9 * max(1, abs(b[1])) else float("inf")
            out.append((tag, len(cur), cur[0][1], b[1], b[0] + off, v, G, t, left, "続ける" if t <= left else "止める", why or ("停滞" if stall else "回数 25 など")))
        cur = []; why = ""; stall = False
    for l in gzip.open(f, "rt"):
        if m := I.search(l): ub = float(m[1])
        if "restart 1 (" in l or "restart 2 (" in l:
            end("主"); off += float(re.findall(r"\(([\d.]+)s\)", l)[-1])
        if m := R.search(l):
            r, o, t = int(m[1]), float(m[2]), float(m[3])
            if cur and t < cur[-1][0]: end("主")
            cur.append((t, o)); last = t
        if "-> stop" in l: why = next((b for a, b in WHY if a in l), l.split(":")[-1].strip()[:30])
        if "-> stall" in l: stall = True
        elif "-> progress" in l: stall = False
        if m := B.search(l):
            end("主"); cur = [(float(x.split(" at ")[1].rstrip("s")), float(x.split(" at ")[0])) for x in m[1].split(", ") if " at " in x and x.count(" ") == 2]; why = "裏の手間 20000 反復など"; end("裏")
        if "cut loop done:" in l: end("主")
    end("主")
    for o in out: print(f"| {p} | {q[1:]} | {w} | {o[0]} | {o[1]} | {o[2]:.6g} → {o[3]:.6g} | {o[4]:.0f} | {o[5]:.3g} | {o[6]:.4g} | {o[7]:.0f} | {o[8]:.0f} | {o[9]} | {o[10]} |")
