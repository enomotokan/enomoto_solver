"""調整に使っていない 100 問を選ぶ (測る前に固定)。python3 pick.py → sets.json
元 = coll2017_20261219 の 372 問 (collection のうち benchmark 240 問でなく、正解の値が分かり、numerics の印がなく、非零 200 万以下)。
そこから、手の調整・数えに使った 256 問 (240 + P58 の 16)、答えが実行不能の問題、非零 30 万を越えるものを外し、名前順に並べて種 20270102 で 100 問。
非零 30 万は「小〜中」の線 (MIPLIB の collection の 372 問の中央は下に出す)。"""
import json, random, statistics
from pathlib import Path
A = Path(__file__).resolve().parents[1]
c = json.load(open(A / "coll2017_20261219/problems.json"))["all"]; m = json.load(open(A / "coll2017_20261219/meta.json")); s = json.load(open(A / "coll2017_20261219/solu.json"))
used = {json.loads(l)["p"] for f in ("presgap_20270102/count.jsonl", "formup_b_20270102/count2.jsonl", "formup_a_20270102/count_k.jsonl") for l in open(A / f)} | set(json.load(open(A / "rel240c_20261204/problems.json"))["all"])
ok = sorted(p for p in c if p not in used and s[p]["kind"] == "opt" and m[p]["nnz"] <= 300000)
h = sorted(random.Random(20270102).sample(ok, 100))
print(len(c), len(used), len(ok), "非零の中央", statistics.median(m[p]["nnz"] for p in c), statistics.median(m[p]["nnz"] for p in h))
json.dump(dict(used=sorted(used), hold=h), open(Path(__file__).with_name("sets.json"), "w"), ensure_ascii=False, indent=0)
