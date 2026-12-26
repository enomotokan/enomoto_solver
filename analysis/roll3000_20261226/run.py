"""roll3000 (ほか) の 1T を腕ごとに並列で回す: python run.py <出力> <並列> <種 4-19> <腕,腕,...> [問題,...] [秒]
1T は決定的なので、ノード数と手間 (`MIP: TICKS` の total) で比べる。版の腕 (a705・ea68) は環境変数 R3_BUILDS の下の <腕>/enomoto_solver を読む。済んだ行は飛ばす。"""
import gzip, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
W = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(os.path.dirname(W)); B = os.environ.get("R3_BUILDS", "")
out, par, ss, arms = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4].split(","); probs = (sys.argv[5] if len(sys.argv) > 5 else "roll3000").split(","); tl = sys.argv[6] if len(sys.argv) > 6 else "600"
a, b = (ss.split("-") + [ss])[:2]; seeds = range(int(a), int(b) + 1); ALL = ["b3", "b4", "b6", "b7", "b9"]; BUILD = ("a705", "ea68")
def env(arm):  # 腕の名: def / old (34 個を全部戻す) / -b3 (束を戻す) / str0 / 版の名 / そのほかは NOCONST の値をそのまま (`+` 区切り)
    if arm == "def" or arm in BUILD: return {}
    if arm == "str0": return {"ENOMOTO_T_SMALL_TERM_RELAX": "0"}
    if arm == "old": return {"ENOMOTO_MIP_NOCONST": "0,b1,b2"}
    if arm in ["-" + x for x in ALL]: return {"ENOMOTO_MIP_NOCONST": "0,b1,b2," + ",".join(x for x in ALL if "-" + x != arm)}
    return {"ENOMOTO_MIP_NOCONST": arm.replace("+", ",")}
done = {(j["arm"], j["name"], j["seed"]) for j in map(json.loads, open(f"{W}/{out}"))} if os.path.exists(f"{W}/{out}") else set()
def one(t):
    n, s, arm = t
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(env(arm), PYTHONPATH=f"{B}/{arm if arm in BUILD else 'tip'}")
    p = subprocess.run([sys.executable, f"{R}/analysis/comp07_20261225/onerun.py", n, "1", str(s), tl], env=e, capture_output=True, text=True, errors="replace")
    gzip.open(f"{W}/log/{n}_s{s}_{arm}.log.gz", "wt").write(p.stderr)
    if p.returncode: print("失敗", t, p.stderr[-500:], flush=True); return
    j = json.loads(p.stdout.strip().splitlines()[-1]); m = re.findall(r"MIP: TICKS cpu [\d.]+ total (\d+)", p.stderr); j.update(arm=arm, seed=s, ticks=int(m[-1]) if m else None)
    open(f"{W}/{out}", "a").write(json.dumps(j) + "\n")
with ThreadPoolExecutor(par) as ex: list(ex.map(one, [(n, s, a) for n in probs for s in seeds for a in arms if (a, n, s) not in done]))
