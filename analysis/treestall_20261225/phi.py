#!/usr/bin/env python3
"""処理したノードの位置 φ = (取り出したときの下界 − その時刻の大域の下界) / (その時刻の暫定解 − 大域の下界) の分布。
phi.py <完全なログ (.log.gz)>...   (要 ENOMOTO_MIP_TREE_LOG=1・ENOMOTO_MIP_TCTRACE=1)
閉じたノード (ENODE) と分枝したノード (EBR) の両方を数える (ENODE だけだと打ち切り値の近くに偏る)。
最後の再始動の後だけを見る。TCTRACE の glb・ub は定数だけずれるので、最後の行の値と終わりの報告の差で直す。
ub の行が inf の間のノードは数えない。φ>1 は打ち切り値を超えていたノード (取り出してすぐ捨てる)。"""
import bisect, gzip, math, os, re, sys

def load(f):
    tc, en, rest = [], [], -1
    final = [None, None]
    for s in gzip.open(f, "rt", errors="replace"):
        if s.startswith("TCTRACE"):
            w = s.split(); d = dict(zip(w[1::2], w[2::2]))
            r = int(d["restarts"])
            if r > rest:
                tc, en, rest = [], [], r
            tc.append((float(d["solve"]), float(d["glb"]), float(d["ub"])))
        elif s.startswith(("ENODE", "EBR")):
            d = dict(x.split("=", 1) for x in s.split()[1:] if "=" in x)
            try:
                en.append((float(d["t"]), float(d["plb"]), float(d["lp"]) if "lp" in d else math.nan, d["src"], d.get("r", "branch"), int(d["d"])))
            except (KeyError, ValueError):
                pass
    return tc, en, rest

def q(v, p):
    return v[min(len(v) - 1, int(p * len(v)))] if v else math.nan

if __name__ == "__main__":
    import json
    fin = {}
    args = []
    for a in sys.argv[1:]:
        if a.endswith(".jsonl"):
            for l in open(a):
                r = json.loads(l)
                if r["solver"] != "ours": continue
                fin[(r["tag"], r["problem"], r.get("seed", 1))] = r["result"]
        else:
            args.append(a)
    print("| ログ | 再始動 | ノード | 分枝した割合 | 定数のずれ (解/下界) | φ 10% | φ 50% | φ 90% | 分枝したノードの φ 10/50/90% | 閉じたノードの φ 50% | φ<0.1 | 0.1〜0.5 | 0.5〜0.9 | 0.9 以上 |")
    print("|---|--:|--:|--:|---|--:|--:|--:|---|--:|--:|--:|--:|--:|")
    for f in args:
        b = os.path.basename(f)[:-len(".log.gz")]
        tc, en, rest = load(f)
        r = next((v for k, v in fin.items() if b in (f"{k[0]}_{k[1]}_ours", f"{k[0]}_{k[1]}_ours_s{k[2]}") and (("_s" in b[-3:]) == (k[2] != 1))), None)
        t = [x for x in tc if math.isfinite(x[2])]
        if not t or not en or r is None or r.get("objective") is None:
            print(f"| {b} | {rest} | {len(en)} | 数えられない |"); continue
        cu, cl = t[-1][2] - r["objective"], t[-1][1] - r["bound"]
        T = [x[0] for x in t]; ph = []
        for (tt, plb, lp, src, why, dep) in en:
            i = bisect.bisect_right(T, tt) - 1
            if i < 0 or abs(plb) > 1e200: continue
            g, u = t[i][1] - cu, t[i][2] - cu
            if u - g <= 1e-9 * max(1, abs(u)): continue
            ph.append(((plb - g) / (u - g), why))
        v = sorted(x[0] for x in ph); n = max(1, len(v))
        sh = lambda a, c: 100 * sum(a <= x < c for x in v) / n
        br = sorted(x[0] for x in ph if x[1] == "branch"); cl_ = sorted(x[0] for x in ph if x[1] != "branch")
        print(f"| {b} | {rest} | {len(v)} | {100*len(br)/n:.0f}% | {cu:.6g} / {cl:.6g} | {q(v,.1):.2f} | {q(v,.5):.2f} | {q(v,.9):.2f} | {q(br,.1):.2f} / {q(br,.5):.2f} / {q(br,.9):.2f} | {q(cl_,.5):.2f} | {sh(-1e9,.1):.0f}% | {sh(.1,.5):.0f}% | {sh(.5,.9):.0f}% | {sh(.9,1e18):.0f}% |")
