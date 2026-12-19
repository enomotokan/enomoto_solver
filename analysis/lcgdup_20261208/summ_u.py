"""文字 u の計測の集計: python analysis/lcgdup_20261208/summ_u.py [res_u.jsonl] → 標準出力 (Markdown)。
- 本計測 (19 問 × 種 1・2、4T、300 秒): 腕 def・g・gu。ずらし 10 秒の幾何平均比 (g / def・gu / def・gu / g、[95%] は組ごとの log の比の t 近似)、
  解けた数、1 回ごとの秒と、g・gu の最後の求解の LCGTHREAD の行の成果 (g_lcg [節, 閉じ]・g_tree [減り, 締め])・役の入れ替え。
- 見張り (P58、4T、種 1、60 秒): def と gu。(秒 + 1) の幾何平均比、1.25 倍を越えて遅い・速い回、片方だけ解けた回。
- 誤答: 既知の値 (solu.json) との不一致、同じ (問題, 種) の def との最適値の不一致・最適と実行不能の衝突。
関数は summ_ab.py と同じ。"""
import json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res_u.jsonl"):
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
def lt(r):
    ls = [l for l in (r["result"].get("lcg") or {}).get("lines") or [] if l.startswith("LCGTHREAD: {")]
    if not ls: return {}
    try: return json.loads(ls[-1][len("LCGTHREAD: "):])
    except json.JSONDecodeError: return {}
def gm(xs):
    if not xs: return float("nan"), float("nan"), float("nan")
    m = sum(xs) / len(xs); se = (sum((x - m) ** 2 for x in xs) / max(1, len(xs) - 1) / len(xs)) ** 0.5
    return math.exp(m), math.exp(m - 2.0 * se), math.exp(m + 2.0 * se)

bad = []
for (p, s_, c, sd), r in R.items():
    so = SOLU.get(p, {})
    if st(r) == "optimal" and so.get("kind") == "opt" and obj(r) is not None and not same(obj(r), so["value"], 1e-6): bad.append(f"{p} {c} 種{sd}: {obj(r)} ≠ 既知 {so['value']}")
    if st(r) == "infeasible" and so.get("kind") == "opt": bad.append(f"{p} {c} 種{sd}: 実行不能と言ったが既知の値 {so['value']}")
    if c != "def_t4" and (p, s_, "def_t4", sd) in R:
        q = R[(p, s_, "def_t4", sd)]
        if st(r) == "optimal" and st(q) == "optimal" and obj(r) is not None and obj(q) is not None and not same(obj(r), obj(q), 1e-6): bad.append(f"{p} 種{sd}: {c} {obj(r)} / def {obj(q)}")
        if {st(r), st(q)} == {"optimal", "infeasible"}: bad.append(f"{p} {c} 種{sd}: 最適と実行不能の衝突")
print("# lcgdup の文字 u の集計\n")
print("誤答: " + ("なし" if not bad else "; ".join(bad)) + "\n")

A = ["def_t4", "g_t4", "gu_t4"]
pairs = sorted({(p, sd) for (p, s_, c, sd) in R if s_ == "proof" and all((p, s_, a, sd) in R for a in A)})
print(f"## 本計測 (19 問 × 種 1・2、4T、300 秒、3 腕のそろった組 {len(pairs)})\n")
for a, b in (("g_t4", "def_t4"), ("gu_t4", "def_t4"), ("gu_t4", "g_t4")):
    g = gm([math.log((T(R[(p, 'proof', a, sd)]) + 10) / (T(R[(p, 'proof', b, sd)]) + 10)) for p, sd in pairs])
    print(f"- 全体の秒の比 {a[:-3]} / {b[:-3]}: {g[0]:.3f} [{g[1]:.3f}, {g[2]:.3f}]")
print("- 解けた数: " + "、".join(f"{a[:-3]} {sum(solved(R[(p, 'proof', a, sd)]) for p, sd in pairs)}" for a in A) + "\n")
print("| 問題 | 種 | T def / g / gu (未 = 時間切れ) | g の成果 LCG [節, 閉じ] / 木 [減り, 締め] | gu の成果 LCG / 木 | 入れ替え (木へ / LCG へ) g・gu |")
print("|---|---|---|---|---|---|")
for p, sd in pairs:
    rs = [R[(p, "proof", a, sd)] for a in A]
    f = lambda r: f"{T(r):.0f}{'' if solved(r) else '未'}"
    def gg(r):
        j = lt(r); gl, gt_ = j.get("g_lcg", [0, 0]), j.get("g_tree", [0, 0])
        return f"[{gl[0]:.3g}, {gl[1]:.3g}] / [{gt_[0]:.3g}, {gt_[1]:.3g}]", f"{j.get('to_tree', '-')} / {j.get('to_lcg', '-')}"
    a1, b1 = gg(rs[1]); a2, b2 = gg(rs[2])
    print(f"| {p} | {sd} | {' / '.join(f(r) for r in rs)} | {a1} | {a2} | {b1}・{b2} |")
print()

pp = sorted({p for (p, s_, c, sd) in R if s_ == "p58" and (p, s_, "def_t4", sd) in R and (p, s_, "gu_t4", sd) in R})
if pp:
    print(f"## 見張り P58 (4T、種 1、60 秒、両腕のそろった {len(pp)} 問)\n")
    g3 = gm([math.log((T(R[(p, 'p58', 'gu_t4', 1)]) + 1) / (T(R[(p, 'p58', 'def_t4', 1)]) + 1)) for p in pp])
    s = lambda c: sum(solved(R[(p, "p58", c, 1)]) for p in pp)
    print(f"- 解けた数 def {s('def_t4')} → gu {s('gu_t4')}、(秒 + 1) の幾何平均比 gu / def {g3[0]:.3f} [{g3[1]:.3f}, {g3[2]:.3f}]")
    sl = [(p, (T(R[(p, 'p58', 'gu_t4', 1)]) + 1) / (T(R[(p, 'p58', 'def_t4', 1)]) + 1)) for p in pp]
    fm = lambda p, x: f"{p} {x:.2f} ({T(R[(p, 'p58', 'def_t4', 1)]):.1f} → {T(R[(p, 'p58', 'gu_t4', 1)]):.1f} 秒)"
    print("- 1.25 倍を越えて遅い (gu / def): " + (", ".join(fm(p, x) for p, x in sorted(sl, key=lambda z: -z[1]) if x > 1.25) or "なし"))
    print("- 0.8 倍未満 (速い): " + (", ".join(fm(p, x) for p, x in sorted(sl, key=lambda z: z[1]) if x < 0.8) or "なし"))
    one = [p for p in pp if solved(R[(p, "p58", "def_t4", 1)]) != solved(R[(p, "p58", "gu_t4", 1)])]
    print("- 片方だけ解けた: " + (", ".join(f"{p} ({'def' if solved(R[(p, 'p58', 'def_t4', 1)]) else 'gu'} だけ)" for p in one) or "なし"))
