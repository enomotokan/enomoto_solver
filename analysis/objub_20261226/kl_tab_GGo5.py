"""kql3h は h で、かけ直さないときは 3 の解を捨てるので、働いた = k のかけ直しだけと数える。
目的が連続の 1 列の 14 問 × ×1・q1・q2 の 既定 / kq / kq3 (02e4c73de4・1T・300 秒) の表と提案表 (HEAD5 の依頼 3、2026-12-27)。
res_kl_GGo5.jsonl を読む。既定は今の時間帯で取り直した kndef_1T。
比は (秒+10) の幾何平均 (時間切れは 300 秒)、95% 信頼区間は組の再標本 (2 万回)。
働いた = k の前処理のかけ直し・3 の Local-MIP が解を良くした のどちらか。解けた = 300 秒内に最適。
解だけ変わった = 両方とも時間切れで解の値が違う組 (良 / 悪)。"""
import gzip, json, math, random, re
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "removeC_20261224" / "logs"
R = {(r["tag"], r["problem"]): r for r in map(json.loads, open(D / "res_kl_GGo5.jsonl"))}
P = "bppc4-08 fiball roll3000 swath1 b-ball bppc8-09 neos-4322846-ryton neos-4391920-timok neos-5178119-nalagi swath2 neos-5193246-nerang ns2071214 neos-4359986-taipa opt1217".split()
Q = [p + v for v in ["", "__q1", "__q2"] for p in P]
sec = lambda r: r["result"]["time"] if r["result"]["status"] == "optimal" else 300.0
def cell(r):
    if r is None: return "-"
    s = r["result"]
    return f"{s['time']:.1f}" if s["status"] == "optimal" else f"TL {s.get('objective')!s:.8}"
def work(tag, q):
    f = L / f"{tag}_{q}_s1.log.gz"
    if not f.exists(): return None
    x = gzip.open(f, "rt").read()
    k = x.count("presolving again with the bound on the objective") > 0
    l3 = re.findall(r"OBJUB 3: Local-MIP in the presolved problem from (\S+): (\S+)", x)
    b3 = bool(l3) and l3[0][1] != "no" and (l3[0][0] == "nothing" or float(l3[0][1]) < float(l3[0][0]) - 1e-9 * max(1.0, abs(float(l3[0][0]))))
    return k, b3
print("| 問題 | 既定 | kq | kq3 | kq の働き | kq3 の働き |"); print("|---|---|---|---|---|---|")
for q in Q:
    a, b, c = R.get(("kndef_1T", q)), R.get(("klkq_1T", q)), R.get(("klkq3_1T", q))
    wb, wc = work("klkq_1T", q), work("klkq3_1T", q)
    f = lambda w: "-" if w is None else ("k" if w[0] else "") + ("3" if len(w) > 1 and w[1] else "") or "なし"
    print(f"| {q} | {cell(a)} | {cell(b)} | {cell(c)} | {f(wb and (wb[0],))} | {f(wc)} |")
random.seed(1)
print("\n| 形 | 組 | 働いた組 | 解けた (既定→形) | (秒+10) 比 [95%CI] | 働いた組の比 | 解だけ変わった 良/悪 | 害 (比 >1.1 か解が悪い) |"); print("|---|---|---|---|---|---|---|---|")
for tag, nm in [("klkq_1T", "kq"), ("klkq3_1T", "kq3"), ("klkql3h_1T", "kql3h")]:
    xs, xw, sa, sb, good, bad, harm = [], [], 0, 0, 0, 0, []
    for q in Q:
        a, b = R.get(("kndef_1T", q)), R.get((tag, q))
        if not a or not b: continue
        w = work(tag, q); w = (w[0],) if nm in ("kq", "kql3h") and w else w; wk = bool(w and any(w))
        x = math.log((sec(b) + 10) / (sec(a) + 10)); xs.append(x)
        if wk: xw.append(x)
        sa += a["result"]["status"] == "optimal"; sb += b["result"]["status"] == "optimal"
        if a["result"]["status"] == b["result"]["status"] == "time_limit":
            oa, ob = a["result"].get("objective"), b["result"].get("objective")
            if oa is not None and ob is not None and abs(oa - ob) > 1e-6 * max(1, abs(oa)):
                if ob < oa: good += 1
                else: bad += 1; harm.append(f"{q} 解 {oa:.6g}→{ob:.6g}")
        elif x > math.log(1.1): harm.append(f"{q} {sec(a):.0f}→{sec(b):.0f}s")
    bs = sorted(math.exp(sum(random.choice(xs) for _ in xs) / len(xs)) for _ in range(20000)) if xs else []
    g = lambda v: f"{math.exp(sum(v) / len(v)):.3f}" if v else "-"
    print(f"| {nm} | {len(xs)} | {len(xw)} | {sa}→{sb} | {g(xs)} [{bs[500]:.3f}, {bs[19499]:.3f}] | {g(xw)} | {good}/{bad} | {'; '.join(harm) or 'なし'} |")
