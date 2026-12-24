"""rel240f の「当方 ÷ rel240d の腕」を、台ごとの物差し (analysis/hsruler_20261224) で台の速さを直して比べ直す (HEAD5 12-24 の依頼):
python analysis/rel240f_20261223/summ_ruler.py → 標準出力 (README 4 節の元)。

物差し: rel240d の HiGHS の腕を、rel240f を回した台で 20 問 × 1T・4T 測り直した値 (FcsJ の台: hsruler の res.jsonl、Gkoa の台: res_gkoa.jsonl)。
- 台 M・rel240d の台の型 T (cpu 欄の 2.10GHz・2.30GHz) ごとに、速さの比 f[M, T] = 今の秒 / rel240d の秒 の相乗平均 (ずらしなし。
  物差しの問題はどれも 10〜400 秒で解けているので、ずらしの有無はほぼ効かない) と、その 95% 区間 (t 分布)。f > 1 なら今の台が遅い。
- rel240f の行の台: 分担 0 と res_s3_tail は Gkoa の台、res_s3 は FcsJ の台、res_s1 は HNG2 の台 (2.30GHz 型)、res_s2 は HsTC の台 (2.10GHz 型)。
  HNG2・HsTC の台には物差しがないので、点は同じ型の物差しのある台 (2.30GHz 型 → Gkoa、2.10GHz 型 → FcsJ) の値を借り、
  幅は物差しのある 2 台の区間の端まで広げる。
補正のしかた: rel240d の腕 (HiGHS・前の既定) の秒を、その問題を rel240f で回した台の遅さに直してから比を取る。
- 解けた回: 秒 t → t × f[M, T]。t × f > 600 になれば、今の台の 600 秒では解けなかったとみなして時間切れ (600 秒) にする (件数を出す)。
- 時間切れの回: 600 秒のまま。f ≥ 1 なら今の台でも解けないので正しい。f < 1 (今の台が速い) なら 600 × f 秒の内に解けたかもしれないので、
  相手に有利な (遅い) 側の値になる (件数を出す)。
- 当方の秒はそのまま。比は rel240d と同じ (秒 + 10) の相乗平均の比と、問題ごとの log の比の 95% 区間。
- 幅: f を全部の台で同時に区間の上端・下端に置いて比べ直し、比べの 95% 区間と合わせた端 [f が上端の時の区間の下, f が下端の時の区間の上] を出す。"""
import collections, glob, json, math, statistics as stt
from pathlib import Path
D = Path(__file__).resolve().parent
D0 = D.parent / "rel240d_20261209"
H = D.parent / "hsruler_20261224"
TL, SH = 600.0, 10.0
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179,
       13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086, 25: 2.060, 30: 2.042, 39: 2.023}
def tq(df): return T95.get(df) or T95[min(T95, key=lambda d: abs(d - df))]


def st(r):
    s = str(r["result"].get("status") or "").lower()
    return "time_limit" if s == "time limit reached" else s
def solved(r): return st(r) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
def typ(r): return "2.30" if "2.30GHz" in (r.get("cpu") or "") else "2.10" if "2.10GHz" in (r.get("cpu") or "") else "?"


def load(pats, tag=None):
    R = {}
    for f in pats:
        for g in sorted(glob.glob(str(f))):
            for l in open(g, encoding="utf-8"):
                if not l.strip(): continue
                r = json.loads(l); key = (r["problem"], r["cfg"])
                if tag: r["_m"] = tag(g)
                if key in R and R[key].get("retake") and not r.get("retake"): continue
                if key not in R or r.get("retake") or st(r) != "crash":
                    R[key] = r
    return R


def mach(g):
    n = Path(g).name
    return {"res_s0.jsonl": "Gkoa", "res_s3_tail.jsonl": "Gkoa", "res_s3.jsonl": "FcsJ", "res_s1.jsonl": "HNG2", "res_s2.jsonl": "HsTC"}[n]


F = load([D / "res_s*.jsonl"], mach)
R0 = load([D0 / "res_s*.jsonl", D0 / "res_retake_*.jsonl"])
PJ = json.loads((D / "problems.json").read_text())
prev = json.loads((H / "prev.json").read_text())

# 物差し
# Gkoa の台の物差しは、04:24 UTC に台が作り直されて取れていない (hsruler README 3 節)。res_gkoa.jsonl はない
RULER_FILES = {"FcsJ": H / "res.jsonl", "Gkoa": H / "res_gkoa.jsonl"}
FAC = {}  # (台, 型) → (点, 下, 上, 回数)
print("== 物差し: 今の台の秒 / rel240d の秒 (HiGHS 1.16.1、ずらしなしの相乗平均、[ ] は 95% 区間)")
for m, f in RULER_FILES.items():
    if not f.exists():
        print(f"  {m}: {f.name} がない"); continue
    cur = load([f])
    cpu = next(iter(cur.values())).get("cpu")
    for T in ("2.10", "2.30", "全部"):
        xs = [math.log(t(cur[k]) / prev[f"{k[0]} {k[1]}"]["result"]["time"]) for k in cur
              if f"{k[0]} {k[1]}" in prev and solved(cur[k]) and (T == "全部" or typ(prev[f"{k[0]} {k[1]}"]) == T)]
        if len(xs) < 2: continue
        mu, s = stt.mean(xs), stt.stdev(xs); h = tq(len(xs) - 1) * s / math.sqrt(len(xs))
        FAC[(m, T)] = (math.exp(mu), math.exp(mu - h), math.exp(mu + h), len(xs))
        print(f"  {m} ({cpu}) 前が {T}: {math.exp(mu):.3f} [{math.exp(mu - h):.3f}, {math.exp(mu + h):.3f}] ({len(xs)} 回、log の標準偏差 {s:.3f})")
KNOWN = sorted({m for m, _ in FAC})
PROXY = {"HNG2": "Gkoa", "HsTC": "FcsJ", "Gkoa": "Gkoa", "FcsJ": "FcsJ"}


def fac(m, T, end):
    """end: 0 点、1 下端、2 上端"""
    if T not in ("2.10", "2.30"): T = "全部"
    if m in KNOWN:
        return FAC[(m, T)][end]
    src = PROXY[m] if PROXY[m] in KNOWN else KNOWN[0]
    if end == 0: return FAC[(src, T)][0]
    vals = [FAC[(k, T)][end] for k in KNOWN]
    return min(vals) if end == 1 else max(vals)


print("  物差しのない台: HNG2 (2.30GHz 型) は Gkoa の値、HsTC (2.10GHz 型) は FcsJ の値を点に借り、幅は物差しのある台の区間の端まで広げる")


def ratio(pairs):
    n = len(pairs)
    d = [math.log(a + SH) - math.log(b + SH) for a, b in pairs]
    m = sum(d) / n
    se = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1) / n)
    return math.exp(m), math.exp(m - 1.96 * se), math.exp(m + 1.96 * se)


def compare(arm, th, probs, end, machines=None):
    pairs, sa, sb, over, upper = [], 0, 0, 0, 0
    for p in sorted(probs):
        a, b = F.get((p, f"def_{th}")), R0.get((p, f"{arm}_{th}"))
        if not a or not b: continue
        if machines and a["_m"] not in machines: continue
        f = fac(a["_m"], typ(b), end)
        if solved(b):
            tb = t(b) * f
            if tb > TL: tb = TL; over += 1
            else: sb += 1
        else:
            tb = TL
            if f < 1: upper += 1
        sa += solved(a)
        pairs.append((t(a), tb))
    return ratio(pairs), sa, sb, len(pairs), over, upper


def fmt(x): return f"{x[0]:.3f} [{x[1]:.3f}, {x[2]:.3f}]"


OUT = []
for arm, title in (("highs", "rel240f def / rel240d HiGHS"), ("def", "rel240f def / rel240d def")):
    print(f"\n== {title} (rel240d の秒を台の遅さで直したもの)")
    for th in ("t1", "t4"):
        for sname, S in (("240 問全部", set(PJ["all"])), ("M 186 問", set(PJ["M"]))):
            r0 = compare(arm, th, S, 0)
            rhi, rlo = compare(arm, th, S, 2), compare(arm, th, S, 1)
            lo, hi = rhi[0][1], rlo[0][2]
            print(f"  {th} {sname}: 補正 {fmt(r0[0])}、物差しの幅を含めた端 [{lo:.3f}, {hi:.3f}] (f が上端で {rhi[0][0]:.3f}、下端で {rlo[0][0]:.3f})"
                  f"、解けた数 {r0[1]} 対 {r0[2]} ({r0[3]} 問)、直して 600 秒を越え時間切れにした回 {r0[4]}、f < 1 の台の時間切れ {r0[5]}")
            OUT.append((title, th, sname, r0, lo, hi))
        for ms in (["Gkoa"], ["FcsJ"], ["HNG2"], ["HsTC"], KNOWN):
            r = compare(arm, th, set(PJ["all"]), 0, set(ms))
            print(f"    台 {'+'.join(ms)}: {fmt(r[0])} ({r[3]} 問、解けた数 {r[1]} 対 {r[2]}、時間切れにした回 {r[4]})"
                  + ("" if all(m in KNOWN for m in ms) else "  (物差しは借り物)"))

print("\n== まとめ")
for title, th, sname, r0, lo, hi in OUT:
    print(f"  {title} {th} {sname}: {fmt(r0[0])}、幅 [{lo:.3f}, {hi:.3f}]、解けた数 {r0[1]} 対 {r0[2]}")
