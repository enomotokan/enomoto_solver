"""対象の問題の MPS を .miplib_cache に取り込む (計測の前に 1 度)。python3 dl.py"""
import json, sys
from pathlib import Path
M = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(M / "scripts"))
import run_miplib_benchmark as rb
for p in json.load(open(Path(__file__).parent / "unsolved.json")):
    try: print(p, rb.fetch(p, M / ".miplib_cache").stat().st_size >> 20, flush=True)
    except Exception as e: print(p, "ERR", e, flush=True)
