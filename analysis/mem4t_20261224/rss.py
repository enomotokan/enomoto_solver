"""fuzz_slack.py の問題を 1 プロセスで続けて解き、求解ごとの RSS を測る (4 スレッドでメモリが膨らむ件)。
使い方: ENOMOTO_MIP_THREADS=4 python3 rss.py 個数 開始の種 [繰り返し] > 出力
行ごとに: 種 状態 秒 求解中の山 (MB) 求解後の RSS (MB) スレッド数。RSS が上限 (環境変数 RSS_MAX_MB、既定 9000) を越えたら終了コード 9 で止める"""
import io, os, sys, threading, time
here = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(here, "../wrongans_20261112/seed14/fuzz_slack.py")).read().split("\nN = int(sys.argv[1])")[0]
exec(compile(src, "fuzz_slack", "exec"))
LIM = float(os.environ.get("RSS_MAX_MB", "9000"))
cur = [None]


def st(key):
    for l in open("/proc/self/status"):
        if l.startswith(key + ":"):
            return int(l.split()[1])


def watch():
    while True:
        if st("VmRSS") / 1024 > LIM:
            os.write(3, f"上限超え: 種 {cur[0]}\n".encode()); os._exit(9)
        time.sleep(0.05)


os.dup2(1, 3)
threading.Thread(target=watch, daemon=True).start()
n, s0 = int(sys.argv[1]), int(sys.argv[2])
for rep in range(int(sys.argv[3]) if len(sys.argv) > 3 else 1):
    for seed in range(s0, s0 + n):
        lp = gen(seed); cur[0] = seed
        open("/proc/self/clear_refs", "w").write("5")
        t = time.time(); s, _ = ours(lp); t = time.time() - t
        os.write(3, f"{seed} {s} {t:.3f} {st('VmHWM')/1024:.0f} {st('VmRSS')/1024:.0f} {st('Threads')}\n".encode())
