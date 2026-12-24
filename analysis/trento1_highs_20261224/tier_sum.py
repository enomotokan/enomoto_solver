"""res_tier.jsonl の集計: PYTHONDONTWRITEBYTECODE=1 python3 tier_sum.py [res_tier_bin.jsonl] 。org = 元の問題、gap = 罰金の列の大きい段を下限に固定。
良い / 悪い = 300 秒の目的値 (向きはそろえる) が最良値との相対差で 0.1% を超えて違う。t(→org) = gap の腕が org の 300 秒の値に届いた実時間。
失う時間 = gap が実行不能と分かるまでの秒 (分からなければ、gap の最初の解の時刻か 300 秒)。
LCG = ログの LCGBANK 行の LCG の秒 (1 回ごとの累計。再スタートで 0 に戻るので、戻る手前の値の和。木と根の LCG だけで、前処理の分は入らない) / 全体の実時間 と、出どころに LCG が付く暫定解の数 (ログは /home/user/gapnow_vb/tier/)。"""
import collections, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = Path("/home/user/gapnow_vb/tier"); F0 = sys.argv[1] if len(sys.argv) > 1 else "res_tier.jsonl"; SX = (re.findall(r"_s\d+", F0) or [""])[0]
def lcg(p, a):
    f = W / f"{p}_{a}{SX}.err"; t = f.read_text(errors="replace") if f.exists() else ""
    m = [(float(x), float(y)) for x, y in re.findall(r"LCG ([\d.]+)s of ([\d.]+)s \(", t)]; e = re.findall(r"^\[ *([\d.]+)\]", t, re.M)
    if not e: return None
    return sum(x for (x, y), z in zip(m, m[1:] + [(0.0, -1.0)]) if z[1] < y) / float(e[-1])  # 累計が戻る所 (再スタート・次の成分) の手前を足す
def main_inc(p, a, inc):
    """成分に分けて解く問題では、小さい成分の解も new incumbent に出る。解き 1 回の終わりの行で区切り、いちばん長い区間 (本体) の解だけを返す。(解の列, 区切りの数)"""
    f = W / f"{p}_{a}{SX}.err"
    if not f.exists(): return inc, 1
    S = [[0.0, 0.0, []]]
    for l in open(f, errors="replace"):
        m = re.match(r"\[ *([\d.]+)\] (.*)", l)
        if not m: continue
        w = float(m[1]); S[-1][1] = w; x = re.match(r"MIP: new incumbent (\S+) at node \d+ .*\[(.*)\]", m[2])
        if x: S[-1][2].append([w, float(x[1]), x[2]])
        if m[2].startswith("MIP: leaves with all integer columns fixed"): S.append([w, w, []])
    return max(S, key=lambda s: s[1] - s[0])[2], sum(s[1] - s[0] > 0.005 for s in S[:-1]) or 1
TY = {r["problem"]: r["r"] for r in map(json.loads, open(D / "scan.jsonl"))}
def typ(p): r = TY[p]; return "0-1" if r["at_cont"] + r["at_genint"] == 0 else "連続+一般整数" if r["at_cont"] and r["at_genint"] else "連続" if r["at_cont"] else "一般整数"
C = collections.Counter(); L = []
for r in map(json.loads, open(D / F0)):
    if r.get("error") or "gap" not in r: print("失敗", r["problem"], r.get("error")); C["失敗"] += 1; continue
    o, g, b = r["org"], r["gap"], r["best"]; zo, zg = o["objective"], g["objective"]
    for a in ("org", "gap"): r[a]["inc"], r[a]["seg"] = main_inc(r["problem"], a, r[a]["inc"])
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
        print(f"{r['problem']:25s}{r['set']:5s}{typ(r['problem'])} 区切り {o['seg']}/{g['seg']} 固定 {r['fixed']}/{r['at']} 段 {r['classes']} 差 {f(eo)}→{f(eg)} {o['status'][:7]}/{g['status'][:7]} 最初の解 {t1} t(→org) {hit} 失う {lost:.1f} LCG {f(lcg(r['problem'],'org'))}/{f(lcg(r['problem'],'gap'))} 解 {nl[0]}/{len(o['inc'])} {nl[1]}/{len(g['inc'])}")
print("\n", dict(C))
def med(v): v = sorted(v); return v[len(v) // 2] if v else None
for a in ("org", "gap"):
    v = [lcg(y[1]["problem"], a) for y in L if y[1][a]["status"] != "infeasible"]; v = [x for x in v if x is not None]
    n = [(sum("LCG" in i[2] for i in y[1][a]["inc"]), len(y[1][a]["inc"])) for y in L]
    print(f"LCG {a}: 問題 {len(v)} 割合の中央 {f(med(v))} 1% 未満 {sum(x < 0.01 for x in v)} 10% 以上 {sum(x >= 0.1 for x in v)} 解 {sum(x for x, _ in n)}/{sum(y for _, y in n)} (LCG の解がある問題 {sum(x > 0 for x, _ in n)})")
for t in ("連続", "一般整数", "連続+一般整数", "0-1"):
    x = [y for y in L if typ(y[1]["problem"]) == t]
    if x: print(t, len(x), dict(collections.Counter(y[0] for y in x)), "失う秒 (悪い・矛盾・gap だけ解なし)", [round(y[5], 1) for y in x if y[0][:2] in ("悪い", "矛盾", "ga")])
