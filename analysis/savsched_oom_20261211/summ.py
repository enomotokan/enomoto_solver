"""LCGOBJSTEP の比べのまとめ: python analysis/savsched_oom_20261211/summ.py [res_*.jsonl ...] (既定は 3 つ全部)。
組 (問題, スレッド, 種) ごとに腕の組 (def と os (LCGOBJSTEP=1)、def と ol (LCGOBJSTEP=ol)、os と ol) を比べる。両方 optimal なら時間の比 (os / def)、時間切れなら目的値と下界。
crash・最適値の食い違いは別に出す。"""
import json, sys, math
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
files = sys.argv[1:] or [str(D / f) for f in ("res_sav.jsonl", "res_proof.jsonl", "res_p58.jsonl")]
for f in files:
    rows = [json.loads(l) for l in open(f) if l.strip()]
    by = defaultdict(dict)
    for r in rows:
        by[(r["problem"], r["threads"], r["seed"])][r["tag"]] = r
    print(f"## {Path(f).name} ({len(rows)} 回)")
    for B, A in (("def", "os"), ("def", "ol"), ("os", "ol")):
     if not any(B in a and A in a for a in by.values()):
        continue
     print(f" ### {A} / {B}")
     for th in (1, 4):
         ratios, wins, losses, sol = [], [], [], [0, 0, 0]
         for (p, t, s), a in sorted(by.items()):
             if t != th or B not in a or A not in a:
                 continue
             d, o = a[B]["result"], a[A]["result"]
             ds, os_ = d.get("status"), o.get("status")
             if ds == "crash" or os_ == "crash":
                 print(f"  crash: {p} t{t} s{s} {B} {ds} hwm {a[B].get('hwm_mb')} / {A} {os_} hwm {a[A].get('hwm_mb')}")
             if ds == "optimal" and os_ == "optimal":
                 if abs(d["objective"] - o["objective"]) > 1e-6 * max(1, abs(d["objective"])):
                     print(f"  最適値の食い違い: {p} t{t} s{s} {d['objective']} / {o['objective']}")
                 td, to = max(d["time"], 1.0), max(o["time"], 1.0)  # 1 秒未満は 1 秒に (比の揺れを抑える)
                 ratios.append(math.log(to / td))
                 if to < td / 1.1: wins.append(f"{p}:s{s} {d['time']:.1f}→{o['time']:.1f}")
                 if to > td * 1.1: losses.append(f"{p}:s{s} {d['time']:.1f}→{o['time']:.1f}")
             elif ds == "optimal" or os_ == "optimal":
                 (wins if os_ == "optimal" else losses).append(f"{p}:s{s} {ds}→{os_}")
             else:
                 do, oo = d.get("objective"), o.get("objective")
                 if do is not None and oo is not None:
                     sense = 1  # 最小化 (MIPLIB はすべて最小化で読み込む)
                     sol[0 if oo < do - 1e-9 * max(1, abs(do)) else 1 if oo > do + 1e-9 * max(1, abs(do)) else 2] += 1
         g = math.exp(sum(ratios) / len(ratios)) if ratios else float("nan")
         print(f"  {th}T: 両方 optimal {len(ratios)} 組、時間の幾何平均の比 ({A}/{B}) {g:.3f}")
         print(f"    {A} が 1.1 倍以上速い/解けた {len(wins)}: {wins}")
         print(f"    {A} が 1.1 倍以上遅い/解けない {len(losses)}: {losses}")
         print(f"    両方時間切れの暫定解: {A} が良い {sol[0]}、悪い {sol[1]}、同じ {sol[2]}")
