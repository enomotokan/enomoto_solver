"""(3) P58 のうち (2) で測っていない 42 問: python p58.py <版> <結果.jsonl> [腕...]。環境変数 P58_T (スレッド、既定 1)・P58_SEED (既定 1)。60 秒、直列。同じ問題の腕は続けて (順は乱数)。済みは飛ばす。
結果の形は solve.py と同じで、ssum.py で読める (end・heur・inc は成分の行も混ざる)"""
import gzip, json, os, random, re, subprocess, sys, tempfile
from pathlib import Path
from root import CTL, HIT, M

ver, out, arms = sys.argv[1], Path(sys.argv[2]), sys.argv[3:] or ["n", "a"]


def digest(e):
    """ログから: 最初の根のカットの終わり、根の解探し (名前 → [命中, 回数])、暫定解の列 [値, 節, 秒, 名前]、RENS・RINS の固定の割合"""
    end = next((json.loads(l[6:]) for l in e.splitlines() if l.startswith('LPCUT {"end"')), None)
    h = {}
    for n, r in re.findall(r"MIP: root heuristic (.+?): (found|none)", e):
        c = h.setdefault(n, [0, 0])
        c[0] += r == "found"
        c[1] += 1
    inc = [[float(v), int(n), float(t), w] for v, n, t, w in re.findall(r"MIP: new incumbent (\S+) at node (\d+) \((\S+?)s\) \[(.*)\]", e)]
    return dict(
        end={k: end[k] for k in ("end", "obj", "frac", "free_int", "fixed", "rc_opt", "n", "m", "limit", "rounds")} if end else None,
        heur=h, inc=inc, after=re.findall(r"after root heuristics: incumbent (\S+) \((\S+?)s\)", e),
        rens=[float(x) for x in re.findall(r"SUBFIX RENS try \d+: target \S+, fixing rate ([0-9.]+)", e)],
        rins=[float(x) for x in re.findall(r"RINS \(HiGHS fill\): fixing rate \S+ from agreeing columns, ([0-9.]+)", e)],
    )


R = {(r["p"], r["s"], r["arm"]) for r in map(json.loads, out.open())} if out.exists() else set()
T, SEED = os.environ.get("P58_T", "1"), int(os.environ.get("P58_SEED", "1"))
D = Path(tempfile.gettempdir()) / "lpcut_p58"
D.mkdir(exist_ok=True)
for p in json.loads((M / "analysis/lcggain_20261208/p58.json").read_text()):
    if p in HIT + CTL:
        continue
    for a in random.Random(f"{p}{SEED}").sample(arms, len(arms)):
        if (p, SEED, a) in R:
            continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=ver, ENOMOTO_MIP_THREADS=T, ENOMOTO_T_MIP_SEED=str(SEED), ENOMOTO_MIP_LPCUT=a, ENOMOTO_MIP_LOG="1")
        c = subprocess.run([sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(M / f".miplib_cache/{p}.mps"), "--time-limit", "60", "--threads", T],
                           env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", cwd="/")
        with gzip.open(D / f"{p}_{T}_{SEED}_{a}.log.gz", "wt") as h:
            h.write(c.stderr)
        try:
            d = json.loads([l for l in c.stdout.splitlines() if l.startswith("{")][-1])
        except (IndexError, ValueError):
            d = dict(status="broken", time=60.0, nodes=0, objective=None, bound=None, root_bound=None)
        r = dict(p=p, q="", s=SEED, arm=a) | {k: d.get(k) for k in ("status", "time", "nodes", "objective", "bound", "root_bound")} | digest(c.stderr)
        with out.open("a") as h:
            h.write(json.dumps(r) + "\n")
print("終わり")
