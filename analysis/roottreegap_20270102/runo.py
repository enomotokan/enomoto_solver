"""(やり直しの得の出所を分ける版 (HEAD5 の依頼)。1T。腕 def、force = 500・4500・35000 節で木を捨ててやり直す、nocut = force と同じだがやり直した根でカットのループを回さない (持ち込んだ行・擬似費用・解はそのまま)、alt = 木を捨てずに同じ節の数で根の LP に戻り、根のカットのループを続けて足した行を全部の節に使う (ENOMOTO_MIP_ALTROOT=1 を節の数で起こす)。→ origin.jsonl。ログは全部残す)
(元の説明: early = 木に入った直後 (1・2・3 節) に 3 回やり直す、木で学ぶ物を持ち越さない形。long = やり直さず、根のカットの回数・時間・停滞の上限を外す)
木を 500・4500・35000 節で必ずやり直させる実験: python3 runf.py <スレッド> <種,…> <秒> → force.jsonl、logs/force*_*.log.gz。診断版 (diag.patch、ENOMOTO_RTG_FORCE)。
腕 def = 既定、force = 既定 + 全部の求解を通した節の累計が 500・4500・35000 に届いたら必ずやり直す。最適値は渡さない。1T は 4 本並べ (同じ問題・種の 2 腕を隣り合わせ)、4T は直列で計測中の印を置く。腕の順は種で入れ替える。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from common import *
while os.path.exists("/tmp/claude-0/s/447483074584/scratchpad/hold"): time.sleep(2) # push の切れ目 (測る前に待つ)
TH, SEED, TL = sys.argv[1], sys.argv[2].split(","), sys.argv[3]; W = Path("/home/user/es_rtgd"); OUT = D / "origin.jsonl"; P = "neos-3024952-loue uct-subprob n3div36 leo1".split()
if TH != "1":
    M = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"; M.write_text(f"pid {os.getpid()}\nwhat roottreegap runf\n"); atexit.register(lambda: M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n") and M.unlink()); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
done = {(r["problem"], r["arm"], r["seed"], r["th"], r["tl"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
def one(q):
    s, p, a = q
    if (p, a, s, TH, TL) in done: return
    E = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": s, "ENOMOTO_MIP_REL_GAP": "1e-4", "ENOMOTO_MIP_THREADS": TH, "ENOMOTO_MIP_TCTRACE": "1"} | {"force": {"ENOMOTO_RTG_FORCE": "500,4500,35000"}, "nocut": {"ENOMOTO_RTG_FORCE": "500,4500,35000", "ENOMOTO_RTG_NOCUT": "1"}, "alt": {"ENOMOTO_MIP_ALTROOT": "1", "ENOMOTO_RTG_ALT": "500,4500,35000"}}.get(a, {})
    r = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", TL, "--threads", TH], env=E, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/", timeout=float(TL) * 3 + 100)
    L = r.stdout.splitlines(); j = next((json.loads(l) for l in L if l.startswith("{")), {}); gzip.open(D / f"logs/origin{TH}_{p}_{a}_{s}.log.gz", "wt").write("\n".join(L))
    R = dict(problem=p, arm=a, seed=s, th=TH, tl=TL, rc=r.returncode, status=j.get("status"), obj=j.get("objective"), bound=j.get("bound"), nodes=j.get("nodes"), time=j.get("time"), forced=[l for l in L if l.startswith(("RTGFORCE", "RTGNOCUT", "MIP: ALTROOT turn"))], natural=sum(l.startswith("MIP: TREE restart") for l in L) - sum(l.startswith("RTGFORCE") for l in L)); open(OUT, "a").write(json.dumps(R) + "\n"); print(short(p), a, s, TH, R["status"], R["bound"], R["obj"], R["nodes"], len(R["forced"]), R["natural"], flush=True)
J = [(s, p, a) for s in SEED for p in P for a in (("def", "force", "nocut", "alt") if SEED.index(s) % 2 == 0 else ("alt", "nocut", "force", "def"))]
with ThreadPoolExecutor(4 if TH == "1" else 1) as ex: list(ex.map(one, J))
