"""木に入る時点の同じ問題を並べ替えて、検出 (`DWBOUND start:`) が変わるかを見る (ordchk.py の続き)。前処理・延長・従属な等式の除去は切り、問題を変えない。
python3 permtree.py 書き出し.mps ..."""
import os, subprocess, sys, tempfile
from pathlib import Path
import ordchk as O
F = O.subprocess.Popen
def P(cmd, env=None, **k):
    if env: env = dict(env, ENOMOTO_MIP_DEPDROP="0", ENOMOTO_MIP_NO_CLIQUE_EXTEND="1")
    return F(cmd, env=env, **k)
O.subprocess.Popen = P
for a in sys.argv[1:]:
    d = Path(tempfile.mkdtemp()); print("##", Path(a).name, flush=True)
    for s in ("元", "1", "2", "3"):
        f = Path(a) if s == "元" else d / f"p{s}.mps"
        if s != "元": subprocess.run([sys.executable, "-I", str(O.R / "analysis/frac_20261226/permute_mps.py"), a, str(f), s], check=True)
        w, sp = O.found(f, False); print("  並べ替え", s, w, "|", (sp[-1:] or ["候補なし"])[0].strip()[:95], flush=True)
