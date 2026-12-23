"""RSTFRAC の診断の読み解き。ログ (ENOMOTO_MIP_LOG=1 の標準エラー、gzip) を並べて:
    python3 analysis/rstfrac_20261223/parse.py ログ... [--json 出力]
ログごとに、木の中の再スタートの判定 (`TRSTAT: due`) の行を並べ、ガードの結果 (pass・stop K・stop R など) を数える。
- 判定の行から: 木の秒 tree、閉じた重み q、新たな固定 newly / 自由な整数列 free0、効いているカット tcuts、問題の行 m、
  全体の平均の残り est_left、前の判定からの残り est_r、根の秒 root。
- 通った再スタート (`MIP: TREE restart`) ごとに: 再スタートの時刻、次の前処理の行 (`presolve: rows A -> B, free columns C -> D,
  nonzeros E -> F`)、子の木に入った時刻 (`TRSTAT: tree start outer ... restarts k`)、手間 = 子の木に入った時刻 − 再スタートの時刻
  (前処理 + 根)、前の木の速さ q / tree (最後の判定)、子の木の最初の判定の速さ。縮みは、再スタートの前の求解の前処理の後の大きさに対する
  子の前処理の後の大きさ (行・自由な列・非零)。
"""
import gzip, json, re, sys

RE_F = lambda k: re.compile(r"\b" + k + r" ([-0-9.e+]+|inf|NaN)")
KEYS = ["outer", "tree", "root", "q", "est", "est_left", "est_r", "restarts", "nodes"]
RX = {k: RE_F(k) for k in KEYS}
RE_NEWLY = re.compile(r"newly (\d+)/(\d+)")
RE_CUTS = re.compile(r"cuts (\d+)/(\d+) tcuts (\d+)")
RE_PRE = re.compile(r"MIP: presolve: rows (\d+) -> (\d+), free columns (\d+) -> (\d+), nonzeros (\d+) -> (\d+)")
RE_TREST = re.compile(r"MIP: TREE restart: (\d+) newly fixed integer columns at node (\d+) \(([0-9.]+)s\)")
RE_TSTART = re.compile(r"TRSTAT: tree start outer ([0-9.]+) solve [0-9.]+ restarts (\d+)")


def fnum(rx, l):
    m = rx.search(l)
    return float(m.group(1)) if m else None


def parse(path):
    lines = gzip.open(path, "rt", errors="replace").read().splitlines()
    dues, rsts, pres, starts = [], [], [], []
    for i, l in enumerate(lines):
        if l.startswith("TRSTAT: due"):
            d = {k: fnum(RX[k], l) for k in KEYS}
            m = RE_NEWLY.search(l); c = RE_CUTS.search(l)
            d.update({"newly": int(m.group(1)), "free0": int(m.group(2)), "cuts": int(c.group(1)), "m": int(c.group(2)), "tcuts": int(c.group(3)),
                      "guard": l[l.rfind("guard ") + 6:].strip(), "i": i})
            dues.append(d)
        elif (m := RE_TREST.search(l)):
            rsts.append({"newly": int(m.group(1)), "node": int(m.group(2)), "t": float(m.group(3)), "i": i})
        elif (m := RE_PRE.search(l)):
            pres.append((i, tuple(int(x) for x in m.groups())))
        elif (m := RE_TSTART.search(l)):
            starts.append((i, float(m.group(1)), int(m.group(2))))
    out = []
    for r in rsts:
        before = [p for p in pres if p[0] < r["i"]]
        after = [p for p in pres if p[0] > r["i"]]
        st = next((s for s in starts if s[0] > r["i"]), None)
        last = [d for d in dues if d["i"] < r["i"]]
        child = [d for d in dues if d["i"] > r["i"]]
        e = {"t": r["t"], "newly": r["newly"], "node": r["node"]}
        if before and after:
            b, a = before[-1][1], after[0][1]
            e.update({"rows": (b[1], a[1]), "cols": (b[3], a[3]), "nnz": (b[5], a[5])})
            e["shrink"] = {k: round(1 - a[j] / b[j], 4) if b[j] else None for k, j in (("rows", 1), ("cols", 3), ("nnz", 5))}
        if st:
            e["child_tree_at"] = st[1]
            # 手間: 再スタートの時刻 (solve の時計) と子の木の始め (outer の時計) は時計が違うので、outer の時計どうしで比べる
            prev_out = last[-1]["outer"] if last else None
            e["cost"] = round(st[1] - prev_out, 2) if prev_out is not None else None
        if last:
            d = last[-1]
            e["before"] = {k: d[k] for k in ("tree", "q", "est_left", "est_r", "root", "tcuts", "m")}
            e["speed_before"] = d["q"] / d["tree"] if d["tree"] else None
        if child:
            d = child[0]
            e["speed_after"] = d["q"] / d["tree"] if d["tree"] else None
            e["child_first"] = {k: d[k] for k in ("tree", "q", "newly", "free0")}
        out.append(e)
    return {"log": path, "dues": [{k: v for k, v in d.items() if k != "i"} for d in dues], "restarts": out}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    js = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
    if js:
        args = [a for a in args if a != js]
    allr = []
    for p in args:
        r = parse(p); allr.append(r)
        g = {}
        for d in r["dues"]:
            g[d["guard"]] = g.get(d["guard"], 0) + 1
        print(p.split("/")[-1], "due", len(r["dues"]), g)
        for e in r["restarts"]:
            print("   restart", json.dumps(e, ensure_ascii=False))
    if js:
        json.dump(allr, open(js, "w"), ensure_ascii=False, indent=0)
