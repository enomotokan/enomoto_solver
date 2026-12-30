"""HEURSHARE_RETRY の値選びに使わない 16 問: unsel.py と同じ母集団 88 問から先の 24 問を除いた残りを乱数で引く。リポジトリの根から: python3 unsel2.py P58の一覧 → retry16.json"""
import json, random, runpy, sys
sys.argv = ["unsel.py", sys.argv[1]]; g = runpy.run_path("analysis/primal20_20261229/tools/unsel.py")
V = [p for p in g["V"] if p not in g["D"]]; D = sorted(random.Random(20261230).sample(V, 16)); print(len(V), D)
json.dump(D, open("analysis/primal20_20261229/retry16.json", "w"), indent=0)
