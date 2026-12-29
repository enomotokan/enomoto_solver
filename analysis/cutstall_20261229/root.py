"""根だけの走: python3 root.py 出力.jsonl 並列数 腕,腕,... 種 制限秒 問題 [問題...] [--first=1] [--cap=秒 (1 走の実時間の打ち切り)]
問題は 名前、名前__q番号 (並べ替え。permute_mps.py)、または problems.json の組の名前 (all・p58)。腕は ARMS の名前。続きから回る。
木には入らない (ENOMOTO_MIP_NODE_LIMIT=1)。根のカットのループごとに、ラウンドの始めの (下界, 手間, 秒, 行の数) と止まった理由を残す。
--first=1 なら最初のループが終わったところで自分の子を止める (数えと下界だけが要るとき。根のヒューリスティクスを待たない)。
下界と手間を見るもので、秒の比べには使わない。"""
import json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; C = WT / ".miplib_cache"; SRC = Path(os.environ.get("CS_WT", WT.parent / "es_cs"))
T = "ENOMOTO_T_MIP_"; BIG = "1000000"
K1 = {T + "CUT_INTOBJ_STALL": BIG}
K2 = {**K1, T + "CUT_STALL": BIG, T + "CUT_ROUNDS": "300", T + "CUT_TIME_FRAC": "0.3"}
SEL = {"ENOMOTO_T_CUTSEL_MIN_REL": "0", "ENOMOTO_T_CUTSEL_MAXPAR": "0.95", "ENOMOTO_T_CUTSEL_GOODMAXPAR": "0.95", "ENOMOTO_T_CUTSEL_HIGHS_MAXPAR": "0.95", T + "ROOT_MAX_CUTS": "500"}
CLQ = {T + "CLIQUE_MAX": "1000"}
ARMS = {"D": {}, "K1": K1, "K2": K2, "S": SEL, "K2S": {**K2, **SEL}, "K1S": {**K1, **SEL},
        "K2A": {**K2, T + "ROOT_CUT_AGE": "10"},
        # 選び方の中身: Sn = 本数の上限だけ、Sr = 質の下限だけ、Sp = 平行度の上限だけ
        "Sn": {T + "ROOT_MAX_CUTS": "500"}, "Sr": {"ENOMOTO_T_CUTSEL_MIN_REL": "0"}, "Sp": {k: v for k, v in SEL.items() if "PAR" in k},
        # クリークの分離器の 1 巡の本数の上限 (型の割合 f を掛ける) を 100 → 1000
        "C": CLQ, "R": {T + "CUT_ROUNDS": "300"}, "SC": {**SEL, **CLQ}, "K2C": {**K2, **CLQ}, "K2SC": {**K2, **SEL, **CLQ}}
a = [x for x in sys.argv[1:] if not x.startswith("--")]; opt = dict(x[2:].split("=", 1) for x in sys.argv[1:] if x.startswith("--"))
out, np, arms, seed, tl = a[0], int(a[1]), a[2].split(","), a[3], a[4]; P = json.loads((D.parent / "binpackcut_20261229/problems.json").read_text())
names = [n for x in a[5:] for n in P.get(x, [x])]
key = lambda r: (r["p"], r["arm"], r["seed"], r["tl"])  # noqa: E731
done = {key(r) for r in map(json.loads, open(out))} if os.path.exists(out) else set(); LOCK = threading.Lock()
def mps_of(p):
    if "__q" not in p: return C / f"{p}.mps"
    b, q = p.split("__q"); f = C / "perm" / f"{p}.mps"; f.parent.mkdir(exist_ok=True)
    with LOCK:
        if not f.exists():
            subprocess.run([sys.executable, "-I", str(D.parent / "frac_20261226/permute_mps.py"), str(C / f"{b}.mps"), str(f) + ".part", q], check=True); os.rename(str(f) + ".part", f)
    return f
def one(j):
    p, arm = j
    if (p, arm, seed, tl) in done: return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(SRC / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=seed, ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_MIP_CUTSTOP_LOG="1")
    if "__q" in p: env["ENOMOTO_MIP_REORDER"] = "0"
    env.update(ARMS[arm]); t0 = time.time(); loops, cur, res, killed = [], [], {}, None
    with subprocess.Popen([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(mps_of(p)), tl, "1", "1e-4"], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace") as pr:
        w = threading.Timer(float(opt.get("cap", float(tl) + 200)), pr.kill); w.start()
        for s in pr.stdout:
            if s.startswith("CUTTK round "):
                m = re.match(r"CUTTK round (\d+) obj (\S+) tk (\d+) rows (\d+) nnz (\d+) total_tk (\d+) secs (\S+)", s)
                if m: cur.append([int(m[1]), float(m[2]), int(m[3]), int(m[4]), int(m[6]), float(m[7])])
            elif s.startswith("CUTFRAC round ") and cur:
                f = s.split(); cur[-1] += [int(f[6]), float(f[8])]
            elif s.startswith("CUTSTOP {"):
                loops.append(dict(stop=json.loads(s[8:]), rounds=cur)); cur = []
                if "first" in opt: killed = "first"; pr.kill(); break
            elif s.startswith("{"): res = json.loads(s)
            elif "panicked" in s: res["panic"] = s[:300]
        pr.stdout.close(); rc = pr.wait(); w.cancel()
    r = dict(p=p, arm=arm, seed=seed, tl=tl, rc=rc, killed=killed, status=res.get("status"), obj=res.get("objective"), bound=res.get("bound"), panic=res.get("panic"), loops=loops, unfinished=cur, wall=round(time.time() - t0, 1))
    with LOCK: open(out, "a").write(json.dumps(r) + "\n")
    s = loops[0]["stop"] if loops else {}
    print(time.strftime("%H:%M:%S"), p, arm, s.get("reason"), s.get("rounds"), s.get("obj0"), s.get("obj1"), s.get("t_loop"), f"wall {r['wall']}", flush=True)
with ThreadPoolExecutor(np) as ex: list(ex.map(one, [(p, x) for p in names for x in arms]))
print("all done")
