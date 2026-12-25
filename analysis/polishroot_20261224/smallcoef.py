"""fuzz_smallcoef を、当方に 5 秒の上限を付けて回す: python smallcoef.py 問題数 [開始の種]
既定の当方が種 380 で終わらない (磨きの試作とは無関係。README の 4 節)。ほかの種は上限に掛からない (2000 問で 38 秒)。
2026-12-25 からは使わない: 元の fuzz_smallcoef.py が 3 つ目の引数で秒の上限を受け取る (`fuzz_smallcoef.py 2000 0 5`)。"""
from pathlib import Path
s = (Path(__file__).resolve().parents[1] / "highsfix_20261211/fuzz_smallcoef.py").read_text()
a = "threads=THREADS)"; assert s.count(a) == 1
exec(compile(s.replace(a, "threads=THREADS, time_limit=5)"), "fuzz_smallcoef", "exec"))
