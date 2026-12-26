"""14 個の形 (r14) と 20 個だけ (x20) の 1T の手間 (TICKS の total) の比: python3 r14_ana.py res_x22b_t1.jsonl res_r14_t1.jsonl (13 個の形は res_r13_t1.jsonl だけを渡す)。
種 5・6 で走り直していない組は、+b4 の手間が x20 と同じ (= ropmin も道筋を変えない) ので、+b3 と b4 の両方を入れた x35 の値を使う。
両腕とも解けた組だけ。区間は問題で引き直す bootstrap 95%。"""
import collections, gzip, json, math, random, re, sys
L = "../removeC_20261224/logs/"; R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)): R[r["problem"], r["seed"], r["tag"]] = r["result"]
def tk(p, s, t):
    m = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"{L}{t}_{p}_s{s}.log.gz", "rt").read(), re.M); return int(m[-1]) if m else 0
E = []; C = collections.defaultdict(lambda: [0, 0, 0]); bad = []; rep = 0
for p, s in sorted({k[:2] for k in R}):
    t = next(a for a in ("r13", "r14", "x35") if (p, s, a) in R); rep += t == "x35"; a, b = R[p, s, "x20"], R[p, s, t]; c = C[s]
    c[0] += 1; c[1] += a["status"] == "optimal"; c[2] += b["status"] == "optimal"
    if a["status"] != b["status"]: print("状態が違う", p, s, a["status"], "→", b["status"], a.get("time"), b.get("time"))
    if a["status"] == b["status"] == "optimal":
        if abs(a["objective"] - b["objective"]) > 1e-6 * max(1, abs(a["objective"])): bad.append((p, s, a["objective"], b["objective"]))
        x, y = tk(p, s, "x20"), tk(p, s, t)
        if x and y: E.append((p, s, math.log(y / x)))
def ci(E):
    D = collections.defaultdict(list); [D[p].append(d) for p, s, d in E]; P = list(D); q = random.Random(1)
    f = lambda S: math.exp(sum(d for p in S for d in D[p]) / sum(len(D[p]) for p in S)); b = sorted(f(q.choices(P, k=len(P))) for _ in range(4000))
    return "%.3f [%.3f, %.3f] (%d 組、うち手間の同じ組 %d)" % (f(P), b[100], b[3899], len(E), sum(abs(d) < 1e-5 for *_, d in E))
print("x35 で代えた組", rep, "目的値の違い", bad or "なし")
for s in sorted(C): print("種", s, "走・解けた数 (20 個, 20+14 個)", C[s], ci([e for e in E if e[1] == s]))
X = ("mc11", "timtab1", "noswot")
G = (("種 13〜16 (13 個の形)", range(13, 17)),) if any(k[2] == "r13" for k in R) else (("種 5〜12", range(5, 13)), ("種 9〜12 (選ぶのに使わない)", range(9, 13)), ("種 7〜12 (値を選ぶ計測の後)", range(7, 13)))
for n, g in G:
    e = [x for x in E if x[1] in g]; print(n, ci(e), "| 3 問を除く", ci([x for x in e if x[0] not in X]), "| 解けた", sum(C[s][1] for s in g), "→", sum(C[s][2] for s in g))
D = collections.defaultdict(list); [D[p].append(d) for p, s, d in E]
print("問題ごと (全部の種、5% より違うもの):", ", ".join("%s %.2f(%d)" % (p, math.exp(sum(v) / len(v)), len(v)) for p, v in sorted(D.items(), key=lambda z: -sum(z[1]) / len(z[1])) if abs(sum(v) / len(v)) > .05))
