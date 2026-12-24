"""fuzz_smallcoef を、比べ先 (HiGHS) に 20 秒の上限を付けて回す: python smallcoef.py 問題数 [開始の種]
この台では HiGHS 1.16.1 が種 380 で終わらない (当方ではなく比べ先)。上限に当たったら "HiGHS crash" と同じ扱い (比べない)。"""
from pathlib import Path
s = (Path(__file__).resolve().parents[1] / "highsfix_20261211/fuzz_smallcoef.py").read_text()
a = "    pr.start(); pr.join()\n"; assert s.count(a) == 1
exec(compile(s.replace(a, "    pr.start(); pr.join(20)\n    if pr.is_alive():\n        pr.kill(); pr.join(); print('HiGHS timeout', flush=True); return 'HiGHS crash', None\n"), "fuzz_smallcoef", "exec"))
