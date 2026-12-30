"""秒の比べ (直列): python sec.py 組 スレッド 出力.jsonl 版の置き場 [腕 (b)]。組 = moved (根で段が伸びた 10 問、種 1〜3、両腕を交互)、p58 (元・q1・q2、種 1)、hit (数え上げで L が当たった問題、種 1〜3。環境変数 SEEDS で変える)
先に段ありで解き、段が 1 度も動かなければ道筋は同じなので切の側は回さない (same=1、比 1.00 と数える)。動けば続けて切の側を解く。q は両腕とも REORDER=0。上限は 60 秒 (環境変数 TL)。"""
import atexit, json, os, subprocess, sys
R = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")); kind, th, out, py = sys.argv[1:5]; arm = sys.argv[5] if len(sys.argv) > 5 else "b"; TL = float(os.environ.get("TL", "60"))
M = R + "/.git/measuring"; open(M, "w").write(f"pid {os.getpid()}\nwhat TABSTAGE の秒 {kind} {th}T\n"); atexit.register(lambda: os.path.exists(M) and os.remove(M))
HIT = "blp-ic98 neos8 nw04 qiu supportcase40 blp-ar98 leo2 leo1 sp98ar unitcal_7 neos-662469 dcmulti sp97ar seymour1 germanrr air05 rout neos-3627168-kasai uct-subprob neos-4722843-widden netdiversion".split()
P = json.load(open(R + "/analysis/lcggain_20261208/p58.json")); C = R + "/.miplib_cache/"
MV = "leo1 supportcase40 qiu dcmulti assign1-5-8 mas76 neos-1456979 neos-911970 ran14x18-disj-8 rout".split()  # 根で段が 1 回以上伸びた全問 (root_v2.jsonl の b)
W = [(p, "x1", s) for s in (1, 2, 3) for p in MV] if kind == "moved" else [(p, v, 1) for v in ("x1", "q1", "q2") for p in P] if kind == "p58" else [(p, "x1", s) for s in map(int, os.environ.get("SEEDS", "1 2 3").split()) for p in HIT]
def run(p, v, s, a):
    e = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=py, OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_LOG="1")
    if v != "x1": e["ENOMOTO_MIP_REORDER"] = "0"
    if a != "-": e["ENOMOTO_MIP_TABSTAGE"] = a
    f = C + (f"{p}.mps" if v == "x1" else f"perm_p58/{p}_{v}.mps")
    try: q = subprocess.run([sys.executable, R + "/analysis/rel240g_20261228/worker.py", "ours", f, str(TL), th, "1e-4"], cwd="/", env=e, capture_output=True, text=True, timeout=3 * TL + 120)
    except subprocess.TimeoutExpired: return dict(p=p, v=v, s=s, a=a, th=th, status="hang"), True
    r = json.loads(q.stdout.splitlines()[-1]) if q.returncode == 0 else dict(status="crash", err=q.stderr[-300:]); st = [x[14:] for x in q.stderr.splitlines() if "TABSTAGE: loop" in x]
    return dict(p=p, v=v, s=s, a=a, th=th, st=st, **r), bool(st) or q.returncode != 0
done = {(d["p"], d["v"], d["s"], d["a"]) for d in map(json.loads, open(out))} if os.path.exists(out) else set()
with open(out, "a") as f:
    for p, v, s in W:
        if kind != "moved" and (p, v, s, "-") in done: continue
        if kind == "moved":  # 両腕を必ず解き、順は問題と種で入れ替える
            for a in (("-", arm), (arm, "-"))[(MV.index(p) + s) % 2]:
                if (p, v, s, a) not in done: f.write(json.dumps(run(p, v, s, a)[0]) + "\n"); f.flush()
            continue
        r, ran = run(p, v, s, arm); f.write(json.dumps(r) + "\n"); o = run(p, v, s, "-")[0] if ran else dict(r, a="-", same=1); f.write(json.dumps(o) + "\n"); f.flush()
