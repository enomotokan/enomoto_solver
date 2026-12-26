"""自前の行の上位。python3 lines.py 問題 [関数の一部] [上位]"""
import json, sys
d = json.load(open(f"out/{sys.argv[1]}_1t.json")); F = sys.argv[2] if len(sys.argv) > 2 else ""; N = int(sys.argv[3]) if len(sys.argv) > 3 else 15
for k, s, sub, l, fn, n in [r for r in d["rows"] if F in r[4] or F in r[3]][:N]: print(f"{100*n/d['total']:5.1f}% {k} {l} {fn[:80]}")
