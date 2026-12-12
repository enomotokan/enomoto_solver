"""型 A の直し (A2: ENOMOTO_T_DUAL_RANGE_CHECK) の P58 での比べ。リポジトリの根から: timeout 6900 python analysis/smallcoef_20261211/p58_a2.py
P58 × 種 1・2 × 1T・4T × 2 版 (A2 = 直した版の既定、A0 = 同じ版で ENOMOTO_T_DUAL_RANGE_CHECK=0 の前の形)、60 秒。
加えて決定性を見るため、1T・種 1 の A2 をもう 1 回 (rep 2)。版の順は問題ごとに入れ替える。ENOMOTO_* は外し、
種は ENOMOTO_T_MIP_SEED、OPENBLAS_NUM_THREADS=1。済んだ行は飛ばす (同じ命令で続きから)。結果は res_p58a2.jsonl。
まとめ: python analysis/smallcoef_20261211/p58_a2.py summ。4T の取り直しは引数 rep4 (まとめは summ4)"""
import json, math, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis" / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402

S = "/tmp/claude-0/-home-user-enomoto-solver/bd5a46ac-8ff9-5b08-a008-d1cf7563b4a5/scratchpad"
INST = {"A2": f"{S}/inst-a2", "A0": f"{S}/inst-a2"}
ARM_ENV = {"A0": {"ENOMOTO_T_DUAL_RANGE_CHECK": "0"}}
TL = 60
OUT = Path(__file__).parent / "res_p58a2.jsonl"


def plan():
    if sys.argv[1:] == ["rep4"]:
        # 4T の取り直し (7 節): 版の順を 1 回目と逆にし (rep 3)、揺れの対照に前の形をもう 1 回 (A0 の rep 4) 解く
        rows = []
        for seed in (1, 2):
            for i, p in enumerate(PROBS):
                vs = ("A0", "A2") if (i + seed + 4) % 2 else ("A2", "A0")
                rows += [(p, v, 4, seed, 3) for v in vs] + [(p, "A0", 4, seed, 4)]
        return rows
    rows = []
    for seed in (1, 2):
        for th in (1, 4):
            for i, p in enumerate(PROBS):
                vs = ("A2", "A0") if (i + seed + th) % 2 else ("A0", "A2")
                rows += [(p, v, th, seed, 1) for v in vs]
    rows += [(p, "A2", 1, 1, 2) for p in PROBS]
    return rows


def run():
    done = set()
    if OUT.exists():
        for l in open(OUT):
            r = json.loads(l)
            done.add((r["problem"], r["ver"], r["threads"], r["seed"], r["rep"]))
    for key in plan():
        if key in done:
            continue
        p, v, th, seed, rep = key
        env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(PYTHONPATH=INST[v], ENOMOTO_T_MIP_SEED=str(seed), OPENBLAS_NUM_THREADS="1")
        env.update(ARM_ENV.get(v, {}))
        cmd = [sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(ROOT / ".miplib_cache" / f"{p}.mps"),
               "--time-limit", str(TL), "--threads", str(th)]
        t = time.time()
        try:
            pr = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=TL * 3 + 60)
            res = json.loads(pr.stdout.strip().splitlines()[-1]) if pr.stdout.strip() else {"status": "crash", "rc": pr.returncode, "err": pr.stderr[-300:]}
        except subprocess.TimeoutExpired:
            res = {"status": "killed"}
        row = {"problem": p, "ver": v, "threads": th, "seed": seed, "rep": rep, "tl": TL, "result": res, "wall": round(time.time() - t, 1)}
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, v, th, seed, rep, res.get("status"), round(res.get("time") or 0, 2), res.get("nodes"), flush=True)


def summ():
    """解けた数、shifted geomean (ずらし 10 秒)、両版で解けた組 (0.5 秒超) の時間比 A2/A0、1.5 倍を超える差、決定性"""
    T = {}
    for l in open(OUT):
        r = json.loads(l); s = r["result"]; ok = s.get("status") == "optimal"
        T[(r["problem"], r["ver"], r["threads"], r["seed"], r["rep"])] = (ok, min(s.get("time") or TL, TL) if ok else float(TL), s.get("nodes"), s.get("objective"))
    for th in (1, 4):
        print(f"## {th}T")
        for seed in (1, 2, None):
            ks = [(p, s) for p in PROBS for s in ((seed,) if seed else (1, 2)) if all((p, v, th, s, 1) in T for v in ("A2", "A0"))]
            line = []
            for v in ("A0", "A2"):
                xs = [T[(p, v, th, s, 1)] for p, s in ks]
                sg = math.exp(sum(math.log(x[1] + 10) for x in xs) / len(xs)) - 10 if xs else float("nan")
                line.append(f"{v} 解けた {sum(x[0] for x in xs)}/{len(xs)} sgm {sg:.2f}")
            both = [(p, s) for p, s in ks if T[(p, "A2", th, s, 1)][0] and T[(p, "A0", th, s, 1)][0] and max(T[(p, "A2", th, s, 1)][1], T[(p, "A0", th, s, 1)][1]) > 0.5]
            rat = [T[(p, "A2", th, s, 1)][1] / T[(p, "A0", th, s, 1)][1] for p, s in both]
            gm = math.exp(sum(map(math.log, rat)) / len(rat)) if rat else float("nan")
            big = [(p, s, round(x, 2)) for (p, s), x in zip(both, rat) if x > 1.5 or x < 1 / 1.5]
            same = sum(T[(p, "A2", th, s, 1)][2] == T[(p, "A0", th, s, 1)][2] for p, s in ks)
            print(f"  種 {seed or '1・2'}: " + " / ".join(line) + f" / 時間比 A2/A0 {gm:.4f} ({len(rat)} 組) / ノード数が同じ {same}/{len(ks)} / 1.5 倍超 {big}")
    ks = [p for p in PROBS if (p, "A2", 1, 1, 2) in T and (p, "A2", 1, 1, 1) in T]
    a = [p for p in ks if T[(p, "A2", 1, 1, 1)][0] and T[(p, "A2", 1, 1, 2)][0]]
    d = [p for p in a if T[(p, "A2", 1, 1, 1)][2:] != T[(p, "A2", 1, 1, 2)][2:]]
    print(f"## 決定性 (A2、1T、種 1 の 2 回): 両回で解けた {len(a)} 問のうちノード数・目的値の違う問題 {d}")


def summ4():
    """4T の取り直し: A2 (rep 3) / A0 (rep 3) と、揺れの対照 A0 (rep 4) / A0 (rep 3) の時間比"""
    T = {}
    for l in open(OUT):
        r = json.loads(l); s = r["result"]; ok = s.get("status") == "optimal"
        T[(r["problem"], r["ver"], r["threads"], r["seed"], r["rep"])] = (ok, min(s.get("time") or TL, TL) if ok else float(TL))
    for a, b in ((("A2", 3), ("A0", 3)), (("A0", 4), ("A0", 3)), (("A2", 1), ("A0", 1))):
        for seed in (1, 2, None):
            ks = [(p, s) for p in PROBS for s in ((seed,) if seed else (1, 2)) if (p, a[0], 4, s, a[1]) in T and (p, b[0], 4, s, b[1]) in T]
            xs = [(T[(p, a[0], 4, s, a[1])], T[(p, b[0], 4, s, b[1])]) for p, s in ks]
            rat = [x[1] / y[1] for x, y in xs if x[0] and y[0] and max(x[1], y[1]) > 0.5]
            gm = math.exp(sum(map(math.log, rat)) / len(rat)) if rat else float("nan")
            print(f"4T {a[0]} rep{a[1]} / {b[0]} rep{b[1]} 種 {seed or '1・2'}: 解けた {sum(x[0] for x, _ in xs)} / {sum(y[0] for _, y in xs)} ({len(xs)} 組)、時間比 {gm:.4f} ({len(rat)} 組)")


if __name__ == "__main__":
    if sys.argv[1:] == ["summ4"]:
        summ4()
    else:
        summ() if sys.argv[1:] == ["summ"] else run()
