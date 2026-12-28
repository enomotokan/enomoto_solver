"""(2) 解くまでの秒: python solve.py <版> <結果.jsonl> [腕...]。直列、1T・120 秒。同じ (問題, 種) の腕は続けて (順は乱数)。済みは飛ばす。
×1 種 1 → q1 種 1 → q2 種 1 → ×1 種 2 → ×1 種 3 の順。×1 種 1 でどの腕も解けなかった問題は、q1 まで"""
import gzip, json, os, random, re, subprocess, sys, tempfile
from pathlib import Path
from root import CTL, HIT, M

ver, out, arms = sys.argv[1], Path(sys.argv[2]), sys.argv[3:] or ["n", "s", "a"]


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


R = {(r["p"], r["q"], r["s"], r["arm"]): r for r in map(json.loads, out.open())} if out.exists() else {}
D = Path(tempfile.gettempdir()) / "lpcut_q"  # 並べ替えの問題と、走のログ
D.mkdir(exist_ok=True)
TWIN = {("q2", 1): ("q1", 1), ("", 3): ("", 2)}


def same(a, b):
    k = lambda r: (r["status"], r["nodes"], r["root_bound"], r["end"], [i[:2] for i in r["inc"]])
    return bool(a and b and a["status"] == "optimal" and k(a) == k(b))


for q, s in (("", 1), ("q1", 1), ("q2", 1), ("", 2), ("", 3)):
    for p in HIT + CTL:
        solved = [R[p, "", 1, a]["status"] == "optimal" for a in arms if (p, "", 1, a) in R]
        if solved and not any(solved) and (q, s) not in (("", 1), ("q1", 1)):
            continue
        f = M / f".miplib_cache/{p}.mps"
        if q:
            g = D / f"{p}_{q}.mps"
            if not g.exists():
                subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(f), str(g), q[1:]], check=True)
            f = g
        order = random.Random(f"{p}{q}{s}").sample(arms, len(arms))
        if (q, s) in TWIN:  # 前の組と同じ道かを見るため、切を先に
            order.sort(key=lambda a: a != "n")
        for a in order:
            if (p, q, s, a) in R:
                continue
            if a != "n" and (q, s) in TWIN and same(R.get((p, q, s, "n")), R.get((p, *TWIN[q, s], "n"))):
                continue  # 切が前の組とまったく同じ道 (並べ替えの後の REORDER で同じ並びに戻る・乱数を使わない): 独立な組ではないので測らない
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=ver, ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_LPCUT=a, ENOMOTO_MIP_LOG="1")
            cmd = [sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", "120", "--threads", "1"]
            c = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", cwd="/")
            o = c.stdout
            with gzip.open(D / f"{p}_{q}_{s}_{a}.log.gz", "wt") as h:
                h.write(c.stderr)
            try:
                d = json.loads([l for l in o.splitlines() if l.startswith("{")][-1])
            except (IndexError, ValueError):
                d = dict(status="broken", time=120.0, nodes=0, objective=None, bound=None, root_bound=None)
            r = dict(p=p, q=q, s=s, arm=a) | {k: d.get(k) for k in ("status", "time", "nodes", "objective", "bound", "root_bound")} | digest(c.stderr)
            R[p, q, s, a] = r
            with out.open("a") as h:
                h.write(json.dumps(r) + "\n")
print("終わり")
