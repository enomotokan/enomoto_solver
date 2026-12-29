"""カットを足した LP から始めた木と足さない木の比べ (依頼の 2 の (c)): python tree.py 出力.jsonl 並列数 秒 接頭辞[:腕,腕] ...
腕: base (今の根の LP)・cut (vpc.py の全部のカット)・cut1 (1 段目だけ)・obj (目的の行だけ、対照)。種 1〜3、1 スレッド。
木だけを比べるため、前処理・分離・再スタートは切り、最適値を打ち切り値として渡す (どの腕も同じ)。最適値は problems.json"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; W = D.parent / "rel240g_20261228/worker.py"; OPT = json.loads((D / "problems.json").read_text())["opt"]
out, par, tl = D / sys.argv[1], int(sys.argv[2]), sys.argv[3]; J = []; SEEDS = [int(x) for x in os.environ.get("SEEDS", "1,2,3").split(",")]
for a in sys.argv[4:]:
    p, _, arms = a.partition(":"); J += [(p, arm, s) for s in SEEDS for arm in (arms.split(",") if arms else ["base", "cut", "cut1", "obj"])]
done = {(r["prefix"], r["arm"], r["seed"], r["tl"]) for r in map(json.loads, open(out))} if out.exists() else set()
def one(a):
    p, arm, s = a; name = Path(p).name
    if (name, arm, s, tl) in done: return
    opt = OPT[name.split("@")[0]]; env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_NO_PRESOLVE="1", ENOMOTO_MIP_NO_CUTS="1", ENOMOTO_MIP_NO_RESTART="1", ENOMOTO_MIP_NO_TREE_SEP="1", ENOMOTO_MIP_COMPSPLIT="0",
               ENOMOTO_MIP_CUTOFF=repr(opt + 1e-6 * max(1, abs(opt))), ENOMOTO_MIP_LOG="1")
    pr = subprocess.run([sys.executable, str(W), "ours", f"{p}_{arm}.mps", tl, "1", "1e-4"], env=env, cwd="/", capture_output=True, text=True)
    try: r = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except IndexError: r = dict(status="crash")
    m = re.findall(r"RANGECHK: dual simplex iterations (\d+)", pr.stderr); r = dict(prefix=name, arm=arm, seed=s, tl=tl, **r, iters=int(m[-1]) if m else None); (Path(os.environ["DB_LOG"]) / f"tree_{name}_{arm}_{s}.log").write_text(pr.stderr)
    open(out, "a").write(json.dumps(r) + "\n"); print(name, arm, s, r["status"], r.get("nodes"), r.get("bound"), round(r.get("time") or -1, 1), r['iters'], flush=True)
with ThreadPoolExecutor(par) as ex: list(ex.map(one, J))
