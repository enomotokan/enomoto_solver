"""ENOMOTO_MIP_ZEROSIDE (暫定解がない間、目的を 0 にした根の問題を横で解く試作) の計測: python3 run.py 分 種 [問題...] → res.jsonl (続きから)。
版は /home/user/es_zero (先端 + zeroside.patch)。環境変数 TH = スレッド (既定 1。1 なら 3 本並列、4 なら 1 本ずつ)、TL = 秒 (既定 300)、OUT = 結果のファイル名、ARMS = 腕 (既定 def,z)。
環境変数 WT = 作業木の名前 (既定 es_zero、4T の版は es_zero4)。腕: def = 今の形、p = 4T で 1p、ps = 4T で 1ps、off = 切 (=0)、z = ENOMOTO_MIP_ZEROSIDE=1。問題の番号 + 種の偶奇で順を入れ替え、同じ (問題, 種) を続けて回す。
first = 最初の解の秒 (ログの外側の行)、incs = 外側の解の列 [秒, 値, 出どころ, ノード] の最初の 3 つと最後、side = ZEROSIDE のログ (始め・子の終わり・受け取り)。
sig = 解の列 (値・ノード) のハッシュ (同じ道かの目安)。問題は pentier_20261224 の 11・12 節の 25 問。ログは gapnow_vb/zeroside/ (push しない)。"""
import atexit, gzip, hashlib, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
A = sys.argv[1:]; sys.argv[1:] = ["1"]; D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "gapnow_20261223/vbcount")); import vbcount as V
WT = V.ROOT.parent / os.environ.get("WT", "es_zero"); O = D / os.environ.get("OUT", "res.jsonl"); L = V.FULL / "zeroside"; L.mkdir(exist_ok=True)
MIN, SEED, PS = float(A[0]), A[1], A[2:]; TL = int(os.environ.get("TL", "300")); TH = int(os.environ.get("TH", "1")); ARMS = os.environ.get("ARMS", "def,z").split(",")
ENV = {"def": {}, "off": {"ENOMOTO_MIP_ZEROSIDE": "0"}, "z": {"ENOMOTO_MIP_ZEROSIDE": "1"}, "z2": {"ENOMOTO_MIP_ZEROSIDE": "1"}, "p": {"ENOMOTO_MIP_ZEROSIDE": "1p"}, "ps": {"ENOMOTO_MIP_ZEROSIDE": "1ps"}, "v": {"ENOMOTO_MIP_ZEROSIDE": "1v"}, "v2": {"ENOMOTO_MIP_ZEROSIDE": "1v"}, "def2": {}}
LIST = """germanrr neos-1354092 ns1644855 csched007 app1-2 bab2 bab6 cmflsp50-24-8-8 cryptanalysiskb128n5obj14 irish-electricity ns1952667 peg-solitaire-a3 physiciansched3-3
neos-2075418-temuka neos-3988577-wolgan csched008 dano3_3 dano3_5 neos-3216931-puriri istanbul-no-cutoff dws008-01 neos-5093327-huahum s250r10 roi5alpha10n8 rail01""".split()
W = '''
import json, sys, time
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = bh._read_our_model(Path(sys.argv[1])); t = time.perf_counter(); r = m.solve(None, False, float(sys.argv[2]), None, None, int(sys.argv[3]))
print(json.dumps(dict({k: r[k] for k in ("status", "objective", "nodes")}, bound=r.get("best_bound", r.get("bound", r.get("dual_bound"))), time=time.perf_counter() - t, first=r.get("first_solution_time"))))
'''
def parse(t):
    I = [[float(m[3]), float(m[1]), m[4], int(m[2])] for m in re.finditer(r"^MIP: new incumbent (\S+) at node (\d+) \(([\d.]+)s\).*?\[(.*)\]", t, re.M)]
    return dict(n_inc=len(I), incs=I[:3] + I[3:][-1:], sig=hashlib.md5(json.dumps([[i[1], i[3]] for i in I]).encode()).hexdigest()[:8], side=[x[15:] for x in re.findall(r"^MIP: ZEROSIDE: .*", t, re.M)][:8])
LOCK = threading.Lock()
def pair(p):
    arms = list(ARMS); i = LIST.index(p) if p in LIST else 0
    if (i + int(SEED)) % 2: arms.reverse()
    if time.time() - V.T0 > MIN * 60: return
    f, _ = V.fetch(p)
    for a in arms:
        if (p, SEED, a, TL, TH) in done: continue
        env = {k: v for k, v in V.env0.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=str(WT / "python"), ENOMOTO_T_MIP_SEED=SEED, ENOMOTO_MIP_LOG="1", OPENBLAS_NUM_THREADS="1", **ENV[a])
        q = subprocess.run([sys.executable, "-c", W, str(f), str(TL), str(TH)], env=env, capture_output=True, text=True, errors="replace", cwd="/")
        gzip.open(L / f"{p}_s{SEED}_{a}_{TL}_t{TH}.log.gz", "wt").write(q.stderr)
        r = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
        r = dict(problem=p, seed=SEED, arm=a, tl=TL, th=TH, rc=q.returncode, **r, **parse(q.stderr))
        with LOCK: open(O, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(time.strftime("%H:%M:%S"), *r.values(), flush=True)
if __name__ == "__main__":
    if V.MARK.exists(): sys.exit("ほかの計測中")
    V.MARK.write_text(f"pid {os.getpid()}\nwhat gapnow zeroside\n"); atexit.register(lambda: V.MARK.unlink(missing_ok=True))
    done = {(r["problem"], r["seed"], r["arm"], r["tl"], r["th"]) for r in map(json.loads, open(O))} if O.exists() else set()
    with ThreadPoolExecutor(3 if TH == 1 else 1) as ex: list(ex.map(pair, PS or LIST))
    print("### 済み")
