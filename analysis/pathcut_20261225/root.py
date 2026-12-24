"""根の最初のカットのループだけの比べ: python3 root.py <出力.jsonl> <版の置き場 (python/ を含む)> <作業表.json> [並列の本数、既定 1]
作業表の 1 行 = [札, 問題, 種, 秒, {環境変数}]。当方を 1 スレッドで回し、ログの CUTSTOP の行 (主の問題の最初のカットのループの終わり) が出たら
自分が始めたそのプロセスを止める。ラウンドごとの LP の値 (元の問題の目的、内部の最小化の向き) を残す。同じ (札, 問題, 種) は飛ばす。"""
import json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
OUT = Path(sys.argv[1]); SW = sys.argv[2]; J = json.loads(Path(sys.argv[3]).read_text()); P = int(sys.argv[4]) if len(sys.argv) > 4 else 1
done = {(r["tag"], r["p"], r["seed"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
lk = threading.Lock(); L = OUT.resolve().parent / "logs"; L.mkdir(exist_ok=True)
RL = re.compile(r"^MIP: cut round (\d+): (\d+) cuts \(of (\d+), sep ([\d.]+)s.*obj (\S+) \(([\d.]+)s\)"); R0 = re.compile(r"^MIP: root LP (-?[\d.]+e?-?\d*) \(\d+ iters, ([\d.]+)s")
def one(j):
    tag, p, seed, tl, ex = j
    if (tag, p, seed) in done: return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=SW + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_CUTSTOP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed), **ex)
    t = time.time(); rounds, stop, lp0, stat = [], None, None, "no_cutstop"
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(tl), "--threads", "1"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True, errors="replace")
    tm = threading.Timer(tl * 1.3 + 30, pr.kill); tm.start()
    with open(L / f"{tag}_{p}_s{seed}.log", "w") as h:
        for l in pr.stdout:
            h.write(l)
            if m := R0.match(l): lp0 = lp0 if lp0 is not None else float(m[1])
            elif m := RL.match(l): rounds.append([int(m[2]), int(m[3]), float(m[4]), float(m[5]), float(m[6])])
            elif l.startswith("CUTSTOP {"):
                stop = l[8:].strip(); stat = "ok"; pr.kill(); break
            elif l.startswith('{"status"'): stat = "ended:" + json.loads(l)["status"]
    pr.wait(); tm.cancel()
    s = json.loads(stop) if stop else {}
    row = dict(tag=tag, p=p, seed=seed, tl=tl, env=ex, stat=stat, lp0=lp0, reason=s.get("reason"), n=s.get("rounds"), obj1=s.get("obj1"), rounds=rounds, wall=round(time.time() - t, 1))
    with lk, open(OUT, "a") as h: h.write(json.dumps(row) + "\n")
    print(tag, p, seed, stat, lp0, row["obj1"], row["reason"], row["n"], row["wall"], flush=True)
with ThreadPoolExecutor(P) as ex: list(ex.map(one, J))
