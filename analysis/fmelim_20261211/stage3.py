"""FMELIM 段 3 の集計: python analysis/fmelim_20261211/stage3.py > analysis/fmelim_20261211/stage3.out
- res3_s*.jsonl (分担 0〜3) を読み、(問題, スレッド, 種) の def/fm の組を比べる (段 2 の stage2.py と同じ確かめと表)。
- 種 4〜6 を足した組があるので、問題ごとの表は種の数をそろえずに、ある種すべての平均を出す (列「種」)。
- 段 2 との比べ: 種 1〜3 の同じ (問題, スレッド, 種) について、段 2 の fm と段 3 の fm、段 2 の def と段 3 の def
  (既定の道筋は同じなので、def どうしの差はゆらぎの目安) の sgm を集合・スレッドごとに出す。"""
import glob, json, math
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent


def load(pat):
    rows = []
    for f in sorted(glob.glob(str(D / pat))):
        rows += [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]
    return rows


rows = load("res3_s*.jsonl")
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


def index(rows):
    R = {}
    for r in rows:
        arm, th = r["cfg"].split("_t")
        R[(r["problem"], int(th), r["seed"], arm)] = (r["result"], r["tl"], r["set"])
    return R


R = index(rows)
R2 = index(load("res_s*.jsonl"))


def tm(res, tl):
    return tl if res["status"] == "time_limit" else min(res["time"], tl)


def gap(res):
    o, b = res.get("objective"), res.get("bound")
    if o is None or b is None:
        return 1.0
    return abs(o - b) / max(abs(o), abs(b), 1e-9)


def sgm(xs, sh=10.0):
    return math.exp(sum(math.log(x + sh) for x in xs) / len(xs)) - sh


def table(R, title, seeds=None):
    keys = sorted({k[:3] for k in R if seeds is None or k[2] in seeds})
    print()
    print(title)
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


table(R, "段 3 (種すべて)")
table(R, "段 3 (種 1〜3 のみ、段 2 とそろえる)", seeds={1, 2, 3})

keys = sorted({k[:3] for k in R})
print()
def better(d, f):
    """両方時間切れの組で、解の良い腕 (最小化なら小さい方。向きは解 >= 限界かで決める)。-1 def、1 fm、0 同じ・決まらない"""
    od, of = d.get("objective"), f.get("objective")
    if od is None and of is None:
        return 0
    if od is None or of is None:
        return 1 if od is None else -1
    if abs(od - of) <= 1e-6 * max(1, abs(od)):
        return 0
    mn = od >= d["bound"]
    return 1 if (of < od) == mn else -1


print("fm23 の問題ごと (ある種すべて): 種 / 平均秒 def fm 比 / 解けた数 def fm / 時間切れの平均ギャップ def fm / 両方時間切れの組で解が良い種の数 def fm")
print("  (ギャップ |解-限界|/max(|解|,|限界|) は限界が負で解が正のとき解の悪さを隠すので、最後の列も見る)")
for th in (1, 4):
    print(f"-- {th}T")
    for p in sorted({k[0] for k in keys if R.get((k[0], th, k[2], "def"), (0, 0, ""))[2] == "fm23"}):
        ss = sorted({k[2] for k in keys if k[0] == p and k[1] == th and (p, th, k[2], "def") in R and (p, th, k[2], "fm") in R})
        D_ = [R[(p, th, s, "def")] for s in ss]
        F_ = [R[(p, th, s, "fm")] for s in ss]
        md = sum(tm(r, tl) for r, tl, _ in D_) / len(D_)
        mf = sum(tm(r, tl) for r, tl, _ in F_) / len(F_)
        nd = sum(r["status"] != "time_limit" for r, _, _ in D_)
        nf = sum(r["status"] != "time_limit" for r, _, _ in F_)
        gd = [gap(r) for r, _, _ in D_ if r["status"] == "time_limit"]
        gf = [gap(r) for r, _, _ in F_ if r["status"] == "time_limit"]
        g = lambda v: f"{sum(v) / len(v):.2e}" if v else "-"
        bb = [better(d, f) for (d, _, _), (f, _, _) in zip(D_, F_) if d["status"] == f["status"] == "time_limit"]
        w = f"{bb.count(-1)} {bb.count(1)}" if bb else "-"
        print(f"{p:28s} {len(ss)}  {md:7.1f} {mf:7.1f} {mf / md:5.2f}  {nd} {nf}  {g(gd)} {g(gf)}  {w}")

print()
print("p58 で比が 1.5 倍を超えた組 (どちらかが 5 秒以上)")
for k in keys:
    if (k + ("def",)) in R and (k + ("fm",)) in R and R[k + ("def",)][2] == "p58":
        d, tl, _ = R[k + ("def",)]
        f, _, _ = R[k + ("fm",)]
        a, b = tm(d, tl), tm(f, tl)
        if max(a, b) >= 5 and (b / max(a, 1e-9) > 1.5 or a / max(b, 1e-9) > 1.5):
            print(f"  {k[0]:28s} {k[1]}T 種{k[2]} def {a:6.1f} {d['status']:10s} fm {b:6.1f} {f['status']}")

print()
print("段 2 → 段 3 (種 1〜3 の同じ組): sgm 秒 段2 段3 比 / 解けた数 段2 段3 (def どうしはゆらぎの目安)")
for arm in ("def", "fm"):
    for st in ("fm23", "p58"):
        for th in (1, 4):
            ks = [k for k in R if k[3] == arm and k[1] == th and k[2] <= 3 and R[k][2] == st and k in R2]
            a = [tm(*R2[k][:2]) for k in ks]
            b = [tm(*R[k][:2]) for k in ks]
            na = sum(R2[k][0]["status"] != "time_limit" for k in ks)
            nb = sum(R[k][0]["status"] != "time_limit" for k in ks)
            print(f"{arm:3s} {st} {th}T {len(ks)} | {sgm(a):.1f} {sgm(b):.1f} {sgm(b) / sgm(a):.3f} | {na} {nb}")
