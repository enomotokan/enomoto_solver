"""ring_sec.txt の集計: 答えを全列挙 (ring.brute) と突き合わせ、秒を種ごとに 3 回の中央値で比べる"""
import collections, json, math, statistics as st, ring
T, S = collections.defaultdict(lambda: collections.defaultdict(list)), collections.Counter()
opt = {}
for l in open("ring_sec.txt"):
    if l[0] == "#": _, _, th, _, rep, _, cy = l.split(); continue
    r = json.loads(l); s = r["seed"]
    if s not in opt: opt[s] = ring.brute(ring.gen(s))
    b = opt[s]; ok = r["status"] == "infeasible" if b == math.inf else r["status"] == "optimal" and abs(r["obj"] - b) <= 1e-5 * max(1, abs(b))
    S[th, cy, r["status"] if r["status"] not in ("optimal", "infeasible") or ok else "誤り"] += 1; T[th, cy][s].append(r["sec"])
print("件数 (スレッド, 輪, 結果):", dict(S))
for th in "14":
    a, b = ({s: st.median(v) for s, v in T[th, c].items()} for c in "01"); q = [math.log(max(b[s], .01) / max(a[s], .01)) for s in a]
    print(f"{th}T 中央値の和 {sum(a.values()):.1f} → {sum(b.values()):.1f} 秒、比の幾何平均 {math.exp(sum(q) / len(q)):.3f}、1.5 倍以上速い {sum(x < -math.log(1.5) for x in q)}・遅い {sum(x > math.log(1.5) for x in q)} / {len(q)} 種、動きの大きい種:", [(s, a[s], b[s]) for s in sorted(a, key=lambda s: -abs(a[s] - b[s]))[:6]], "10035・40163:", [(a[s], b[s]) for s in (10035, 40163)])
