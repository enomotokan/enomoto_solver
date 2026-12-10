"""LCG の成果を木で使う試作 (LCGACT・QREPRUNE) の手元の計測: python analysis/lcgtree_20261209/run.py <名前> <スレッド> <種,...> <秒> <設定,...> <問題,...>
- 設定は CFGS の名前。(問題, 種) ごとに設定を続けて解き (順は問題ごとにずらす)、res_<名前>.jsonl に 1 行ずつ足す。同じ (問題, 設定, 種) があれば飛ばす。
- 標準エラーの `LCGTREE:` の行 (スレッドごと) を行の lcgtree に、`LCGTHREAD:` の行を lcgthread に残す。
- 解き方は candp2 の run.py と同じ (scripts/run_miplib_benchmark.py --worker-ours、ENOMOTO_T_MIP_SEED)。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
CFGS = {
    "def": {},
    "act": {"ENOMOTO_MIP_LCGACT": "s"},
    "acti": {"ENOMOTO_MIP_LCGACT": "i"},
    "qr": {"ENOMOTO_MIP_QREPRUNE": "1"},
    "both": {"ENOMOTO_MIP_LCGACT": "s", "ENOMOTO_MIP_QREPRUNE": "1"},
    "actc": {"ENOMOTO_MIP_LCGACT": "c"},
    "actcr": {"ENOMOTO_MIP_LCGACT": "cr"},
    "norm": {"ENOMOTO_MIP_HYNORM": "1"},
    "normp": {"ENOMOTO_MIP_HYNORM": "p"},
    "normc": {"ENOMOTO_MIP_HYNORM": "c"},
    "normi": {"ENOMOTO_MIP_HYNORM": "i"},
    "norme": {"ENOMOTO_MIP_HYNORM": "e"},
    "normf": {"ENOMOTO_MIP_HYNORM": "f"},
    "normg": {"ENOMOTO_MIP_HYNORM": "g"},
    "normeg": {"ENOMOTO_MIP_HYNORM": "eg"},
    "normh": {"ENOMOTO_MIP_HYNORM": "h"},
    "normci": {"ENOMOTO_MIP_HYNORM": "ci"},
    "normeh": {"ENOMOTO_MIP_HYNORM": "eh"},
}
name, th, tl = sys.argv[1], sys.argv[2], float(sys.argv[4])
seeds = [int(s) for s in sys.argv[3].split(",")]
cfgs = sys.argv[5].split(",")
probs = sys.argv[6].split(",")
OUT = D / f"res_{name}.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["seed"]))
for i, p in enumerate(probs):
    mps = rb.fetch(p, WT / ".miplib_cache")
    for seed in seeds:
        order = cfgs[(i + seed) % len(cfgs):] + cfgs[:(i + seed) % len(cfgs)]
        for c in order:
            if (p, c, seed) in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(CFGS[c]); env["ENOMOTO_MIP_THREADS"] = th; env["ENOMOTO_T_MIP_SEED"] = str(seed)
            t0 = time.time()
            with tempfile.TemporaryFile("w+") as ef:
                try:
                    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", th],
                                        cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=tl + 300)
                    out = pr.stdout
                except subprocess.TimeoutExpired:
                    out = ""
                ef.seek(0)
                lt, lth = [], []
                for l in ef:
                    if l.startswith("LCGTREE: "):
                        try: lt.append(json.loads(l[9:]))
                        except Exception: pass  # noqa: BLE001
                    elif l.startswith("LCGTHREAD: "):
                        try: lth.append(json.loads(l[11:]))
                        except Exception: pass  # noqa: BLE001
            try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
            except Exception: res = {"status": "crash"}  # noqa: BLE001
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "th": th, "cfg": c, "seed": seed, "tl": tl, "status": res.get("status"), "time": res.get("time"), "nodes": res.get("nodes"),
                                    "obj": res.get("objective"), "bound": res.get("bound"), "wall": round(time.time() - t0, 2), "lcgtree": lt, "lcgthread": lth[-1:] }) + "\n")
