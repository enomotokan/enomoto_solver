"""試作 ENOMOTO_MIP_PENTIER の比べ: python3 cmp.py 分 種 [問題...] → res_cmp.jsonl (続きから)
腕 tk0 = p の試しの手間を全体の手間の合計に残す形 (`PENTIER_TK=0`、10 節)。口のある試作の版だけで意味がある (最終形の tk_fix.patch には口がないので on と同じになる)。
腕 (部品を足していく入れ子): def = 切 (`PENTIER=0`。2026-12-25 に p が既定になる前の既定)、on = 環境変数なし (既定)、t = 根の LP の後の trivial だけ (入れ子の外)、p = 前処理の中の FJ だけ、nolp = p + 根の LP の後の trivial・FJ、all = PENTIER=1 (さらに LP + 丸め・RENS)。1T・300 秒 (環境変数 TL)。版は es_pen (同じ .so で環境変数だけ変える)。
1 つの (問題, 種) の腕は同じ台で続けて回し、問題は 3 問ずつ並べる。pen = ログの PENTIER の行 (段・試し・当たり・手間)。
inc = [起動からの実時間, 目的値, 出どころ] (成分に分けた問題では小さい成分の解も混ざる。最後の値は objective を見る)。
環境変数 P58=scan: P58 (mc11・timtab1・noswot 抜き 55 問) を nolp だけ 90 秒で → res_p58scan.jsonl (どの問題で試しが走るかを数える)。
P58=1: そのうち pen の行がある問題だけを def・p・nolp で → res_p58.jsonl (残りは試作のコードを通らず道が同じ)。環境変数 ARMS=def,p,nolp で腕を絞る。
P58=1 では腕の順は問題ごとに入れ替える。
環境変数 JOBS = 並べる問題の数 (既定は 1T 3・4T 1)。TH=4 なら 4 スレッドで 1 問ずつ → res_cmp_t4.jsonl・res_p58_t4.jsonl。WT = ビルド済みの作業木 (省けば ../es_pen)。
TAG=名前: 出力とログの名前に足す (版や組を分ける。例 TAG=_w → res_cmp_w.jsonl)。
viol・intv・dobj = 返した解を元の MPS で確かめた違反・整数からのずれ・目的値の差 (w.py)。"""
import atexit, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; A = sys.argv[1:]; sys.argv[1:] = A[:1]
sys.path.insert(0, str(D.parent / "gapnow_20261223/vbcount"))
import vbcount as V
GOOD = "supportcase42 neos-935234 neos-983171 neos-933966 neos-555424 trento1".split()
RISK = "core2536-691 nursesched-medium04 nursesched-medium-hint03 nursesched-sprint-late03".split()
INF = "neos-5107597-kakapo neos-3216931-puriri neos-4532248-waihi dws008-01 neos-3665875-lesum neos-5182409-nasivi uct-subprob mad neos-5193246-nerang".split()
ARMS = {"def": "0", "on": None, "p": "p", "t": "t", "nolp": "ptf", "all": "1", "tk0": "p"}
P58 = os.environ.get("P58"); SCAN = P58 == "scan"
if P58: os.environ.setdefault("ARMS", "nolp" if SCAN else "def,p,nolp"); GOOD = P55 = [w for l in open(D.parent / "rowsymh_20261210/p58.txt") if l.strip() and not l.startswith("#") for w in l.split()[:1] if w not in ("mc11", "timtab1", "noswot")]; RISK = []; INF = []
if P58 == "1": GOOD = [r["problem"] for r in map(json.loads, open(D / "res_p58scan.jsonl")) if r["pen"]]
if os.environ.get("ARMS"): ARMS = {k: ARMS[k] for k in os.environ["ARMS"].split(",")}
if __name__ == "__main__":
    SEED = A[1]; TH = os.environ.get("TH", "1"); TAG = os.environ.get("TAG", ""); TL = int(os.environ.get("TL", "90" if SCAN else "300")); PS = A[2:] or GOOD + RISK + INF
    if V.MARK.exists(): sys.exit("ほかの計測中")
    V.MARK.write_text(f"pid {os.getpid()}\nwhat gapnow pentier cmp\n"); atexit.register(lambda: V.MARK.unlink(missing_ok=True))
    WT = Path(os.environ.get("WT") or V.ROOT.parent / "es_pen").resolve(); W = V.FULL / "pentier"; W.mkdir(parents=True, exist_ok=True); O = D / ("res_p58scan.jsonl" if SCAN else "res_p58.jsonl" if P58 else "res_cmp.jsonl").replace(".jsonl", TAG + (".jsonl" if TH == "1" else f"_t{TH}.jsonl"))
    so = next((WT / 'python/enomoto_solver').glob('_core*.so'))
    if so.read_bytes() != (WT / 'target/release/lib_core.so').read_bytes(): sys.exit('.so が target/release と違う')
    env = {k: v for k, v in V.env0.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=SEED)
    done = {(r["problem"], r["seed"], r["arm"], r["tl"]) for r in map(json.loads, open(O))} if O.exists() else set()
    def arm(p, a, f):
        t0 = time.time(); inc = []; pen = []; en = dict(env, **({"ENOMOTO_MIP_PENTIER": ARMS[a]} if ARMS[a] else {}), **({"ENOMOTO_MIP_PENTIER_TK": "0"} if a == "tk0" else {}))
        q = subprocess.Popen([sys.executable, str(D / "w.py"), str(f), str(TL), TH], env=en, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", cwd="/")
        out = []; th = threading.Thread(target=lambda: out.append(q.stdout.read())); th.start()
        with open(W / f"{p}_{a}_s{SEED}_t{TL}{TAG}{"" if TH == "1" else "_th" + TH}.err", "w") as g:
            for l in q.stderr:
                w = time.time() - t0; g.write(f"[{w:8.2f}] {l}"); m = re.match(r"MIP: new incumbent (\S+) at node (\d+) .*\[(.*)\]", l)
                if m: inc.append([round(w, 2), float(m[1]), m[3]])
                if re.match(r"MIP: PENTIER( P)?:", l): pen.append(l[5:].strip())
        q.wait(); th.join(); x = next((json.loads(l) for l in reversed(out[0].splitlines()) if l.startswith("{")), {"status": "crash"})
        return dict(rc=q.returncode, wall=round(time.time() - t0, 1), **{k: x.get(k) for k in ("status", "objective", "bound", "nodes", "time", "first_solution_time", "viol", "intv", "dobj")}, pen=pen, inc=inc)
    def job(p):
        todo = [a for a in ARMS if (p, SEED, a, TL) not in done]
        if not todo or time.time() - V.T0 > V.MIN * 60: return
        m, tmp = V.fetch(p)
        if P58 == "1" and PS.index(p) % 2: todo = [a for a in todo if a != "def"] + [a for a in todo if a == "def"]
        for a in todo:
            r = dict(problem=p, seed=SEED, arm=a, tl=TL, **arm(p, a, m))
            with V.LOCK:
                open(O, "a").write(json.dumps(r) + "\n"); print(time.strftime("%H:%M:%S"), p, a, r["status"], r["objective"], r["time"], r["pen"][-1:] , flush=True)
        if tmp: m.unlink(missing_ok=True)
    with ThreadPoolExecutor(int(os.environ.get("JOBS", "3" if TH == "1" else "1"))) as ex: list(ex.map(job, PS))
