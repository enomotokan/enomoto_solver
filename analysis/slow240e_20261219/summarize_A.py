"""slow240e A: 種 1 (rel240e) と種 2・3 (res_A.jsonl) を合わせ、問題ごとに def / v021 の比を出して A.md を書く。
比 = ずらし幾何平均 (ずらし 10 秒) の def / v021。時間切れ・crash は制限時間 (600 秒) として数える。
使い方 (リポジトリの根から): python3 analysis/slow240e_20261219/summarize_A.py
"""
import json, math
from pathlib import Path

D = Path(__file__).resolve().parent
R = D.parent / "rel240e_20261218"
SH = 10.0
plan = json.loads((D / "shards_A.json").read_text())["shards"][0]
pairs = []  # (問題, スレッド)
for p, cfg, _, _ in plan:
    t = cfg.split("_")[1]
    if (p, t) not in pairs: pairs.append((p, t))


def load(paths):
    out = {}
    for f in paths:
        for l in open(f):
            r = json.loads(l)
            out[(r["problem"], r["cfg"], r["seed"])] = r  # 同じ組が 2 行あれば後の行
    return out


rows1 = load(sorted(R.glob("res_s*.jsonl")))
rowsA = load([D / "res_A.jsonl"])
ALL = {**rows1, **rowsA}


def tm(r):
    x = r["result"]; st = x.get("status")
    if st == "optimal" or st == "infeasible": return float(x["time"]), st
    return float(r.get("tl", 600)), st


def sgm(ts): return math.exp(sum(math.log(t + SH) for t in ts) / len(ts)) - SH


lines = ["# slow240e A: 既定 (1f2b738e2) が 0.2.1 より 1.25 倍超遅かった 16 問 (18 組) を種 2・3 で測り直した結果", "",
         "種 1 は rel240e (analysis/rel240e_20261218/res_s*.jsonl)、種 2・3 は res_A.jsonl (GU3W の台で測った)。各 600 秒、OPENBLAS_NUM_THREADS=1、highspy 1.16.1、4 コア 16 GB の Xeon。種 1 は rel240e の分担の台、種 2・3 はすべてこの 1 台 (同じ問題の回は同じ台)。",
         "比は def / v021 で、どれも 10 秒ずらした時間の比 ((def+10)/(v021+10)。1 より大きいと既定が遅い)。3 種の比はずらし幾何平均 (10 秒) を同じくずらしたままの比で、種ごとの比の幾何平均に等しい。時間切れ・crash は 600 秒として数えるので、def が時間切れの組の比は下限。", "",
         "| 問題 | スレッド | 種 1 比 | 種 2 比 | 種 3 比 | 3 種の比 | def 秒 (種 1/2/3) | v021 秒 (種 1/2/3) | 判定 |",
         "|---|---|---|---|---|---|---|---|---|"]
cls = {}
for p, t in pairs:
    per = []; dts = []; vts = []; miss = False; note = []
    for s in (1, 2, 3):
        d = ALL.get((p, f"def_{t}", s)); v = ALL.get((p, f"v021_{t}", s))
        if not d or not v: miss = True; per.append(None); continue
        (dt, dst), (vt, vst) = tm(d), tm(v)
        dts.append(dt); vts.append(vt); per.append((dt + SH) / (vt + SH))
        for nm, st in (("def", dst), ("v021", vst)):
            if st not in ("optimal", "infeasible"): note.append(f"{nm} 種{s} {st}")
    tot = (sgm(dts) + SH) / (sgm(vts) + SH) if dts else float("nan")  # 種ごとの比 (t+10 の比) の幾何平均と同じ
    ok = [x for x in per if x is not None]
    if miss: k = "欠けあり"
    elif all(x > 1.25 for x in ok): k = "3 種とも遅い (本質の疑い)"
    elif all(x > 1.0 for x in ok): k = "3 種とも遅いが 1.25 倍以下の種あり"
    else: k = "種で入れ替わる (運)"
    cls.setdefault(k, []).append(f"{p} {t}")
    f = lambda x: "-" if x is None else f"{x:.2f}"
    ts = lambda a: "/".join(f"{x:.0f}" for x in a)
    lines.append(f"| {p} | {t} | {f(per[0])} | {f(per[1])} | {f(per[2])} | {tot:.2f} | {ts(dts)} | {ts(vts)} | {k}{'; ' + ', '.join(note) if note else ''} |")
lines += ["", "## 分け", ""]
for k, v in cls.items(): lines.append(f"- {k} ({len(v)} 件): {', '.join(v)}")
(D / "A.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
