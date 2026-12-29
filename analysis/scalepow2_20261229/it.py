"""LP の前処理の倍率を 2 の冪にする直し (ENOMOTO_T_SCALE_POW2) の切・入で、単体法の反復を比べる (1T の LP、整数の印は外す)。
python3 it.py <版> <出力 jsonl> <秒> <同時の本数> <並べ替え,…> <腕,…> <問題… または @一覧のファイル>
腕: 数字 = ENOMOTO_T_SCALE_POW2 の値。問題は .mps の道 (LP) か .miplib_cache の名 (整数の印を外して書き直す)。並べ替え 0 は元の並び。秒は同時に流すので目安"""
import json, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; V, O, TL, J, Q, A = sys.argv[1:7]; P = sys.argv[7:]
if P[0].startswith("@"): P = open(P[0][1:]).read().split()
REL = 'import sys, highspy\nh = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); a = h.getLp(); a.integrality_ = []; h.passModel(a); h.writeModel(sys.argv[2])'
b = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1")
done = {(r["p"], r["q"], r["a"]) for r in map(json.loads, open(O))} if os.path.exists(O) else set()
def one(t):
    p, q = t; n = Path(p).stem; arms = [a for a in A.split(",") if (n, q, a) not in done]
    if not arms: return
    with tempfile.TemporaryDirectory(dir=os.environ.get("WORK")) as d:
        f = p
        if "/" not in p: f = d + "/r.mps"; subprocess.run([sys.executable, "-c", REL, str(R / f".miplib_cache/{p}.mps"), f], check=True)
        if q != "0": subprocess.run([sys.executable, "-I", str(R / "analysis/frac_20261226/permute_mps.py"), f, d + "/q.mps", q], check=True); f = d + "/q.mps"
        for a in arms:
            r = subprocess.run([sys.executable, str(R / "analysis/rootlp_20261224/lpours.py"), f, TL, "simplex"], env=b | dict(PYTHONPATH=V + "/python", ENOMOTO_DEBUG_EXT_ITERS="1", ENOMOTO_T_SCALE_POW2=a), cwd=V, capture_output=True, text=True, errors="replace")
            t = r.stdout + r.stderr; j = [json.loads(l) for l in r.stdout.split("\n") if l.startswith('{"status')]; L = [int(x) for x in re.findall(r"main_loop_iters=(\d+)", t)]
            w = dict(p=n, q=q, a=a, rc=r.returncode, it=sum(L), n=len(L)) | (j[-1] if j else {}); w.pop("iters", None)
            open(O, "a").write(json.dumps(w) + "\n"); print(w, flush=True)
with ThreadPoolExecutor(int(J)) as ex: list(ex.map(one, [(p, q) for q in Q.split(",") for p in P]))
