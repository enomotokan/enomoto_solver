"""配分の物差しの k (LCGTHREAD=efizok) の計測の集計: python analysis/lcgdup_20261208/summ_k.py [res_k.jsonl] → 標準出力 (Markdown)。summ_c5b.py の写しで、
腕を c5 (LCGCONT=5) と c5k (同じに LCGTHREAD=efizok) にし、比べる元を c5 にした。LCGTHREAD の行から LCG の秒の和と最後の p_lcg を足した。
- 腕 def (既定 = 形 4)・c5 (LCGCONT=5、12 節で直した形)。どの腕にも診断 LCGDUP。
- 本計測 (19 問 × 種 1〜3、4T、300 秒): ずらし 10 秒の幾何平均比 (c5 / def)、証明の秒 (T − t*、ずらし 1 秒) の比、解けた数。
  1 回ごと: 秒、t*、証明の秒、t* の後の LCG の秒 (空回りの見積り)、LCG のスレッドの学び直し (溜めにある、連続を含む / 整数だけ)、
  学んだ節の平均の長さ・LBD、c5 の縮約で除いた変更の割合 (プロセス全体の累計の最後の値)。
- 見張り (P58、種 1〜3、60 秒): 2 腕の解けた数、(秒 + 1) の幾何平均比 (種ごとと 3 種の合わせ)、1.25 倍を越えて遅い回。neos-911970 の秒。
- 誤答: 既知の値・def との不一致。
関数 (t*・LCGPROOF の行の秒) は summ_ab.py と同じ。"""
import json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res_k.jsonl"):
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
def rmf(r):
    """c5 の縮約: 最後の LCGDUP の行の rm (縮約した組、前の変更、除いた変更) から、除いた割合"""
    v = None
    for x in (r["result"].get("lcg") or {}).get("dup") or []:
        m = re.search(r'"rm": (\[.*?\])', x)
        if m: v = json.loads(m.group(1))
    return f"{100 * v[2] / v[1]:.0f}%" if v and v[1] else "-"
def gm(xs):
    if not xs: return float("nan"), float("nan"), float("nan")
    m = sum(xs) / len(xs); se = (sum((x - m) ** 2 for x in xs) / max(1, len(xs) - 1) / len(xs)) ** 0.5
    return math.exp(m), math.exp(m - 2.0 * se), math.exp(m + 2.0 * se)

A = ["c5_t4", "c5k_t4"]
CMP = (("c5k_t4", "c5_t4"),)
nm = lambda a: a[:-3]
bad = []
for (p, s_, c, sd), r in R.items():
    so = SOLU.get(p, {})
    if st(r) == "optimal" and so.get("kind") == "opt" and obj(r) is not None and not same(obj(r), so["value"], 1e-6): bad.append(f"{p} {c} 種{sd}: {obj(r)} ≠ 既知 {so['value']}")
    if st(r) == "infeasible" and so.get("kind") == "opt": bad.append(f"{p} {c} 種{sd}: 実行不能と言ったが既知の値 {so['value']}")
    if c != "c5_t4" and (p, s_, "c5_t4", sd) in R:
        q = R[(p, s_, "c5_t4", sd)]
        if st(r) == "optimal" and st(q) == "optimal" and obj(r) is not None and obj(q) is not None and not same(obj(r), obj(q), 1e-6): bad.append(f"{p} 種{sd}: {c} {obj(r)} / c5 {obj(q)}")
        if {st(r), st(q)} == {"optimal", "infeasible"}: bad.append(f"{p} {c} 種{sd}: 最適と実行不能の衝突")
print("# lcgdup の配分の物差しの k (衝突だけを数える) の集計 (c5k / c5)\n")
print("誤答: " + ("なし" if not bad else "; ".join(bad)) + "\n")

pairs = sorted({(p, sd) for (p, s_, c, sd) in R if s_ == "proof" and all((p, s_, a, sd) in R for a in A)})
print(f"## 本計測 (5 問 × 種 1〜2、4T、300 秒、2 腕のそろった組 {len(pairs)})\n")
for a, b in CMP:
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
                      f"{n[1]}/{n[2]}", f"{z[1] / z[0]:.1f}/{z[2] / z[0]:.1f}" if z[0] else "-", rmf(r)))
    rows.append(f"| {p} | {sd} | " + " | ".join(" / ".join(cc[i] for cc in cells) for i in range(5)) + f" | {cells[-1][5]} |")
print(f"- t* の後の LCG のスレッドの秒の和: " + "、".join(f"{nm(a)} {tot[a][0]:.0f}" for a in A))
print(f"- 学び直しの和 (溜めにある、連続を含む / 整数だけ): " + "、".join(f"{nm(a)} {tot[a][1]} / {tot[a][2]}" for a in A) + "\n")
print("| 問題 | 種 | 秒 c5 / c5k (未 = 時間切れ) | 証明の秒 | t* の後の LCG の秒 | 学び直し (連続を含む/整数だけ) | 節の平均の長さ/LBD | c5k の縮約で除いた割合 |")
print("|---|---|---|---|---|---|---|---|")
print("\n".join(rows))
print("\n(学び直し・長さ・LBD は LCG のスレッドの全求解の和。証明の秒の + は時間切れ。)\n")

pp = sorted({(p, sd) for (p, s_, c, sd) in R if s_ == "p58" and all((p, s_, a, sd) in R for a in A)})
if pp:
    sds = sorted({sd for p, sd in pp})
    print(f"## 見張り P58 (4T、種 {sds}、60 秒、2 腕のそろった {len(pp)} 回)\n")
    print("- 解けた数 (全部の種の和): " + "、".join(f"{nm(a)} {sum(solved(R[(p, 'p58', a, sd)]) for p, sd in pp)}" for a in A))
    ratio = lambda a, b, p, sd: (T(R[(p, 'p58', a, sd)]) + 1) / (T(R[(p, 'p58', b, sd)]) + 1)
    for a, b in CMP:
        g3 = gm([math.log(ratio(a, b, p, sd)) for p, sd in pp])
        per = "、".join(f"種 {s} {gm([math.log(ratio(a, b, p, sd)) for p, sd in pp if sd == s])[0]:.3f}" for s in sds)
        # 問題ごとに種の幾何平均をとって、1.25 倍を越えて遅い・0.8 倍未満の問題
        probs = sorted({p for p, sd in pp})
        pr = {p: math.exp(sum(math.log(ratio(a, b, p, sd)) for q, sd in pp if q == p) / sum(1 for q, sd in pp if q == p)) for p in probs}
        print(f"- {nm(a)} / {nm(b)}: (秒 + 1) の幾何平均比 {g3[0]:.3f} [{g3[1]:.3f}, {g3[2]:.3f}] ({per})。問題ごと (種の幾何平均) に 1.25 倍を越えて遅い: "
              + (", ".join(f"{p} {x:.2f}" for p, x in sorted(pr.items(), key=lambda z: -z[1]) if x > 1.25) or "なし")
              + "。0.8 倍未満: " + (", ".join(f"{p} {x:.2f}" for p, x in sorted(pr.items(), key=lambda z: z[1]) if x < 0.8) or "なし"))
        one = [(p, sd) for p, sd in pp if solved(R[(p, "p58", b, sd)]) != solved(R[(p, "p58", a, sd)])]
        print(f"  - 片方だけ解けた: " + (", ".join(f"{p} 種{sd} ({nm(b) if solved(R[(p, 'p58', b, sd)]) else nm(a)} だけ)" for p, sd in one) or "なし"))
    for sd in sds:
        if ("neos-911970", sd) in pp:
            print(f"- neos-911970 (種 {sd}): " + " / ".join(f"{nm(a)} {T(R[('neos-911970', 'p58', a, sd)]):.1f}{'' if solved(R[('neos-911970', 'p58', a, sd)]) else '未'}" for a in A) + " 秒")

def lt(r):
    """LCGTHREAD の行 (求解ごと) の lcg_secs の和と、最後の行の p_lcg・p_tree"""
    secs, pl, pt = 0.0, None, None
    for x in (r["result"].get("lcg") or {}).get("lines") or []:
        if x.startswith("LCGTHREAD: "):
            d = json.loads(x[len("LCGTHREAD: "):]); secs += d.get("lcg_secs", 0.0); pl, pt = d.get("p_lcg"), d.get("p_tree")
    return secs, pl, pt
print("\n## LCG のスレッドの秒の和と配分の物差し (本計測、c5 / c5k)\n")
print("| 問題 | 種 | LCG の秒 | 最後の p_lcg | 最後の p_tree |")
print("|---|---|---|---|---|")
f = lambda v: "-" if v is None else f"{v:.0f}"
for p, sd in pairs:
    a, b = lt(R[(p, "proof", "c5_t4", sd)]), lt(R[(p, "proof", "c5k_t4", sd)])
    print(f"| {p} | {sd} | {a[0]:.0f} / {b[0]:.0f} | {f(a[1])} / {f(b[1])} | {f(a[2])} / {f(b[2])} |")
