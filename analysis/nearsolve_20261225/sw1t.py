"""PROBE_SEPWORK の 1T の比べ: 試し (cut selection probe) が変わった問題と変わらない問題を分けた比と、道筋の一致。
python3 sw1t.py [res_sw_1t.jsonl]  (ログは logs_sw1t/。まだ移していないものは logs/ を見る)
変わったかの判定は swtab.py と同じ (回数・理由・選んだ側)。比は picktab.py と同じ ((秒+10)、時間切れは制限の秒、mc11 など 4 問は抜く)。"""
import gzip, json, math, random, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; OK = ("optimal", "infeasible"); EX = ("mc11", "timtab1", "noswot", "10teams"); TL = 300
T = {}
for r in map(json.loads, open(sys.argv[1] if len(sys.argv) > 1 else D / "res_sw_1t.jsonl")): T.setdefault(r["p"], {})[r["arm"]] = r
def probe(r):
    f = f"{r['p']}_{r['arm']}_s1_t1_tl300.log.gz"; q = D / "logs_sw1t" / f
    s = gzip.open(q if q.exists() else D / "logs" / f, "rt", errors="replace").read()
    c = re.findall(r"cut selection probe: compared at (\d+) rounds(?: \(([^)]*)\))?.*?probe wall ([\d.]+)s", s)
    return [x[:2] for x in c], re.findall(r"^MIP: cut selection probe.*?-> (\w+)", s, re.M), sum(float(x[2]) for x in c)
sec = lambda x: min(x["time"], TL) if x["status"] in OK else TL
def ratio(name, L):
    L = [math.log((sec(b) + 10) / (sec(a) + 10)) for p, a, b in L if p not in EX]
    if not L: return print(f"{name}: なし")
    R = random.Random(0); B = sorted(sum(R.choices(L, k=len(L))) / len(L) for _ in range(4000))
    print(f"{name} (n={len(L)}): {math.exp(sum(L)/len(L)):.3f} [{math.exp(B[100]):.3f}, {math.exp(B[3899]):.3f}]")
G = {"変わった": [], "変わらない・試しあり": [], "試しなし": []}; rows = []
for p, d in T.items():
    if len(d) < 2: continue
    a, b = d["def"]["result"], d["sw"]["result"]; A, B = probe(d["def"]), probe(d["sw"])
    g = "変わった" if A[:2] != B[:2] else "変わらない・試しあり" if A[0] or A[1] else "試しなし"
    ia, ib = [x[1] for x in a["trace"]], [x[1] for x in b["trace"]]
    if a["status"] in OK and b["status"] in OK:
        same = "同じ" if all(a.get(k) == b.get(k) for k in ("status", "objective", "bound", "nodes", "root_bound")) and ia == ib else "違う"
    else:
        m = min(len(ia), len(ib)); same = "共通部分は同じ" if ia[:m] == ib[:m] and a.get("root_bound") == b.get("root_bound") else "違う (時間切れ)"
    G[g].append((p, a, b)); rows.append((g, p, a, b, same, A, B))
al = [x for v in G.values() for x in v]; print(f"そろった問題 {len(al)}、解けた数 def {sum(a['status'] in OK for _, a, _ in al)} sw {sum(b['status'] in OK for _, _, b in al)}")
ratio("sw/def 全部", al); ratio("sw/def どちらかが解けた", [x for x in al if x[1]["status"] in OK or x[2]["status"] in OK])
for g, v in G.items():
    ratio(f"sw/def {g} [{len(v)} 問]", v)
    q = [r[4] for r in rows if r[0] == g]; print("   道筋:", {k: q.count(k) for k in sorted(set(q))})
for p, a, b in al:
    if a["status"] in OK and b["status"] in OK and (a["status"] != b["status"] or a["objective"] is not None and abs(a["objective"] - b["objective"]) > 1e-6 * max(1, abs(a["objective"]))): print("答えの食い違い", p, a["objective"], b["objective"])
print("\n| 問題 | 組 | def 秒 | sw 秒 | def ノード | sw ノード | 道筋 | 試し (def) | 試し (sw) |\n|---|---|---|---|---|---|---|---|---|")
t = lambda x: f"{x['time']:.1f}" if x["status"] in OK else "TL"
fm = lambda A: " ".join(f"{n}回 {y}" for n, y in A[0][:3]) + " → " + ",".join(A[1][:3]) + f" ({A[2]:.1f}s)"
for g, p, a, b, s, A, B in sorted(rows, key=lambda r: (r[0], -abs(math.log((sec(r[3]) + 10) / (sec(r[2]) + 10))))): print(f"| {p} | {g} | {t(a)} | {t(b)} | {a.get('nodes')} | {b.get('nodes')} | {s} | {fm(A)} | {fm(B)} |")
