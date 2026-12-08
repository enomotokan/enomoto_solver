"""集計: python analysis/lcgdup_20261208/summ.py [res_s0.jsonl] → 標準出力 (Markdown、README の表の元)。
- 本計測 (集合 proof、19 問 × 種 1・2、4T、300 秒): 腕 g と def を比べる。
  - 1 回ごと: 解く秒 T (解けなければ上限)、最適解が出た時刻 t* (analysis/lcgproof_20261207/summ.py と同じ: 暫定解の履歴で既知の最適値に
    着いた最初の時刻。実行不能の回は 0)、証明の秒 T − t*。
  - 最適解の後に LCG が使った秒: 診断 LCGPROOF の行 (0 番のスレッド) の専用スレッドの秒 lcgt_secs の、t* の前の最後の行から終わりまでの差
    (再スタートで数が戻ったら、前の求解の最後の値を足す)。木の役で待った秒 lcgt_parked も同じ。
  - 比: ずらし 10 秒の幾何平均比 c / def (全体の秒、[95%] は問題と種の組ごとの log の比の平均の t 近似)、証明の秒の幾何平均比
    (両方が t* を持ち両方解けた組、ずらし 1 秒)、解けた数。
  - 専用スレッドの勘定 (最後の求解の LCGTHREAD の行): g の成果の内訳 g_lcg・g_tree、学び直した節 g_dup、役の入れ替えの回数。
- 見張り (集合 p58、58 問、種 1、4T、60 秒): 解けた数、(秒 + 1) の幾何平均比 c / def、1.25 倍を越えて遅い・速い回。
- 誤答: 既知の値 (solu.json) との不一致、同じ (問題, 種) の def との最適値の不一致・最適と実行不能の衝突。"""
import json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res_s0.jsonl"):
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["set"], r["cfg"], r["seed"])] = r
SOLU = {}
for f in (WT / "analysis/rel240c_20261204/solu.json", WT / "analysis/candp2_20261203/solu.json"):
    for k, v in json.loads(f.read_text()).items(): SOLU.setdefault(k, v)
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible") and (r["result"].get("time") or 1e9) <= r["tl"] + 1e-6
def T(r): return min(r["result"]["time"], r["tl"]) if solved(r) else r["tl"]
def same(a, b, tol=1e-6): return abs(a - b) <= tol * max(1.0, abs(a), abs(b))
def obj(r):
    v = r["result"].get("objective"); return v if isinstance(v, (int, float)) and math.isfinite(v) else None


def topt(r):
    if st(r) == "infeasible": return 0.0
    so = SOLU.get(r["problem"], {}); tr = r["result"].get("trace") or []
    v = so.get("value") if so.get("kind") == "opt" else (r["result"].get("objective") if st(r) == "optimal" else None)
    if v is None: return None
    return next((t for t, z in tr if same(z, v, 1e-7)), None)


KEYS = ["nodes", "lcgt_secs", "lcgt_parked"]


def snaps(r):
    out, base, prev = [], dict.fromkeys(KEYS, 0.0), None
    for l in (r["result"].get("lcg") or {}).get("proof") or []:
        f = l.split()[3:]
        d = {f[i]: f[i + 1] for i in range(0, len(f) - 1, 2)}
        try: v = {k: float(d.get(k, 0)) for k in KEYS}
        except ValueError: continue
        if prev is not None and v["nodes"] < prev["nodes"]:
            base = {k: base[k] + prev[k] for k in KEYS}
        prev = v
        out.append((float(d["t"]), {k: base[k] + v[k] for k in KEYS}))
    return out


def after(r, t0):
    ss = snaps(r)
    if not ss: return None
    a = max((s for s in ss if s[0] <= t0), key=lambda s: s[0], default=(0.0, dict.fromkeys(KEYS, 0.0)))[1]
    e = ss[-1][1]
    return {k: e[k] - a[k] for k in KEYS}


def lt(r):
    ls = [l for l in (r["result"].get("lcg") or {}).get("lines") or [] if l.startswith("LCGTHREAD: {")]
    if not ls: return {}
    try: return json.loads(ls[-1][len("LCGTHREAD: "):])
    except json.JSONDecodeError: return {}


def gm(xs):
    if not xs: return float("nan"), float("nan"), float("nan")
    m = sum(xs) / len(xs); se = (sum((x - m) ** 2 for x in xs) / max(1, len(xs) - 1) / len(xs)) ** 0.5
    return math.exp(m), math.exp(m - 2.0 * se), math.exp(m + 2.0 * se)


# 誤答
bad = []
for (p, s_, c, sd), r in R.items():
    so = SOLU.get(p, {})
    if st(r) == "optimal" and so.get("kind") == "opt" and obj(r) is not None and not same(obj(r), so["value"], 1e-6): bad.append(f"{p} {c} 種{sd}: {obj(r)} ≠ 既知 {so['value']}")
    if st(r) == "infeasible" and so.get("kind") == "opt": bad.append(f"{p} {c} 種{sd}: 実行不能と言ったが既知の値 {so['value']}")
    if c == "c_t4" and (p, s_, "def_t4", sd) in R:
        q = R[(p, s_, "def_t4", sd)]
        if st(r) == "optimal" and st(q) == "optimal" and obj(r) is not None and obj(q) is not None and not same(obj(r), obj(q), 1e-6): bad.append(f"{p} 種{sd}: g {obj(r)} / def {obj(q)}")
        if {st(r), st(q)} == {"optimal", "infeasible"}: bad.append(f"{p} 種{sd}: 最適と実行不能の衝突")
print("# lcgdup (LCGCONT) の集計\n")
print("誤答: " + ("なし" if not bad else "; ".join(bad)) + "\n")

pairs = sorted({(p, sd) for (p, s_, c, sd) in R if s_ == "proof" and (p, s_, "def_t4", sd) in R and (p, s_, "c_t4", sd) in R})
print(f"## 本計測 (19 問 × 種 1・2、4T、300 秒、両腕のそろった組 {len(pairs)})\n")
lg = [math.log((T(R[(p, 'proof', 'c_t4', sd)]) + 10) / (T(R[(p, 'proof', 'def_t4', sd)]) + 10)) for p, sd in pairs]
pf = []
for p, sd in pairs:
    a, b = R[(p, "proof", "def_t4", sd)], R[(p, "proof", "c_t4", sd)]
    ta, tb = topt(a), topt(b)
    if solved(a) and solved(b) and ta is not None and tb is not None: pf.append(math.log((T(b) - tb + 1) / (T(a) - ta + 1)))
sv = lambda c: sum(solved(R[(p, "proof", c, sd)]) for p, sd in pairs)
g1 = gm(lg); g2 = gm(pf)
print(f"- 全体の秒の比 c / def: {g1[0]:.3f} [{g1[1]:.3f}, {g1[2]:.3f}]、解けた数 def {sv('def_t4')} → c {sv('c_t4')}")
print(f"- 証明の秒 (T − t*、ずらし 1 秒) の比 c / def: {g2[0]:.3f} [{g2[1]:.3f}, {g2[2]:.3f}] ({len(pf)} 組)\n")
print("| 問題 | 種 | T def / c (未 = 時間切れ) | t* def / c | 証明の秒 def / c | t* の後の LCG の秒 def / c | t* の後の木の役で待った秒 def / c | g の成果 LCG [節, 閉じ] / 木 [減り, 締め] | g の学び直し | g の入れ替え (木へ / LCG へ) |")
print("|---|---|---|---|---|---|---|---|---|---|")
tot = {"def_t4": [0.0, 0.0], "c_t4": [0.0, 0.0]}
for p, sd in pairs:
    a, b = R[(p, "proof", "def_t4", sd)], R[(p, "proof", "c_t4", sd)]
    ta, tb = topt(a), topt(b)
    xa = after(a, ta if ta is not None else 0.0) or {}; xb = after(b, tb if tb is not None else 0.0) or {}
    for c, x in (("def_t4", xa), ("c_t4", xb)):
        tot[c][0] += x.get("lcgt_secs", 0.0); tot[c][1] += x.get("lcgt_parked", 0.0)
    f = lambda r: f"{T(r):.0f}{'' if solved(r) else '未'}"
    o = lambda t: "-" if t is None else f"{t:.0f}"
    pr = lambda r, t: "-" if t is None else f"{T(r) - t:.0f}{'' if solved(r) else '+'}"
    j = lt(b)
    gl, gt_ = j.get("g_lcg", [0, 0]), j.get("g_tree", [0, 0])
    print(f"| {p} | {sd} | {f(a)} / {f(b)} | {o(ta)} / {o(tb)} | {pr(a, ta)} / {pr(b, tb)} | {xa.get('lcgt_secs', 0):.1f} / {xb.get('lcgt_secs', 0):.1f} | "
          f"{xa.get('lcgt_parked', 0):.1f} / {xb.get('lcgt_parked', 0):.1f} | [{gl[0]:.3g}, {gl[1]:.3g}] / [{gt_[0]:.3g}, {gt_[1]:.3g}] | {j.get('g_dup', '-')} | {j.get('to_tree', '-')} / {j.get('to_lcg', '-')} |")
print(f"\n(t* の後の LCG の秒の和: def {tot['def_t4'][0]:.0f}・c {tot['c_t4'][0]:.0f}。木の役で待った秒の和: def {tot['def_t4'][1]:.0f}・c {tot['c_t4'][1]:.0f}。"
      "証明の秒の + は時間切れ (上限まで)。g の成果・学び直し・入れ替えは最後の求解の LCGTHREAD の行。)\n")

pp = sorted({p for (p, s_, c, sd) in R if s_ == "p58" and (p, s_, "def_t4", sd) in R and (p, s_, "c_t4", sd) in R})
if pp:
    print(f"## 見張り P58 (4T、種 1、60 秒、両腕のそろった {len(pp)} 問)\n")
    lg = [math.log((T(R[(p, 'p58', 'c_t4', 1)]) + 1) / (T(R[(p, 'p58', 'def_t4', 1)]) + 1)) for p in pp]
    g3 = gm(lg)
    s = lambda c: sum(solved(R[(p, "p58", c, 1)]) for p in pp)
    print(f"- 解けた数 def {s('def_t4')} → c {s('c_t4')}、(秒 + 1) の幾何平均比 c / def {g3[0]:.3f} [{g3[1]:.3f}, {g3[2]:.3f}]")
    sl = [(p, (T(R[(p, 'p58', 'c_t4', 1)]) + 1) / (T(R[(p, 'p58', 'def_t4', 1)]) + 1)) for p in pp]
    print("- 1.25 倍を越えて遅い (g / def): " + (", ".join(f"{p} {x:.2f} ({T(R[(p, 'p58', 'def_t4', 1)]):.1f} → {T(R[(p, 'p58', 'c_t4', 1)]):.1f} 秒)" for p, x in sorted(sl, key=lambda z: -z[1]) if x > 1.25) or "なし"))
    print("- 0.8 倍未満 (速い): " + (", ".join(f"{p} {x:.2f} ({T(R[(p, 'p58', 'def_t4', 1)]):.1f} → {T(R[(p, 'p58', 'c_t4', 1)]):.1f} 秒)" for p, x in sorted(sl, key=lambda z: z[1]) if x < 0.8) or "なし"))
    one = [p for p in pp if solved(R[(p, "p58", "def_t4", 1)]) != solved(R[(p, "p58", "c_t4", 1)])]
    print("- 片方だけ解けた: " + (", ".join(f"{p} ({'def' if solved(R[(p, 'p58', 'def_t4', 1)]) else 'g'} だけ)" for p in one) or "なし"))
