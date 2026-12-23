"""v031cmp の集計 (analysis/v031cmp_20261221/summ.py の写しに、乱数で選んだ 60 問の組 (分担 rand_*) と MIPLIB の正解の一覧を足したもの)。
リポジトリの根から: python3 analysis/v031cmp_20261223/summ.py
- res_*.jsonl を読み、組 (P58・coll2017) × スレッドごとに tip/v031 を出す (1 より小さければ今の先端が速い):
  - 解けた数 (最適・実行不能の確定)。
  - (秒+10) 幾何平均の比と 95% 区間 (問題ごとの log の比の平均 ± 1.96 × 標準誤差。coll2017 の summ.py と同じ)。
    解けない回は上限の秒。2 腕の台 (cpu 欄) が違う組は外して数を出す。
  - 大きく変わった問題 ((秒+10) の比が 1.5 倍を超える、または片方だけ解けた)。
- 食い違い (最優先): 2 腕とも最適で目的値が相対 1e-6 を超えて違う、最適と実行不能、MIPLIB の正解の値 (coll2017 の solu.json) と違う最適値、
  正解があるのに実行不能、実行不能が既知なのに解を返した。
- 異常: crash・killed・fetch_error、上限 + 30 秒を超えた回、warn (WARNING・panic の行) のある回。"""
import glob, json, math
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[1]
SH = 10
# 正解の値: MIPLIB の solu の v31 (scripts/miplib2017-v31.solu) の =opt=・=inf= を先に使い、v31 で =opt=・=inf= でない問題だけ v38
# (coll2017 の raw の写し) の =opt=・=inf= を使う (HEAD5 の判断 2026-12-23。v38 の binkar10_1 の 6741.38 は許容の内の違反で目的値が下がった解で、
# 解のページの Exact の欄は 6742.2。v31 と v38 がどちらも =opt= で値の違う問題は README の「見かけの食い違い」)
def _solu(path):
    out = {}
    for l in path.read_text().splitlines():
        a = l.split()
        if len(a) >= 2:
            if a[0] == "=opt=" and len(a) > 2: out[a[1]] = {"kind": "opt", "value": float(a[2])}
            elif a[0] == "=inf=": out[a[1]] = {"kind": "inf"}
    return out
SOLU = _solu(ROOT / "scripts/miplib2017-v31.solu")
for k, v in _solu(ROOT / "analysis/coll2017_20261219/raw/miplib2017-v38.solu").items():
    SOLU.setdefault(k, v)
R = {}
for f in sorted(glob.glob(str(D / "res_*.jsonl"))):
    for l in open(f, encoding="utf-8"):
        if not l.strip(): continue
        r = json.loads(l)
        sh = r["shard"]
        key = (sh.rsplit("_", 1)[0] if sh.startswith("p58") else ("rand" if sh.startswith("rand") else "coll"), r["problem"], r["threads"], r["arm"])
        if key not in R or str(r["result"].get("status")).lower() not in ("crash", "fetch_error"):
            R[key] = r


def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or r["tl"], r["tl"]) if solved(r) else r["tl"]
def num(v): return v if isinstance(v, (int, float)) and math.isfinite(v) else None
def obj(r): return num(r["result"].get("objective"))
def same(a, b): return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


bad, odd = [], []
for (g, p, th, arm), r in sorted(R.items()):
    tag = f"{p} {th}T {arm}"
    if st(r) in ("crash", "killed", "fetch_error"): odd.append(f"{tag}: {st(r)}")
    if (r["result"].get("time") or 0) > r["tl"] + 30: odd.append(f"{tag}: {r['result'].get('time'):.0f} 秒 (上限 + 30 を超えた)")
    if r["result"].get("warn"): odd.append(f"{tag}: warn {r['result']['warn'][:2]}")
    sol = SOLU.get(p)
    if sol:
        o = obj(r)
        if sol.get("kind") == "inf" and (st(r) in ("optimal", "feasible") or o is not None): bad.append(f"{tag}: 既知は実行不能なのに {st(r)} {o}")
        if sol.get("kind") == "opt" and st(r) == "infeasible": bad.append(f"{tag}: 既知の最適値 {sol['value']} があるのに実行不能")
        if sol.get("kind") == "opt" and st(r) == "optimal" and o is not None and not same(o, sol["value"]): bad.append(f"{tag}: 最適値 {o} が既知の {sol['value']} と違う")
for (g, p, th, arm), a in sorted(R.items()):
    if arm != "v031" or (g, p, th, "tip") not in R: continue
    b = R[(g, p, th, "tip")]
    if st(a) == "optimal" and st(b) == "optimal" and obj(a) is not None and obj(b) is not None and not same(obj(a), obj(b)):
        bad.append(f"{p} {th}T: 最適値が違う (v031 {obj(a)}、tip {obj(b)})")
    if {st(a), st(b)} == {"optimal", "infeasible"}: bad.append(f"{p} {th}T: 最適と実行不能 (v031 {st(a)}、tip {st(b)})")
print(f"行 {len(R)}")
print(f"\n== 食い違い {len(bad)} 件"); [print("  " + x) for x in bad]
print(f"\n== 異常 {len(odd)} 件"); [print("  " + x) for x in odd]
print("\n| 組 | T | 組の数 | 解けた数 v031 → tip | (秒+10) 幾何平均の比 tip/v031 | 95% 区間 | 台違いで外した |")
print("|---|---|---|---|---|---|---|")
detail = []
for g in ("p58_t1", "p58_t4", "coll", "rand"):
    for th in (1, 4):
        ps = sorted({p for (gg, p, tt, _) in R if gg == g and tt == th})
        prs, drop = [], 0
        for p in ps:
            a, b = R.get((g, p, th, "v031")), R.get((g, p, th, "tip"))
            if not a or not b: continue
            if a.get("cpu") != b.get("cpu"): drop += 1; continue
            prs.append(p)
        if not prs: continue
        lr = {p: math.log((t(R[(g, p, th, "tip")]) + SH) / (t(R[(g, p, th, "v031")]) + SH)) for p in prs}
        v = list(lr.values()); m = sum(v) / len(v)
        se = (sum((x - m) ** 2 for x in v) / (len(v) - 1)) ** 0.5 / len(v) ** 0.5 if len(v) > 1 else float("nan")
        sa = sum(solved(R[(g, p, th, "v031")]) for p in prs); sb = sum(solved(R[(g, p, th, "tip")]) for p in prs)
        name = "P58" if g.startswith("p58") else ("乱数 60 問" if g == "rand" else "苦手な組 (B)")
        print(f"| {name} | {th} | {len(prs)} | {sa} → {sb} | {math.exp(m):.3f} | [{math.exp(m - 1.96 * se):.3f}, {math.exp(m + 1.96 * se):.3f}] | {drop} |")
        for p in sorted(prs, key=lambda p: lr[p]):
            a, b = R[(g, p, th, "v031")], R[(g, p, th, "tip")]
            if abs(lr[p]) > math.log(1.5) or solved(a) != solved(b):
                detail.append(f"  {name} {th}T {p}: v031 {st(a)} {t(a):.1f} 秒 → tip {st(b)} {t(b):.1f} 秒 (比 {math.exp(lr[p]):.2f})")
print(f"\n== 大きく変わった問題 ((秒+10) の比が 1.5 倍を超える、または片方だけ解けた) {len(detail)} 件")
[print(x) for x in detail]
