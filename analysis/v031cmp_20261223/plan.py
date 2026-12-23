"""v031cmp_20261223 の分担表 shards.json を作る。リポジトリの根から: python3 analysis/v031cmp_20261223/plan.py
組は 3 つ (HEAD5 の依頼 2026-12-22)。どれも 600 秒・種 1、1 つの (問題, スレッド) の 2 腕は続けて回す (v031 → tip の順)。
- (a) P58 (analysis/rowsymh_20261210/p58.txt): 1T・4T それぞれ前半 [0:29]・後半 [29:58]。分担 p58_t1_a・p58_t1_b・p58_t4_a・p58_t4_b。
- (b) 12-21 と同じ苦手な問題の組 (analysis/v031cmp_20261221 の選び方 B: coll2017 で 0.3.0 相当の既定が解けず HiGHS か 0.2.1 は解けた
  ∪ HiGHS が (秒+10) で 1.5 倍以上速い)。12-21 の分担表の問題をそのまま使い、分担も同じ (coll_t1_0〜2・coll_t4_0〜2)。
- (c) 偏りなく選んだ組: MIPLIB 2017 collection (1065 問、analysis/coll2017_20261219/meta.json) から、非零 ≤ 2,000,000 (制限時間内に
  MPS を読める大きさ。coll2017 と同じ上限) の問題を、P58 と重ならないように除いて、種 20261223 の乱数で 60 問選ぶ。解けたか・状態
  (easy/hard/open)・タグでは選ばない。1T・4T とも同じ 60 問。分担 rand_t1_0〜1・rand_t4_0〜1 (見積りの近い 2 つずつ)。
- 見積り: 12-21 の結果 (v031・tip の秒、解けなければ 600) があればそれを、なければ coll2017 の 0.3.0 相当の既定の秒 × 2 腕、
  それもなければ状態が easy なら 300 秒・それ以外は 600 秒 × 2 腕で数える。"""
import glob, json, random
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[1]
TL = 600
OLD = ROOT / "analysis/v031cmp_20261221"
P58 = (ROOT / "analysis/rowsymh_20261210/p58.txt").read_text().split()
assert len(P58) == 58
rows = lambda probs, th: [[p, th, a, TL] for p in probs for a in ("v031", "tip")]
shards = {"p58_t1_a": rows(P58[:29], 1), "p58_t1_b": rows(P58[29:], 1), "p58_t4_a": rows(P58[:29], 4), "p58_t4_b": rows(P58[29:], 4)}
old = json.loads((OLD / "shards.json").read_text())["shards"]
for k, v in old.items():
    if k.startswith("coll_"):
        shards[k] = v
meta = json.loads((ROOT / "analysis/coll2017_20261219/meta.json").read_text())
pool = sorted(p for p, m in meta.items() if (m.get("nnz") or 0) <= 2_000_000 and m.get("nnz") is not None and p not in set(P58))
RAND = sorted(random.Random(20261223).sample(pool, 60))

# 見積り (秒、2 腕の和)
est = {}
for f in glob.glob(str(OLD / "res_*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        x = r["result"]
        s = min(x.get("time") or TL, TL) if str(x.get("status")).lower() in ("optimal", "infeasible") else TL
        est[(r["problem"], r["threads"])] = est.get((r["problem"], r["threads"]), 0.0) + s
C = ROOT / "analysis/coll2017_20261219"
cd = {}
for f in glob.glob(str(C / "res_s*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r.get("cfg", "").startswith("def_t"):
            x = r["result"]
            s = min(x.get("time") or TL, TL) if str(x.get("status")).lower() in ("optimal", "infeasible") else TL
            cd[(r["problem"], int(r["cfg"][-1]))] = s


def guess(p, th):
    if (p, th) in est: return est[(p, th)]
    if (p, th) in cd: return 2 * cd[(p, th)]
    return 2 * (300 if meta[p].get("status") == "easy" else TL)


for th in (1, 4):
    load, parts = [0.0, 0.0], [[], []]
    for p in sorted(RAND, key=lambda p: (-guess(p, th), p)):
        i = load.index(min(load)); parts[i].append(p); load[i] += guess(p, th)
    for i in range(2):
        shards[f"rand_t{th}_{i}"] = rows(sorted(parts[i]), th)
for k, v in shards.items():
    h = sum(guess(p, th) for p, th, a, _ in v if a == "v031") / 3600
    print(f"{k}: {len(v) // 2} 問、{len(v)} 回、見積り {h:.1f} 時間")
st = {}
for p in RAND: st[meta[p].get("status")] = st.get(meta[p].get("status"), 0) + 1
print("乱数の 60 問の状態:", st, " 非零の中央値:", sorted(meta[p]["nnz"] for p in RAND)[30])
(D / "shards.json").write_text(json.dumps({"tl": TL, "rand": RAND, "shards": shards}, ensure_ascii=False) + "\n")
