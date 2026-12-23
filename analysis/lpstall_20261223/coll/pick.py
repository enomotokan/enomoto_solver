"""coefmax.jsonl から問題を選ぶ (結果を見る前に決める): 最大係数の段 1e3〜1e5・1e5〜1e7・1e7 以上から同じ数ずつ 30 問。
1e7 以上は 6 問しかないので全部、残りの 24 問を 2 段に 12 問ずつ。各段の中は種 20261223 の乱数で選ぶ。python3 pick.py → pick.json"""
import json, random
R = [json.loads(l) for l in open("coefmax.jsonl")]
R = [r for r in R if "amax" in r]
tiers = [("1e3-1e5", [r["problem"] for r in R if 1e3 <= r["amax"] < 1e5]), ("1e5-1e7", [r["problem"] for r in R if 1e5 <= r["amax"] < 1e7]), ("1e7-", [r["problem"] for r in R if r["amax"] >= 1e7])]
g = random.Random(20261223)
want = {"1e7-": 6, "1e5-1e7": 12, "1e3-1e5": 12}
out = {}
for name, ps in tiers:
    ps = sorted(ps)
    out[name] = sorted(g.sample(ps, min(want[name], len(ps))))
json.dump(out, open("pick.json", "w"), indent=1)
print({k: len(v) for k, v in out.items()}, out)
