#!/usr/bin/env python3
"""noinc: 当方のログ (logs/<問題>_ours_t<th>_s<種>.log.gz) から、解探しの呼び出し・秒・結果と木の様子を抜き出す。

使い方: python3 ana.py [ログ ...]  (引数なしなら logs/ の当方のログ全部)
"""
import gzip, re, sys, pathlib, json

D = pathlib.Path(__file__).resolve().parent


def ana(p):
    lines = gzip.open(p, "rt", errors="replace").read().splitlines()
    head = json.loads(lines[0]) if lines and lines[0].startswith("{") else {}
    out = {"log": p.name, "status": head.get("status"), "obj": head.get("objective"), "bound": head.get("bound"),
           "nodes": head.get("nodes"), "first": head.get("first_solution_time")}
    root = []  # (名前, 結果, 秒)
    sub = []   # サブ MIP の行
    misc = []
    for s in lines:
        m = re.match(r"MIP: root heuristic (.+?): (\S+.*?) \(([\d.]+)s\)$", s)
        if m:
            root.append((m.group(1), m.group(2)[:40], float(m.group(3))))
            continue
        if "sub-MIP:" in s and "free columns" in s:
            m = re.search(r"sub-MIP: (\d+) free columns of (\d+), status (\w+), nodes (\d+), objective (\S+), .*?, ([\d.]+)s,", s)
            if m:
                sub.append(f"{m.group(1)}/{m.group(2)} {m.group(3)} n{m.group(4)} obj {m.group(5)} {m.group(6)}s")
            continue
        for key in ("after root heuristics", "PRECHAIN L", "no-incumbent RENS", "TRSTAT: tree start", "DFSBB4", "DFSBB:",
                    "new incumbent", "early FJ/Local-MIP for", "ALNS-CP arms", "finish start", "restart check", "FP stage",
                    "LCGBANK node", "solve returned", "RENS: fixing rate", "ROOTCAP h", "restart:", "MIP: restart "):
            if key in s:
                misc.append(s[:260])
                break
    out["root"] = root
    out["sub"] = sub
    out["misc"] = misc
    return out


def main():
    ps = [pathlib.Path(a) for a in sys.argv[1:]] or sorted((D / "logs").glob("*_ours_*.log.gz")) + sorted((D / "logs").glob("*_fjlcg_*.log.gz"))
    for p in ps:
        o = ana(p)
        print(f"== {o['log']}: {o['status']} obj {o['obj']} bound {o['bound']} nodes {o['nodes']} first {o['first']}")
        tot = sum(r[2] for r in o["root"])
        print(f"  根の解探し {len(o['root'])} 本、合計 {tot:.1f} s")
        for r in o["root"]:
            if r[2] >= 0.5 or r[1] != "none":
                print(f"    {r[0]}: {r[1]} ({r[2]:.2f}s)")
        for s in o["sub"]:
            print(f"    sub-MIP {s}")
        for s in o["misc"]:
            print(f"  | {s}")


if __name__ == "__main__":
    main()
