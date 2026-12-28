"""c の案の机上の見込み (cd.jsonl): あきらめる時点で、残りの押し出しの見込み (残り × それまでの 1 本の秒) と同じだけ単体を回し、解けなければ押し出しに戻る。
単体の秒は「今の形の全体 − あきらめの時刻」、押し切りの秒は「上限なしの全体」から取る。"""
import json, re
R = {}
for l in open("cd.jsonl"): r = json.loads(l); R[r["p"], r["suf"]] = r
for (p, s), r in R.items():
    if s != "def": continue
    t = " ".join(r["L"]); q = re.search(r"([0-9.]+) CROSSOVER megiddo: (\d+) superbasics left", t); n = R.get((p, "nolim"))
    if not q or not n: continue
    lo = int(re.search(r"leftover superbasics=(\d+)", t)[1]); m = int(re.search(r"CROSSOVER m=(\d+)", t)[1]); T = float(re.search(r"megiddo prof: total=([0-9.]+)", t)[1]); left = int(q[2]); at = float(q[1])
    est = left * T / (lo - left); sx = r["t"] - at; done = "optimal" in r["res"]; nd = "optimal" in n["res"]
    hy = at + sx if done and sx <= est else n["t"] + est
    print(f"| {p} | {m} | {lo} | {left} | {at:.0f} | {est:.1f} | {'' if done else '>'}{sx:.1f} | {'' if done else '>'}{r['t']:.0f} | {'' if nd else '>'}{n['t']:.0f} | {'' if (nd or (done and sx<=est)) else '>'}{hy:.0f} | {'続ける' if left < m else 'やめる'} |")
