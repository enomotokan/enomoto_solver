"""HYNORM の負ける原因の診断: python analysis/hynormw_20261209/diag.py <名前> <種> <秒> <設定,...> <問題,...>
- 1 スレッド。設定は analysis/lcgtree_20261209/run.py の CFGS の名前。
- ENOMOTO_MIP_SBTRACE=500 (始めの 500 ノードの分枝の選び方) と ENOMOTO_MIP_HYDIAG=1 (分枝の点数の項の内訳) を付けて解き、
  diag_<名前>.jsonl に (問題, 設定, 種) ごとに 1 行 (結果・SBTRACE の行・HYDIAG の行) を足す。同じものがあれば飛ばす。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(WT / "analysis/lcgtree_20261209"))
import run_miplib_benchmark as rb  # noqa: E402
CFGS = {
    "def": {},
    "norm": {"ENOMOTO_MIP_HYNORM": "1"},
    "normp": {"ENOMOTO_MIP_HYNORM": "p"},
    "norme": {"ENOMOTO_MIP_HYNORM": "e"},
    "normf": {"ENOMOTO_MIP_HYNORM": "f"},
    "normg": {"ENOMOTO_MIP_HYNORM": "g"},
    "normeg": {"ENOMOTO_MIP_HYNORM": "eg"},
    "normh": {"ENOMOTO_MIP_HYNORM": "h"},
    "normeh": {"ENOMOTO_MIP_HYNORM": "eh"},
}
name, seed, tl = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
cfgs, probs = sys.argv[4].split(","), sys.argv[5].split(",")
OUT = D / f"diag_{name}.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["seed"]))
for p in probs:
    mps = rb.fetch(p, WT / ".miplib_cache")
    for c in cfgs:
        if (p, c, seed) in done: continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(CFGS[c]); env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_SBTRACE": "500", "ENOMOTO_MIP_HYDIAG": "1"})
        t0 = time.time()
        with tempfile.TemporaryFile("w+") as ef:
            try:
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"],
                                    cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=tl + 300)
                out = pr.stdout
            except subprocess.TimeoutExpired:
                out = ""
            ef.seek(0)
            tr, hd = [], []
            for l in ef:
                if l.startswith("SBTRACE "):
                    tr.append(l.split()[1:])
                elif l.startswith("MIP: HYDIAG "):
                    hd.append(l.strip()[5:])
        try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
        except Exception: res = {"status": "crash"}  # noqa: BLE001
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "cfg": c, "seed": seed, "tl": tl, "status": res.get("status"), "time": res.get("time"), "nodes": res.get("nodes"),
                                "obj": res.get("objective"), "wall": round(time.time() - t0, 2), "hydiag": hd, "trace": tr}) + "\n")
        print(p, c, res.get("status"), res.get("time"), res.get("nodes"), hd[-1:] if hd else "", flush=True)
