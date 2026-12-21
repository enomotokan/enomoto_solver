"""subrootcmp の段 B: 当方の根の sub-MIP の要素を診断用の印で 1 つずつ変え、最適値 (gapsplit の HiGHS の値) に届く時刻を測る。
  python3 b.py 問題 [問題 ...] → res_b_<SUBROOT_HOST>.jsonl (続きから)
1T・種 1・時間の上限 600 秒 (根の発見法の枠を gapsplit とそろえる)、`ENOMOTO_MIP_TRACE_INC=1` の `MIP-INC 秒 値` を読み、
最適値に届いたらその場で止める。届かなければ min(600, gapsplit の当方の秒) + 30 秒で止める (届かず)。
腕は ARMS (既定とそれぞれ 1 つの印。決め打ちの値を既定にするためではなく、どの要素が効くかを見るため)。"""
import json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(D))
import a  # noqa: E402
OUT = D / f"res_b_{a.HOST}.jsonl"
ARMS = {
    "def": {},
    "nooutcome": {"ENOMOTO_MIP_NO_SUBMIP_OUTCOME_STOP": "1"},           # 根の sub-MIP の成果連動の打ち切りを外す
    "nodes10": {"ENOMOTO_T_MIP_SUBMIP_NODES_MULT_ROOT": "10"},          # 根の sub-MIP のノード上限 ×10
    "nostop": {"ENOMOTO_T_MIP_SUBMIP_NOSOL_CAP": "0", "ENOMOTO_T_MIP_SUBMIP_STALL": "1000000000"},  # 解なし・停滞の打ち切りを外す
    "subouter": {"ENOMOTO_MIP_SUBOUTER": "1"},                           # 根の RENS・RINS を外側の形で解く
    "sbon": {"ENOMOTO_T_MIP_SUBMIP_RELIABLE": "-1"},                     # sub-MIP でも強分枝
    "hsall": {"ENOMOTO_MIP_SUBMIP_HIGHS": "1"},                          # HiGHS 風の部分を全部 (s を含む)
}
done = {(r["problem"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()


def run(p, arm, envx):
    g = a.G[p]; opt = g["obj_h"]
    mps = a.rb.fetch(p, WT / ".miplib_cache")
    env = dict(a.env0, ENOMOTO_MIP_TRACE_INC="1", **envx)
    cap = min(600.0, g["To"]) + 30.0
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"],
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    t_opt = None; last = None; os.set_blocking(pr.stderr.fileno(), True)
    import selectors
    sel = selectors.DefaultSelector(); sel.register(pr.stderr, selectors.EVENT_READ)
    while True:
        if time.time() - t0 > cap: break
        ev = sel.select(timeout=1.0)
        if not ev:
            if pr.poll() is not None: break
            continue
        l = pr.stderr.readline()
        if not l:
            if pr.poll() is not None: break
            continue
        if l.startswith("MIP-INC"):
            _, s, v = l.split()[:3]; last = (float(s), float(v))
            if opt is not None and abs(float(v) - opt) <= 1e-6 * max(1, abs(opt)):
                t_opt = float(s); break
    if pr.poll() is None:
        pr.send_signal(signal.SIGKILL)
    pr.wait()
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "arm": arm, "env": envx, "t_opt": t_opt, "last_inc": last, "cap": cap, "wall": round(time.time() - t0, 1),
                            "host": a.HOST, "src": a.SRC, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, arm, t_opt, last, flush=True)


if __name__ == "__main__":
    a.MARK.write_text(f"pid {os.getpid()}\nwhat subrootcmp 段 B\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    try:
        for p in sys.argv[1:]:
            for arm, ex in ARMS.items():
                if (p, arm) not in done: run(p, arm, ex)
    finally:
        try:
            if a.MARK.read_text().startswith(f"pid {os.getpid()}\n"): a.MARK.unlink()
        except OSError: pass
