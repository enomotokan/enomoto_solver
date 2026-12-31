"""測り: python run.py 種類 スレッド 出力.jsonl 版の置き場 腕(,区切り、- は既定)  (環境変数 TL・SEEDS・PS=問題の組の上書き・PAR)
種類: root (節点 1、数えた手間を見るので並列でよい)、sec (直列、腕を回し順に)、p58 (×1・q1・q2、種 1、直列。q は全部の腕で REORDER=0)。
腕 = ENOMOTO_MIP_VBCUT の値。済んだ (問題, 版, 種, 腕) は飛ばす。sec・p58 は計測中の印を置く"""
import atexit, concurrent.futures as cf, json, os, re, subprocess, sys
R = os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")); kind, th, out, py, arms = sys.argv[1:6]; arms = arms.split(",")
G = os.environ.get; TL = G("TL", "300"); C = R + "/.miplib_cache/"
P16 = ("khb05250 neos-3627168-kasai radiationm18-12-05 supportcase7 neos-5195221-niemur p200x1188c neos-4954672-berkel unitcal_7 pg radiationm40-10-02 beasleyC3 "
       "neos-3656078-kumeu neos-4413714-turia lotsize mas76 qiu neos-1456979 timtab1").split()  # 最後の 2 問は過去に VB_IMPL で遅くなったもの (HEAD5 の依頼、測りの前に追加)
P = G("PS").split() if G("PS") else json.load(open(R + "/analysis/lcggain_20261208/p58.json")) if kind == "p58" else P16
W = [(p, v, s) for v in ((G("VS", "x1 q1 q2").split()) if kind == "p58" else ("x1",)) for s in map(int, G("SEEDS", "1").split()) for p in P]
def lpw(err):
    """最後の TICKS の行の LP の手間 (lp + lu + lum) と単体法の反復数"""
    m = re.findall(r"TICKS cpu .*? lp (\d+) .* lpit (\d+) lu (\d+) lum (\d+)", err)
    return [int(m[-1][0]) + int(m[-1][2]) + int(m[-1][3]), int(m[-1][1])] if m else None
def run(p, v, s, a):
    e = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=py, OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_LOG="1")
    if kind == "root": e["ENOMOTO_MIP_NODE_LIMIT"] = "1"
    if v != "x1": e["ENOMOTO_MIP_REORDER"] = "0"
    if a != "-": e["ENOMOTO_MIP_VBCUT"] = a
    f = C + (f"{p}.mps" if v == "x1" else f"perm_p58/{p}_{v}.mps"); k = dict(p=p, v=v, s=s, a=a, th=th)
    try: q = subprocess.run([sys.executable, R + "/analysis/rel240g_20261228/worker.py", "ours", f, TL, th, "1e-4"], cwd="/", env=e, capture_output=True, text=True, timeout=3 * float(TL) + 120)
    except subprocess.TimeoutExpired: return dict(k, status="hang")
    if q.returncode: return dict(k, status="crash", err=q.stderr[-300:])
    t = re.findall(r"TICKS cpu \S+ total (\d+)", q.stderr)
    return dict(k, tk=float(t[-1]) if t else None, lpt=lpw(q.stderr), st=[x[12:] for x in q.stderr.splitlines() if "MIP: VBCUT" in x][:4], **json.loads(q.stdout.splitlines()[-1]))
done = {(d["p"], d["v"], d["s"], d["a"]) for d in map(json.loads, open(out))} if os.path.exists(out) else set()
if kind != "root":
    M = subprocess.run(["git", "-C", R, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip() + "/measuring"
    open(M, "w").write(f"pid {os.getpid()}\nwhat VBCUT の秒 {kind} {th}T\n"); atexit.register(lambda: os.path.exists(M) and os.remove(M))
J = [(*w, a) for i, w in enumerate(W) for a in arms[i % len(arms):] + arms[:i % len(arms)] if (*w, a) not in done]
with open(out, "a") as f, cf.ThreadPoolExecutor(int(G("PAR", "4")) if kind == "root" else 1) as ex:
    for g in cf.as_completed([ex.submit(run, *j) for j in J]): f.write(json.dumps(g.result(), ensure_ascii=False) + "\n"); f.flush()
