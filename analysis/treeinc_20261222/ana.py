"""treeinc の集計: python3 analysis/treeinc_20261222/ana.py → find.md・find.json。
(問題, 種, ソルバー) ごとに、最適値 (両方のどれかが最適で終えた値、なければ gapsplit の HiGHS の値) を最初に持った時刻・ノード・手段と、
暫定解の推移を並べる。
- 当方: `MIP-INC 秒 値` (解き始めからの秒・最小化形) のうち最初に最適値に届いた行と、その直後の `MIP: new incumbent 値 at node N (t s) [手段]`
  の N・手段 (手段 `tree` は木の LP 解が整数、それ以外は発見法の名)。届かなければ None。
- HiGHS: 表の行 (Src Proc. ... BestSol ... Time) のうち、BestSol が最初に最適値に届いた行の Src・Proc.・Time。"""
import glob, gzip, json, math, re, statistics, sys
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "gapsplit_20261221"))
# 表の行。LpIters は 1050k のような k・m つきもある (gapsplit の parse.ROW は数字だけ)
ROW = re.compile(r"^ ?([A-Za-z]?)\s+(\d+)\s+(\d+)\s+(\d+)\s+([0-9.]+)%\s+(\S+)\s+(\S+)\s+(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([0-9.]+[km]?)\s+([0-9.]+)s\s*$")
INC = re.compile(r"^MIP-INC ([0-9.]+) (\S+)")
DFS = re.compile(r"^MIP: DFSBB: kind (\d+), W (\d+) .*plunges (\d+), ended by the work limit (\d+), ended at a leaf or by pruning (\d+)")
NEW = re.compile(r"^MIP: new incumbent (\S+) at node (\d+) \(([0-9.]+)s\) \[(.*)\]")
G = {x["problem"]: x for x in json.load(open(D.parent / "gapsplit_20261221" / "summ.json"))}


def close(a, b):
    return abs(a - b) <= 1e-6 * max(1.0, abs(b)) + 1e-9


def ours(path, opt):
    o = {"trace": [], "find": None}
    try: lines = gzip.open(path, "rt").read().splitlines()
    except OSError: return o
    want = None
    for i, l in enumerate(lines):
        m = DFS.match(l)
        if m: o["dfsbb"] = {"plunges": int(m[3]), "cut": int(m[4]), "leaf": int(m[5])}
        m = INC.match(l)
        if m:
            t, v = float(m[1]), float(m[2])
            o["trace"].append((t, v))
            if o["find"] is None and opt is not None and (close(v, opt) or close(-v, opt)):
                o["find"] = {"t": t}; want = i
    news = [(float(m[1]), int(m[2]), float(m[3]), m[4]) for m in map(NEW.match, lines) if m]
    if want is not None and news and o["find"]["t"] >= o["trace"][-1][0] - 1e-9 and len(o["trace"]) <= 2:
        # 畳み込み (MIP_FOLD) などで途中の MIP-INC が出ない: 最後の (= 返した) 内部値を最初に持った new incumbent の行 (解き始めからの秒は近似 ~)
        best = news[-1][0]
        v, n, t, how = next(x for x in news if close(x[0], best))
        o["find"] = {"t": t, "node": n, "how": how + " ~"}
        return o
    if want is not None:
        for l in lines[want:want + 40]:
            m = NEW.match(l)
            if m: o["find"].update(node=int(m[2]), how=m[4]); break
        else:
            # 木の外 (前処理・根の前) で見つけた
            o["find"].update(node=0, how="pre/root(no line)")
    return o


def highs(path, opt):
    o = {"trace": [], "find": None}
    try: lines = gzip.open(path, "rt").read().splitlines()
    except OSError: return o
    for l in lines:
        m = ROW.match(l.rstrip("\n"))
        if not m or not m[1]: continue
        try: v = float(m[7])
        except ValueError: continue
        t = float(m[13]); o["trace"].append((t, v))
        if o["find"] is None and opt is not None and close(v, opt):
            o["find"] = {"t": t, "node": int(m[2]), "how": m[1]}
    return o


def main():
    rows = []
    for f in sorted(glob.glob(str(D / "res_s*_*.jsonl"))):
        rows += [json.loads(l) for l in open(f)]
    R = {}
    for r in rows: R[(r["problem"], r["seed"], r["solver"])] = r["result"]
    probs = json.load(open(D / "shards.json"))["problems"]
    out = []
    for p in probs:
        opts = [R[k]["objective"] for k in R if k[0] == p and R[k].get("status") in ("optimal", "Optimal") and R[k].get("objective") is not None]
        opt = opts[0] if opts else G.get(p, {}).get("obj_h")
        if opts and any(not close(x, opt) for x in opts): print("食い違い", p, opts)
        for s in (1, 2, 3):
            e = {"problem": p, "seed": s, "opt": opt}
            for sv, fn in (("ours", ours), ("highs", highs)):
                res = R.get((p, s, sv))
                if res is None: continue
                a = fn(D / "logs" / f"{p}_s{s}_{sv}.log.gz", opt)
                e[sv] = {"status": res.get("status"), "time": res.get("time"), "nodes": res.get("nodes"), "find": a["find"], "dfsbb": a.get("dfsbb"), "trace": a["trace"][-40:]}
            out.append(e)
    json.dump(out, open(D / "find.json", "w"))
    # 表: 問題ごとに種 1〜3 の (当方の時刻/ノード/手段 | HiGHS の時刻/ノード/手段)
    L = ["| 問題 | 種 | 当方: 見つけた秒 | ノード | 手段 | 終わり | HiGHS: 見つけた秒 | ノード | Src | 終わり |", "|---|---|---|---|---|---|---|---|---|---|"]
    fm = lambda x: "-" if x is None else (f"{x:.1f}" if isinstance(x, float) else str(x))
    for e in out:
        if "ours" not in e and "highs" not in e: continue
        c = []
        for sv in ("ours", "highs"):
            v = e.get(sv) or {}; fd = v.get("find") or {}
            c += [fm(fd.get("t")), fm(fd.get("node")), fd.get("how", "-"), f"{v.get('status', '-')} {fm(v.get('time'))}"]
        L.append(f"| {e['problem']} | {e['seed']} | " + " | ".join(c) + " |")
    # 問題ごとの見つけた時刻の中央値と比
    L += ["", "| 問題 | 当方 見つけた秒 (種 1/2/3) | HiGHS 見つけた秒 (種 1/2/3) | 中央値の比 当/H | 当方が早い種の数 |", "|---|---|---|---|---|"]
    for p in probs:
        es = [e for e in out if e["problem"] == p]
        ft = lambda e, sv: ((e.get(sv) or {}).get("find") or {}).get("t", 600.0) if e.get(sv) else None
        a = [ft(e, "ours") for e in es]; b = [ft(e, "highs") for e in es]
        if any(x is None for x in a + b): continue
        ma, mb = statistics.median(a), statistics.median(b)
        L.append(f"| {p} | {' / '.join(f'{x:.0f}' for x in a)} | {' / '.join(f'{x:.0f}' for x in b)} | {(ma + 1) / (mb + 1):.2f} | {sum(x < y for x, y in zip(a, b))} |")
    (D / "find.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[-len(probs) - 2:]))


if __name__ == "__main__":
    main()
