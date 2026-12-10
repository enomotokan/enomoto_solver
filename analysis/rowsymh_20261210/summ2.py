"""ROWSYMH 段 2 の比べの集計: python summ2.py [res2_s*.jsonl ...] (引数がなければ、この場所の res2_s*.jsonl を全部)
- 速さ: 腕 (cx・h・cxh・f) を def と (問題, スレッド, 種) で組にし、両方解けた組の秒の比を問題ごとに種で幾何平均、
  問題を単位にした bootstrap の 95% 区間 (種 0、2 万回)。解けた数と状態の食い違い、目的値の食い違い (誤答の疑い)。
- 揺れ (spread16.txt の 16 問、種 1〜8): 腕ごとに、問題ごとの log 時間の標準偏差 (時間切れは 60 秒) と最大/最小の比、
  最初の暫定値・最終の暫定値の種によるばらつき (相対の幅 (最大 − 最小) / max(1, |中央値|))。MIP-INC の行 (最小化の形) から読む。
- ROWSYMH の入れ替えの数え (MIP: ROWSYMH heuristic の行): 呼んだ回数・良くなった回数。"""
import glob, json, math, random, re, statistics as stt, sys
from collections import defaultdict
from pathlib import Path

D = Path(__file__).resolve().parent
files = sys.argv[1:] or sorted(glob.glob(str(D / "res2_s*.jsonl")))
rows = [json.loads(l) for f in files for l in Path(f).read_text().splitlines() if l.strip()]
spread = set((D / "spread16.txt").read_text().split())
by = {(r["problem"], r["threads"], r["seed"], r["tag"]): r for r in rows}
st = lambda r: r["result"].get("status")
ok = lambda r: st(r) in ("optimal", "infeasible")
tm = lambda r: max(r["result"].get("time") or 0.0, 0.01)
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v)) if v else float("nan")
print("ファイル", [Path(f).name for f in files], "行", len(rows), "版", sorted({r["commit"] for r in rows}),
      "crash", [r["name"] for r in rows if st(r) not in ("optimal", "infeasible", "time_limit")])

# 誤答の疑い (腕・スレッド・種をまたいで最適値が食い違う、時間切れの区間に最適値が入らない)
grp = defaultdict(list)
for r in rows:
    grp[r["problem"]].append(r)
bad = []
for p, rs in grp.items():
    opt = [r["result"]["objective"] for r in rs if st(r) == "optimal"]
    if any(st(r) == "infeasible" for r in rs) and opt:
        bad.append(f"{p}: 最適と実行不能が混ざる")
    if opt:
        o, tol = opt[0], 1e-6 * max(1.0, abs(opt[0]))
        if max(opt) - min(opt) > tol:
            bad.append(f"{p}: 最適値が食い違う {sorted(set(round(x, 6) for x in opt))}")
        for r in rs:
            res = r["result"]
            if st(r) == "time_limit" and res.get("objective") is not None and res.get("bound") is not None:
                lo, hi = sorted([res["objective"], res["bound"]])
                if not lo - tol <= o <= hi + tol:
                    bad.append(f"{p} {r['name']}: 区間 [{lo}, {hi}] に最適 {o} が入らない")
print("誤答の疑い:", *bad, sep="\n  ") if bad else print("誤答の疑い: なし")


def incs(r):
    """MIP-INC の行から (最初の暫定値, 最終の暫定値)。なければ結果の first_solution_objective と objective"""
    v = [float(m.group(2)) for k in r["keep"] for m in [re.match(r"MIP-INC (\S+) (\S+)", k)] if m]
    if v:
        return v[0], v[-1]
    res = r["result"]
    return res.get("first_solution_objective"), res.get("objective")


for th in (1, 4):
    arms = [a for a in ("cx", "h", "cxh", "f") if any(k[1] == th and k[3] == a for k in by)]
    keys = sorted({(k[0], k[2]) for k in by if k[1] == th and k[3] == "def"})
    if not keys:
        continue
    print(f"\n=== {th}T: (問題, 種) {len(keys)} 組、問題 {len({p for p, _ in keys})}")
    print("解けた数:", ", ".join(f"{a} {sum(ok(by[(p, th, s, a)]) for p, s in keys if (p, th, s, a) in by)}/{sum((p, th, s, a) in by for p, s in keys)}" for a in ["def"] + arms))
    for a in arms:
        per, diff = defaultdict(list), []
        for p, s in keys:
            x, y = by.get((p, th, s, "def")), by.get((p, th, s, a))
            if not x or not y:
                continue
            if ok(x) != ok(y):
                diff.append(f"{p} 種 {s}: def {st(x)} {tm(x):.1f} / {a} {st(y)} {tm(y):.1f}")
            elif ok(x):
                per[p].append(tm(y) / tm(x))
        q = {p: gm(v) for p, v in per.items()}
        ks = sorted(q)
        if not ks:
            continue
        rnd = random.Random(0)
        bs = sorted(gm([q[rnd.choice(ks)] for _ in ks]) for _ in range(20000))
        print(f"[{a}/def] {len(ks)} 問: 比 {gm(list(q.values())):.3f} [{bs[500]:.3f}, {bs[19499]:.3f}]; 揺れの 16 問だけ {gm([q[p] for p in ks if p in spread]):.3f}")
        far = sorted([p for p in ks if q[p] > 1.5 or q[p] < 1 / 1.5], key=lambda p: -q[p])
        if far:
            print("   1.5 倍を超える問題: " + ", ".join(f"{p} {q[p]:.2f}" for p in far))
        if diff:
            print(f"   状態の食い違い ({len(diff)}): " + "; ".join(diff[:12]))
    # 揺れ
    print(f"揺れ (16 問、種ごと): 腕ごとの log 時間の標準偏差の中央値・平均、最初/最終の暫定値の相対の幅の中央値")
    for a in ["def"] + arms:
        sd, ratio, wf, wl = [], [], [], []
        for p in sorted(spread):
            rs = [by[(p, th, s, a)] for s in range(1, 9) if (p, th, s, a) in by]
            if len(rs) < 3:
                continue
            t = [60.0 if not ok(r) else tm(r) for r in rs]
            if max(t) >= 1.0:
                sd.append(stt.pstdev([math.log(max(x, 0.05)) for x in t]))
                ratio.append(max(t) / max(min(t), 0.05))
            fi = [incs(r) for r in rs]
            f0 = [x for x, _ in fi if x is not None and math.isfinite(x)]
            f1 = [y for _, y in fi if y is not None and math.isfinite(y)]
            if len(f0) >= 3:
                wf.append((max(f0) - min(f0)) / max(1.0, abs(stt.median(f0))))
            if len(f1) >= 3:
                wl.append((max(f1) - min(f1)) / max(1.0, abs(stt.median(f1))))
        if sd:
            print(f"   {a}: 問題 {len(sd)}、log 時間の標準偏差 中央値 {stt.median(sd):.3f}・平均 {stt.mean(sd):.3f}、最大/最小 中央値 {stt.median(ratio):.2f}; "
                  f"最初の暫定値の幅 中央値 {stt.median(wf) if wf else float('nan'):.4f}、最終の暫定値の幅 中央値 {stt.median(wl) if wl else float('nan'):.4f}")
    # 入れ替えの数え
    for a in ("h", "cxh", "f"):
        c = [0, 0]
        for (p, t, s, tag), r in by.items():
            if t == th and tag == a:
                for k in r["keep"]:
                    m = re.search(r"ROWSYMH heuristic: .*calls (\d+) improved (\d+)", k)
                    if m:
                        c[0] += int(m.group(1))
                        c[1] += int(m.group(2))
        if c[0]:
            print(f"   入れ替え ({a}): 呼んだ {c[0]}、良くなった {c[1]}")
