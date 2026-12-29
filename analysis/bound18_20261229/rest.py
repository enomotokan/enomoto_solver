"""一覧のうち出力にまだない問題: python3 rest.py 一覧 出力.jsonl"""
import sys, json, os
d={json.loads(l)["p"] for l in open(sys.argv[2])} if os.path.exists(sys.argv[2]) else set()
print("\n".join(p for p in open(sys.argv[1]).read().split() if p not in d))
