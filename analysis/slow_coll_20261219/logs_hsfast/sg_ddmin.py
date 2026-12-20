# hsfast.md 11 節の ddmin (sg_gen.py で作った版を /home/user/es_bis に build してから回す)。使い方: python3 sg_ddmin.py <mps> <しきい値> [追加の環境変数 ...]
# 打ち切り値・ノード上限 (ENVS の中) は neos-555424 sub0 用。ほかの問題では書き換える
# ddmin: SG に入れる番号の最小の組 (目的値 <= THR) を探す
import subprocess, sys, json, os
S = "/tmp/claude-0/s/757309694500/scratchpad"
MPS = sys.argv[1] if len(sys.argv) > 1 else f"{S}/sub555/sub0.mps"
THR = float(sys.argv[2]) if len(sys.argv) > 2 else 1.34e6
EXTRA = sys.argv[3:]
cache = {}
def ranges(ids):
    ids = sorted(ids); out = []; a = b = None
    for i in ids:
        if a is None: a = b = i
        elif i == b + 1: b = i
        else: out.append((a, b)); a = b = i
    if a is not None: out.append((a, b))
    return ",".join(f"{x}-{y}" if x != y else f"{x}" for x, y in out)
def test(ids):
    k = ranges(ids)
    if k in cache: return cache[k]
    env = ["ENOMOTO_MIP_NODE_LIMIT=500", "ENOMOTO_MIP_CUTOFF=3970503.97", "ENOMOTO_MIP_DEBUG_AS_SUBMIP=1", "ENOMOTO_MIP_SUBCOMP=1", f"SG={k}"] + EXTRA
    r = subprocess.run(["python3", "/home/user/enomoto_solver/analysis/slow_coll_20261219/tsrun2.py", "/home/user/es_bis", MPS, "1", "12", f"{S}/bis555/dd.log"] + env, capture_output=True, text=True)
    x = json.loads(r.stdout.strip().splitlines()[-1]); o = x.get("objective") or 1e18
    cache[k] = o <= THR
    print(f"{len(ids):5d} {o:.0f} {cache[k]} {k[:200]}", flush=True)
    return cache[k]
ids = list(range(1, 1006))
assert test(ids)
n = 2
while len(ids) >= 2:
    ch = [ids[i * len(ids) // n:(i + 1) * len(ids) // n] for i in range(n)]
    done = False
    for c in ch:
        if test(c): ids, n, done = c, 2, True; break
    if not done:
        for i in range(n):
            comp = [x for j, c in enumerate(ch) if j != i for x in c]
            if test(comp): ids, n, done = comp, max(n - 1, 2), True; break
    if not done:
        if n >= len(ids): break
        n = min(len(ids), 2 * n)
print("RESULT", ranges(ids), flush=True)
