"""くくり出し (`ENOMOTO_MIP_FACTOR`) の前後比べ (段階 3): 数題を既定 (def)・くくり出し (fac、`=1`、逓減で打ち切る)・打ち切らない (facu、`=1u`) で、1T・4T、種 1、60 秒で解く。
`ENOMOTO_MIP_LOG=1` のログから、前処理の後の大きさ (根の LP の行・自由な列・非零)、根の LP の反復・秒、カットの回り (本数と目的値)、
対称性の生成元・軌道、くくり出しの行を拾う。結果は cmp.jsonl に 1 回 1 行、ログは logs/<問題>_<設定>_<T>t.log.gz。既にある回は飛ばす。
使い方 (リポジトリの根から): python analysis/factor_20261202/cmp.py [出力の名前 [問題 ...]]"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
PROBS = ["comp07-2idx", "neos-5052403-cygnet", "ns1644855", "bab6", "neos-5093327-huahum", "germanrr", "physiciansched3-3", "sp97ar",
         "blp-ar98", "neos-860300", "academictimetablesmall", "nursesched-sprint02", "satellites2-40", "mushroom-best"]
CFGS = {"def": {}, "fac": {"ENOMOTO_MIP_FACTOR": "1"}, "facu": {"ENOMOTO_MIP_FACTOR": "1u"}}
TL = 60
# 引数: [出力の名前 (既定 cmp) [問題 ...]]
NAME = sys.argv[1] if len(sys.argv) > 1 else "cmp"
if len(sys.argv) > 2:
    PROBS = sys.argv[2:]
OUT = D / f"{NAME}.jsonl"
(D / "logs").mkdir(exist_ok=True)
done = {(r["problem"], r["cfg"], r["threads"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()


def parse(log):
    g = {}
    m = re.search(r"MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)", log)
    if m:
        g["root_rows"], g["root_cols"], g["root_nnz"] = map(int, m.groups())
    m = re.search(r"MIP: root LP (\S+) \((\d+) iters, ([\d.]+)s\)", log)
    if m:
        g["root_lp"], g["root_iters"], g["root_secs"] = float(m[1]), int(m[2]), float(m[3])
    rounds = re.findall(r"MIP: cut round (\d+): (\d+) cuts .*?obj (\S+) \(", log)
    if rounds:
        g["cut_rounds"] = len(rounds)
        g["cuts"] = sum(int(c) for _, c, _ in rounds)
        g["cut_obj"] = float(rounds[-1][2])
    m = re.search(r"MIP: symmetry: (\d+) generators, (\d+) orbits on (\d+) columns", log)
    if m:
        g["sym_gens"], g["sym_orbits"], g["sym_cols"] = map(int, m.groups())
    m = re.search(r"MIP: FACTOR: .*", log)
    if m:
        g["factor"] = m[0]
    return g


for p in PROBS:
    for th in (1, 4):
        for cfg, extra in CFGS.items():
            if (p, cfg, th) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_LOG": "1"}, **extra)
            t0 = time.time()
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                 "--time-limit", str(TL), "--threads", str(th)], cwd=WT, env=env, capture_output=True, text=True, timeout=TL * 4 + 120)
            last = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            final = json.loads(last[-1]) if last else None
            with gzip.open(D / "logs" / f"{NAME}_{p}_{cfg}_{th}t.log.gz", "wt") as f:
                f.write(pr.stderr)
            row = {"problem": p, "cfg": cfg, "threads": th, "seed": 1, "tl": TL, "final": final, **parse(pr.stderr), "wall": round(time.time() - t0, 1)}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            fz = final or {}
            print(p, cfg, th, fz.get("status"), fz.get("objective"), fz.get("bound"), row.get("root_secs"), row.get("root_iters"), row.get("sym_gens"), row["wall"], flush=True)
