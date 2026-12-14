"""FMELIM 段 2 の集計: python analysis/fmelim_20261211/stage2.py > analysis/fmelim_20261211/stage2.out
- res_s*.jsonl (分担 0〜4) を読み、(問題, スレッド, 種) の def/fm の組を比べる。
- 答えの確かめ: crash (status が optimal/time_limit/infeasible 以外)、最適値の食い違い、
  最適値が他の行の [bound, 解] の外にあるもの、片方だけ infeasible。
- 時間: 時間切れは上限の秒で数え、shifted geomean (ずらし 10 秒) を集合・スレッドごとに出す。
- fm23 の問題ごとの表: 3 種の平均秒、解けた数、時間切れの相対ギャップの平均。"""
import glob, json, math
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
rows = []
for f in sorted(glob.glob(str(D / "res_s*.jsonl"))):
    rows += [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]
OK = {"optimal", "time_limit", "infeasible"}
print(f"行の数 {len(rows)}")
bad = [r for r in rows if r["result"].get("status") not in OK]
print(f"crash 等 {len(bad)}")
for r in bad:
    print("  ", r["problem"], r["cfg"], r["seed"], r["result"].get("status"))
opt = defaultdict(set)
for r in rows:
    s = r["result"]
    if s["status"] == "optimal":
        opt[r["problem"]].add(round(s["objective"], 6))
nmis = 0
for p, v in opt.items():
    v = sorted(v)
    if v[-1] - v[0] > 1e-6 * max(1, abs(v[0])):
        nmis += 1
        print("  最適値の食い違い", p, v)
for r in rows:
    s = r["result"]
    p = r["problem"]
    if p in opt and s.get("bound") is not None and s.get("objective") is not None:
        lo, hi = sorted([s["bound"], s["objective"]])
        v = min(opt[p])
        t = 1e-6 * max(1, abs(v))
        if not (lo - t <= v <= hi + t):
            nmis += 1
            print("  範囲外", p, r["cfg"], r["seed"], lo, hi, v)
inf = defaultdict(set)
for r in rows:
    inf[r["problem"]].add(r["result"]["status"] == "infeasible")
for p, v in inf.items():
    if len(v) > 1:
        nmis += 1
        print("  infeasible の食い違い", p)
print(f"答えの食い違い {nmis}")

R = {}
for r in rows:
    arm, th = r["cfg"].split("_t")
    R[(r["problem"], int(th), r["seed"], arm)] = (r["result"], r["tl"], r["set"])


def tm(res, tl):
    return tl if res["status"] == "time_limit" else min(res["time"], tl)


def gap(res):
    o, b = res.get("objective"), res.get("bound")
    if o is None or b is None:
        return 1.0
    return abs(o - b) / max(abs(o), abs(b), 1e-9)


def sgm(xs, sh=10.0):
    return math.exp(sum(math.log(x + sh) for x in xs) / len(xs)) - sh


keys = sorted({k[:3] for k in R})
print()
print("集合 スレッド 組 | 状態 def (最適/時間切れ/infeasible) fm | sgm 秒 def fm 比 | 両方解けた組の sgm def fm 比 | 片方だけ解けた def のみ fm のみ")
for st in ("fm23", "p58"):
    for th in (1, 4):
        ks = [k for k in keys if k[1] == th and (k + ("def",)) in R and (k + ("fm",)) in R and R[k + ("def",)][2] == st]
        cnt = {a: defaultdict(int) for a in ("def", "fm")}
        td, tf, bd, bf = [], [], [], []
        od = of = 0
        for k in ks:
            d, tl, _ = R[k + ("def",)]
            f, _, _ = R[k + ("fm",)]
            cnt["def"][d["status"]] += 1
            cnt["fm"][f["status"]] += 1
            td.append(tm(d, tl))
            tf.append(tm(f, tl))
            sd, sf = d["status"] != "time_limit", f["status"] != "time_limit"
            if sd and sf:
                bd.append(tm(d, tl))
                bf.append(tm(f, tl))
            od += sd and not sf
            of += sf and not sd
        c = lambda a: f"{cnt[a]['optimal']}/{cnt[a]['time_limit']}/{cnt[a]['infeasible']}"
        a, b = sgm(td), sgm(tf)
        x, y = (sgm(bd), sgm(bf)) if bd else (float("nan"),) * 2
        print(f"{st} {th}T {len(ks)} | {c('def')} {c('fm')} | {a:.1f} {b:.1f} {b / a:.3f} | {x:.1f} {y:.1f} {y / x:.3f} ({len(bd)} 組) | {od} {of}")

print()
print("fm23 の問題ごと (3 種): 平均秒 def fm 比 / 解けた数 def fm / 時間切れの平均ギャップ def fm")
for th in (1, 4):
    print(f"-- {th}T")
    for p in sorted({k[0] for k in keys if R.get((k[0], th, k[2], "def"), (0, 0, ""))[2] == "fm23"}):
        D_ = [R[(p, th, s, "def")] for s in (1, 2, 3) if (p, th, s, "def") in R]
        F_ = [R[(p, th, s, "fm")] for s in (1, 2, 3) if (p, th, s, "fm") in R]
        md = sum(tm(r, tl) for r, tl, _ in D_) / len(D_)
        mf = sum(tm(r, tl) for r, tl, _ in F_) / len(F_)
        nd = sum(r["status"] != "time_limit" for r, _, _ in D_)
        nf = sum(r["status"] != "time_limit" for r, _, _ in F_)
        gd = [gap(r) for r, _, _ in D_ if r["status"] == "time_limit"]
        gf = [gap(r) for r, _, _ in F_ if r["status"] == "time_limit"]
        g = lambda v: f"{sum(v) / len(v):.2e}" if v else "-"
        print(f"{p:28s} {md:7.1f} {mf:7.1f} {mf / md:5.2f}  {nd} {nf}  {g(gd)} {g(gf)}")

print()
print("p58 で比が 1.5 倍を超えた組 (どちらかが 5 秒以上)")
for k in keys:
    if (k + ("def",)) in R and (k + ("fm",)) in R and R[k + ("def",)][2] == "p58":
        d, tl, _ = R[k + ("def",)]
        f, _, _ = R[k + ("fm",)]
        a, b = tm(d, tl), tm(f, tl)
        if max(a, b) >= 5 and (b / max(a, 1e-9) > 1.5 or a / max(b, 1e-9) > 1.5):
            print(f"  {k[0]:28s} {k[1]}T 種{k[2]} def {a:6.1f} {d['status']:10s} fm {b:6.1f} {f['status']}")
