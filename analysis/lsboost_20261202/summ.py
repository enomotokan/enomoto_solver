"""集計 (python summ.py > summ.txt): 問題・スレッドごとに、腕の最後の gap と最初の解の秒 (結果の first_solution_time)、
既定の最後の値に届いた秒 (INCSRC の inc の行。届かなければ -)。gap は analysis/heurcont_20261202/summ.py の pgap (解なしは 1)。
最後に、スレッドと腕ごとに、gap の平均・解のあった問題の数・最初の解の秒のずらし幾何平均 (ずらし 1 秒、解なしは 60)・既定より良い/悪い問題の数。"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "heurcont_20261202"))
from summ import SOLU, pgap  # noqa: E402
sys.path.insert(0, str(HERE))
from run import ARMS, PROBS, TL  # noqa: E402


def reach(r, target, sense_min=True):
    if target is None:
        return None
    for l in r["incsrc"]:
        t = l.split("\t")
        if t[0] != "INCSRC inc":
            continue
        z, sec = float(t[3]), float(t[4])
        if z <= target + 1e-6 * max(1.0, abs(target)):
            return sec
    return None


def main():
    rows = []
    for f in sorted(HERE.glob("res_s*.jsonl")):
        rows += [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
    by = {(r["problem"], r["threads"], r["arm"]): r for r in rows if r["seed"] == 1}
    bad = [(r["problem"], r["threads"], r["arm"]) for r in rows if r["result"] is None or r["rc"] != 0]
    print(f"行 {len(rows)}、結果なし・rc≠0 {len(bad)} {bad[:10]}")
    print()
    print("問題 | スレッド | 腕 | 状態 | 目的値 | gap | 最初の解の秒 | 既定の最後の値に届いた秒")
    agg = defaultdict(lambda: {"gap": [], "sol": 0, "ft": [], "win": 0, "lose": 0})
    for p in PROBS:
        opt = SOLU.get(p)
        for th in (1, 4):
            d = by.get((p, th, "def"))
            dz = d and d["result"] and d["result"].get("objective")
            dg = pgap(dz, opt) if dz is not None else 1.0
            for a in ARMS:
                r = by.get((p, th, a))
                if r is None or r["result"] is None:
                    continue
                res = r["result"]
                z = res.get("objective")
                g = pgap(z, opt) if z is not None else 1.0
                g = 1.0 if g is None else g
                ft = res.get("first_solution_time")
                rt = reach(r, dz) if dz is not None else None
                print(f"{p} | {th} | {a} | {res['status']} | {z if z is None else round(z, 4)} | {g:.4f} | {'-' if ft is None else round(ft, 1)} | {'-' if rt is None else round(rt, 1)}")
                A = agg[(th, a)]
                A["gap"].append(g)
                A["sol"] += z is not None
                A["ft"].append(min(ft, TL) if ft is not None else TL)
                if a != "def":
                    dg1 = 1.0 if dg is None else dg
                    if g < dg1 - 1e-6:
                        A["win"] += 1
                    elif g > dg1 + 1e-6:
                        A["lose"] += 1
    print()
    print("スレッド | 腕 | 問題 | gap の平均 | 解のあった問題 | 最初の解の秒 (ずらし幾何平均) | 既定より gap が良い / 悪い問題")
    for th in (1, 4):
        for a in ARMS:
            A = agg[(th, a)]
            if not A["gap"]:
                continue
            k = len(A["gap"])
            sg = math.exp(sum(math.log(t + 1.0) for t in A["ft"]) / k) - 1.0
            print(f"{th} | {a} | {k} | {sum(A['gap']) / k:.4f} | {A['sol']} | {sg:.2f} | {A['win']} / {A['lose']}")


if __name__ == "__main__":
    main()
