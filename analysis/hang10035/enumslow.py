"""fuzz_enum の生成元 (repro.py の gen) の種を解いて秒を測る。4T が 1T の何倍遅いかを数える (HEAD5 の頼みの (3))。
使い方:
  enumslow.py run T 種の始め 種の終わり 時間上限  → 1 種 1 行の JSON を標準出力へ (子として使う)
  enumslow.py all 出力.jsonl 種の始め 種の終わり 時間上限 札の組 (例 "def:,a:a")  → 100 種ずつ、札 × {1T, 4T} を交互に回す
札の組は 名前:ENOMOTO_MIP_PRCAP の値 を , で並べる。"""
import json, os, subprocess, sys, time
from math import inf

HERE = os.path.dirname(os.path.abspath(__file__))


def gen_fn():
    src = open(os.path.join(HERE, "repro.py")).read().split("\nth = ")[0]
    g = {}
    exec(src, g)
    return g["gen"], g["Model"]


def run(th, a, b, tl):
    gen, Model = gen_fn()
    for seed in range(a, b):
        n0, lo, up, c, rows, rlo, rup, cyc = gen(seed)
        M = Model(); x = [M.add_variable(int, lo[j], up[j]) for j in range(len(lo))]
        M.set_objective(sum(w * v for w, v in zip(c, x)))
        for r, l, u in zip(rows, rlo, rup):
            e = sum(w * x[j] for j, w in r)
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
        t0 = time.time()
        s = M.solve(mip_rel_gap=1e-9, threads=th, log=False, time_limit=tl)
        print(json.dumps({"seed": seed, "th": th, "status": str(s.status), "obj": s.objective, "secs": round(time.time() - t0, 4)}), flush=True)


def all_(out, a, b, tl, arms):
    arms = [x.split(":", 1) for x in arms.split(",")]
    with open(out, "a") as f:
        for c0 in range(a, b, 100):
            c1 = min(b, c0 + 100)
            for name, v in arms:
                for th in (1, 4):
                    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_PRCAP=v)
                    p = subprocess.run([sys.executable, os.path.abspath(__file__), "run", str(th), str(c0), str(c1), str(tl)], env=env, capture_output=True, text=True)
                    for ln in p.stdout.splitlines():
                        d = json.loads(ln); d["arm"] = name; f.write(json.dumps(d) + "\n")
                    f.flush()
                    if p.returncode != 0:
                        print(f"rc {p.returncode} {name} {th}T {c0}: {p.stderr[-300:]}", flush=True)
            print(f"done {c1}", flush=True)
    summary(out)


def summary(out):
    R = {}
    for ln in open(out):
        d = json.loads(ln); R.setdefault(d["arm"], {}).setdefault(d["seed"], {})[d["th"]] = d
    for arm, S in R.items():
        both = [v for v in S.values() if 1 in v and 4 in v]
        rat = sorted(((v[4]["secs"] / max(v[1]["secs"], 0.01), v[4]["seed"], v[1]["secs"], v[4]["secs"]) for v in both), reverse=True)
        bad = [r for r in rat if r[0] >= 20]
        mism = [v[4]["seed"] for v in both if v[1]["status"] == v[4]["status"] == "optimal" and abs(v[1]["obj"] - v[4]["obj"]) > 1e-6 * max(1, abs(v[1]["obj"]))]
        t1 = sum(v[1]["secs"] for v in both); t4 = sum(v[4]["secs"] for v in both)
        print(f"{arm}: {len(both)} 種、4T が 1T の 20 倍以上 {len(bad)}、合計 1T {t1:.1f} s 4T {t4:.1f} s、目的値の食い違い {mism}")
        for r in rat[:8]:
            print(f"  種 {r[1]}: 1T {r[2]:.2f} s 4T {r[3]:.2f} s 比 {r[0]:.1f}")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5]))
    elif sys.argv[1] == "all":
        all_(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5]), sys.argv[6])
    else:
        summary(sys.argv[2])
