#!/usr/bin/env python3
"""treeinc B: 当方の木の中の解探し (ALNS-CP と木の中の RENS・RINS) を、66 組の計測のログ (logs/<p>_s<種>_ours.log.gz) から数える。

ALNS-CP の 1 回 = 直前の `sub-MIP:` 行 (状態・ノード・秒) + `ALNS-CP tid` 行 (近傍・外した整数列・改善・dtick)。
近傍ごとに 回数・状態の内訳・ノード 0 で止まった回数・ノードの中央値・dtick の中央値・改善の回数、最初と最後の呼び出しの秒を出す。
HiGHS が L で最適値を見つけた秒 (find.json) までに当方が何回呼んだかも出す。

  python3 submip_ours.py [問題 ...]   (既定は sct2・nexp-150-20-8-5・neos-2746589-doon・fast0507)
"""
import gzip, json, re, statistics, sys
from pathlib import Path

D = Path(__file__).resolve().parent
PROBS = sys.argv[1:] or ["sct2", "nexp-150-20-8-5", "neos-2746589-doon", "fast0507"]
SUB = re.compile(r"^MIP:   sub-MIP: (\d+) free columns of (\d+), status (\w+), nodes (\d+), .*?, ([0-9.]+)s, (\d+) LP iterations")
ALNS = re.compile(r"^MIP:   ALNS-CP tid \d+ (\w+) d ([0-9.]+) -> [0-9.]+ relaxed (\d+)/(\d+) (\w+) improved (\w+) .* dtick ([0-9.]+)")
NEW = re.compile(r"^MIP: new incumbent (\S+) at node (\d+) \(([0-9.]+)s\) \[(.*)\]")
INC = re.compile(r"^MIP-INC ([0-9.]+) ")
FIND = {(x["problem"], x["seed"]): x for x in json.load(open(D / "find.json"))}


def one(p, s):
    path = D / "logs" / f"{p}_s{s}_ours.log.gz"
    lines = gzip.open(path, "rt").read().splitlines()
    calls, last_sub, t = [], None, 0.0
    tree_other = {}
    for l in lines:
        m = INC.match(l)
        if m: t = float(m[1])
        m = SUB.match(l)
        if m: last_sub = m; continue
        m = ALNS.match(l)
        if m:
            sub = last_sub
            calls.append({"k": m[1], "relaxed": int(m[3]), "nint": int(m[4]), "status": m[5], "improved": m[6] == "true",
                          "dtick": float(m[7]), "nodes": int(sub[4]) if sub else None, "t": t})
            last_sub = None; continue
        m = NEW.match(l)
        if m and m[4].startswith("tree") and "ALNS" not in m[4]:
            tree_other[m[4]] = tree_other.get(m[4], 0) + 1
    f = FIND.get((p, s), {})
    hf = (f.get("highs") or {}).get("find") or {}
    return calls, tree_other, hf


def main():
    out = ["# 当方の木の中の ALNS-CP (66 組の計測のログ)", "",
           "秒の列は直前の MIP-INC の秒 (近似)。「HiGHS まで」は HiGHS が最適値を見つけた秒までの呼び出しの数。", "",
           "| 問題 | 種 | HiGHS の見つけ (手段・ノード・秒) | 近傍 | 回数 (HiGHS まで) | 状態 (最適/実行不能/時間/ノード) | ノード 0 | ノードの中央値 | 外した整数列の割合の中央値 | dtick の中央値 | 改善 |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for p in PROBS:
        for s in (1, 2, 3):
            calls, other, hf = one(p, s)
            hs = f"{hf.get('how')}・{hf.get('node')}・{hf.get('t', 0):.0f}" if hf else "見つけず"
            for k in ("rins", "random", "graph"):
                c = [x for x in calls if x["k"] == k]
                if not c: out.append(f"| {p} | {s} | {hs} | {k} | 0 | | | | | | |"); continue
                st = [sum(1 for x in c if x["status"] == w) for w in ("Optimal", "Infeasible", "TimeLimit", "NodeLimit")]
                n0 = sum(1 for x in c if x["nodes"] == 0)
                nm = statistics.median([x["nodes"] for x in c if x["nodes"] is not None] or [0])
                rr = statistics.median([x["relaxed"] / max(1, x["nint"]) for x in c])
                dm = statistics.median([x["dtick"] for x in c])
                upto = sum(1 for x in c if hf and x["t"] <= hf.get("t", 0))
                out.append(f"| {p} | {s} | {hs} | {k} | {len(c)} ({upto}) | {'/'.join(map(str, st))} | {n0} | {nm:.0f} | {rr:.2f} | {dm:.2f} | {sum(x['improved'] for x in c)} |")
            if other: out.append(f"| {p} | {s} | | 木の中のほかの解 | {other} | | | | | | |")
    (D / "submip_ours.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
