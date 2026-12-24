"""res_tier.jsonl の集計: PYTHONDONTWRITEBYTECODE=1 python3 tier_sum.py [res_tier_bin.jsonl] 。org = 元の問題、gap = 罰金の列の大きい段を下限に固定。
良い / 悪い = 300 秒の目的値 (向きはそろえる) が最良値との相対差で 0.1% を超えて違う。t(→org) = gap の腕が org の 300 秒の値に届いた実時間。
失う時間 = gap が実行不能と分かるまでの秒 (分からなければ、gap の最初の解の時刻か 300 秒)。
LCG = ログの最後の LCGBANK 行の「LCG の秒 / 全体の秒」と、出どころに LCG が付く暫定解の数 (ログは /home/user/gapnow_vb/tier/)。"""
import collections, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = Path("/home/user/gapnow_vb/tier")
def lcg(p, a):
    f = W / f"{p}_{a}.err"; t = f.read_text(errors="replace") if f.exists() else ""
    m = re.findall(r"LCG (\S+)s of (\S+)s \(", t); s = float(m[-1][0]) / max(float(m[-1][1]), 1e-9) if m else None
    return s
def vals(r, a):  # 元の向きでの列、最初の解・最後の値
    return [x for x in r[a]["inc"]]
C = collections.Counter(); L = []
for r in map(json.loads, open(D / (sys.argv[1] if len(sys.argv) > 1 else "res_tier.jsonl"))):
    if r.get("error") or "gap" not in r: print("失敗", r["problem"], r.get("error")); C["失敗"] += 1; continue
    o, g, b = r["org"], r["gap"], r["best"]; zo, zg = o["objective"], g["objective"]
    # 最小化か最大化か: 最良値より良い側には行かない
    k = 1 if all(z is None or z >= b - 1e-6 * max(1, abs(b)) for z in (zo, zg)) else -1
    e = lambda z: None if z is None else max(0.0, k * (z - b)) / max(1, abs(b), abs(z)); eo, eg = e(zo), e(zg)
    if g["status"] == "infeasible": c = "矛盾 (実行不能)"
    elif eg is None: c = "両方解なし" if eo is None else "gap だけ解なし"
    elif eo is None: c = "良い (org は解なし)"
    else: c = "良い" if eg < eo - 1e-3 else "悪い" if eg > eo + 1e-3 else "同じ"
    C[c] += 1; hit = None
    if zo is not None:
        off = (zg - g["inc"][-1][1]) if g["inc"] and zg is not None else 0.0  # 定数項のずれ
        hit = next((t for t, z, _ in g["inc"] if k * (z + off - zo) <= 1e-6 * max(1, abs(zo))), None)
    lost = g["time"] if g["status"] == "infeasible" else (g["inc"][0][0] if g["inc"] else 300.0)
    L.append((c, r, eo, eg, hit, lost))
f = lambda x: "-" if x is None else f"{x:.2%}"
for c in sorted(C):
    print(f"\n■ {c}: {C[c]}")
    for c2, r, eo, eg, hit, lost in sorted((x for x in L if x[0] == c), key=lambda x: -((x[2] or 0) - (x[3] or 0))):
        o, g = r["org"], r["gap"]; nl = [sum("LCG" in i[2] for i in r[a]["inc"]) for a in ("org", "gap")]
        t1 = [r[a]["inc"][0][0] if r[a]["inc"] else None for a in ("org", "gap")]
        print(f"{r['problem']:25s}{r['set']:5s}固定 {r['fixed']}/{r['at']} 段 {r['classes']} 差 {f(eo)}→{f(eg)} {o['status'][:7]}/{g['status'][:7]} 最初の解 {t1} t(→org) {hit} 失う {lost:.1f} LCG {f(lcg(r['problem'],'org'))}/{f(lcg(r['problem'],'gap'))} 解 {nl[0]}/{len(o['inc'])} {nl[1]}/{len(g['inc'])}")
print("\n", dict(C))
