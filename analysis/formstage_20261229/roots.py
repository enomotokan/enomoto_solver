"""根だけの数え: python3 roots.py 版の置き場 出力.jsonl 並列 秒 腕,腕,... [名前...]  (名前がなければ 256 問)。続きから回る。
腕は ENOMOTO_MIP_FORMSTAGE の値 (`x` を付けて根のカットの終わりで止める)。ログは環境変数 FS_LOG の下に置く。"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
R = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + "/../.."); V, OUT, PAR, TL, ARMS = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), sys.argv[5].split(",")
P = sys.argv[6:] or open(R + "/analysis/reform_20261229/1_flowsplit/names.txt").read().split(); LOG = os.environ["FS_LOG"]; os.makedirs(LOG, exist_ok=True)
P.sort(key=lambda p: os.path.getsize(f"{R}/.miplib_cache/{p}.mps"))  # 小さい問題から
EX = dict(x.split("=", 1) for x in os.environ.get("FS_ENV", "").split(",") if x); TAG = os.environ.get("FS_TAG", "")
done = {(d["p"], d["arm"]) for d in map(json.loads, open(OUT))} if os.path.exists(OUT) else set()
NUM = r"(-?[\d.]+(?:e[+-]?\d+)?|-?inf|NaN)"
def one(j):
    p, a = j; env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_T_MIP_SEED=os.environ.get("FS_SEED", "1"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_FORMSTAGE=a, ENOMOTO_MIP_DEBUG_ROWDEG="1", ENOMOTO_MIP_CUTSTOP_LOG="1", **EX)
    f = f"{LOG}/{p}_{a}{TAG}.log"; t = time.time(); r = dict(p=p, arm=a + TAG)
    with open(f, "w") as h:
        try: q = subprocess.run([sys.executable, f"{R}/analysis/rel240g_20261228/worker.py", "ours", f"{R}/.miplib_cache/{p}.mps", str(TL), "1", "1e-4"], env=env, stdout=subprocess.PIPE, stderr=h, text=True, cwd="/", timeout=2 * TL + 200)
        except subprocess.TimeoutExpired: q = None
    try: r["st"] = json.loads([l for l in q.stdout.splitlines() if l.startswith("{")][-1])["status"]
    except (AttributeError, IndexError): r["st"] = "crash" if q else "killed"
    r["wall"] = round(time.time() - t, 1); L = open(f, errors="replace").read().splitlines()
    for l in L:
        m = re.search(r"FORMSTAGE (root cuts begin|loop end|root cuts end): restarts 0, obj " + NUM + r", work ([\d.e+-]+), LP iters (\d+), cut rows (\d+)", l)
        k = m and {"root cuts begin": "b", "loop end": "l", "root cuts end": "e"}[m[1]]
        if m and k not in r: r[k] = [float(m[2]), float(m[3]), int(m[4]), int(m[5])]  # 下界・手間・反復・カットの行
        m = re.search(r"FORMSTAGE stage (\w+): restarts 0, (\d+) rounds, (\d+) portions, stop \((.*?)\), added \[(.*?)\], obj " + NUM + " -> " + NUM + r", work ([\d.e+-]+) \(root LP ([\d.e+-]+)\), LP iters (\d+), cut rows (\d+)", l)
        if m: r.setdefault("stages", []).append(dict(at=m[1], rounds=int(m[2]), why=m[4], added=m[5], o0=float(m[6]), o1=float(m[7]), work=float(m[8]), it=int(m[10]), rows=int(m[11]))); r["rootlp"] = float(m[9])
        if l.startswith("CUTSTOP {"):
            d = json.loads(l[8:]); r.setdefault("loops", []).append([d["reason"], d["rounds"], d["obj1"], d["ncuts"]]) if not d["restarts"] and not d["bg"] else None
        m = re.match(r"ROWDEG root end \(restarts 0\): .*?\) \| ?(.*)", l)
        if m: r["fam"] = {x.rsplit(" ", 1)[0]: sum(map(int, x.rsplit(" ", 1)[1].split("/"))) for x in re.findall(r"\w+ \d+/\d+/\d+", m[1])}
        if "panicked" in l or "cuts off the incumbent" in l or "MIP: warning" in l: r.setdefault("warn", []).append(l[:200])
    open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(p, r["arm"], r["st"], r["wall"], r.get("e"), flush=True)
with ThreadPoolExecutor(PAR) as ex: list(ex.map(one, [(p, a) for p in P for a in ARMS if (p, a + TAG) not in done]))
print("DONE")
