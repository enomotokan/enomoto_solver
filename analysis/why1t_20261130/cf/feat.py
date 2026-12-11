"""why1t 12 節: 木の中の再スタートの時点の量をログから集める。

使い方: python feat.py LOG.gz [...]  → 1 行 1 再スタート (タブ区切り)

量 (再スタートの直前の `TRSTAT: due` の行と、その前後の行から):
- q (木の完了率)、est_left (q からの残りのノードの見込み)、nodes・open (木のノード・開いたノード)
- gap (相対ギャップ)、rootgap = (lb − root_lb) / |ub − root_lb| (根から木の下界がギャップのどれだけ進んだか)
- slope = 直近の状態行 2 つの間の下界の伸び / ギャップ / 1000 ノード (下界の直近の傾き)
- newly (新たな固定の割合)、cuts (LP の中の効くカット / 行)、tcuts (効くカットの数え)、rowdrop、kept (持ち込むカットの数、restart 行)
- pc_obs (擬似費用の観測の数、上 + 下)、pc_cols (観測のある列 / 自由な整数列)
- rootjump = (再スタート後の木の始めの下界 − 再スタートの時点の下界) / |ub − lb| (やり直した根で下界がギャップのどれだけ上がったか。負なら下がった)
"""
import gzip, re, sys


def feats(path):
    out = []
    last_status = []  # (nodes, lb)
    due = None; pend = None
    for line in gzip.open(path, "rt", errors="replace"):
        if m := re.match(r"MIP: +(\S+)s nodes +(\d+) open +(\d+) lb (\S+) ub (\S+)", line):
            try:
                last_status.append((int(m[2]), float(m[4])))
                last_status = last_status[-3:]
            except ValueError:
                pass
        elif line.startswith("TRSTAT: due"):
            due = dict(re.findall(r"(\w+) (\S+)", line[len("TRSTAT: due"):]))
            due["_status"] = list(last_status)
        elif m := re.match(r"MIP: TREE restart: (\d+) newly fixed integer columns at node (\d+)", line):
            pend = dict(due=due, node=int(m[2]), k=int(m[1]))
        elif pend and (m := re.match(r"MIP: restart (\d+) \(\d+ of \d+ integer columns newly fixed at the root, (\d+) cuts kept\)", line)):
            pend["idx"] = int(m[1]); pend["kept"] = int(m[2])
        elif pend and (m := re.match(r"MIP: restart \d+: pseudocost observations: columns up (\d+), down (\d+), both (\d+) \(free integer columns (\d+)\); observations up (\d+), down (\d+)", line)):
            pend["pc_cols"] = int(m[3]) / max(int(m[4]), 1); pend["pc_obs"] = int(m[5]) + int(m[6])
        elif pend and line.startswith("TRSTAT: tree start"):
            f = dict(re.findall(r"(\w+) (\S+)", line))
            pend["lb_after"] = float(f.get("lb", "nan"))
            out.append(pend); pend = None; last_status = []
        elif pend is None and line.startswith("TRSTAT: tree start"):
            last_status = []
    rows = []
    for r in out:
        d = r["due"] or {}
        try:
            lb = float(d["lb"]); rlb = float(d["root_lb"]); ub = float(d["ub"])
        except (KeyError, ValueError):
            continue
        g = abs(ub - lb) or 1e-9; g0 = abs(ub - rlb) or 1e-9
        st = d.get("_status", [])
        slope = float("nan")
        if len(st) >= 2 and st[-1][0] > st[0][0]:
            slope = (st[-1][1] - st[0][1]) / g / ((st[-1][0] - st[0][0]) / 1000.0)
        nw = d.get("newly", "0/1").split("/")
        cu = d.get("cuts", "0/1").split("/")
        rows.append(dict(idx=r.get("idx"), node=r["node"], k=r["k"], q=float(d.get("q", "nan")), est_left=float(d.get("est_left", "nan").replace("inf", "1e300")),
                         open=int(d.get("open", 0)), gap=float(d.get("gap", "nan")), rootgap=(lb - rlb) / g0, slope=slope,
                         newly=int(nw[0]) / max(int(nw[1]), 1), cuts=int(cu[0]) / max(int(cu[1]), 1), tcuts=int(d.get("tcuts", 0)),
                         rowdrop=int(d.get("rowdrop", 0)), nra=int(d.get("nra", "0").rstrip(",")), m=int(cu[1]), free0=int(nw[1]), kept=r.get("kept"), pc_obs=r.get("pc_obs"), pc_cols=r.get("pc_cols"),
                         rootjump=(r.get("lb_after", float("nan")) - lb) / g, guard=d.get("guard")))
    return rows


if __name__ == "__main__":
    cols = ["idx", "node", "k", "m", "free0", "nra", "q", "est_left", "open", "gap", "rootgap", "slope", "newly", "cuts", "tcuts", "rowdrop", "kept", "pc_obs", "pc_cols", "rootjump", "guard"]
    print("log\t" + "\t".join(cols))
    for p in sys.argv[1:]:
        for r in feats(p):
            print(p.split("/")[-1].replace(".log.gz", "") + "\t" + "\t".join(f"{r[c]:.4g}" if isinstance(r[c], float) else str(r[c]) for c in cols))
