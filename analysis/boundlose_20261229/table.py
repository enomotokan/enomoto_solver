"""rel240g の 1T の結果 (res_s0〜7.jsonl) から、両方とも時間切れ・600 秒の組の下界を比べて lose.md を作る。
リポジトリの根から: python3 analysis/boundlose_20261229/table.py
g = |基準の値 − 下界| / max(1, |基準の値|)。基準は既知の最適値 (solu.json)、なければ両ソルバー・両方の並びの一番良い解。
差 d = g当 − gH (正なら当方の負け)。|d| ≤ 1e-6 か、大きいほうの g の 1% 以内なら「同じ」とする (boundgap_20261224 と同じ決まり)。"""
import collections, glob, json
D = "analysis/rel240g_20261228/"; R = {}
for f in sorted(glob.glob(D + "res_s[0-9].jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["th"] == 1 and r["gap"] > 0: R[r["problem"], r["perm"], r["solver"]] = r
solu = json.load(open(D + "solu.json")); rows = []; cnt = collections.Counter(); n = collections.Counter(); miss = []; solved = []
for p in sorted({k[0] for k in R}):
    objs = [(abs(r["objective"]), r["objective"]) for q in (0, 240) for s in ("ours", "highs") if (r := R.get((p, q, s))) and r.get("objective") is not None]
    k = solu.get(p, {}); z = k.get("value") if k.get("kind") == "opt" else None; known = z is not None; res = {}
    if z is None and objs:  # 最小化の問題は一番小さい解。最大化かどうかは下界と解の大小で見る
        r = next((R[p, q, s] for q in (0, 240) for s in ("ours", "highs") if (p, q, s) in R and R[p, q, s].get("objective") is not None and R[p, q, s].get("bound") is not None), None)
        z = (max if r and r["bound"] > r["objective"] else min)(o for _, o in objs)
    for q in (0, 240):
        a, b = R.get((p, q, "ours")), R.get((p, q, "highs"))
        if not a or not b: continue
        n[q] += 1; oa, ob = a["status"] == "optimal", b["status"] == "optimal"
        if oa or ob:
            cnt[q, "解けた"] += 1; res[q] = ("E" if oa else "") + ("H" if ob else "") + "解"; 
            if ob and not oa: solved.append((p, q, a.get("bound"), z, b["time"]))
            continue
        if z is None or a.get("bound") is None or b.get("bound") is None: cnt[q, "比べられない"] += 1; miss.append((p, q, a["status"], b["status"], a.get("bound"), b.get("bound"))); res[q] = "?"; continue
        ga, gb = (abs(z - x["bound"]) / max(1, abs(z)) for x in (a, b)); d = ga - gb
        v = "同じ" if abs(d) <= max(1e-6, .01 * max(ga, gb)) else "負け" if d > 0 else "勝ち"; cnt[q, v] += 1; res[q] = (v, ga, gb, a, b)
    rows.append((p, z, known, res))
v = lambda x: x[0] if isinstance(x, tuple) else x
lose = [r for r in rows if any(v(x) == "負け" for x in r[3].values())]
def key(r):
    L = [x for x in r[3].values() if isinstance(x, tuple)]; b = all(v(r[3].get(q)) == "負け" for q in (0, 240))
    return (0 if b else 1 if len(r[3]) == 1 else 2, -min(x[1] - x[2] for x in L if x[0] == "負け"))
lose.sort(key=key); out = [__doc__.split("\n")[0], "", "| 並び | 比べた問題 | どちらかが解けた | 両方時間切れ: 負け | 同じ | 勝ち | 比べられない |", "|---|---|---|---|---|---|---|"]
for q in (0, 240): out.append(f"| {'元' if q == 0 else '並べ替え'} | {n[q]} | " + " | ".join(str(cnt[q, s]) for s in ("解けた", "負け", "同じ", "勝ち", "比べられない")) + " |")
both = [r[0] for r in lose if key(r)[0] == 0]; out += ["", f"両方の並びで負け: {len(both)} 問", "", "g は 当 / H。ノードは 当 / H (千)。基準の * は最適値が未知 (一番良い解)。", "", "| 問題 | 基準 | 元: 判定 | g | ノード | 並べ替え: 判定 | g | ノード |", "|---|---|---|---|---|---|---|---|"]
for p, z, kn, res in lose:
    c = []
    for q in (0, 240):
        x = res.get(q)
        c += [x[0], f"{x[1]:.4g} / {x[2]:.4g}", f"{x[3]['nodes']/1e3:.1f} / {x[4]['nodes']/1e3:.1f}"] if isinstance(x, tuple) else [x or "まだ", "", ""]
    out.append(f"| {p} | {z:.7g}{'' if kn else '*'} | " + " | ".join(c) + " |")
out += ["", "比べられない組 (解も最適値もないか、下界が無限大): " + "、".join(f"{m[0]} ({m[1]}; {m[4]} / {m[5]})" for m in miss)]
open("analysis/boundlose_20261229/lose.md", "w").write("\n".join(out) + "\n"); json.dump({"both": both}, open("analysis/boundlose_20261229/both.json", "w"))
