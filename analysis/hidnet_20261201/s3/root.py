"""隠れた網の最後の確かめ (analysis/hidnet_20261201 の 11 節): P の外の大きな候補で、既定と ENOMOTO_MIP_HIDNET=a・c・ac を根だけ
(ENOMOTO_MIP_NODE_LIMIT=1) で比べる。1 スレッド。python analysis/hidnet_20261201/s3/root.py [同時に回す数 (既定 3)] [時間 (既定 900)]。
結果は root.jsonl ({problem, cfg, res, root_t, root_obj, rounds, cuts, detect, hidden, sep})。root_t・root_obj は最後の cut round の行の値"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

D = Path(__file__).resolve().parent
WT = D.parents[2]
OUT = D / "root.jsonl"
PROBS = ["neos-3627168-kasai", "nursesched-sprint02", "neos-5093327-huahum", "academictimetablesmall", "neos-5195221-niemur", "nursesched-medium-hint03",
         "physiciansched3-3", "cryptanalysiskb128n5obj14", "cryptanalysiskb128n5obj16", "neos-4300652-rahue", "highschool1-aigio", "gfd-schedulen180f7d50m30k18"]
CFGS = {"d": None, "a": "a", "c": "c", "ac": "ac"}
NPAR = int(sys.argv[1]) if len(sys.argv) > 1 else 3
TL = int(sys.argv[2]) if len(sys.argv) > 2 else 900
done = {(r["problem"], r["cfg"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
ROUND = re.compile(r"MIP: cut round (\d+): (\d+) cuts \(of \d+.*obj ([-\d.e+]+) \(([\d.]+)s\)")


def one(job):
    p, cfg = job
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_MIP_DEBUG_MCF": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_NODE_LIMIT": "1"})
    if CFGS[cfg]:
        env["ENOMOTO_MIP_HIDNET"] = CFGS[cfg]
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "1"],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 300)
        out, err = pr.stdout, pr.stderr
    except subprocess.TimeoutExpired as e:
        dec = lambda b: b.decode() if isinstance(b, bytes) else (b or "")
        out, err = dec(e.stdout), dec(e.stderr)
    res = next((json.loads(l) for l in out.splitlines()[::-1] if l.startswith("{")), None)
    lines = err.splitlines()
    # 主の根 (最初の cut round 0 から次の cut round 0 の前まで。再スタートの後の根は数えない)
    rounds = []
    for l in lines:
        m = ROUND.search(l)
        if m:
            if m.group(1) == "0" and rounds:
                break
            rounds.append((int(m.group(1)), int(m.group(2)), float(m.group(3)), float(m.group(4))))
    det = [l for l in lines if l.startswith("MCF detect")]
    hid = [l for l in lines if l.startswith("HIDNET nets")]
    sep = [re.match(r"MCF sep: (\d+) aggregations, (\d+) cands, ([\d.]+)s", l) for l in lines if l.startswith("MCF sep")]
    sep = [m.groups() for m in sep if m]
    row = {"problem": p, "cfg": cfg, "wall": round(time.time() - t0, 1), "res": res,
           "root_t": rounds[-1][3] if rounds else None, "root_obj": rounds[-1][2] if rounds else None, "rounds": len(rounds), "cuts": sum(r[1] for r in rounds),
           "detect": det[:2], "hidden": hid[:2],
           "sep": {"calls": len(sep), "aggs": sum(int(a) for a, _, _ in sep), "cands": sum(int(c) for _, c, _ in sep), "secs": round(sum(float(s) for _, _, s in sep), 3)}}
    with open(OUT, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(p, cfg, res and res.get("status"), res and res.get("root_bound"), row["root_t"], row["cuts"], row["sep"], flush=True)


jobs = [(p, c) for p in PROBS for c in CFGS if (p, c) not in done]
with ThreadPoolExecutor(NPAR) as ex:
    list(ex.map(one, jobs))
