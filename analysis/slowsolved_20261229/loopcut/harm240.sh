# 11 節の通し: 数え → 絞り → 比べ → 案 3 の 4T の snp
cd "$(dirname "$0")"
python3 scan.py 1 3 120 p240.txt scan240.jsonl 0
python3 - <<'P'
import json, random
H = sorted({r["p"] for r in map(json.loads, open("scan240.jsonl")) if r["st"] == "hit"}); print("働いた問題", len(H), H)
if len(H) > 12: H = sorted(random.Random(20261230).sample(H, 12))
open("hit240.txt", "w").write("\n".join(H) + "\n"); print("比べる問題", len(H), H, flush=True)
P
[ -s hit240.txt ] && for t in 1 4; do python3 run.py $t 1 off,1 --p=$(grep . hit240.txt | paste -sd,) --q=0,1 --tl=300 --out=res240.jsonl; done
python3 run.py 4 1 off,rs --p=snp-02-004-104 --q=2,3 --seed=2,3 --out=res240.jsonl
