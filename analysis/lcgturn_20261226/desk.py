"""def.jsonl の集計: LCG が閉じた走と、閉じなかった走。python3 desk.py [入力]
S = LCG の使った秒の合計、el = 最後の番の時刻 (どちらも手間の時計)。割合 r を必ず残す形なら、閉じるのは遅くとも S/r 秒ごろ (LCG の仕事が同じなら)"""
import json, sys
from pathlib import Path
D = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("def.jsonl")): d = json.loads(l); D[d["p"], d["seed"]] = d
print(len(D), "本")
C, N = [], []
for d in D.values():
    T = d["turns"]; c = d["lcg_closed"] and d["status"] in ("optimal", "infeasible") and T and T[-1]["hit"] and isinstance(d["lcg_closed"], list) or (d["lcg_closed"] is True and T and T[-1]["hit"] and d["status"] in ("optimal", "infeasible"))
    (C if c else N).append(d)
print("\n## 最後の番が LCG の閉じ")
for d in sorted(C, key=lambda d: (d["p"], d["seed"])):
    T = d["turns"]; e = T[-1]; prev = T[-2]["at"] if len(T) > 1 else 0; print(f"{d['p']:26s} {d['seed']} 全体 {d['secs']:6.1f} 番 {len(T):3d} 閉じ {e['at']:6.1f} S {e['S']:6.2f} S/el {e['S'] / max(.05, e['at']):.2f} 最後の番 {e['used']:.2f} 前の番から {e['at'] - e['used'] - prev:6.1f} 木の始め {d['tree0']}")
print("\n## 閉じない (木に 5 秒以上いた走): LCG の割合")
W = []
for d in N:
    T = d["turns"]; t0 = d["tree0"]
    if d["secs"] is None or t0 is None or d["secs"] - t0 < 5: continue
    S = T[-1]["S"] if T else 0; W.append((d["p"], d["seed"], d["status"], d["secs"], len(T), S, S / d["secs"], sum(t["pl"] > 0 for t in T if "pl" in t)))
for w in sorted(W): print("%-26s %s %-10s %6.1f 番 %3d S %6.2f 割合 %.3f 成果のある番 %d" % w)
print(len(C), "本が LCG の閉じ、", len(W), "本が閉じない (木 5 秒以上)、うち時間切れ", sum(w[2] == "time_limit" for w in W), "割合 0.05 未満", sum(w[6] < .05 for w in W), "0.2 以上", sum(w[6] >= .2 for w in W))
