"""MIPLIB 2017 collection から、今の 240 問 (benchmark) に足す最初の集合の案を作る: python select.py > select.txt (first_add.json も書く)。
条件: benchmark 以外、状態 easy (MIPLIB が既知の最適を持ち、1 時間で解けたとされる)、非零 ≤ 2e6 (手元 16 GB・4 コアで rel240 が落ちずに
回った大きさ。rel240 で crash・killed した 3 問は非零 0.76e6〜9.0e6)、同じ group (生成元が同じ問題の組) は 2 問まで (同じ型ばかりに偏らない)。
時間の見積り: rel240 の def_t4 で、同じ条件 (easy・非零 ≤ 2e6) の benchmark の問題の 1 回あたりの wall の平均を使う。"""
import csv, json, glob, collections
from pathlib import Path
D = Path(__file__).resolve().parent
A = D.parent
R = list(csv.DictReader(open(D / "raw/miplib2017_collection.csv")))
B = {b.replace(".mps.gz", "") for b in open(D / "raw/benchmark-v2.test").read().split()}
def typ(r):
    ni, nc = int(r["Integers"]), int(r["Continuous"])
    return "bin" if ni == 0 and nc == 0 else "int" if nc == 0 else "mixed"
def size(r):
    z = int(r["Nonz."])
    return "小 (<1e4)" if z < 1e4 else "中 (1e4〜1e5)" if z < 1e5 else "大 (1e5〜1e6)" if z < 1e6 else "特大 (1e6〜2e6)"
cand = [r for r in R if r["Instance"] not in B and r["Status"] == "easy" and int(r["Nonz."]) <= 2_000_000]
cand.sort(key=lambda r: (r["Group"], int(r["Nonz."])))
per = collections.Counter(); pick = []
for r in cand:
    g = r["Group"]
    if g != "–":
        if per[g] >= 2: continue
        per[g] += 1
    pick.append(r)
print(f"benchmark 以外 {sum(r['Instance'] not in B for r in R)} 問、easy・非零 ≤ 2e6 {len(cand)} 問、group を 2 問までにして {len(pick)} 問")
print("型:", dict(collections.Counter(typ(r) for r in pick)), " (240 問は", dict(collections.Counter(typ(r) for r in R if r["Instance"] in B)), ")")
print("大きさ:", dict(sorted(collections.Counter(size(r) for r in pick).items())))
tags = collections.Counter(t for r in pick for t in r["Tags"].split("\n") if t)
print("タグ:", tags.most_common(20))
inf = [r["Instance"] for r in pick if "infeasible" in r["Tags"]]
print("実行不能:", len(inf))
# 時間の見積り
rows = [json.loads(l) for f in glob.glob(str(A / "rel240_20261202/res_s*.jsonl")) for l in open(f) if l.strip()]
Rd = {r["Instance"]: r for r in R}
w = [x["wall"] for x in rows if x["cfg"] == "def_t4" and Rd[x["problem"]]["Status"] == "easy" and int(Rd[x["problem"]]["Nonz."]) <= 2_000_000]
sol = [x for x in rows if x["cfg"] == "def_t4" and Rd[x["problem"]]["Status"] == "easy" and int(Rd[x["problem"]]["Nonz."]) <= 2_000_000]
mw = sum(w) / len(w)
print(f"見積り: rel240 の def_t4 で同じ条件の {len(w)} 回の wall の平均 {mw:.0f} 秒 (解けた割合 {sum(x['result']['status'] in ('optimal','infeasible') for x in sol) / len(sol):.2f})"
      f" → {len(pick)} 問 × 1 設定 × 1 種 = {len(pick) * mw / 3600:.1f} 時間 (1 台)、1T・4T × 2 設定 (def と候補) なら {4 * len(pick) * mw / 3600:.0f} 時間")
json.dump({"source": "MIPLIB 2017 collection (raw/miplib2017_collection.csv)、select.py の条件", "problems": [r["Instance"] for r in pick]},
          open(D / "first_add.json", "w"), indent=0)
