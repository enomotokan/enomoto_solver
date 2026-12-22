"""v031cmp の分担表 shards.json を作る。リポジトリの根から: python3 analysis/v031cmp_20261221/plan.py [coll の選び方 A|B|C]
- P58 (analysis/rowsymh_20261210/p58.txt): 1T・4T それぞれ前半 [0:29]・後半 [29:58]。分担 p58_t1_a・p58_t1_b・p58_t4_a・p58_t4_b。
- coll2017 (analysis/coll2017_20261219 の結果、0.3.0 相当の既定 def・HiGHS 1.16.1・0.2.1 の 600 秒・種 1) から、スレッド数ごとに選ぶ。
  分担は coll_t1_0〜2・coll_t4_0〜2 (スレッドごとに 3 台。見積り (def の時間、解けなければ 600 秒) が近くなるように、
  重い問題から順に、いちばん軽い分担へ入れる)。選び方 (引数。省けば coll の分担は作らない):
  - A: def が解けない (最適・実行不能の確定でない) ∪ HiGHS が def より速い。
  - B: def が解けず HiGHS か 0.2.1 は解けた ∪ HiGHS が (秒+10) で def の 1.5 倍以上速い。
  - C: def が解けない ∪ HiGHS が (秒+10) で def の 1.5 倍以上速い。
- 1 つの (問題, スレッド) の 2 腕は続けて回す (v031 → tip の順)。600 秒。"""
import contextlib, io, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[1]
TL = 600
P58 = (ROOT / "analysis/rowsymh_20261210/p58.txt").read_text().split()
assert len(P58) == 58
rows = lambda probs, th: [[p, th, a, TL] for p in probs for a in ("v031", "tip")]
shards = {"p58_t1_a": rows(P58[:29], 1), "p58_t1_b": rows(P58[29:], 1), "p58_t4_a": rows(P58[:29], 4), "p58_t4_b": rows(P58[29:], 4)}
rule = sys.argv[1] if len(sys.argv) > 1 else None
sel = {}
if rule:
    C = ROOT / "analysis/coll2017_20261219"
    sys.path.insert(0, str(C))
    with contextlib.redirect_stdout(io.StringIO()):
        import summ  # noqa: E402  (import のときに集計を印字するので捨てる)
    R = summ.load([C / "res_s*.jsonl"])
    probs = json.loads((C / "problems.json").read_text())["all"]
    for th in (1, 4):
        d = lambda p: R[(p, f"def_t{th}", 1)]; h = lambda p: R[(p, f"highs_t{th}", 1)]; v = lambda p: R[(p, f"v021_t{th}", 1)]
        uns = {p for p in probs if not summ.solved(d(p))}
        fast = {p for p in probs if summ.solved(h(p)) and summ.t(h(p)) < summ.t(d(p))}
        fast15 = {p for p in fast if (summ.t(d(p)) + 10) / (summ.t(h(p)) + 10) >= 1.5}
        s = {"A": uns | fast, "B": {p for p in uns if summ.solved(h(p)) or summ.solved(v(p))} | fast15, "C": uns | fast15}[rule]
        sel[th] = sorted(s)
        load, parts = [0.0] * 3, [[], [], []]
        for p in sorted(s, key=lambda p: (-summ.t(d(p)), p)):
            i = load.index(min(load)); parts[i].append(p); load[i] += summ.t(d(p)) * 2 / 3600
        for i in range(3):
            shards[f"coll_t{th}_{i}"] = rows(sorted(parts[i]), th)
            print(f"  coll_t{th}_{i}: {len(parts[i])} 問、見積り {load[i]:.1f} 時間")
        est = sum(summ.t(d(p)) for p in s) * 2 / 3600
        print(f"coll t{th}: 選び方 {rule} で {len(s)} 問、見積り {est:.1f} 時間 (0.3.0 相当の時間 × 2 腕)")
for k, v in shards.items():
    print(k, len(v), "回")
(D / "shards.json").write_text(json.dumps({"tl": TL, "coll_rule": rule, "shards": shards}, ensure_ascii=False) + "\n")
