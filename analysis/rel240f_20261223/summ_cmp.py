"""rel240f の既定 (def) を rel240d の腕と比べる集計 (HEAD5 12-24 の依頼): python analysis/rel240f_20261223/summ_cmp.py → 標準出力 (README の表の元)。
比べる対 (分子 / 分母、1 より小さければ分子が速い):
- (1) rel240f def / rel240d highs (HiGHS 1.16.1)、1T・4T。
- (2) rel240f def / rel240d def (rel240d の版 b50c32e2b の既定)、1T・4T。
- (4) 物差し: rel240f highs (shards_highs.json の 20 問を今の台で測り直し) / rel240d highs。同じソルバー・同じ版なので、1 からのずれが台と日の違いの大きさ。
集合は M 186 問と 240 問全部 (problems.json)。
- 読む行: rel240f は res_s*.jsonl (持ち主 res_sK と手伝い res_sK_tail) と res_highs.jsonl (物差し)。rel240d は analysis/rel240d_20261209/summ.py と同じ規則
  (res_s*.jsonl と res_retake_*.jsonl、取り直しの行を優先し、その中では crash でない行、その中では後の行)。
- 状態: highs の "Time limit reached" は時間切れ。killed・crash・not_solved は解けない回として上限 600 秒で数える (rel240d と同じ)。
- 計算 (rel240d と同じ): ずらし幾何平均の比 (秒 + 10 の相乗平均の比)、問題ごとの log の比の平均と 95% 区間 (1.96 × 標準誤差、種 1 つ)、
  解けた数、片方だけ解けた問題。台 (cpu 欄) が対の 2 つの回で同じ問題と違う問題に分けた比も出す (台はどちらも 4 コア 16 GB の 2.10GHz か 2.30GHz)。
- 食い違い: solu.json (rel240c) との不一致、対の相手 (rel240d の highs・def) の最適値との不一致、最適と実行不能の衝突。"""
import collections, glob, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
D0 = D.parent / "rel240d_20261209"
TL, SH = 600.0, 10.0


def load(pats):
    R = {}
    for f in pats:
        for g in sorted(glob.glob(str(f))):
            for l in open(g, encoding="utf-8"):
                if not l.strip(): continue
                r = json.loads(l); key = (r["problem"], r["cfg"], r["seed"])
                if key in R and R[key].get("retake") and not r.get("retake"): continue
                if key not in R or r.get("retake") or str(r["result"].get("status") or "").lower() != "crash":
                    R[key] = r
    return R


F = load([D / "res_s*.jsonl"])
FH = load([D / "res_highs.jsonl"])
R0 = load([D0 / "res_s*.jsonl", D0 / "res_retake_*.jsonl"])
PJ = json.loads((D / "problems.json").read_text())
SETS = [("M 186 問", set(PJ["M"])), ("240 問全部", set(PJ["all"]))]
SOLU = json.loads((D.parent / "rel240c_20261204" / "solu.json").read_text())


def st(r):
    s = str(r["result"].get("status") or "").lower()
    return "time_limit" if s == "time limit reached" else s
def solved(r): return st(r) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
def num(v): return v if isinstance(v, (int, float)) and math.isfinite(v) else None
def obj(r): return num(r["result"].get("objective"))
def same(a, b): return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
def desc(r): return f"{st(r)} {t(r):.1f}s"
def cpu(r): return "2.30" if "2.30GHz" in (r.get("cpu") or "") else "2.10" if "2.10GHz" in (r.get("cpu") or "") else (r.get("cpu") or "?")


def dates(R, cfgs):
    a = sorted(r.get("at") or "" for (p, c, s), r in R.items() if c in cfgs and r.get("at"))
    return f"{a[0]} 〜 {a[-1]}" if a else "?"


print(f"rel240f の行 {len(F)} {dict(sorted(collections.Counter(c for _, c, _ in F).items()))}、版 {dict(collections.Counter(r.get('ver') for r in F.values()))}")
print(f"  台 {dict(collections.Counter(cpu(r) for r in F.values()))}、日時 (UTC) {dates(F, {'def_t1', 'def_t4'})}")
print(f"rel240f の物差しの行 {len(FH)} {dict(sorted(collections.Counter(c for _, c, _ in FH).items()))}、版 {dict(collections.Counter(r.get('ver') for r in FH.values()))}、"
      f"台 {dict(collections.Counter(cpu(r) for r in FH.values()))}、日時 {dates(FH, {'highs_t1', 'highs_t4'})}")
for a in ("highs_t1", "highs_t4", "def_t1", "def_t4"):
    rs = [r for (p, c, s), r in R0.items() if c == a]
    print(f"rel240d {a}: {len(rs)} 行、版 {dict(collections.Counter(r.get('ver') for r in rs))}、台 {dict(collections.Counter(cpu(r) for r in rs))}、"
          f"日時 {dates(R0, {a})}")
miss = [(p, a) for p in sorted(PJ["all"]) for a in ("def_t1", "def_t4") if (p, a, 1) not in F]
print(f"rel240f の足りない回 {len(miss)}: {miss[:40]}")
odd = [(p, c, st(r), r.get("max_rss_mb")) for (p, c, s), r in sorted(F.items()) if st(r) in ("", "crash", "killed", "error", "not_solved")]
print(f"rel240f の crash・killed・not_solved {len(odd)} (解けない回として数える): {odd}")


def ratio(pairs):
    """pairs: [(分子の秒, 分母の秒)] → (ずらし幾何平均の比, log の比の平均の exp, 95% 区間の下, 上)"""
    n = len(pairs)
    if n == 0: return None
    la = sum(math.log(a + SH) for a, _ in pairs) / n; lb = sum(math.log(b + SH) for _, b in pairs) / n
    d = [math.log(a + SH) - math.log(b + SH) for a, b in pairs]
    m = sum(d) / n
    se = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1) / n) if n > 1 else float("nan")
    return math.exp(la - lb), math.exp(m - 1.96 * se), math.exp(m + 1.96 * se)


def fmt(x):
    return "—" if x is None else f"{x[0]:.3f} [{x[1]:.3f}, {x[2]:.3f}]"


def compare(name, A, a_cfg, B, b_cfg, probs, detail=True):
    P = [p for p in sorted(probs) if (p, a_cfg, 1) in A and (p, b_cfg, 1) in B]
    pr = [(t(A[(p, a_cfg, 1)]), t(B[(p, b_cfg, 1)])) for p in P]
    sa = sum(solved(A[(p, a_cfg, 1)]) for p in P); sb = sum(solved(B[(p, b_cfg, 1)]) for p in P)
    sameP = [p for p in P if cpu(A[(p, a_cfg, 1)]) == cpu(B[(p, b_cfg, 1)])]
    diffP = [p for p in P if p not in sameP]
    rs = ratio([(t(A[(p, a_cfg, 1)]), t(B[(p, b_cfg, 1)])) for p in sameP])
    rd = ratio([(t(A[(p, a_cfg, 1)]), t(B[(p, b_cfg, 1)])) for p in diffP])
    print(f"  {name}: {len(P)} 問、比 {fmt(ratio(pr))}、解けた数 {sa} 対 {sb}"
          f" | 台が同じ {len(sameP)} 問 {fmt(rs)} / 台が違う {len(diffP)} 問 {fmt(rd)}")
    if detail:
        oa = [p for p in P if solved(A[(p, a_cfg, 1)]) and not solved(B[(p, b_cfg, 1)])]
        ob = [p for p in P if solved(B[(p, b_cfg, 1)]) and not solved(A[(p, a_cfg, 1)])]
        print(f"    分子だけ解けた {len(oa)}: " + ", ".join(f"{p} ({t(A[(p, a_cfg, 1)]):.0f}s)" for p in oa))
        print(f"    分母だけ解けた {len(ob)}: " + ", ".join(f"{p} ({t(B[(p, b_cfg, 1)]):.0f}s)" for p in ob))
    return ratio(pr), sa, sb, len(P)


SUMMARY = []
for title, bk in (("(1) rel240f def / rel240d highs (HiGHS 1.16.1)", "highs"), ("(2) rel240f def / rel240d def (b50c32e2b)", "def")):
    print(f"\n== {title}")
    for th in ("t1", "t4"):
        for sname, S in SETS:
            x = compare(f"{th} {sname}", F, f"def_{th}", R0, f"{bk}_{th}", S, detail=(sname == "240 問全部"))
            SUMMARY.append((title, th, sname) + x)

print("\n== (4) 物差し: rel240f highs (今の台で測り直し) / rel240d highs")
YARD = {}
for th in ("t1", "t4"):
    P = sorted(p for (p, c, s) in FH if c == f"highs_{th}")
    x = compare(f"{th} {len(P)} 問", FH, f"highs_{th}", R0, f"highs_{th}", set(P))
    YARD[th] = x
    for p in P:
        a, b = FH[(p, f"highs_{th}", 1)], R0[(p, f"highs_{th}", 1)]
        print(f"      {p:24s} 今 {desc(a):22s} ({cpu(a)}) 前 {desc(b):22s} ({cpu(b)}) 比 {(t(a) + SH) / (t(b) + SH):.3f}")

bad = []
for (p, c, s), r in sorted(F.items()):
    sol = SOLU.get(p); o = obj(r)
    if not sol: continue
    if sol["kind"] == "inf" and (st(r) == "optimal" or o is not None): bad.append(f"{p} {c}: 既知は実行不能なのに {st(r)} {o}")
    if sol["kind"] == "opt" and st(r) == "infeasible": bad.append(f"{p} {c}: 既知の最適値 {sol['value']} があるのに実行不能")
    if sol["kind"] == "opt" and st(r) == "optimal" and o is not None and not same(o, sol["value"]): bad.append(f"{p} {c}: 最適値 {o} が既知の {sol['value']} と違う")
    if sol["kind"] in ("opt", "best") and o is not None and sol["value"] is not None and o < sol["value"] - 1e-6 * max(1.0, abs(sol["value"])):
        bad.append(f"{p} {c}: 解 {o} が既知の値 {sol['value']} より良い (MIPLIB は最小化)")
for th in ("t1", "t4"):
    for bk in ("highs", "def"):
        for p in sorted(PJ["all"]):
            a, b = F.get((p, f"def_{th}", 1)), R0.get((p, f"{bk}_{th}", 1))
            if not a or not b: continue
            if st(a) == "optimal" and st(b) == "optimal" and obj(a) is not None and obj(b) is not None and not same(obj(a), obj(b)):
                bad.append(f"{p} {th}: rel240f def の最適値 {obj(a)} 対 rel240d {bk} {obj(b)}")
            if {st(a), st(b)} == {"optimal", "infeasible"}: bad.append(f"{p} {th}: 最適と実行不能 (rel240f def {st(a)}、rel240d {bk} {st(b)})")
print(f"\n== (3) 食い違い (誤答) {len(bad)} 件")
for x in bad: print("  ", x)

print("\n== まとめ (比は分子 / 分母、1 より小さければ rel240f の既定が速い。[ ] は 95% 区間)")
for title, th, sname, r, sa, sb, n in SUMMARY:
    print(f"  {title} {th} {sname}: {fmt(r)}、解けた数 {sa} 対 {sb} ({n} 問)")
for th, (r, sa, sb, n) in YARD.items():
    print(f"  (4) 物差し highs {th}: {fmt(r)} ({n} 問、解けた数 {sa} 対 {sb})")
