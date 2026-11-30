"""why1t 11 節: 再スタートの実績と次の再スタートの得の相関、再スタートの効き目の予測の力を、ログから出す。

使い方: python analyze.py RES.jsonl[,RES2.jsonl...] LOGDIR [--tree-only]
  RES は 1 行 1 回 (problem・cfg・seed・result.nodes・result.status)。ログは LOGDIR/{problem}_{cfg}_s{seed}.log.gz。

ログから読むもの (ENOMOTO_MIP_LOG=1。TREER の行は要らない):
- `MIP: restart check: newly fixed X, integer columns N, free at the root F, threshold E` (再スタートの判定。F = 根の始めに自由な整数列、
  E = 2 回目以降の再スタートの閾値の数 = g の期待の得 e)
- `TRSTAT: due ... nodes M ... est_left L ...` (木の中の再スタートの直前の木の大きさと残りの見積り)
- `MIP: TREE restart: K newly fixed integer columns at node M` (木の中の再スタート)
- `MIP: restart i (k of N integer columns newly fixed at the root ...)` (行った再スタートと得 k)

1 回の再スタート i について: 種類 (根・木)、得 k_i、F_i、e_i、捨てた木 (木: M、根: 0)、残りの見積り L、後の区間のノード
(次の木の再スタートの M、最後なら全体のノード − 捨てた木の和)、後の区間が解き終わったか。

問 1: 続く再スタートの組 (k_i, k_{i+1}) と割合 (k_i / F_i, k_{i+1} / F_{i+1}) の順位相関 (Spearman)。区間は問題ごとの塊のブートストラップ (95%)。
問 2: 木の中の再スタートの効き目 y = log((後の区間のノード + 1) / (捨てた木 + 1)) (解き終わった区間だけ) を、
  (i) 今の候補の得の割合 k_i / F_i、(ii) 前回の実績 (k_{i-1} / F_{i-1}、w_{i-1} = σ(ln((k + 1) / (e + 1))))、
  それぞれとの順位相関で比べる。y2 = log((後の区間のノード + 1) / (L + 1)) (見積りに対する後の木) も出す。
"""
import gzip, json, math, random, re, sys
from pathlib import Path
import numpy as np


def ranks(a):
    a = np.asarray(a, float)
    o = np.argsort(a, kind="mergesort")
    r = np.empty(len(a))
    i = 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and a[o[j + 1]] == a[o[i]]:
            j += 1
        r[o[i:j + 1]] = (i + j) / 2.0
        i = j + 1
    return r


def spearman(x, y):
    if len(x) < 3:
        return float("nan")
    rx, ry = ranks(x), ranks(y)
    if rx.std() == 0 or ry.std() == 0:
        return float("nan")
    return float(np.corrcoef(rx, ry)[0, 1])


def boot(pairs, B=2000, seed=0):
    """pairs: [(cluster, x, y)]。塊 (問題) ごとのブートストラップで Spearman の 95% 区間。"""
    rng = random.Random(seed)
    cl = {}
    for c, x, y in pairs:
        cl.setdefault(c, []).append((x, y))
    keys = list(cl)
    est = spearman([p[1] for p in pairs], [p[2] for p in pairs])
    vals = []
    for _ in range(B):
        xs, ys = [], []
        for _ in keys:
            for x, y in cl[rng.choice(keys)]:
                xs.append(x); ys.append(y)
        v = spearman(xs, ys)
        if not math.isnan(v):
            vals.append(v)
    if not vals:
        return est, float("nan"), float("nan")
    vals.sort()
    return est, vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]


def parse(path, total_nodes, solved):
    rs = []  # 行った再スタート
    chk = None; due = None; tree = None
    for line in gzip.open(path, "rt", errors="replace"):
        if m := re.match(r"MIP: restart check: newly fixed (\d+), integer columns (\d+), free at the root (\d+), threshold (\S+),", line):
            chk = (int(m[1]), int(m[3]), float(m[4]))
        elif line.startswith("TRSTAT: due"):
            f = dict(re.findall(r"(\w+) (\S+)", line))
            try:
                due = (int(f["nodes"]), float(f["est_left"]))
            except (KeyError, ValueError):
                due = None
        elif m := re.match(r"MIP: TREE restart: (\d+) newly fixed integer columns at node (\d+)", line):
            tree = (int(m[1]), int(m[2]))
        elif m := re.match(r"MIP: restart (\d+) \((\d+) of (\d+) integer columns newly fixed at the root", line):
            k = int(m[2])
            F = chk[1] if chk else None
            e = chk[2] if chk else None
            if tree is not None:
                rs.append(dict(kind="tree", k=k, F=F, e=e, before=tree[1], est=(due[1] if due and due[0] == tree[1] else None)))
            else:
                rs.append(dict(kind="root", k=k, F=F, e=e, before=0, est=None))
            tree = None; due = None
    # 後の区間のノード: 次の木の再スタートの捨てた木 (根の再スタートなら 0)、最後は全体 − 捨てた木の和
    discarded = sum(r["before"] for r in rs)
    for i, r in enumerate(rs):
        if i + 1 < len(rs):
            r["after"] = rs[i + 1]["before"]; r["done"] = True
            r["after_kind"] = rs[i + 1]["kind"]
        else:
            r["after"] = max(total_nodes - discarded, 0) if total_nodes is not None else None
            r["done"] = solved; r["after_kind"] = "end"
    return rs


def center(P):
    by = {}
    for p, x, y in P:
        by.setdefault(p, []).append((math.log(x + 1), math.log(y + 1)))
    out = []
    for p, v in by.items():
        if len(v) < 2:
            continue
        m = sum(a + b for a, b in v) / (2 * len(v))
        out += [(p, a - m, b - m) for a, b in v]
    return out


def w_of(k, e):
    ratio = (k + 1.0) / (e + 1.0)
    return ratio / (1.0 + ratio)


def main():
    res_files = sys.argv[1].split(","); L = Path(sys.argv[2])
    runs = []
    for rf in res_files:
        for l in Path(rf).read_text().splitlines():
            if not l.strip():
                continue
            r = json.loads(l)
            lg = L / f"{r['problem']}_{r['cfg']}_s{r['seed']}.log.gz"
            if not lg.exists():
                continue
            res = r["result"]
            rs = parse(lg, res.get("nodes"), res.get("status") == "optimal" or res.get("status") == "infeasible")
            runs.append((r["problem"], r["cfg"], r["seed"], rs))
    nrs = sum(len(x[3]) for x in runs)
    ntree = sum(1 for x in runs for r in x[3] if r["kind"] == "tree")
    print(f"回 {len(runs)}、再スタート {nrs} (木の中 {ntree})、2 回以上の回 {sum(1 for x in runs if len(x[3]) >= 2)}")
    # 問 1
    for label, filt in (("全部の組", lambda a, b: True), ("木→木", lambda a, b: a["kind"] == "tree" and b["kind"] == "tree"),
                        ("前が根", lambda a, b: a["kind"] == "root")):
        P = []; Pf = []
        for p, c, s, rs in runs:
            for a, b in zip(rs, rs[1:]):
                if not filt(a, b):
                    continue
                P.append((p, a["k"], b["k"]))
                if a["F"] and b["F"]:
                    Pf.append((p, a["k"] / a["F"], b["k"] / b["F"]))
        if len(P) >= 3:
            est, lo, hi = boot(P); estf, lof, hif = boot(Pf)
            print(f"問1 {label}: 組 {len(P)} (問題 {len({x[0] for x in P})})  k: ρ {est:+.3f} [{lo:+.3f}, {hi:+.3f}]  k/F: ρ {estf:+.3f} [{lof:+.3f}, {hif:+.3f}]")
            # 問題の大きさの違いを除く: log(k + 1) から問題ごとの平均 (前と後の両方の平均) を引いた値どうし (同じ問題に 2 組以上ある問題だけ)
            Pc = center(P)
            if len(Pc) >= 3:
                e2, l2, h2 = boot(Pc)
                print(f"      問題の中だけ (log(k+1) − 問題の平均): 組 {len(Pc)} (問題 {len({x[0] for x in Pc})})  ρ {e2:+.3f} [{l2:+.3f}, {h2:+.3f}]")
        else:
            print(f"問1 {label}: 組 {len(P)} (足りない)")
    # 問 2
    rows = []
    for p, c, s, rs in runs:
        for i, r in enumerate(rs):
            if r["kind"] != "tree" or r["after"] is None or not r["done"] or not r["F"]:
                continue
            y = math.log((r["after"] + 1) / (r["before"] + 1))
            y2 = math.log((r["after"] + 1) / (r["est"] + 1)) if r["est"] is not None and math.isfinite(r["est"]) else None
            prev = rs[i - 1] if i > 0 else None
            rows.append(dict(p=p, y=y, y2=y2, now=r["k"] / r["F"], wnow=w_of(r["k"], r["e"]),
                             prev=(prev["k"] / prev["F"]) if prev and prev["F"] else None,
                             wprev=w_of(prev["k"], prev["e"]) if prev else None))
    print(f"問2: 木の中の再スタートで後の区間が解き終わったもの {len(rows)} (前の再スタートあり {sum(1 for r in rows if r['prev'] is not None)})")
    for ylab in ("y", "y2"):
        for xlab in ("now", "wnow", "prev", "wprev"):
            P = [(r["p"], r[xlab], r[ylab]) for r in rows if r[xlab] is not None and r[ylab] is not None]
            if len(P) >= 3:
                est, lo, hi = boot(P)
                print(f"  {ylab} ~ {xlab:5s}: n {len(P):4d} (問題 {len({x[0] for x in P}):3d})  ρ {est:+.3f} [{lo:+.3f}, {hi:+.3f}]")
        # 問題の中だけ: x と y から問題ごとの平均を引く (同じ問題に 2 行以上ある問題だけ)
        for xlab in ("now", "prev"):
            by = {}
            for r in rows:
                if r[xlab] is not None and r[ylab] is not None:
                    by.setdefault(r["p"], []).append((r[xlab], r[ylab]))
            Pc = []
            for pp, v in by.items():
                if len(v) >= 2:
                    mx = sum(a for a, _ in v) / len(v); my = sum(b for _, b in v) / len(v)
                    Pc += [(pp, a - mx, b - my) for a, b in v]
            if len(Pc) >= 3:
                e2, l2, h2 = boot(Pc)
                print(f"  {ylab} ~ {xlab:5s} 問題の中だけ: n {len(Pc):4d} (問題 {len({x[0] for x in Pc}):3d})  ρ {e2:+.3f} [{l2:+.3f}, {h2:+.3f}]")
        # 前の再スタートがある行だけで、今と前を同じ行で比べる
        P2 = [r for r in rows if r["prev"] is not None and r[ylab] is not None]
        if len(P2) >= 3:
            a = boot([(r["p"], r["now"], r[ylab]) for r in P2]); b = boot([(r["p"], r["prev"], r[ylab]) for r in P2])
            print(f"  {ylab} 同じ行 (前あり、n {len(P2)}): 今 ρ {a[0]:+.3f} [{a[1]:+.3f}, {a[2]:+.3f}]  前 ρ {b[0]:+.3f} [{b[1]:+.3f}, {b[2]:+.3f}]")


if __name__ == "__main__":
    main()
