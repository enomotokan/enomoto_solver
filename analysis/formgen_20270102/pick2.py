"""2 つ目の使っていない問題 (`hold2`、測る前に固定)。python3 pick2.py → sets.json に足す。
訳: ENOMOTO_MIP_CAPAGG の段をループの後に置く形 (`a`) は、`hold` 100 問の途中の結果 (前に置く `f` の下がり) を見て作ったので、`hold` はもう「使っていない」と言えない。
選び方は pick.py と同じ (同じ 372 問・同じ線) で、`used` と `hold` を除いた残りから種 20270103 で最大 100 問。"""
import json, random
from pathlib import Path
A = Path(__file__).resolve().parents[1]; F = Path(__file__).with_name("sets.json"); S = json.load(open(F))
c = json.load(open(A / "coll2017_20261219/problems.json"))["all"]; m = json.load(open(A / "coll2017_20261219/meta.json")); s = json.load(open(A / "coll2017_20261219/solu.json")); no = set(S["used"]) | set(S["hold"])
ok = sorted(p for p in c if p not in no and s[p]["kind"] == "opt" and m[p]["nnz"] <= 300000)
S["hold2"] = sorted(random.Random(20270103).sample(ok, min(100, len(ok)))); print(len(ok), len(S["hold2"]), sum(m[p]["nnz"] for p in S["hold2"]))
json.dump(S, open(F, "w"), ensure_ascii=False, indent=0)
