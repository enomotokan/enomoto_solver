"""symdef (SYMKEEP=cx + ORBGRP=m の既定化の判断材料) の集計: python summ.py [res_s*.jsonl ...]
引数がなければ、この場所の res_s*.jsonl を全部読む。
- 腕 cxm・m を def と (問題, スレッド, 種, 秒) で組にする。
- 両方解けた (最適・実行不能の証明) 組で秒の比 腕/def。
  - 問題ごとに種の比の幾何平均をとり、問題を単位にした bootstrap の 95% 区間 (種 0 の乱数、2 万回)。
  - 1T・4T 別に、60 秒と 300 秒も別に出す。
- 解けた数、状態の食い違い (片方だけ解けた)、目的値の食い違い (誤答の疑い)。
- 大きく負ける問題: 問題ごとの比が 1.5 倍を超えるもの、または def だけが解けた組のある問題。
- 群が変わった問題: 検出した群の行 ("MIP: symmetry: N generators, …" の最初の行)・
  full orbitopes の行・ORBGRP で見つけた orbitope の数のどれかが def と違う (問題, スレッド, 種) を数える。"""
import glob, json, math, random, re, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
files = sys.argv[1:] or sorted(glob.glob(str(D / "res_s*.jsonl")))
rows = [json.loads(l) for f in files for l in Path(f).read_text().splitlines() if l.strip()]
by = {(r["problem"], r["threads"], r["seed"], r["tl"], r["tag"]): r for r in rows}
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v)) if v else float("nan")
st = lambda r: r["result"].get("status")
tm = lambda r: max(r["result"].get("time") or 0.0, 0.01)
ok = lambda r: st(r) in ("optimal", "infeasible")
print("ファイル", [Path(f).name for f in files], "行", len(rows), "版", sorted({r["commit"] for r in rows}),
      "crash", sum(st(r) not in ("optimal", "infeasible", "time_limit") for r in rows))


def sig(r):
    """群の印: 検出の行の頭・full orbitopes の行・ORBGRP の orbitope の数"""
    k = r["keep"]
    det = next((re.sub(r" \(.*", "", l) for l in k if re.match(r"MIP: symmetry: [0-9]+ generators,", l)), "none")
    orb = next((l for l in k if "full orbitopes" in l), "")
    grp = next((re.sub(r"\(.*", "", l) for l in k if "ORBGRP:" in l), "")
    grp = "" if grp.startswith("MIP: symmetry: ORBGRP: 0 orbitopes") else grp
    return (det, orb, grp)


# 目的値の食い違い (どの腕どうしでも、最適同士・最適と実行不能・時間切れの区間)
bad = []
grp = defaultdict(list)
for r in rows:
    grp[r["problem"]].append(r)
for p, rs in grp.items():
    opt = [r["result"]["objective"] for r in rs if st(r) == "optimal"]
    if any(st(r) == "infeasible" for r in rs) and opt:
        bad.append(f"{p}: 最適と実行不能が混ざる")
    if opt:
        o = opt[0]
        tol = 1e-6 * max(1.0, abs(o))
        if max(opt) - min(opt) > tol:
            bad.append(f"{p}: 最適値が食い違う {sorted(set(round(x, 6) for x in opt))}")
        for r in rs:
            res = r["result"]
            if st(r) == "time_limit" and res.get("objective") is not None and res.get("bound") is not None:
                lo, hi = sorted([res["objective"], res["bound"]])
                if not lo - tol <= o <= hi + tol:
                    bad.append(f"{p} {r['name']}: 区間 [{lo}, {hi}] に最適 {o} が入らない")
print("誤答の疑い:", *bad, sep="\n  ") if bad else print("誤答の疑い: なし")

for tl in (60, 300):
    for th in (1, 4):
        keys = sorted({(k[0], k[2]) for k in by if k[1] == th and k[3] == tl})
        if not keys:
            continue
        probs = sorted({p for p, _ in keys})
        print(f"\n=== {tl} 秒・{th}T: 問題 {len(probs)}、(問題, 種) {len(keys)} 組")
        solved = {t: sum(ok(by[(p, th, s, tl, t)]) for p, s in keys if (p, th, s, tl, t) in by) for t in ("def", "cxm", "m")}
        runs = {t: sum((p, th, s, tl, t) in by for p, s in keys) for t in ("def", "cxm", "m")}
        print("解けた数 (最適・実行不能の証明):", ", ".join(f"{t} {solved[t]}/{runs[t]}" for t in solved))
        for arm in ("cxm", "m"):
            per = defaultdict(list)
            diff, chg = [], set()
            for p, s in keys:
                a, b = by.get((p, th, s, tl, "def")), by.get((p, th, s, tl, arm))
                if not a or not b:
                    continue
                if sig(a) != sig(b):
                    chg.add(p)
                if ok(a) != ok(b):
                    diff.append(f"{p} 種 {s}: def {st(a)} {tm(a):.1f} / {arm} {st(b)} {tm(b):.1f}")
                elif ok(a):
                    per[p].append(tm(b) / tm(a))
            pp = {p: gm(v) for p, v in per.items()}
            ks = sorted(pp)
            if ks:
                rnd = random.Random(0)
                bs = sorted(gm([pp[rnd.choice(ks)] for _ in ks]) for _ in range(20000))
                print(f"[{arm}/def] 両方解けた {sum(map(len, per.values()))} 組・{len(ks)} 問: 比の幾何平均 {gm(list(pp.values())):.3f}、"
                      f"95% 区間 [{bs[500]:.3f}, {bs[19499]:.3f}]")
                big = [p for p in ks if pp[p] > 1.5]
                print(f"  1.5 倍を超えて負ける問題: " + (", ".join(f"{p} {pp[p]:.2f} (" + "/".join(f"{x:.2f}" for x in per[p]) + ")" for p in sorted(big, key=lambda p: -pp[p])) or "なし"))
                win = [p for p in ks if pp[p] < 1 / 1.5]
                print(f"  1.5 倍を超えて勝つ問題: " + (", ".join(f"{p} {pp[p]:.2f}" for p in sorted(win, key=lambda p: pp[p])) or "なし"))
            print(f"  状態の食い違い ({len(diff)}):", *diff, sep="\n    ") if diff else print("  状態の食い違い: なし")
            print(f"  群が def と変わった問題 ({len(chg)}): {', '.join(sorted(chg)) or 'なし'}")
