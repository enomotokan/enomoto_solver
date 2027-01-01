"""(analysis/lp4t_20270101/prep.py の写し。自分の lp60.txt の mitt だけ、並べ替えなし)
測る前の用意 (並列でよい): python3 prep.py <miplib|mitt> <元の置き場> <LP の置き場> <並べ替えの置き場> <同時の数>
miplib = 問題の一覧 (probs236.txt) の .mps から整数の印を外す。mitt = plato.asu.edu の LP を落として開き、同じ書き方で書き直す。
どちらも、並べ替え 1 つ (permute_mps.py の種 1) も書く。行・列・非零の数が元と同じことを見る。"""
import os, re, subprocess, sys, json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parents[1]; R = H.parents[1]; W = {l.split()[0] for l in open(H / "lp60.txt") if l.split()[1] == "mitt"}; mode = sys.argv[1]; src, lp, lq = map(Path, sys.argv[2:5]); N = int(sys.argv[5])
REL = r'''
import sys, highspy
def rd(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); assert h.readModel(f) != highspy.HighsStatus.kError; return h, h.getLp()
h, a = rd(sys.argv[1]); a.integrality_ = []; h.passModel(a); h.writeModel(sys.argv[2])
k = lambda a: (a.num_row_, a.num_col_, len(a.a_matrix_.value_)); _, b = rd(sys.argv[2]); assert k(a) == k(b), (k(a), k(b)); print(*k(a))
'''
def one(p, f):
    o, q = lp / f"{p}.mps", lq / f"{p}.mps"; z = "済"
    if not o.exists():
        t = lp / f"{p}.tmp.mps"; r = subprocess.run([sys.executable, "-c", REL, str(f), str(t)], capture_output=True, text=True)
        if r.returncode: t.unlink(missing_ok=True); return p, "失敗 " + r.stderr[-200:]
        z = r.stdout.split("\n")[0]; t.rename(o)
    if False:
        t = lq / f"{p}.tmp"; r = subprocess.run([sys.executable, "-I", str(R / "analysis/frac_20261226/permute_mps.py"), str(o), str(t), "1"], capture_output=True, text=True)
        if r.returncode: t.unlink(missing_ok=True); return p, "並べ替え失敗 " + r.stderr[-200:]
        t.rename(q)
    return p, z
def mitt(x):
    p, rel, nz = x; f = src / Path(rel).name
    if (lp / f"{p}.mps").exists(): return p, "済"
    if not f.exists():
        r = subprocess.run(["curl", "-sSf", "--retry", "3", "-o", f"{f}.part", "https://plato.asu.edu/ftp/lptestset/" + rel], capture_output=True, text=True)
        if r.returncode: return p, "落とせない " + r.stderr[-150:]
        os.rename(f"{f}.part", f)
    m = src / f"{p}.mps"
    if rel.endswith(".mps.bz2"): c = f"bzcat '{f}' > '{m}'"
    else: c = f"bzcat '{f}' > '{m}.e' && '{EMPS}' '{m}.e' > '{m}' && rm '{m}.e'"
    r = subprocess.run(["bash", "-c", c], capture_output=True, text=True)
    if r.returncode: return p, "開けない " + r.stderr[-150:]
    z = one(p, m); m.unlink(); return z
if mode == "miplib": J = [(p, src / f"{p}.mps") for p in (H / "probs236.txt").read_text().split()]; g = lambda x: one(*x)
else:
    sys.path.insert(0, str(R / "scripts")); from netlib_fetch import ensure_emps; EMPS = str(ensure_emps(src, network=True)); g = mitt
    J = [(p, r, int(z)) for p, r, z in re.findall(r'^    \("([^"]+)", "([^"]+)", \d+, \d+, (\d+)\),', (R / "scripts/run_mittelmann_benchmark.py").read_text(), re.M)]
    J = sorted((j for j in J if j[0] in W), key=lambda j: j[2])  # 大きい 5 問は 16 GB の台で動かない
with ThreadPoolExecutor(N) as ex:
    for p, z in ex.map(g, J): print(p, z, flush=True)
