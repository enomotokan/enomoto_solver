"""liorder2.py の出力を、案 (A) の線で集計する: python3 liorder2_sum.py <出力>…
選ぶ形 = probe の平均の非零が少ない方 (同じなら既定)。選ぶ形の秒は、選んだ腕の秒 (もう片方の基底を作る手間は basis の差で別に出す)"""
import json, math, re, sys
def val(r, m):
    R = r["R"]; i = -1 if m == "fin" else 2
    if len(R) < 4: return None
    return float(R[i]) if R[i] not in (None, "None") else None
def line(n, X):
    k = len(X)
    if not k: return
    g = math.exp(sum(math.log((b + 1) / (a + 1)) for a, b in X) / k); slow = sum(b >= 1.5 * a and b - a >= 2 for a, b in X); fast = sum(a >= 1.5 * b and a - b >= 2 for a, b in X)
    print(f"  {n}: {k} 問 和 {sum(a for a, _ in X):.0f} → {sum(b for _, b in X):.0f} 秒、秒+1 の比 {g:.3f}、遅い {slow}・速い {fast} → {'通る' if g <= 1.00 and slow <= fast else '落ちる'}")
for f in sys.argv[1:]:
    A, B, bad = [], [], []; print(f)
    for r in map(json.loads, open(f)):
        if "def" not in r: bad.append((r["p"], r["first"]["R"][:1])); continue
        m = r["mode"]; a, b = val(r["def"], m), val(r["0"], m)
        if a is None or b is None or r["def"]["R"][0] != "optimal" and r["0"]["R"][0] != "optimal": bad.append((r["p"], r["def"]["R"], r["0"]["R"])); continue
        z = [float(x[1]) if (x := re.search(r"mean nz=(\S+)", r[v].get("probe") or "")) else None for v in ("def", "0")]
        A.append((a, b)); pick = "0" if None not in z and z[1] < z[0] else "def"; B.append((a, b if pick == "0" else a))
        if abs(a - b) > 0.5 or None not in z and z[0] != z[1]: print(f"    {r['p']:32s} {a:7.2f} {b:7.2f}  nz {z} → {pick} {'' if (pick == '0') == (b < a) or abs(a - b) < 0.1 * max(a, b) + 0.2 else '外れ'} {r['def']['R'][0]} {r['0']['R'][0]}")
    line("順 0", A); line("選ぶ形", B); print("  使えない", bad)
