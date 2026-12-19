"""分担ごとの進み: python analysis/primal4t_20261211/prog.py → 済んだ回数 / 回数、crash の数、機械 (cpu 欄の種類)。
取り込んだ res_s*.jsonl (持ち主と手伝い) を見る。最新を見るには先に git で取り込む。"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
SH = json.loads((D / "shards.json").read_text())["shards"]
print("分担  済み/回数  crash  機械")
for k, runs in enumerate(SH):
    done = set(); crash = 0; cpu = set()
    for f in (D / f"res_s{k}.jsonl", D / f"res_s{k}_tail.jsonl"):
        if f.exists():
            for l in f.read_text().splitlines():
                if l.strip():
                    r = json.loads(l); st = r["result"].get("status")
                    if st not in ("crash", "fetch_error"): done.add((r["problem"], r["cfg"], r["seed"]))
                    else: crash += 1
                    cpu.add(r.get("cpu"))
    print(f"{k:4d}  {len(done):3d}/{len(runs):3d}  {crash:5d}  {sorted(c for c in cpu if c)}")
