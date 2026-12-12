"""見張りの集合の結果の比べ: python summ_guard.py > summ_guard.txt。各腕と既定の、ずらし 10 秒の SGM の比 (時間切れは 60 秒)、1.25 倍超・0.8 倍未満の問題、解けた数の差。"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for l in open(D / "res_guard.jsonl"):
    r = json.loads(l); R[(r["problem"], r["threads"], r["arm"])] = r
probs = sorted({k[0] for k in R})
def t(r):
    res = r["result"]; return res.get("time") if res.get("status") == "optimal" else None
print("| T | 腕 | 問題 | SGM の比 (腕 / 既定) | 解けた 既定・腕 | 1.25 倍超 | 0.8 倍未満 |")
print("|---|---|---:|---:|---|---|---|")
for th in (1, 4):
    for arm in ("cut", "fj", "both") + (("p0", "p") if th == 1 else ()):
        lr, slow, fast, sa, sb = [], [], [], 0, 0
        for p in probs:
            a, b = R.get((p, th, "d2" if arm == "p" else "def")), R.get((p, th, arm))
            if not a or not b: continue
            ta, tb = t(a), t(b); sa += ta is not None; sb += tb is not None
            ta, tb = ta if ta is not None else 60.0, tb if tb is not None else 60.0
            q = (tb + 10) / (ta + 10); lr.append(math.log(q))
            if q > 1.25: slow.append(f"{p} {ta:.1f}→{tb:.1f}")
            if q < 0.8: fast.append(f"{p} {ta:.1f}→{tb:.1f}")
        if not lr: continue
        print(f"| {th} | {arm} | {len(lr)} | {math.exp(sum(lr) / len(lr)):.3f} | {sa}・{sb} | {'、'.join(slow) or '—'} | {'、'.join(fast) or '—'} |")
