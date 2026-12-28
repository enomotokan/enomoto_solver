"""並べ替え (q1・q2) でブロックが見つからなくなる訳の切り分け (HEAD5 の依頼、2026-12-27)。
python3 ordchk.py 問題... (PYTHONPATH=<版>/python、先に dump.py で 問題・問題__q1・問題__q2 の前処理の後の問題を書いておく)
- 形: 前処理の後の問題 (×1・q1・q2) の行・列・非零の数と、問題全体の色の細分化の印。印が同じなら並べ替えただけの同じ問題とみられ、違えば同じ問題ではない。
- 検出: 前処理の後の ×1 の問題そのものと、それを並べ替えた 2 つを、前処理なしで解かせて `DWBOUND start:` を見る。違えば検出が並びに頼っている。"""
import gzip, os, re, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
import common as C
import scan as S
R = Path(__file__).resolve().parents[2]
def sig(Q, it=12):
    M, F, U = S._mix, S._fh, np.uint64; ri, ci = Q["ri"], Q["ci"]; hv = F(Q["va"])
    with np.errstate(over="ignore"):
        cc = M(M(F(Q["lb"]) + U(1)) ^ M(F(Q["ub"]) + U(2)) ^ Q["isint"].astype(U)) ^ F(Q["cost"]); rc = M(F(Q["rl"]) ^ M(F(Q["ru"]) + U(3)))
        for _ in range(it):
            a = np.zeros(Q["n"], U); np.add.at(a, ci, M(rc[ri] ^ hv)); b = np.zeros(Q["m"], U); np.add.at(b, ri, M(cc[ci] ^ hv ^ U(77))); cc = M(cc ^ a); rc = M(rc ^ b)
        return hex(int(cc.sum() ^ M(rc.sum() + U(1))) & (2**48 - 1)), len(np.unique(cc)), len(np.unique(rc))
def found(mps, pre):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DWBOUND="1vhcen", ENOMOTO_MIP_DWBOUND_TRACE="1")
    if not pre: e["ENOMOTO_MIP_NO_PRESOLVE"] = "1"
    q = subprocess.Popen([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", "1"], env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/"); sp = []
    for l in q.stdout:
        if l.startswith("DWSPLIT"): sp.append(re.sub(r"\t", " ", l)[:110])
        m = re.search(r"DWBOUND start: (.*?), work", l)
        if m: q.kill(); q.wait(); return m[1], sp
    q.wait(); return "木に入らず", sp
for p in sys.argv[1:] if __name__ == "__main__" else []:
    print("##", p, flush=True)
    for k in ("", "__q1", "__q2"):
        Q = C.load(p + k); print(f"  前処理の後 {k or '×1'}: 行 {Q['m']} 列 {Q['n']} 非零 {len(Q['va'])} 印・列の色・行の色 {sig(Q)}", flush=True)
    d = Path(tempfile.mkdtemp()); a = d / f"{p}.mps"; a.write_bytes(gzip.open(S.PRE / f"{p}.mps.gz").read())
    for s in ("元の並び", "1", "2"):
        f = a if s == "元の並び" else d / f"{p}_{s}.mps"
        if f != a: subprocess.run([sys.executable, "-I", str(R / "analysis/frac_20261226/permute_mps.py"), str(a), str(f), s], check=True)
        w, sp = found(f, False); print(f"  ×1 の前処理の後を並べ替え {s}: {w}", flush=True)
        for l in sp[:3]: print("     ", l.strip(), flush=True)
