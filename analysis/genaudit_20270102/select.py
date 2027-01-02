"""調整に使っていない collection の小〜中の問題 100 問を選ぶ: python3 select.py → hold100.json
条件: analysis/coll2017_20261219 の 372 問 (最適値か実行不能が分かっている、numerics でない) から、256 問にある物、非零 20 万を越える物、
src の注釈と analysis の README (問題の一覧だけの coll2017・instsets・holdout・rel240 を除く) に名前が出る物を除き、乱数 (種 20270102) で 100 問。足りなければ名前の出る回数の少ない順に足す。"""
import json, random, re, subprocess
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]
meta = json.load(open(W / "analysis/coll2017_20261219/meta.json")); P = json.load(open(W / "analysis/coll2017_20261219/problems.json"))["all"]
p256 = set(json.load(open(W / "analysis/structheur_20261218/probs.json"))["all"])
skip = re.compile(r"analysis/(coll2017|instsets|holdout|rel240|genaudit)")
txt = []
for f in subprocess.run(["git", "ls-files", "src", "analysis/*README.md", "analysis/*.md", "docs/*.md"], cwd=W, capture_output=True, text=True).stdout.split("\n"):
    if f and not skip.match(f) and (f.endswith(".md") or f.endswith(".rs")):
        try: txt.append(set(re.findall(r"[A-Za-z0-9_.+-]+", open(W / f, errors="replace").read())))
        except OSError: pass
c = [p for p in P if p not in p256 and meta[p]["nnz"] <= 200000]
cnt = {p: sum(p in t for t in txt) for p in c}
zero = sorted(p for p in c if cnt[p] == 0); rnd = random.Random(20270102); rnd.shuffle(zero)
sel = zero[:100] + sorted((p for p in c if cnt[p]), key=lambda p: (cnt[p], p))[:max(0, 100 - len(zero))]
json.dump({"candidates": len(c), "never_mentioned": len(zero), "sel": sorted(sel), "mentions": {p: cnt[p] for p in sel if cnt[p]}}, open(D / "hold100.json", "w"), indent=0)
print(len(c), len(zero), len(sel))
