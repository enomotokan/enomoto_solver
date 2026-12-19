"""段階 2 の集計 (python summ.py > summ.txt): 問題・スレッドごとに、腕 (既定・試作) の最後の gap (種の平均) と、
「同じ種の既定の最後の値に届いた時刻」(届かなければ -) を出す。gap は段階 1 と同じ式 (../summ.py の pgap)。
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from summ import SOLU, pgap  # noqa: E402


def incs(r):
    out = []
    for l in r["incsrc"]:
        t = l.split("\t")
        if t[0] == "INCSRC inc":
            out.append((float(t[4]), float(t[3])))
    return out


def main():
    rows = [json.loads(l) for l in (HERE / "res.jsonl").read_text().splitlines()]
    by = {(r["problem"], r["threads"], r["seed"], r["arm"]): r for r in rows}
    arms = sorted({r["arm"] for r in rows}, key=lambda a: ["def", "contlp", "pdlp"].index(a) if a in ("def", "contlp", "pdlp") else 9)
    probs = sorted({r["problem"] for r in rows})
    print("問題 | スレッド | 腕 | 回 | 最後の gap (種ごと) | 平均 | 既定の最後の値に届いた秒 (種ごと) | CONTLP の行 (最後)")
    tot = defaultdict(list)
    for p in probs:
        opt = SOLU.get(p)
        for th in (1, 4):
            for a in arms:
                gs, ts, cl = [], [], ""
                for seed in (1, 2, 3):
                    r = by.get((p, th, seed, a))
                    if r is None:
                        continue
                    res = r["result"] or {}
                    z = res.get("objective")
                    g = pgap(z, opt) if z is not None else None
                    gs.append(g)
                    d = by.get((p, th, seed, "def"))
                    dz = (d["result"] or {}).get("objective") if d else None
                    if dz is None or opt is None:
                        ts.append(None)
                    else:
                        dg = pgap(dz, opt)
                        hit = next((t for t, v in incs(r) if pgap(v, opt) is not None and pgap(v, opt) <= dg + 1e-12), None)
                        ts.append(hit)
                    c = [l for l in r["incsrc"] if "CONTLP:" in l]
                    if c:
                        cl = c[-1].split("CONTLP: ")[1][:160]
                if not gs:
                    continue
                v = [g for g in gs if g is not None]
                mg = sum(v) / len(v) if v else None
                tot[(th, a)].append(mg if mg is not None else 1.0)
                f = lambda x: "-" if x is None else f"{x:.3f}"
                print(f"{p} | {th} | {a} | {len(gs)} | {' '.join(f(g) for g in gs)} | {f(mg)} | {' '.join('-' if t is None else f'{t:.1f}' for t in ts)} | {cl}")
    print()
    print("スレッド・腕ごとの、問題の平均 gap の平均 (解なしは 1)")
    for (th, a), v in sorted(tot.items()):
        print(f"  {th}T {a}: {sum(v) / len(v):.3f} ({len(v)} 問)")


if __name__ == "__main__":
    main()
