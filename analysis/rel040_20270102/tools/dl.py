"""問題を落とす (測る前。並べてよい): dl.py。P58・r60・LP の元を .miplib_cache へ、P58 の並べ替え (permute_mps.py の種 1) を q1/ へ、LP は整数の印を外して lp/ へ。"""
import subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parents[1]; R = H.parents[1]; V = Path("/home/user/rel040"); C = R / ".miplib_cache"; sys.path.insert(0, str(R / "scripts")); import run_miplib_benchmark as rb
Q = V / "q1"; L = V / "lp"; Q.mkdir(exist_ok=True); L.mkdir(exist_ok=True)
P = (H / "p58.txt").read_text().split(); M = (H / "r60.txt").read_text().split(); K = [l.split() for l in open(H / "lp60.txt")]
REL = "import sys,highspy\nh=highspy.Highs();h.setOptionValue('output_flag',False);assert h.readModel(sys.argv[1])!=highspy.HighsStatus.kError\na=h.getLp();a.integrality_=[];h.passModel(a);h.writeModel(sys.argv[2])"
def go(p):
    try:
        f = rb.fetch(p, C)
        if p in P and not (Q / f"{p}.mps").exists(): subprocess.run([sys.executable, "-I", str(R / "analysis/frac_20261226/permute_mps.py"), str(f), str(Q / f"{p}.mps"), "1"], check=True)
        if [p, "miplib"] in K and not (L / f"{p}.mps").exists(): t = L / f"{p}.tmp.mps"; subprocess.run([sys.executable, "-c", REL, str(f), str(t)], check=True); t.rename(L / f"{p}.mps")
        return p, "済"
    except Exception as e: return p, "失敗 " + repr(e)[:200]
with ThreadPoolExecutor(3) as ex:
    for p, z in ex.map(go, sorted(set(P + M + [p for p, s in K if s == "miplib"]))): print(p, z, flush=True)
print("全部済み")
