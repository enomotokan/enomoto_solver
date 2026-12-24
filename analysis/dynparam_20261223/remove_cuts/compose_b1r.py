"""11 個の形 (b1r) の 1T の組み立て: 直列で測り直した (問題, 種) は def3・b1r を、それ以外 (12 個の形 b1 と道筋が同じ、または 300 秒でも時間切れ) は def・b1 をそのまま使う。
結果は標準出力 (札 rmb_defc・rmb_b1c)。python3 compose_b1r.py > out.jsonl; python3 ana_b.py 3,4 out.jsonl base=defc arms=b1c"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent; R = {}
for f in ("res_b.jsonl", "res_b_s4.jsonl"):
    for r in map(json.loads, open(D / f)): R[r["tag"][4:], r["problem"], r["seed"]] = r
for (t, p, s) in [k for k in R if k[0] == "def" and k[2] in (3, 4)]:
    new = ("b1r", p, s) in R and ("def3", p, s) in R
    for tag, a in (("rmb_defc", "def3" if new else "def"), ("rmb_b1c", "b1r" if new else "b1")): print(json.dumps(dict(R[a, p, s], tag=tag)))
