"""PARSCALE の分担表 shards.json を作る: python analysis/parscale_20261211/plan.py <build> <分担の数>
- 仕事: P58 (analysis/cbcimpl_20261029/probs.py) の 1T・4T × 種 1〜3 × 60 秒と、lcgproof 19 問 (analysis/lcgproof_20261207/picked.json) の
  1T・4T × 種 1・2 × 300 秒。腕は既定 (def) だけ。
- 同じ問題の仕事は全部 1 つの分担にまとめる (同じ (問題, 種) の 1T・4T を同じ台で回すため)。1T と 4T の順は問題ごとにずらす。
- 見積り: analysis/nolcg_20261209 の def の実時間 (同じ問題・スレッド・上限の平均)。なければ上限 + 3 秒。重い順に軽い分担へ (LPT)。"""
import json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import probs as _p58  # noqa: E402
LCGP = [r["problem"] for r in json.loads((D.parent / "lcgproof_20261207/picked.json").read_text())["picked"]]
build, n = sys.argv[1], int(sys.argv[2])
W = defaultdict(list)
for f in sorted((D.parent / "nolcg_20261209").glob("res_s*.jsonl")):
    for l in f.read_text().splitlines():
        r = json.loads(l)
        if r.get("arm") == "def" and r.get("wall"):
            W[(r["problem"], r["threads"], r["tl"])].append(r["wall"])
est = lambda p, th, tl: (sum(W[(p, th, tl)]) / len(W[(p, th, tl)])) if W[(p, th, tl)] else tl + 3
jobs = defaultdict(list)
for i, p in enumerate(_p58.PROBS):
    for th in ((1, 4) if i % 2 == 0 else (4, 1)):
        for s in (1, 2, 3):
            jobs[p].append((est(p, th, 60), [p, f"def_t{th}", s, 60, "p58"]))
for i, p in enumerate(LCGP):
    for th in ((1, 4) if i % 2 == 0 else (4, 1)):
        for s in (1, 2):
            jobs[p].append((est(p, th, 300), [p, f"def_t{th}", s, 300, "lcgproof"]))
units = sorted(((sum(w for w, _ in v), [r for _, r in v]) for v in jobs.values()), key=lambda u: -u[0])
sh = [[] for _ in range(n)]; load = [0.0] * n
for w, runs in units:
    k = min(range(n), key=lambda j: load[j])
    sh[k] += runs; load[k] += w
cfgs = {"def_t1": {}, "def_t4": {}}
(D / "shards.json").write_text(json.dumps({"build": build, "cfgs": cfgs, "shards": sh, "est_hours": [round(x / 3600, 2) for x in load]}, ensure_ascii=False, indent=1))
print(sum(len(s) for s in sh), "回, 見積り (時間):", [round(x / 3600, 2) for x in load], "見積りなし", sum(1 for v in jobs.values() for w, r in v if not W[(r[0], int(r[1][-1]), r[3])]))
