"""11 節の続き (線の外の参考): 不能に届いた問題で U を刻みずつ上げ、届かなくなるまで回す。python3 climb.py 腕 (mc|mdc) 始めの U 刻み 問題 最適値"""
import re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; a, U, s, n, o = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4], float(sys.argv[5])
while U < o:
    d = f"climb/{a}_{U:g}"; (D / "climb").mkdir(exist_ok=True)
    subprocess.run([sys.executable, "run.py", d, f"1{a}", "1", "600", n, f"ENOMOTO_T_MIP_PACKCUT_CUT={U!r}", "ENOMOTO_T_MIP_PACKCUT_LPCAP=10"], cwd=D, check=True, stdout=subprocess.DEVNULL)
    t = (D / d / f"{n}.txt").read_text(); q = re.search(r"round (\d+) Infeasible.* at ([\d.]+)", t); e = re.search(r"end obj .*rounds (\d+).*total ([\d.]+)", t)
    print(n, a, U, f"不能 {q[1]} ラウンド {q[2]} 秒" if q else f"届かず {e and e.groups()}", flush=True)
    if not q: break
    U += s
print(n, a, f"示せた下界 {U:g} (最適値・既知の最良 {o:g})", flush=True)
