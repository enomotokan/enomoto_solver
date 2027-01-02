"""腕を並べて解く: python3 run.py <出力.jsonl> <秒> <スレッド> <種,..> <並列> <腕,..> <問題の一覧のファイル | 問題,..> → 出力.jsonl と、その隣の logs/ (走の間はリポジトリの外に書き、区切りで写す)
腕 (名=MPS とも書ける): a = 元の MPS、b = HiGHS の前処理の後 (mkb.py)、q1・q2 = a の行と列を並べ替えたもの (../frac_20261226/permute_mps.py)、b1 = b の並べ替え。
REORDER=0 は環境変数 PSW_REORDER0=1 で全部の腕に付ける (段 2)。並列 1 のときは計測中の印を置く。済んだ組は飛ばす。組の順は 問題 → 種 → 腕 (腕は続けて交互)。"""
import atexit, gzip, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; C = W / ".miplib_cache"; HP = Path("/home/user/psw/hp"); PM = Path("/home/user/psw/perm"); PM.mkdir(exist_ok=True, parents=True)
out, TL, T, seeds, K, arms, P = Path(sys.argv[1]), float(sys.argv[2]), sys.argv[3], sys.argv[4].split(","), int(sys.argv[5]), sys.argv[6].split(","), sys.argv[7]
P = Path(P).read_text().split() if Path(P).is_file() else P.split(","); (out.parent / "logs").mkdir(exist_ok=True); L = threading.Lock(); R0 = os.environ.get("PSW_REORDER0") == "1"
if K == 1:
    MK = Path(subprocess.run(["git", "-C", str(D), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
    MK.write_text(f"pid {os.getpid()}\nwhat preswap run\n"); atexit.register(lambda: MK.unlink(missing_ok=True))
V = (Path("/home/user/psw/VERSION").read_text().strip())  # ビルドした版 (HEAD ではない)
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH="/home/user/psw/python", ENOMOTO_MIP_LOG="1") | (dict(ENOMOTO_MIP_REORDER="0") if R0 else {})
XP = {a.split("=")[0]: Path(a.split("=")[1]) for a in arms if "=" in a}; arms = [a.split("=")[0] for a in arms]  # 腕は 名=MPS とも書ける (1 問だけの試し)
def mps(p, a):
    if a in XP: return XP[a]
    if a in "ab": return C / f"{p}.mps" if a == "a" else HP / f"{p}__hp.mps"
    s, k = mps(p, "b" if a[0] == "b" else "a"), a[-1]; f = PM / f"{s.stem}__q{k}.mps"
    if not f.exists(): subprocess.run([sys.executable, "-I", str(W / "analysis/frac_20261226/permute_mps.py"), str(s), str(f), k], check=True)
    return f
def parse(e):
    """ログから: 根の LP の大きさ (初め・最後)、根の LP の値 (初め)、根のカットの後の値 (初め)、手間 (ticks、並列の台でも揺れない物差し)、反復、再スタートの回数"""
    g = {}; f = lambda r: re.findall(r, e)
    z = [tuple(map(int, x)) for x in f(r"MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)")]
    if z: g["size0"], g["size1"] = z[0], z[-1]
    x = f(r"MIP: root LP (-?[\d.]+e-?\d+) \((\d+) iters"); y = f(r"MIP: cut loop done: .*? obj (-?[\d.e-]+) -> (-?[\d.e-]+)")
    if x: g["lp0"] = float(x[0][0]); g["lp1"] = float(x[-1][0])
    if y: g["cut0"] = float(y[0][1]); g["cut1"] = float(y[-1][1])
    k = f(r"MIP: TICKS cpu ([\d.]+) total")
    if k: g["work"] = float(k[-1])
    g["restarts"] = max([int(v) for v in f(r"restarts=(\d+) tid")] or [0]); m = f(r"REORDER h gate: .*?; (\w+)"); g["gate"] = m[0] if m else None
    return g
def one(j):
    while Path('/home/user/psw/PAUSE').exists(): time.sleep(2)  # push の間は新しい走を始めない
    p, s, a = j; f = mps(p, a)
    if a[0] == "b" and a not in XP and not f.exists(): return print(p, a, "b の MPS なし", flush=True)
    q = subprocess.run([sys.executable, str(W / "analysis/rel240g_20261228/worker.py"), "ours", str(f), str(TL), T, "1e-4"], env=env | dict(ENOMOTO_T_MIP_SEED=s), capture_output=True, text=True, errors="replace", cwd="/")
    r = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), dict(status="crash", rc=q.returncode, err=q.stderr[-300:]))
    with gzip.open(out.parent / "logs" / f"{out.stem}_{p}_{a}_s{s}.log.gz", "wt") as g: g.write(q.stdout + "\n".join(l[:400] for l in q.stderr.splitlines()))
    r = dict(p=p, arm=a, seed=int(s), T=int(T), tl=TL, r0=R0, ver=V) | r | parse(q.stderr)
    with L: open(out, "a").write(json.dumps(r) + "\n"); print(p, a, s, r["status"], r.get("objective"), r.get("bound"), r.get("nodes"), round(r.get("time", 0), 1), r.get("work"), flush=True)
done = {(r["p"], str(r["seed"]), r["arm"]) for r in map(json.loads, open(out))} if out.exists() else set()
with ThreadPoolExecutor(K) as ex: list(ex.map(one, [(p, s, a) for p in P for s in seeds for a in arms if (p, s, a) not in done]))
print("RUNDONE", flush=True)
