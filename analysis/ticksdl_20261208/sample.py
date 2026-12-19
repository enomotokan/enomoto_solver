"""期限の後に何が回っているかを gdb で見る: python sample.py 問題 スレッド 秒 札 [ENV=値 ...]
求解のログ (ENOMOTO_MIP_LOG=1) の最初の行の時刻 + 上限 − 1 秒から、0.25 秒ごとに `gdb -p` で全スレッドのスタック (上から 12 段) を取る。
ログは logs/watch/札.log.gz (経過秒付き)、スタックは logs/札.stacks.gz、結果は logs/札.out (コミットしない .gz)。ソースは変えない。"""
import gzip, json, os, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
p, th, tl, tag = sys.argv[1:5]
(D / "logs" / "watch").mkdir(parents=True, exist_ok=True)
mps = rb.fetch(p, WT / ".miplib_cache")
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update({"ENOMOTO_MIP_THREADS": th, "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_LOG": "1"})
for kv in sys.argv[5:]:
    k, v = kv.split("=", 1); env[k] = v
t0 = time.time()
pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", th],
                      cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
lg = gzip.open(D / "logs" / "watch" / f"{tag}.log.gz", "wt")
first = [None]
def pump():
    for l in pr.stderr:
        if first[0] is None and l.startswith("MIP"):
            first[0] = time.time()
        lg.write(f"{time.time() - t0:.2f}\t{l}")
tp = threading.Thread(target=pump); tp.start()
st = gzip.open(D / "logs" / "watch" / f"{tag}.stacks.gz", "wt")
while pr.poll() is None:
    if first[0] is not None and time.time() >= first[0] + float(tl) - 1.0:
        try:
            out = subprocess.run(["gdb", "-p", str(pr.pid), "-batch", "-ex", "set pagination off", "-ex", "thread apply all bt 12"],
                                 capture_output=True, text=True, timeout=20).stdout
        except subprocess.TimeoutExpired:
            out = "(gdb timeout)"
        st.write(f"=== {time.time() - t0:.2f}\n" + "\n".join(l for l in out.splitlines() if l.startswith(("#", "Thread"))) + "\n")
        time.sleep(0.25)
    else:
        time.sleep(0.1)
out = pr.stdout.read(); tp.join(); lg.close(); st.close()
res = [l for l in out.splitlines() if l.startswith("{")]
line = json.dumps({"problem": p, "tag": tag, "threads": th, "env": sys.argv[5:], "result": json.loads(res[-1]) if res else "crash", "wall": round(time.time() - t0, 1)})
(D / "logs" / "watch" / f"{tag}.out").write_text(line + "\n"); print(line)
