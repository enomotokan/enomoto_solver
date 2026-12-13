"""zero-half が効く問題があるかの短い確かめ (HEAD5 の依頼 2026-12-13): python analysis/worse_dual2_20261212/zhcheck.py [並べる数]
zero-half が働く (intsmall ≥ 0.5、analysis/cutmixz_20261120/zscan.jsonl) 問題から選んだ組 × {def, zh (ENOMOTO_MIP_NO_ZEROHALF=0), zha (ENOMOTO_MIP_ZH_ADAPT=1、14 節)} × 1T × 種 1 × 120 秒。
根の下界 (root_bound)・木に入る時刻・最後の下界・時間を zhcheck.jsonl に。"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
PROBS = ["seymour", "cvs16r128-89", "glass-sc", "graph20-20-1rand", "comp21-2idx", "eil33-2", "neos-1354092", "sorrell3", "wachplan", "mzzv42z",
         "hypothyroid-k1", "neos-3024952-loue", "academictimetablesmall", "qap10"]
PROBS = [p for p in PROBS if (WT / ".miplib_cache" / f"{p}.mps").exists()]
CFG = {"def": {}, "zh": {"ENOMOTO_MIP_NO_ZEROHALF": "0"}, "zha": {"ENOMOTO_MIP_ZH_ADAPT": "1"}}
OUT = D / "zhcheck.jsonl"
done = {(r["problem"], r["cfg"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
def run(key):
    p, c = key
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", **CFG[c])
    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", "120", "--threads", "1"],
                        cwd=WT, env=env, capture_output=True, text=True, timeout=600)
    try:
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash"}
    m = re.search(r"^TRSTAT: tree start outer ([0-9.]+)", pr.stderr, re.M)
    lp = re.search(r"^MIP: cut loop done: .* obj (\S+) -> (\S+)", pr.stderr, re.M)
    r = {"problem": p, "cfg": c, **{k: res.get(k) for k in ("status", "objective", "bound", "time", "root_bound", "root_lp_value")},
         "tree_start": float(m.group(1)) if m else None, "cut_loop_obj": float(lp.group(2)) if lp else None,
         "zh_adapt": [l[:160] for l in pr.stderr.splitlines() if "ZH_ADAPT" in l][:2]}
    with open(OUT, "a") as f:
        f.write(json.dumps(r) + "\n")
    print(r, flush=True)
with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 2) as ex:
    list(ex.map(run, [(p, c) for p in PROBS for c in CFG if (p, c) not in done]))
