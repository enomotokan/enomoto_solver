"""res_dump.jsonl と logs/*.txt.gz (run.py dump の書き出し) から、問題ごとの推論の数と合わせた数を数える:
- run.py dump が問題の 10 回を回し終えるたびに record() で数えて summ.jsonl に 1 行足し、bounds/<問題>.txt (P の 5 回を合わせた境界、
  元より締まった列だけ) を書いて、書き出し (logs/) を消す (ディスクの割り当てが小さいため)。
- python analysis/presolveorder_20261204/summ.py: summ.jsonl を表にする (標準出力)。
- 固定: 前処理の後に下限 = 上限 (元は固定でない)。締め付け: 固定でなく、下限か上限が元より締まった列。列を消した (後処理で値を決める) 回は、その列について何も言わない。
- 合わせ: 列ごとに、残った回の下限の最大・上限の最小。衝突の組 (E) は和集合、含意 (I) は (j, v, k, 上限か) の和集合。
- 新しい分: 合わせたものにあって、基準の回 (P0 か D0) にないもの (固定・締め付けは、基準の回で列が残っていて境界がより緩い列)。"""
import gzip, json, math
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
LOGS = D / "logs"
TOL = 1e-6


def parse(f):
    cols = {}; E = set(); I = {}; H = None; X = None; skipped = False
    with gzip.open(f, "rt") as fi:
        for l in fi:
            t = l.split()
            if t[0] == "C":
                j = int(t[1]); cols[j] = (float(t[2]), float(t[3]), float(t[4]), float(t[5]), int(t[6]), int(t[7]))
            elif t[0] == "E": E.add(int(t[1]) << 32 | int(t[2]))  # 組を 1 つの整数にする (メモリを抑える)
            elif t[0] == "I":
                key = (int(t[1]), int(t[2]), int(t[3]), int(t[4])); b = float(t[5])
                I[key] = (min if key[3] else max)(I.get(key, b), b)
            elif t[0] == "H": H = t
            elif t[0] == "X" and t[1] == "edges_all": X = t
            elif t[0] == "X" and t[1] == "edges_skipped": skipped = True
    return {"H": H, "X": X, "cols": cols, "E": E, "I": I, "skipped": skipped}


def gt(a, b):  # a が b より締まった下限
    return a > b + TOL * (1 + abs(b)) if math.isfinite(b) else math.isfinite(a)


def lt(a, b):
    return a < b - TOL * (1 + abs(b)) if math.isfinite(b) else math.isfinite(a)


def fixed(lo, up):
    return math.isfinite(lo) and math.isfinite(up) and up - lo <= 1e-9 * (1 + abs(lo))


def bounds(r):
    """列 → (元の下限, 元の上限, 下限, 上限) (残った列だけ)"""
    return {j: (c[0], c[1], c[2], c[3]) for j, c in r["cols"].items() if c[4] > 0}


def counts(bd):
    fx = {j for j, (l0, u0, l, u) in bd.items() if fixed(l, u) and not fixed(l0, u0)}
    tg = {j for j, (l0, u0, l, u) in bd.items() if j not in fx and not fixed(l0, u0) and (gt(l, l0) or lt(u, u0))}
    return fx, tg


def merge(rs):
    m = {}
    for r in rs:
        for j, (l0, u0, l, u) in bounds(r).items():
            if j in m: m[j] = (l0, u0, max(m[j][2], l), min(m[j][3], u))
            else: m[j] = (l0, u0, l, u)
    E = set().union(*[r["E"] for r in rs])
    I = {}
    for r in rs:
        for k, b in r["I"].items(): I[k] = (min if k[3] else max)(I.get(k, b), b)
    return m, E, I


def newer(m, base):
    """m にあって base にない固定・締め付け (base で列が残っていて、より緩い列)"""
    bb = bounds(base); nf = 0; nt = 0
    for j, (l0, u0, l, u) in m.items():
        if j not in bb or fixed(l0, u0): continue
        bl, bu = bb[j][2], bb[j][3]
        if fixed(l, u) and not fixed(bl, bu): nf += 1
        elif gt(l, bl) or lt(u, bu): nt += 1
    return nf, nt


def main():
    """run.py が問題ごとに数えた summ.jsonl を表にする"""
    write_table([json.loads(l) for l in (D / "summ.jsonl").read_text().splitlines()])


def record(p, mm, want_bound):
    """問題 p の 10 回 (mm: (形, 種) → res_dump の行) の書き出しを数える。want_bound なら bounds/<p>.txt を書く"""
    runs = {}
    for key, r in mm.items():
        f = LOGS / f"{p}_{key[0]}{key[1]}.txt.gz"
        if f.exists(): runs[key] = parse(f)
    rec = {"problem": p}
    for mode in ("D", "P"):
        rs = [runs[(mode, o)] for o in range(5) if (mode, o) in runs and runs[(mode, o)]["H"][1] in ("reduced", "early", "none")]
        ms = [mm[(mode, o)] for o in range(5) if (mode, o) in mm]
        rec[mode] = {"status": [m["status"] for m in ms], "secs": [m["secs"] for m in ms], "ticks": [m["ticks"] for m in ms],
                     "peak_mb": [m["peak_mb"] for m in ms], "nruns": len(rs)}
        if not rs: continue
        n = len(rs[0]["cols"]); rec["n"] = n
        per = []
        for r in rs:
            fx, tg = counts(bounds(r))
            per.append({"fix": len(fx), "tight": len(tg), "E": len(r["E"]), "I": len(r["I"]), "elim": sum(1 for c in r["cols"].values() if c[4] == 0),
                        "edges_all": int(r["X"][2]) if r["X"] else None})
        rec[mode]["per"] = per
        m, E, I = merge(rs)
        conf = sum(1 for (l0, u0, l, u) in m.values() if l > u + TOL * (1 + abs(l)))
        fx, tg = counts(m)
        base = rs[0]
        nf, nt = newer(m, base)
        rec[mode]["merged"] = {"fix": len(fx), "tight": len(tg), "E": len(E), "I": len(I), "conflict": conf,
                               "new_fix": nf, "new_tight": nt, "new_frac": (nf + nt) / max(n, 1),
                               "new_E": len(E - base["E"]), "new_I": len(set(I) - set(base["I"]))}
        if mode == "P" and ("D", 0) in runs:
            nf2, nt2 = newer(m, runs[("D", 0)])
            rec["P"]["merged"]["new_fix_vs_D0"] = nf2; rec["P"]["merged"]["new_tight_vs_D0"] = nt2
            rec["P"]["merged"]["new_E_vs_D0"] = len(E - runs[("D", 0)]["E"])
        if any(r["skipped"] for r in rs):
            rec[mode]["merged"]["edges_skipped"] = True
        if mode == "P" and want_bound:
            (D / "bounds").mkdir(exist_ok=True)
            with open(D / "bounds" / f"{p}.txt", "w") as fo:
                for j, (l0, u0, l, u) in sorted(m.items()):
                    if gt(l, l0) or lt(u, u0): fo.write(f"{j} {l!r} {u!r}\n")
    return rec


def write_table(out):
    hd = f"{'問題':28s} {'n':>7s} | {'D0固定':>6s} {'D0締':>6s} | {'P0固定':>6s} {'P0締':>6s} {'P合固定':>7s} {'P合締':>6s} {'新固':>5s} {'新締':>5s} {'新%':>6s} {'衝突':>4s} | {'新E':>7s} {'新I':>6s} | {'D秒':>12s} {'P秒':>12s}"
    print(hd)
    for r in out:
        if "P" not in r or "merged" not in r["P"]: print(f"{r['problem']:28s} (不足 {r.get('D',{}).get('status')} {r.get('P',{}).get('status')})"); continue
        d0 = r["D"].get("per", [{}])[0]; p0 = r["P"]["per"][0]; pm = r["P"]["merged"]
        sec = lambda v: f"{min(x for x in v if x is not None):.1f}-{max(x for x in v if x is not None):.1f}" if any(x is not None for x in v) else "-"
        print(f"{r['problem']:28s} {r['n']:7d} | {d0.get('fix',0):6d} {d0.get('tight',0):6d} | {p0['fix']:6d} {p0['tight']:6d} {pm['fix']:7d} {pm['tight']:6d} {pm['new_fix']:5d} {pm['new_tight']:5d} {100*pm['new_frac']:5.2f}% {pm['conflict']:4d} | {pm['new_E']:7d} {pm['new_I']:6d} | {sec(r['D']['secs']):>12s} {sec(r['P']['secs']):>12s}")


if __name__ == "__main__":
    main()
