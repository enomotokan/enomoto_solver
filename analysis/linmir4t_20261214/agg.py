"""LINMIR_TICK の 4T の比べ (def / lm0) を種 1 (analysis/deadline_20261213) と種 2・3 (この場所) を合わせて集計する:
python analysis/linmir4t_20261214/agg.py [--top N]
- 集合 (p58・proof) ごと、種ごと、全体で: 両腕のそろった組の数、解けた数 (optimal・infeasible)、秒のずらした幾何平均の比 def/lm0
  (ずらし 1 秒、時間切れは上限の秒。analysis/earlyheur_20261213/summ.py と同じ sgm(def) / sgm(lm0)、sgm = exp(平均 log(x+1)) − 1)、
  その 95% 信頼区間。
  - 区間は問題を単位にしたブートストラップ (2 万回、乱数の種 0): 問題を復元抽出し、選ばれた問題の全部の種の組で比を計算し、
    2.5%・97.5% 点を取る (同じ問題の種どうしの相関を除く)。種ごとの行は 1 問 1 組なので、組のブートストラップと同じ。
  - ns1208400 を除いた値も出す (種 1 で判断から外した問題)。
- 大きく振れた組 (比が 1.3 倍を超え、どちらかが 1 秒以上) を、ノード数と LCG の専用スレッドの手間 (result.thread の lcg_secs・
  conflicts・rounds・ticks) を添えて並べる。"""
import json, glob, math, sys, collections
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
TOP = int(sys.argv[sys.argv.index("--top") + 1]) if "--top" in sys.argv else 40
FS = sorted(glob.glob(str(WT / "analysis/deadline_20261213/res_s[0-9].jsonl"))) + sorted(glob.glob(str(D / "res_s*.jsonl")))
R = {}
for F in FS:
    for l in open(F):
        if not l.strip(): continue
        r = json.loads(l)
        if not r["cfg"].endswith("_t4"): continue
        k = (r["problem"], r["set"], r["cfg"][:-3], r["seed"])
        if r["result"].get("status") in ("crash", "fetch_error"):
            R.setdefault(k, r)
        else:
            R[k] = r
SOLVED = ("optimal", "infeasible")
def secs(r):
    res = r["result"]
    return res.get("time", r["tl"]) if res.get("status") in SOLVED else r["tl"]
import random
def sgm(v):
    return math.exp(sum(math.log(x + 1) for x in v) / len(v)) - 1
def ratio(ps):
    return sgm([secs(r) for *_, r, o in ps]) / sgm([secs(o) for *_, r, o in ps])
def boot(ps, n=20000):
    by = collections.defaultdict(list)
    for x in ps: by[x[0]].append(x)
    ks = sorted(by); rng = random.Random(0); v = []
    for _ in range(n):
        s = [y for _k in (rng.choice(ks) for _ in ks) for y in by[_k]]
        v.append(ratio(s))
    v.sort()
    return v[int(0.025 * n)], v[int(0.975 * n) - 1], len(ks)
pairs = []
crash = [k for k, r in R.items() if r["result"].get("status") in ("crash", "fetch_error")]
for (p, s, a, sd), r in R.items():
    if a != "def": continue
    o = R.get((p, s, "lm0", sd))
    if o is None or r in crash or (p, s, "lm0", sd) in crash: continue
    if r["result"].get("status") in ("crash", "fetch_error") or o["result"].get("status") in ("crash", "fetch_error"): continue
    pairs.append((p, s, sd, r, o))
print("行", len(R), "crash・取得失敗", len(crash), "そろった組", len(pairs))
print("版", collections.Counter((r.get("seed"), r.get("commit")) for r in R.values()))
print("機械", collections.Counter(r.get("cpu") for r in R.values()))
def line(name, ps):
    if not ps: return
    sv = (sum(r["result"].get("status") in SOLVED for *_, r, o in ps), sum(o["result"].get("status") in SOLVED for *_, r, o in ps))
    lo, hi, nk = boot(ps)
    print(f"  {name:28s} 組 {len(ps):3d} (問題 {nk:2d}) 解けた def/lm0 {sv[0]}/{sv[1]}  比 {ratio(ps):.3f} [{lo:.3f}, {hi:.3f}]")
overall = line
for st in ("p58", "proof"):
    print(f"[{st} 4T]")
    ps = [x for x in pairs if x[1] == st]
    for sd in sorted({x[2] for x in ps}):
        line(f"種 {sd}", [x for x in ps if x[2] == sd])
        line(f"種 {sd} (ns1208400 を除く)", [x for x in ps if x[2] == sd and x[0] != "ns1208400"]) if st == "proof" else None
    overall("全体", ps)
    if st == "proof":
        overall("全体 (ns1208400 を除く)", [x for x in ps if x[0] != "ns1208400"])
print("[P58 と lcgproof を合わせた全体]")
overall("全体", pairs)
overall("全体 (ns1208400 を除く)", [x for x in pairs if x[0] != "ns1208400"])
def th(r):
    t = r["result"].get("thread") or {}
    return f"lcg {t.get('lcg_secs', '-')}s 衝突 {t.get('conflicts', '-')} 巡 {t.get('rounds', '-')} 手間 {t.get('ticks', 0) / 1e9 if t.get('ticks') else '-':.4}" if t else "lcg -"
print(f"[大きく振れた組 (比 > 1.3 倍、どちらかが 1 秒以上)、上位 {TOP}]")
big = []
for p, s, sd, r, o in pairs:
    a, b = secs(r), secs(o)
    if max(a, b) >= 1 and max((a + 1) / (b + 1), (b + 1) / (a + 1)) > 1.3:
        big.append((abs(math.log((a + 1) / (b + 1))), p, s, sd, r, o))
for _, p, s, sd, r, o in sorted(big, reverse=True)[:TOP]:
    print(f"  {p} ({s} 種 {sd}, {r.get('cpu', '?')[:24]}): def {secs(r):.1f}s {r['result'].get('status')} ノード {r['result'].get('nodes')} {th(r)}"
          f" | lm0 {secs(o):.1f}s {o['result'].get('status')} ノード {o['result'].get('nodes')} {th(o)}")
wrong = [(p, sd) for p, s, sd, r, o in pairs if r["result"].get("status") == "optimal" and o["result"].get("status") == "optimal"
         and abs(r["result"]["objective"] - o["result"]["objective"]) > 1e-6 * max(1, abs(o["result"]["objective"]))]
print("目的値の食い違い", wrong)
