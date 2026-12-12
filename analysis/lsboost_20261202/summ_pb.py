"""run_pb.py の集計: python analysis/lsboost_20261202/summ_pb.py [名札] [--perprob]
指標は analysis/pbls_20261202/summ.py と同じ: 主ギャップ |z − z*| / max(|z|, |z*|) (解なし・符号が逆なら 1)、PI はそれを 0〜60 秒で積分して 60 で割る
(解が出るまで 1)、最初の解は shifted geometric mean (ずらし 1 秒、解なしは 60)。既知の値 z* のない問題は外す。NuPBO の行 (pbls の res_s1) も並べる。"""
import json, math, sys
from pathlib import Path

D = Path(__file__).resolve().parent
WT = D.parents[1]
TL = 60.0
tag = next((a for a in sys.argv[1:] if not a.startswith("--")), "1")
SOLU = json.loads((WT / "analysis/combo2_20261125/s2/solu.json").read_text())
SOLU.update({k: v for k, v in json.loads((WT / "analysis/bighighs_20261201/c/pw/solu.json").read_text()).items() if k not in SOLU})


def ref(p):
    v = SOLU.get(p)
    return v.get("value") if isinstance(v, dict) else v


def gap(z, zs):
    if z is None or not isinstance(z, (int, float)) or not math.isfinite(z):
        return 1.0
    if z * zs < 0:
        return 1.0
    d = max(abs(z), abs(zs))
    return 0.0 if d == 0 else min(1.0, abs(z - zs) / d)


def pi(tr, zs):
    t0, g0, s = 0.0, 1.0, 0.0
    for t, z in tr:
        t = min(t, TL)
        s += g0 * (t - t0); t0, g0 = t, gap(z, zs)
    s += g0 * (TL - t0)
    return s / TL


R = {}
for l in open(D / f"res_pb_{tag}.jsonl"):
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["arm"])] = r["result"]
for l in open(WT / "analysis/pbls_20261202/res_s1.jsonl"):
    if l.strip():
        r = json.loads(l)
        if r["solver"] == "nupbo":
            res = r["result"]
            if res.get("viol", 0) and res["viol"] > 1e-6:
                res = {"trace": [], "objective": None}
            R[(r["problem"], "nupbo")] = res
arms = []
for (p, a) in R:
    if a not in arms:
        arms.append(a)
probs = sorted({p for (p, a) in R if a != "nupbo" and ref(p) is not None})
rows = {}
for a in arms:
    pis, fs, gs = [], [], []
    for p in probs:
        res = R.get((p, a))
        if res is None:
            continue
        zs = ref(p)
        tr = res.get("trace") or []
        pis.append(pi(tr, zs)); gs.append(gap(res.get("objective"), zs))
        ft = tr[0][0] if tr else TL
        fs.append(math.log(min(ft, TL) + 1))
    if pis:
        rows[a] = (len(pis), sum(pis) / len(pis), sum(gs) / len(gs), math.exp(sum(fs) / len(fs)) - 1)
print(f"名札 {tag}: 既知の値のある {len(probs)} 問")
print("| 腕 | 問 | PI | 60 秒の主ギャップ | 最初の解 SGM 秒 | PI で既定に勝ち / 負け |")
print("|---|---|---|---|---|---|")
for a, (k, mpi, mg, sf) in rows.items():
    w = l_ = 0
    if a != "def":
        for p in probs:
            if (p, a) in R and (p, "def") in R:
                x = pi(R[(p, a)].get("trace") or [], ref(p)); y = pi(R[(p, "def")].get("trace") or [], ref(p))
                w += x < y - 1e-3; l_ += x > y + 1e-3
    print(f"| {a} | {k} | {mpi:.3f} | {mg:.3f} | {sf:.2f} | {w} / {l_} |" if a != "def" else f"| {a} | {k} | {mpi:.3f} | {mg:.3f} | {sf:.2f} | — |")
if "--perprob" in sys.argv:
    print("\n| 問題 | " + " | ".join(arms) + " |")
    print("|---|" + "---|" * len(arms))
    for p in probs:
        cells = []
        for a in arms:
            res = R.get((p, a))
            if res is None:
                cells.append("—"); continue
            tr = res.get("trace") or []
            cells.append(f"{pi(tr, ref(p)):.3f} ({tr[0][0]:.1f})" if tr else "1.000 (なし)")
        print(f"| {p} | " + " | ".join(cells) + " |")
