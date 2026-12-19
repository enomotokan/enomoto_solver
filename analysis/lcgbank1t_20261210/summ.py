"""LCGBANK の j の確かめの集計 (analysis/treef_20261209/summ.py の写しで、腕 f を j に読み替えたもの): python analysis/lcgbank1t_20261210/summ.py [res_*.jsonl ...]
- (集合, スレッド数, 種) ごとに f / def の秒の比 (幾何平均、問題単位のブートストラップの 95% 区間。秒は 1 秒で下を切り、時間切れは上限の 2 倍)、
  解けた数、答えの食い違い (両方が最適で目的値が違う) を出す。
- 木の中の再スタートを、両方の腕で通った・f だけ止めた・def だけ通った (f の側で判定に入らなかったものを含む)・どちらも通らない、
  に分け、組ごとの秒の比を出す (result.trstat の guard pass の数)。"""
import json, math, random, statistics as st, sys, glob, collections
from pathlib import Path
D = Path(__file__).resolve().parent
files = sys.argv[1:] or sorted(glob.glob(str(D / "res_s*.jsonl")))
R = collections.defaultdict(dict)
for f in files:
    for l in open(f):
        if not l.strip(): continue
        r = json.loads(l)
        a, th = r["cfg"].split("_")
        R[(r["set"], th, r["seed"], r["problem"])][a] = r


def sec(r):
    res = r["result"]; tl = r["tl"]
    if res.get("status") != "optimal": return 2.0 * tl
    return max(res.get("time", tl), 1.0)


def npass(r):
    return sum(1 for l in r["result"].get("trstat") or [] if l.rstrip().endswith("guard pass"))


def nstop(r):
    return sum(1 for l in r["result"].get("trstat") or [] if not l.rstrip().endswith("guard pass"))


def ci(v):
    random.seed(0)
    bs = sorted(st.mean(random.choices(v, k=len(v))) for _ in range(4000))
    return math.exp(st.mean(v)), math.exp(bs[100]), math.exp(bs[3900])


grp = collections.defaultdict(list)
for k, v in sorted(R.items()):
    if "j" in v and "def" in v: grp[k[:3]].append((k[3], v["j"], v["def"]))
for g, rows in sorted(grp.items()):
    lr = [math.log(sec(f) / sec(d)) for _, f, d in rows]
    m, lo, hi = ci(lr)
    sf = sum(f["result"].get("status") == "optimal" for _, f, _ in rows); sd = sum(d["result"].get("status") == "optimal" for _, _, d in rows)
    bad = [p for p, f, d in rows if f["result"].get("status") == d["result"].get("status") == "optimal"
           and abs(f["result"]["objective"] - d["result"]["objective"]) > 1e-6 * max(1.0, abs(d["result"]["objective"]))]
    print(f"{g[0]} {g[1]} 種{g[2]}: n={len(rows)} f/def {m:.3f} [{lo:.3f}, {hi:.3f}] 解けた f {sf} def {sd} 答えの食い違い {bad}")
    kinds = collections.defaultdict(list)
    for p, f, d in rows:
        pf, pd, sf_ = npass(f), npass(d), nstop(f)
        k = "両方で通った" if pf and pd else "def だけ通った" if pd else "f だけ通った" if pf else "どちらも通らない"
        kinds[k].append((p, f, d, pf, pd, sf_))
    for k in ("def だけ通った", "f だけ通った", "両方で通った"):
        if k not in kinds: continue
        v = kinds[k]
        print(f"   {k}: {len(v)} 問  f/def {math.exp(st.mean(math.log(sec(f) / sec(d)) for _, f, d, *_ in v)):.3f}")
        for p, f, d, pf, pd, sf_ in v:
            print(f"      {p:20s} def {sec(d):6.1f}s 通過 {pd}  f {sec(f):6.1f}s 通過 {pf} 止め {sf_}")
    if "どちらも通らない" in kinds:
        v = kinds["どちらも通らない"]
        print(f"   どちらも通らない: {len(v)} 問  f/def {math.exp(st.mean(math.log(sec(f) / sec(d)) for _, f, d, *_ in v)):.3f}")
