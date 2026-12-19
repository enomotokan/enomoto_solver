"""C 型の調べ (2026-12-01): 1 問の根のカットのループだけを回して比べる。
使い方: python rootcut.py 問題 名札 スレッド [KEY=VAL ...]
ENOMOTO_MIP_LOG=1・種 1・上限 600 秒で解き始め、「cut loop done」の行が出たら止める (根の発見法・木は回さない)。
各ラウンドの行 (ラウンド・採った本数・LP の反復・カットの行の平均の非零・目的値・時刻) と、根の LP・ループの終わりを c/rootcut.jsonl に足す。
ログは /home/user/bigwork/c/rc_<問題>_<名札>.log。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
p, tag, th = sys.argv[1], sys.argv[2], sys.argv[3]
extra = dict(kv.split("=", 1) for kv in sys.argv[4:])
mps = next((WT / ".miplib_cache").glob(p + ".mps*"))
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", **extra)
log = Path(f"/home/user/bigwork/c/rc_{p}_{tag}.log")
t0 = time.time(); rounds = []; root = None; done = None
with open(log, "w") as lf:
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", th],
                          cwd=WT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    for ln in pr.stderr:
        lf.write(f"{time.time() - t0:9.3f} {ln}")
        m = re.match(r"MIP: root LP ([-0-9.e+]+) \((\d+) iters, ([0-9.]+)s\)", ln)
        if m and root is None: root = {"obj": float(m.group(1)), "iters": int(m.group(2)), "secs": float(m.group(3)), "wall": round(time.time() - t0, 2)}
        m = re.match(r"MIP: cut round (\d+): (\d+) cuts \(of (\d+), sep ([0-9.]+)s, LP (\d+) iters\), LP rows (\d+) \(cut rows mean nnz (\d+)\), obj ([-0-9.e+]+) \(([0-9.]+)s\)", ln)
        if m: rounds.append([int(m.group(1)), int(m.group(2)), int(m.group(3)), float(m.group(4)), int(m.group(5)), int(m.group(7)), float(m.group(8)), float(m.group(9))])
        if ln.startswith("MIP: cut loop done"):
            done = {"line": ln.strip()[:200], "wall": round(time.time() - t0, 2)}
            pr.kill(); break
    pr.wait()
r = {"problem": p, "tag": tag, "threads": th, "env": extra, "root": root, "rounds": rounds, "done": done,
     "obj_end": rounds[-1][6] if rounds else None, "loop_secs": round(done["wall"] - root["wall"], 2) if done and root else None}
with open(D / "rootcut.jsonl", "a") as f: f.write(json.dumps(r) + "\n")
print(p, tag, "root", root and root["secs"], "rounds", len(rounds), "obj_end", r["obj_end"], "loop", r["loop_secs"], flush=True)
