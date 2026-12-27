"""run_s6.py のログから、道筋の印 (双対単体法の反復の合計) を取り出す。python3 mksig.py 結果.jsonl ... > sig_*.json"""
import gzip, json, re, sys
from pathlib import Path
L = Path(__file__).resolve().parents[1] / "removeC_20261224" / "logs"; o = {}
for r in (json.loads(l) for f in sys.argv[1:] for l in open(f)):
    k = f"{r['tag']}_{r['problem']}_s{r['seed']}"
    try: m = re.search(r"RANGECHK: dual simplex iterations (\d+)", gzip.open(L / f"{k}.log.gz", "rt").read())
    except FileNotFoundError: m = None
    o[k] = int(m.group(1)) if m else None
json.dump(o, sys.stdout, indent=0)
