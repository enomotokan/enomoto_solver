"""rootdrop.jsonl をまとめる: 再スタート後の根の下界 (最後の b) が前の根の最後の b より低い組。python3 sum_rootdrop.py rootdrop.jsonl
目的のずれ (前処理の定数) や打ち切り値が絡むと a (根の LP の値) も動くので a0・a1 も並べる。gap 比 = (b0-b1)/(b0-a0)。"""
import json, sys
n = p = t = 0; D = []; up = eq = 0
for l in open(sys.argv[1]):
    x = json.loads(l); n += 1; p += bool(x["pairs"]); q = x["log"].split("/")[-1][:-7]
    for y in x["pairs"]:
        t += 1; d = (y["b1"] - y["b0"]) / max(1, abs(y["b0"])); g = y["b0"] - y["a0"]
        if d < -1e-6: D.append((q, y["k"], y["a0"], y["b0"], y["a1"], y["b1"], d, (y["b0"] - y["b1"]) / g if g > 1e-9 else float("nan")))
        elif d > 1e-6: up += 1
        else: eq += 1
print(f"ログ {n}、再スタートの前後の組があるログ {p}、組 {t}: 上がった {up}、同じ {eq}、下がった {len(D)} ({len({d[0] for d in D})} 問)")
for d in sorted(D, key=lambda d: -d[7] if d[7] == d[7] else 1): print(*[f"{v:.6g}" if isinstance(v, float) else v for v in d])
