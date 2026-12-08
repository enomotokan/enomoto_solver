"""LCGCONT の形 4 の計測の集計: python analysis/lcgdup_20261208/summ_c4.py [res_c4.jsonl] → 標準出力 (Markdown)。
- 腕 def・c1 (LCGCONT=1)・c4 (LCGCONT=4)。どの腕にも診断 LCGDUP。
- 本計測 (19 問 × 種 1・2、4T、300 秒): ずらし 10 秒の幾何平均比 (c1 / def・c4 / def・c4 / c1)、証明の秒 (T − t*、ずらし 1 秒) の比、解けた数。
  1 回ごと: 秒、t*、証明の秒、t* の後の LCG の秒 (空回りの見積り)、LCG のスレッドの学び直し (溜めにある、連続を含む / 整数だけ)、
  学んだ節の平均の長さ・LBD (c1 は決定を打ち消す節の本数と平均の長さも)。
- 見張り (P58、60 秒): 3 腕の解けた数、(秒 + 1) の幾何平均比、1.25 倍を越えて遅い回 (c4 / def)。neos-911970 の 3 腕の秒。
- 誤答: 既知の値・def との不一致。
関数 (t*・LCGPROOF の行の秒) は summ_ab.py と同じ。"""
import json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res_c4.jsonl"):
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
    if not ss: return {}
    a = max((s for s in ss if s[0] <= t0), key=lambda s: s[0], default=(0.0, dict.fromkeys(KEYS, 0.0)))[1]
    e = ss[-1][1]
    return {k: e[k] - a[k] for k in KEYS}
def dup(r):
    """LCGDUP の行 (エンジンごと) の LCG のスレッドの行 (1) の和: n[10]・cont[3]・size[5]"""
    n, c, z = [0] * 10, [0] * 3, [0] * 5
    for x in (r["result"].get("lcg") or {}).get("dup") or []:
        m = re.search(r'"n": (\[\[.*?\]\])', x)
        if not m: continue
        nn = json.loads(m.group(1))
        # 長さ・LBD の勘定 (size) はエンジンの役で分けていないので、LCG のスレッドの行 (n の 1 行目が 0 でない) のものだけを取る
        if not any(nn[1]): continue
        n = [a + b for a, b in zip(n, nn[1])]
        m = re.search(r'"cont": (\[.*?\])', x)
        if m: c = [a + b for a, b in zip(c, json.loads(m.group(1)))]
        m = re.search(r'"size": (\[.*?\])', x)
        if m: z = [a + b for a, b in zip(z, json.loads(m.group(1)))]
    return n, c, z
def gm(xs):
    if not xs: return float("nan"), float("nan"), float("nan")
    m = sum(xs) / len(xs); se = (sum((x - m) ** 2 for x in xs) / max(1, len(xs) - 1) / len(xs)) ** 0.5
    return math.exp(m), math.exp(m - 2.0 * se), math.exp(m + 2.0 * se)

A = ["def_t4", "c1_t4", "c4_t4"]
nm = lambda a: a[:-3]
bad = []
for (p, s_, c, sd), r in R.items():
    so = SOLU.get(p, {})
    if st(r) == "optimal" and so.get("kind") == "opt" and obj(r) is not None and not same(obj(r), so["value"], 1e-6): bad.append(f"{p} {c} 種{sd}: {obj(r)} ≠ 既知 {so['value']}")
    if st(r) == "infeasible" and so.get("kind") == "opt": bad.append(f"{p} {c} 種{sd}: 実行不能と言ったが既知の値 {so['value']}")
    if c != "def_t4" and (p, s_, "def_t4", sd) in R:
        q = R[(p, s_, "def_t4", sd)]
        if st(r) == "optimal" and st(q) == "optimal" and obj(r) is not None and obj(q) is not None and not same(obj(r), obj(q), 1e-6): bad.append(f"{p} 種{sd}: {c} {obj(r)} / def {obj(q)}")
        if {st(r), st(q)} == {"optimal", "infeasible"}: bad.append(f"{p} {c} 種{sd}: 最適と実行不能の衝突")
print("# lcgdup の形 4 (整数列の UIP) の集計\n")
print("誤答: " + ("なし" if not bad else "; ".join(bad)) + "\n")

pairs = sorted({(p, sd) for (p, s_, c, sd) in R if s_ == "proof" and all((p, s_, a, sd) in R for a in A)})
print(f"## 本計測 (19 問 × 種 1・2、4T、300 秒、3 腕のそろった組 {len(pairs)})\n")
for a, b in (("c1_t4", "def_t4"), ("c4_t4", "def_t4"), ("c4_t4", "c1_t4")):
    g = gm([math.log((T(R[(p, 'proof', a, sd)]) + 10) / (T(R[(p, 'proof', b, sd)]) + 10)) for p, sd in pairs])
    pf = []
    for p, sd in pairs:
        x, y = R[(p, "proof", a, sd)], R[(p, "proof", b, sd)]
        tx, ty = topt(x), topt(y)
        if solved(x) and solved(y) and tx is not None and ty is not None: pf.append(math.log((T(x) - tx + 1) / (T(y) - ty + 1)))
    g2 = gm(pf)
    print(f"- {nm(a)} / {nm(b)}: 全体の秒 {g[0]:.3f} [{g[1]:.3f}, {g[2]:.3f}]、証明の秒 {g2[0]:.3f} [{g2[1]:.3f}, {g2[2]:.3f}] ({len(pf)} 組)")
print("- 解けた数: " + "、".join(f"{nm(a)} {sum(solved(R[(p, 'proof', a, sd)]) for p, sd in pairs)}" for a in A))
tot = {a: [0.0, 0, 0] for a in A}
rows = []
for p, sd in pairs:
    cells = []
    for a in A:
        r = R[(p, "proof", a, sd)]; t = topt(r); x = after(r, t if t is not None else 0.0); n, c, z = dup(r)
        tot[a][0] += x.get("lcgt_secs", 0.0); tot[a][1] += n[1]; tot[a][2] += n[2]
        cells.append((f"{T(r):.0f}{'' if solved(r) else '未'}", "-" if t is None else f"{T(r) - t:.0f}{'' if solved(r) else '+'}", f"{x.get('lcgt_secs', 0):.0f}",
                      f"{n[1]}/{n[2]}", f"{z[1] / z[0]:.1f}/{z[2] / z[0]:.1f}" if z[0] else "-", f"{z[3]}/{z[4] / z[3]:.0f}" if z[3] else "-"))
    rows.append(f"| {p} | {sd} | " + " | ".join(" / ".join(cc[i] for cc in cells) for i in range(5)) + f" | {cells[1][5]} |")
print(f"- t* の後の LCG のスレッドの秒の和: " + "、".join(f"{nm(a)} {tot[a][0]:.0f}" for a in A))
print(f"- 学び直しの和 (溜めにある、連続を含む / 整数だけ): " + "、".join(f"{nm(a)} {tot[a][1]} / {tot[a][2]}" for a in A) + "\n")
print("| 問題 | 種 | 秒 def / c1 / c4 (未 = 時間切れ) | 証明の秒 | t* の後の LCG の秒 | 学び直し (連続を含む/整数だけ) | 節の平均の長さ/LBD | c1 の打ち消しの節 (本/平均の長さ) |")
print("|---|---|---|---|---|---|---|---|")
print("\n".join(rows))
print("\n(学び直し・長さ・LBD は LCG のスレッドの全求解の和。証明の秒の + は時間切れ。)\n")

pp = sorted({p for (p, s_, c, sd) in R if s_ == "p58" and all((p, s_, a, sd) in R for a in A)})
if pp:
    print(f"## 見張り P58 (4T、種 1、60 秒、3 腕のそろった {len(pp)} 問)\n")
    print("- 解けた数: " + "、".join(f"{nm(a)} {sum(solved(R[(p, 'p58', a, 1)]) for p in pp)}" for a in A))
    for a in ("c1_t4", "c4_t4"):
        g3 = gm([math.log((T(R[(p, 'p58', a, 1)]) + 1) / (T(R[(p, 'p58', 'def_t4', 1)]) + 1)) for p in pp])
        sl = [(p, (T(R[(p, 'p58', a, 1)]) + 1) / (T(R[(p, 'p58', 'def_t4', 1)]) + 1)) for p in pp]
        fm = lambda p, x: f"{p} {x:.2f} ({T(R[(p, 'p58', 'def_t4', 1)]):.1f} → {T(R[(p, 'p58', a, 1)]):.1f} 秒)"
        print(f"- {nm(a)} / def: (秒 + 1) の幾何平均比 {g3[0]:.3f} [{g3[1]:.3f}, {g3[2]:.3f}]。1.25 倍を越えて遅い: " + (", ".join(fm(p, x) for p, x in sorted(sl, key=lambda z: -z[1]) if x > 1.25) or "なし")
              + "。0.8 倍未満: " + (", ".join(fm(p, x) for p, x in sorted(sl, key=lambda z: z[1]) if x < 0.8) or "なし"))
        one = [p for p in pp if solved(R[(p, "p58", "def_t4", 1)]) != solved(R[(p, "p58", a, 1)])]
        print(f"  - 片方だけ解けた: " + (", ".join(f"{p} ({'def' if solved(R[(p, 'p58', 'def_t4', 1)]) else nm(a)} だけ)" for p in one) or "なし"))
    if "neos-911970" in pp:
        print("- neos-911970 (種 1): " + " / ".join(f"{nm(a)} {T(R[('neos-911970', 'p58', a, 1)]):.1f}{'' if solved(R[('neos-911970', 'p58', a, 1)]) else '未'}" for a in A) + " 秒")
