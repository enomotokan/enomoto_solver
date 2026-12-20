#!/usr/bin/env python3
# zerohalf (NO_ZEROHALF=0) で根の界がどれだけ上がるか (P58・collection)、と culgoa の形の数え。使い方: zhroot.py sets.json out.jsonl [秒=120]
# 根だけ (NODE_LIMIT=1)・1T・種 1・決定的 (TIMEDEP=b・DET1T=onil)。def と zh を続けて回す (1 本ずつ)。
import json, os, sys, time, subprocess, urllib.request, shutil, collections
import numpy as np, highspy
WT = "/home/user/enomoto_solver"
CACHE = f"{WT}/.miplib_cache"
DL = "/tmp/claude-0/s/614882342025/scratchpad/dpdl"
TL = sys.argv[3] if len(sys.argv) > 3 else "120"
BASE = {"ENOMOTO_MIP_NODE_LIMIT": "1", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_TIMEDEP": "b", "ENOMOTO_MIP_DET1T": "onil",
        "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_SEPSTAT": "1", "OPENBLAS_NUM_THREADS": "1"}
CFG = {"def": {}, "zh": {"ENOMOTO_MIP_NO_ZEROHALF": "0"}}


def fetch(name):
    p = f"{CACHE}/{name}.mps"
    if os.path.exists(p):
        return p, False
    os.makedirs(DL, exist_ok=True)
    g = f"{DL}/{name}.mps.gz"
    if not os.path.exists(g):
        with urllib.request.urlopen(f"https://miplib.zib.de/WebData/instances/{name}.mps.gz", timeout=300) as r, open(g + ".part", "wb") as f:
            shutil.copyfileobj(r, f)
        os.rename(g + ".part", g)
    return g, True


def shape(path):
    """culgoa の形: 一般整数 2 列で係数が +a, -a の行 (対の行) と、係数 ±1・整数右辺・10 列以上で、対の行の列を 2 本以上含む行 (長い行)"""
    h = highspy.Highs(); h.setOptionValue("output_flag", False)
    if h.readModel(path) != highspy.HighsStatus.kOk:
        return None
    lp = h.getLp(); n = lp.num_col_
    integ = np.array([int(x) for x in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, int)
    lb = np.array(lp.col_lower_); ub = np.array(lp.col_upper_)
    gen = (integ > 0) & np.isfinite(lb) & np.isfinite(ub) & (ub - lb >= 2)
    A = lp.a_matrix_; st = np.array(A.start_); ix = np.array(A.index_); vv = np.array(A.value_)
    rows = collections.defaultdict(list)
    for j in range(n):
        for k in range(st[j], st[j + 1]):
            rows[ix[k]].append((j, vv[k]))
    pair_cols = set(); npair = 0
    for i, r in rows.items():
        if len(r) == 2 and gen[r[0][0]] and gen[r[1][0]] and abs(r[0][1] + r[1][1]) < 1e-9:
            npair += 1; pair_cols.add(r[0][0]); pair_cols.add(r[1][0])
    rl = np.array(lp.row_lower_); ru = np.array(lp.row_upper_)
    nlong = 0
    for i, r in rows.items():
        if len(r) >= 10 and all(integ[j] > 0 and abs(abs(a) - 1) < 1e-9 for j, a in r):
            rhs = [b for b in (rl[i], ru[i]) if np.isfinite(b)]
            if rhs and all(abs(b - round(b)) < 1e-9 for b in rhs) and sum(j in pair_cols for j, _ in r) >= 2:
                nlong += 1
    return {"n": n, "m": lp.num_row_, "ngen": int(gen.sum()), "pair_rows": npair, "long_rows": nlong}


def run(path, cfg):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(BASE); env.update(CFG[cfg])
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, f"{WT}/scripts/run_miplib_benchmark.py", "--worker-ours", path, "--time-limit", TL, "--threads", "1"],
                           cwd="/", env=env, capture_output=True, text=True, timeout=float(TL) + 300)
        err, so = r.stderr, r.stdout
    except subprocess.TimeoutExpired:
        return {"status": "hang", "wall": round(time.time() - t0, 1)}
    res = {}
    try:
        res = json.loads([l for l in so.splitlines() if l.startswith("{")][-1])
    except Exception:
        pass
    zh = [l for l in err.splitlines() if l.startswith("SEPLEARN root") and " root zerohalf " in l]
    chosen = 0
    for l in zh:
        p = l.split()
        if "chosen" in p:
            chosen += int(p[p.index("chosen") + 1])
    return {"status": res.get("status"), "root_bound": res.get("root_bound"), "root_lp": res.get("root_lp_value"), "objective": res.get("objective"),
            "time": res.get("time"), "wall": round(time.time() - t0, 1), "zh_chosen": chosen}


def main():
    sets = json.load(open(sys.argv[1])); outp = sys.argv[2]
    done = {json.loads(l)["problem"] for l in open(outp)} if os.path.exists(outp) else set()
    names = sorted(set(sets["coll"]) | set(sets["p58"]))
    for p in names:
        if p in done:
            continue
        rec = {"problem": p, "sets": [k for k in ("coll", "p58") if p in sets[k]]}
        try:
            path, tmp = fetch(p)
        except Exception as e:
            rec["error"] = f"fetch {e}"[:200]
            path, tmp = None, False
        if path:
            try:
                rec["shape"] = shape(path)
            except Exception as e:
                rec["shape_error"] = str(e)[:200]
            for c in CFG:
                rec[c] = run(path, c)
            if tmp:
                os.remove(path)
        with open(outp, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print(p, {c: (rec.get(c) or {}).get("root_bound") for c in CFG}, {c: (rec.get(c) or {}).get("wall") for c in CFG}, (rec.get("shape") or {}).get("long_rows"), flush=True)


if __name__ == "__main__":
    main()
