"""問題の mps を .miplib_cache に取り込む。python3 fetch.py <問題,...>"""
import sys; from pathlib import Path
M = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(M / "scripts"))
import run_miplib_benchmark as rb
for p in sys.argv[1].split(","):
    try: print(rb.fetch(p, M / ".miplib_cache"))
    except Exception as e: print(p, "失敗", e)
