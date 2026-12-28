"""LPCONF の数え: python3 run.py <版> <結果.jsonl> <並列> [問題...]。済みは飛ばす。1T・種 1・600 秒まで"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]
P58 = sorted({j[0].split("__")[0] for j in json.load(open(M / "analysis/frac_20261226/jobs_oq_t1.json"))})
WEAK = "neos-3754480-nidda app1-2 neos-4300652-rahue satellites2-40 comp21-2idx dws008-01 nexp-150-20-8-5 glass-sc rococoB10-011000 brazil3 b1c1s1 neos-5188808-nattai neos-4954672-berkel atlanta-ip neos-1354092 neos-3024952-loue cost266-UUE uct-subprob mad neos-3656078-kumeu germanrr seymour neos-4338804-snowy lotsize".split()
def parse(l):
    if "LPCONF {" not in l: return None
    try: return json.loads(l[l.index("LPCONF {") + 7:])
    except json.JSONDecodeError: return {"arm": "broken", "raw": l}
if __name__ == "__main__":
    O = D / sys.argv[2]; P = sys.argv[4:] or P58 + WEAK
    done = {json.loads(l)["p"] for l in open(O)} if O.exists() else set()
    def one(p):
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=sys.argv[1], ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LPCONF="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_CUT_ROUNDS="100000")
        try:
            q = subprocess.run([sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(M / f".miplib_cache/{p}.mps"), "--time-limit", "600", "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", cwd="/", timeout=1200)
            L = q.stderr.splitlines() + q.stdout.splitlines(); rc = q.returncode
        except subprocess.TimeoutExpired as e:
            L = (e.stderr or b"").decode(errors="replace").splitlines(); rc = "timeout"
        r = dict(p=p, rc=rc, arms=[a for a in map(parse, L) if a], tail=[l for l in L if "panicked" in l or l.startswith("{")][-2:] or L[-1:])
        with open(O, "a") as f: f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(p, rc, len(r["arms"]), flush=True)
    with ThreadPoolExecutor(int(sys.argv[3])) as ex: list(ex.map(one, [p for p in P if p not in done]))
    print("終わり")
