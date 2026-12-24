"""LU の分解し直しの理由別の回数・秒と、同じ中身の基底を前に分解していた割合 (luwhy.patch の版のログ)。
python3 analysis/memlp_20261224/lu_ana.py res_luw_p58.jsonl [問題ごとに出す割合の下限 % = 0.5]
fac:<理由>:<前との関係>[:prev]: new 初めての中身 / last 直前の分解と同じ / le64 64 回以内 / older それより前。:prev は前の分解の順を手がかりに使う分解。"""
import collections, gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "dynparam_20261223/logs"
mn = float(sys.argv[2]) if len(sys.argv) > 2 else 0.5
N, S, T, per = collections.Counter(), collections.Counter(), 0.0, []
for r in map(json.loads, open(D / sys.argv[1])):
    p, t = r["problem"], r["result"].get("time") or 0
    s = gzip.open(L / f"{r['tag']}_{p}_s{r['seed']}_ours.log.gz", "rt", errors="replace").read()
    x = {m[1]: (int(m[2]), float(m[3]) / 1e3) for m in re.finditer(r"^LUWHY (\S+) (\d+) ([\d.]+)$", s, re.M)}  # 累計なので後の行が勝つ
    T += t; same = 0.0
    for k, (n, sec) in x.items():
        N[k] += n; S[k] += sec
        if k.startswith("fac:") and k.split(":")[2] != "new": same += sec
    if t: per.append((100 * same / t, 100 * x.get("clone", (0, 0))[1] / t, 100 * x.get("check", (0, 0))[1] / t, p, t))
print(f"時間の和 {T:.0f} 秒")
W = collections.defaultdict(lambda: [0, 0.0, 0, 0.0])
for k in N:
    if k.startswith("fac:"):
        q = k.split(":"); w = W[q[1]]; w[0] += N[k]; w[1] += S[k]
        if q[2] != "new": w[2] += N[k]; w[3] += S[k]
print("理由 | 回数 | 時間の割合 | うち同じ中身: 回数の割合 | 時間の割合")
for k, w in sorted(W.items(), key=lambda e: -e[1][1]): print(f"{k:15} {w[0]:8} {100*w[1]/T:6.2f}% {100*w[2]/w[0]:5.0f}% {100*w[3]/T:6.2f}%")
print("合計", f"{100*sum(w[1] for w in W.values())/T:.2f}% うち同じ中身 {100*sum(w[3] for w in W.values())/T:.2f}%")
for k in ("clone", "check"): print(k, N[k], f"{100*S[k]/T:.2f}%")
if per: print("問題ごとの単純平均: 同じ中身", f"{sum(x[0] for x in per)/len(per):.2f}% 複製 {sum(x[1] for x in per)/len(per):.2f}% 照合 {sum(x[2] for x in per)/len(per):.2f}%")
for x in sorted(per, reverse=True):
    if x[0] + x[1] >= mn: print(f"  {x[3]:22} 同じ中身 {x[0]:.2f}% 複製 {x[1]:.2f}% 照合 {x[2]:.2f}% ({x[4]:.1f} 秒)")
