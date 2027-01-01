"""python3 memrun.py <出力の前置き> <腕 our|hi> <版 (PYTHONPATH)> <問題.mps> <LP なら lp・MIP なら mip> <秒> <スレッド> [ENV=..]
1 本を cgroup (MEMLP_CG、既定は自分の cgroup の内側の memlp、上限 14,000,000,000 B。無ければ作る) の中で走らせ、0.1 秒ごとの RSS を <前置き>.rss に、
記録版 (memev.py) なら出来事を <前置き>.ev に、RSS の最大が 3% 更新されるたびに生きている大きい配列ごとの実際に載っているページを <前置き>.pg に書く。
計測の間は .git/measuring を置く。環境変数 MEMLP_KW (JSON) は、our なら solve の引数、hi なら HiGHS の設定に足す。最後の 1 行に結果 (状態・秒・最大 RSS・終了コード)。"""
import atexit, json, os, subprocess, sys, time
from pathlib import Path
O, arm, V, f, kind, TL, T = sys.argv[1:8]; EX = dict(a.split("=", 1) for a in sys.argv[8:]); R = Path(__file__).resolve().parents[2]
# 枠は自分がいま入っている memory cgroup の内側に作る (外側に付いている上限はそのまま効く)。上限は前の走りと同じ 14,000,000,000 B
_own = next(l.split(":", 2)[2].strip() for l in open("/proc/self/cgroup") if l.split(":")[1] == "memory")
CG = os.environ.get("MEMLP_CG", "/sys/fs/cgroup/memory" + _own.rstrip("/") + "/memlp")
if not os.path.isdir(CG):
    os.mkdir(CG)
    open(CG + "/memory.limit_in_bytes", "w").write("14000000000")
MK = Path(subprocess.run(["git", "-C", str(R), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
if MK.exists() and os.path.exists("/proc/" + MK.read_text().split()[1]): sys.exit("計測中の印がある: " + MK.read_text())
MK.write_text(f"pid {os.getpid()}\nwhat memlp\n"); atexit.register(lambda: MK.unlink(missing_ok=True))
OUR = r'''
import sys, time, json, os, enomoto_solver as e
t0 = time.time(); M = e.Model(); M.readModel(sys.argv[1]); t = time.time(); print("READ", round(t - t0, 2), flush=True)
s = M.solve(threads=int(sys.argv[3]), time_limit=float(sys.argv[2]), log=True, **json.loads(os.environ.get('MEMLP_KW', '{}'))); print("RES " + json.dumps(dict(st=s.status, obj=s.objective, t=round(time.time() - t, 3))), flush=True); os._exit(0)
'''
HI = r'''
import sys, time, json, os, highspy
h = highspy.Highs(); h.setOptionValue("threads", int(sys.argv[3])); h.setOptionValue("time_limit", float(sys.argv[2])); [h.setOptionValue(k, v) for k, v in json.loads(os.environ.get("MEMLP_KW", "{}")).items()]; t0 = time.time(); h.readModel(sys.argv[1]); t = time.time(); print("READ", round(t - t0, 2), flush=True)
h.run(); print("RES " + json.dumps(dict(st=h.modelStatusToString(h.getModelStatus()), obj=h.getInfo().objective_function_value, t=round(time.time() - t, 3))), flush=True); os._exit(0)
'''
e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V if arm == "our" else "", **EX)
ev = O + ".ev"; Path(ev).unlink(missing_ok=True)
if arm == "our": e["MEMEV_OUT"] = ev
t0 = time.time(); base = time.clock_gettime(time.CLOCK_MONOTONIC)
p = subprocess.Popen(["bash", "-c", f"echo $$ > {CG}/cgroup.procs && exec \"$@\"", "x", sys.executable, "-c", OUR if arm == "our" else HI, f, TL, T], env=e, stdout=open(O + ".out", "w"), stderr=subprocess.STDOUT, cwd="/")
def live():
    d = {}; n = 0
    for l in open(ev, errors="replace"):
        n += 1; x = l.split()
        try:
            if x[0] == "A": d[x[3]] = (int(x[4]), n)
            elif x[0] == "F": d.pop(x[3], None)
            elif x[0] == "R": d.pop(x[3], None); d[x[4]] = (int(x[5]), n)
        except Exception: pass
    return d
best = hw = 0; rs = open(O + ".rss", "w"); pg = open(O + ".pg", "w"); rc = None
while True:
    rc = p.poll()
    if rc is not None: break
    try: s = open(f"/proc/{p.pid}/status").read(); r = int(s.split("VmRSS:")[1].split()[0]) / 1024; hw = int(s.split("VmHWM:")[1].split()[0]) / 1024
    except Exception: time.sleep(0.05); continue
    rs.write(f"{time.time() - t0:.2f} {r:.0f}\n"); rs.flush()
    if r > best * 1.03 + 20 and os.path.exists(ev):
        best = r
        try:
            d = live(); m = open(f"/proc/{p.pid}/pagemap", "rb", 0); q = []
            import array
            for a, (n, i) in d.items():
                b = int(a, 16) >> 12; k = (n + 4095) >> 12; m.seek(b * 8); z = array.array("Q"); z.frombytes(m.read(k * 8)); q.append((i, n, sum(v >> 63 for v in z[::16]) * 16 * 4096))
            pg.write(json.dumps(dict(t=round(time.time() - t0, 2), mono=time.clock_gettime(time.CLOCK_MONOTONIC), rss=round(r), live=q)) + "\n"); pg.flush()
        except Exception as x: pg.write(json.dumps(dict(err=str(x))) + "\n")
    if time.time() - t0 > float(TL) * 1.5 + 900: p.kill()
    time.sleep(0.1)
L = [l for l in open(O + ".out", errors="replace").read().splitlines() if l.startswith("RES ")]
res = dict(o=os.path.basename(O), arm=arm, rc=rc, wall=round(time.time() - t0, 1), hwm=round(hw), base=base, **(json.loads(L[-1][4:]) if L else dict(st="落ちた")))
Path(O + ".json").write_text(json.dumps(res, ensure_ascii=False)); print(json.dumps(res, ensure_ascii=False))
