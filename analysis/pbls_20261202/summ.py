"""集計: python summ.py [--perprob] → 標準出力。
res_s1.jsonl (この台で回した ours・nupbo・decils) と、参考に CP-SAT の 1 スレッドの行 (../cpsat_20261202 の res、別の台・別の時刻) を並べる。
基準値・指標の定義は ../cpsat_20261202/summ.py と同じ:
- 主ギャップ: |z − z*| / max(|z|, |z*|)、解なし・符号が逆なら 1。z* は MIPLIB の既知の最適値・最良値 (solu.json)。
- primal integral (PI): 主ギャップを 0〜60 秒で積分して 60 で割る (解が出るまでは 1)。
- 最初の解の時刻: shifted geometric mean (ずらし 1 秒、解なしは 60)。
- 勝ち負け: 当方と比べた差の符号 (差 1e-9 以下は引き分け)。
PB の解き手の解は元の問題で確かめた破れ (viol) を見て、viol > 1e-6 なら解なしとして扱う (数も出す)。
当方の履歴の最後の値が最後の目的値と相対 1e-6 を超えて違う回は、PI・最初の解の比べから外す (cpsat と同じ)。"""
import glob, json, math, sys
from pathlib import Path

D = Path(__file__).resolve().parent
WT = D.parents[1]
C = D.parent / "cpsat_20261202"
PERPROB = "--perprob" in sys.argv
TL = 60.0
R = {}
for l in open(D / "res_s1.jsonl"):
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["solver"])] = r
for f in sorted(glob.glob(str(C / "res_s*.jsonl"))) + [str(C / "res_fix.jsonl")]:
    for l in open(f):
        if l.strip():
            r = json.loads(l)
            if r["solver"] == "cpsat" and r["threads"] == 1 and r["seed"] == 1:
                R[(r["problem"], "cpsat")] = r
SOLU = json.loads((WT / "analysis/combo2_20261125/s2/solu.json").read_text())
SOLU.update({k: v for k, v in json.loads((WT / "analysis/bighighs_20261201/c/pw/solu.json").read_text()).items() if k not in SOLU})
KIND = json.loads((C / "kinds.json").read_text())
SOLVERS = ["ours", "nupbo", "decils", "cpsat"]


def ref_of(p):
    v = SOLU.get(p)
    if isinstance(v, dict):
        return v.get("value"), v.get("kind")
    return v, None


def pgap(z, ref):
    if z is None or ref is None or not math.isfinite(z):
        return 1.0
    if abs(z - ref) <= 1e-9 * max(1.0, abs(ref)):
        return 0.0
    if z * ref < 0:
        return 1.0
    return min(1.0, abs(z - ref) / max(abs(z), abs(ref)))


def usable(r):
    v = r["result"].get("viol")
    return not (v is not None and v > 1e-6)


def trace_ok(r):
    res = r["result"]; tr = res.get("trace") or []; z = res.get("objective")
    if not tr or not isinstance(z, (int, float)):
        return True
    return abs(tr[-1][1] - z) <= 1e-6 * max(1.0, abs(z))


def integral(r, ref):
    tr = [(min(t, TL), z) for t, z in (r["result"].get("trace") or [])] if usable(r) else []
    acc, tp, gp = 0.0, 0.0, 1.0
    for t, z in tr:
        acc += gp * (t - tp); tp, gp = t, pgap(z, ref)
    return (acc + gp * (TL - tp)) / TL


def final(r, ref):
    if not usable(r):
        return 1.0
    z = r["result"].get("objective")
    if not isinstance(z, (int, float)):
        tr = r["result"].get("trace") or []
        z = tr[-1][1] if tr else None
    return pgap(z, ref)


def first(r):
    t = r["result"].get("first_solution_time")
    return min(t, TL) if isinstance(t, (int, float)) and math.isfinite(t) and usable(r) else TL


def sgm(xs, s=1.0):
    return math.exp(sum(math.log(x + s) for x in xs) / len(xs)) - s if xs else float("nan")


probs = sorted({p for p, s in R if s == "ours"})
probs = [p for p in probs if all((p, s) in R for s in ("ours", "nupbo", "decils")) and ref_of(p)[0] is not None]
groups = {"全部": probs, "bin": [p for p in probs if KIND[p]["kind"] == "bin"], "int (0-1 に直した)": [p for p in probs if KIND[p]["kind"] == "int"]}
for g, ps in groups.items():
    print(f"## {g} ({len(ps)} 問)")
    print("| 解き手 | 問題 | PI の問題 | PI | PI で当方に勝ち / 負け | 主ギャップ | 主ギャップで当方に勝ち / 負け | 既知の値に届いた | 解あり | 最初の解 SGM 秒 | 破れ |")
    print("|---|---:|---:|---|---|---|---|---:|---:|---|---:|")
    for s in SOLVERS:
        qs = [p for p in ps if (p, s) in R]
        pi_ps = [p for p in qs if trace_ok(R[(p, "ours")]) and trace_ok(R[(p, s)])]
        pi = [integral(R[(p, s)], ref_of(p)[0]) for p in pi_ps]
        pio = [integral(R[(p, "ours")], ref_of(p)[0]) for p in pi_ps]
        fg = [final(R[(p, s)], ref_of(p)[0]) for p in qs]
        fgo = [final(R[(p, "ours")], ref_of(p)[0]) for p in qs]
        w1 = sum(a < b - 1e-9 for a, b in zip(pi, pio)); l1 = sum(a > b + 1e-9 for a, b in zip(pi, pio))
        w2 = sum(a < b - 1e-9 for a, b in zip(fg, fgo)); l2 = sum(a > b + 1e-9 for a, b in zip(fg, fgo))
        reach = sum(x <= 1e-6 for x in fg)
        has = sum(isinstance(R[(p, s)]["result"].get("objective"), (int, float)) and usable(R[(p, s)]) for p in qs)
        fs = sgm([first(R[(p, s)]) for p in pi_ps])
        bad = sum(not usable(R[(p, s)]) for p in qs)
        cmp1 = "—" if s == "ours" else f"{w1} / {l1}"
        cmp2 = "—" if s == "ours" else f"{w2} / {l2}"
        print(f"| {s} | {len(qs)} | {len(pi_ps)} | {sum(pi) / max(1, len(pi)):.3f} | {cmp1} | {sum(fg) / max(1, len(fg)):.3f} | {cmp2} | {reach} | {has} | {fs:.2f} | {bad} |")
    print()
if PERPROB:
    print("## 問題ごと (PI・主ギャップ・最初の解の秒)")
    print("| 問題 | 型 | " + " | ".join(SOLVERS) + " |")
    print("|---|---|" + "---|" * len(SOLVERS))
    for p in probs:
        cells = []
        for s in SOLVERS:
            if (p, s) not in R:
                cells.append("—"); continue
            r = R[(p, s)]; ref = ref_of(p)[0]
            cells.append(f"{integral(r, ref):.3f} / {final(r, ref):.3f} / {first(r):.1f}")
        print(f"| {p} | {KIND[p]['kind']} | " + " | ".join(cells) + " |")
