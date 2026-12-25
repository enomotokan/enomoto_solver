"""SCIPGATE=os (根の locks・clique・vbounds を暫定解がないときだけにする既定) の副作用の広がり: python3 run.py 分 種 [問題...] → res.jsonl (続きから)。
版は /home/user/es_tip (2fa4f1897)、4T・TL 秒 (既定 300)、1 本ずつ。腕 os (既定のまま)・0 (ENOMOTO_MIP_SCIPGATE=0) を、問題の番号 + 種の偶奇で順を入れ替えて続けて回す。
first = 最初の解の秒。wins = locks・clique・vbounds の解が暫定解を良くした回 [ログの秒, 前, 後, 出どころ, ノード] (外側のログだけ。前が null なら最初の解)。
hs = 根のヒューリスティクスとしての秒 (主のスレッド)、par = 別スレッドのサブ MIP の秒。子の求解 (成分に分けた問題) のログも混ざる。
問題は PROOFPOOL の一覧 (analysis/heavyroot_20261225) から HEAD5 の挙げた 8 問と、改善の大きい残りのうち 300 秒で解き切れなさそうな 4 問 (neos-3075395-nile は 3 秒で解けたので puriri に替えた)。ログは gapnow_vb/scipgate/ (push しない)。"""
import atexit, gzip, json, os, re, subprocess, sys, time
from pathlib import Path
A = sys.argv[1:]; sys.argv[1:] = ["1"]; D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "gapnow_20261223/vbcount")); import vbcount as V
WT = V.ROOT.parent / "es_tip"; O = D / "res.jsonl"; L = V.FULL / "scipgate"; L.mkdir(exist_ok=True)
MIN, SEED, PS = float(A[0]), A[1], A[2:]; TL = int(os.environ.get("TL", "300"))
LIST = """satellites2-60-fs satellites2-40 map06 map18 neos-4805882-barwon neos-4260495-otere momentum1 sing326
neos-4722843-widden neos-5188808-nattai neos-3216931-puriri supportcase33""".split()
W = '''
import json, sys, time
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = bh._read_our_model(Path(sys.argv[1])); t = time.perf_counter(); r = m.solve(None, False, float(sys.argv[2]), None, None, 4)
print(json.dumps(dict({k: r[k] for k in ("status", "objective", "nodes")}, bound=r.get("best_bound", r.get("bound", r.get("dual_bound"))), keys=sorted(r), time=time.perf_counter() - t, first=r.get("first_solution_time"))))
'''
K = r"(locks|clique|vbounds)"
def parse(t):
    z = None; wins = []; n = 0
    for m in re.finditer(r"^MIP: new incumbent (\S+) at node (\d+) \(([\d.]+)s\).*?\[(.*)\]", t, re.M):
        n += 1
        if re.match(K, m[4]): wins.append([float(m[3]), z, float(m[1]), m[4], int(m[2])])
        z = float(m[1])
    hs = {}; par = {}
    for m in re.finditer(r"^MIP: root heuristic (" + K + r"[^:]*): (found|none) \(([\d.]+)s\)", t, re.M): hs[m[1]] = round(hs.get(m[1], 0) + float(m[4]), 2)
    for m in re.finditer(r"^MIP:   parallel sub-MIP \((" + K + r".*?)\): status .*?, ([\d.]+)s", t, re.M): par[m[1]] = round(par.get(m[1], 0) + float(m[3]), 2)
    return dict(n_inc=n, wins=wins, hs=hs, par=par)
if __name__ == "__main__":
    if V.MARK.exists(): sys.exit("ほかの計測中")
    V.MARK.write_text(f"pid {os.getpid()}\nwhat gapnow scipgate\n"); atexit.register(lambda: V.MARK.unlink(missing_ok=True))
    done = {(r["problem"], r["seed"], r["arm"], r["tl"]) for r in map(json.loads, open(O))} if O.exists() else set()
    for p in PS or LIST:
        arms = ["os", "0"]; i = LIST.index(p) if p in LIST else 0
        if (i + int(SEED)) % 2: arms.reverse()
        if time.time() - V.T0 > MIN * 60: break
        for a in arms:
            if (p, SEED, a, TL) in done: continue
            f, _ = V.fetch(p); env = {k: v for k, v in V.env0.items() if not k.startswith("ENOMOTO_")}
            env.update(PYTHONPATH=str(WT / "python"), ENOMOTO_T_MIP_SEED=SEED, ENOMOTO_MIP_LOG="1", OPENBLAS_NUM_THREADS="1", **({"ENOMOTO_MIP_SCIPGATE": "0"} if a == "0" else {}))
            q = subprocess.run([sys.executable, "-c", W, str(f), str(TL)], env=env, capture_output=True, text=True, errors="replace", cwd="/")
            gzip.open(L / f"{p}_s{SEED}_{a}_{TL}.log.gz", "wt").write(q.stderr)
            r = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), {"status": "crash"}); keys = r.pop("keys", None)
            if r.get("bound") is None: print("keys", keys)
            r = dict(problem=p, seed=SEED, arm=a, tl=TL, rc=q.returncode, **r, **parse(q.stderr)); open(O, "a").write(json.dumps(r) + "\n"); print(time.strftime("%H:%M:%S"), *r.values(), flush=True)
