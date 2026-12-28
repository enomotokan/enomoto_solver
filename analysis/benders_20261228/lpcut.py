#!/usr/bin/env python3
"""当方の根のカットのループの最後の LP (最初の再スタートの前) を取り出す。python3 lpcut.py <元の MPS> <先のディレクトリ> [秒] → 1 行の JSON
診断 ENOMOTO_MIP_DEBUG_DUMP_CUT_LP で毎周の LP を書かせ、再スタートの行か木の始まりで止め、いちばん後の周の *.mps を <先>/<問題>_cut.mps に残す"""
import json, os, re, shutil, subprocess, sys, time
from pathlib import Path
WT = Path("/home/user/es_bi"); src, O = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(); p = src.name.split(".mps")[0]; T = O / f"cutlp_{p}"; shutil.rmtree(T, ignore_errors=True); T.mkdir(parents=True)
e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_FOLD="0", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_MIP_DEBUG_DUMP_CUT_LP=str(T), ENOMOTO_T_MIP_SEED="1")
t0 = time.time(); pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(src), "--time-limit", sys.argv[3] if len(sys.argv) > 3 else "300", "--threads", "1"], env=e, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
L, R = [], dict(problem=p, rounds=0)
for l in pr.stderr:
    L.append(l)
    if m := re.search(r"MIP: root LP ([-\d.e]+) \((\d+) iters", l): R.setdefault("root_lp", float(m[1])); R.setdefault("root_iters", int(m[2]))
    if m := re.search(r"MIP: root LP work: .*iters, ([\d.]+)s", l): R.setdefault("root_lp_s", float(m[1]))
    if m := re.search(r"MIP: cut round \d+: \d+ cuts .*LP rows (\d+) .*obj ([-\d.e]+)", l): R["rounds"] += 1; R["cut_rows"], R["cut_obj"] = int(m[1]), float(m[2])
    if re.search(r"MIP: (root )?restart", l) and R["rounds"]: R["stop"] = l.strip()[:120]; break
pr.kill(); pr.wait(); R["wall"] = round(time.time() - t0, 1); (O / f"{p}_cut.log").write_text("".join(L))
F = sorted(T.glob("*.mps"), key=lambda f: f.stat().st_mtime); R["dumps"] = len(F)
if F: shutil.copy(F[-1], O / f"{p}_cut.mps"); R["last"] = F[-1].name
shutil.rmtree(T); print(json.dumps(R))
