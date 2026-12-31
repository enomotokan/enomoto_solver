"""12.6 節 5. の集計: 試作が「既定の終わりの下界」を超えた秒: python3 utmove.py ut_a2.jsonl  (下界の推移 `lbs` は進みの行・木の始め・当たりの行の時刻で取ったもの。整数の切り上げは入らない)"""
import json, sys
R = {(r["problem"], r["seed"], r["arm"]): r for r in map(json.loads, open(sys.argv[1]))}; k = 0
for (n, s, a), r in sorted(R.items()):
    if a != "1" or not R[n, s, "off"]["lbs"]: continue
    d = R[n, s, "off"]; t, v = d["lbs"][-1]; m = next((x[0] for x in r["lbs"] if x[1] > v + 1e-4 * max(1e-2, abs(v))), None); k += m is not None
    print(f"{n} {s} | 既定が終わりの下界 {v:.7g} に着いた秒 {t} | 試作が超えた秒 {'-' if m is None else m}")
print("超えた組", k)
