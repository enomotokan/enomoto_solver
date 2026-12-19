"""分担表 shards.json を作る: python analysis/globalshare_20261213/plan.py <build> <分担の数>
- 仕事: P58 (analysis/cbcimpl_20261029/probs.py) の 1T・4T、種 1・2、60 秒。lcgproof 19 問 (analysis/lcgproof_20261207/picked.json) の 1T・4T、種 1、300 秒。
  腕は base・gs・lsb・carry・ib (run.py)。
- 同じ問題の仕事は全部 1 つの分担にまとめる (同じ (問題, 種) の腕を同じ台で回すため)。
- 見積り: P58 は knowbc_20261211 の base の時間、lcgproof は lcgproof_20261207 の res_s0 の def の時間 (どちらも上限で頭打ち、種で平均) + 3 秒、
  なければ上限 + 3 秒。重い順に軽い分担へ (LPT)。"""
import json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import probs as _p58  # noqa: E402
LCGP = [r["problem"] for r in json.loads((D.parent / "lcgproof_20261207/picked.json").read_text())["picked"]]
build, n = sys.argv[1], int(sys.argv[2])
ARMS = ["base", "gs", "lsb", "carry", "ib"]

acc = defaultdict(list)


def take(r, th, tl, ok):
    if not ok: return
    t = r["result"].get("time") if r["result"].get("status") in ("optimal", "infeasible") else tl
    acc[(r["problem"], th, tl)].append(min(t or tl, tl))


for f in sorted((D.parent / "knowbc_20261211").glob("res_s*.jsonl")):
    for l in f.read_text().splitlines():
        if l.strip():
            r = json.loads(l); take(r, int(r["threads"]), r["tl"], r["arm"] == "base")
for l in (D.parent / "lcgproof_20261207/res_s0.jsonl").read_text().splitlines():
    if l.strip():
        r = json.loads(l); cfg = r.get("cfg", ""); take(r, 4 if cfg.endswith("_t4") else 1, r["tl"], cfg.startswith("def_"))
est = {k: sum(v) / len(v) + 3 for k, v in acc.items()}


def cost(j):
    return est.get((j["problem"], j["th"], j["tl"]), j["tl"] + 3) * len(j["seeds"]) * len(j["arms"])


groups = defaultdict(list)
for p in _p58.PROBS:
    for th in (1, 4):
        groups[p].append({"problem": p, "set": "p58", "th": th, "tl": 60, "seeds": [1, 2], "arms": ARMS})
for p in LCGP:
    for th in (1, 4):
        groups[p].append({"problem": p, "set": "lcgproof", "th": th, "tl": 300, "seeds": [1], "arms": ARMS})
gc = {p: sum(cost(j) for j in js) for p, js in groups.items()}
sh = [[] for _ in range(n)]; load = [0.0] * n
for p in sorted(gc, key=lambda p: -gc[p]):
    k = min(range(n), key=lambda i: load[i]); sh[k] += groups[p]; load[k] += gc[p]
(D / "shards.json").write_text(json.dumps({"build": build, "shards": sh}, indent=1) + "\n")
runs = sum(len(j["seeds"]) * len(j["arms"]) for s in sh for j in s)
print(f"仕事 {sum(len(s) for s in sh)}、求解 {runs} 回、見積りの合計 {sum(load)/3600:.1f} 時間")
for k in range(n): print(k, f"{load[k]/3600:.2f} 時間", len({j['problem'] for j in sh[k]}), "問")
