"""EXACT=1 と 2 で、前処理後の問題 (根の最初の前処理) が 1 バイトでも変わる問題を数える: python3 predump.py 作業木 出力.jsonl [並列] [札=値 …]。札を渡すと、既定とその札で比べる。P58 × (元・並べ替え 1・2)、1T、REORDER=0"""
import filecmp, json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; ARM = dict(a.split("=", 1) for a in sys.argv[4:]); SRC, O = Path(sys.argv[1]).resolve(), sys.argv[2]; P = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
def one(u):
    p, q = u; src = WT / f".miplib_cache/{p}.mps"
    with tempfile.TemporaryDirectory() as t:
        m = src
        if q: m = Path(t) / "p.mps"; subprocess.run([sys.executable, "-I", str(WT / "analysis/frac_20261226/permute_mps.py"), str(src), str(m), str(q)], check=True)
        fs = []
        for v in "12":
            f = Path(t) / f"o{v}.mps"; fs.append(f); env = {k: w for k, w in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=str(SRC / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(f), ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1") | ((ARM if v == "2" else {}) if ARM else dict(ENOMOTO_T_COEF_TIGHTEN_EXACT=v))
            try: subprocess.run([sys.executable, str(WT / "analysis/rel240g_20261228/worker.py"), "ours", str(m), "200", "1", "0.0001"], cwd="/", env=env, capture_output=True, timeout=260)
            except subprocess.TimeoutExpired: pass
        e = [f.exists() for f in fs]; return dict(p=p, q=q, s="同じ" if all(e) and filecmp.cmp(*fs, shallow=False) else "変わる" if all(e) else "書き出しなし" if not any(e) else "片方だけ")
with ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 4) as ex:
    for r in ex.map(one, [(p, q) for q in (0, 1, 2) for p in P]):
        open(O, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); r["s"] != "同じ" and print(r, flush=True)
print("### 済み")
