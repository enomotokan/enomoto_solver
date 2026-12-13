"""PRESOLINC の段ごとの解の有無を、EARLYHEUR と既定で数え直す: python analysis/earlyheur_20261213/pre.py K (K = 0〜3)
(analysis/presolinc_20261212/run.py の ours の側の写し。HiGHS は回さない)。
- 問題: pre_problems.json (PRESOLINC 2 回目 (res2_s*.jsonl) で、ours の 1T か 4T が前処理の終わり (段 A) に解を持たなかった 61 問。
  成分分解の組は除く)。それ以外の問題は EARLYHEUR が回らない (暫定解がある) ので、道筋は既定と同じ。
- 分担: 問題を前の 2 腕の秒の和で 4 つに分ける (LPT)。K 番目を res_pre_sK.jsonl に足す (途中から再開できる)。
- 腕: def_t1・eh_t1・def_t4・eh_t4 (同じ問題の 4 回を続けて解く)。eh = ENOMOTO_MIP_EARLYHEUR=1。種 1、120 秒。
- 段の印 (`ENOMOTO_MIP_PHASE_INC`) と暫定解 (`ENOMOTO_MIP_TRACE_INC`) の行を集め、`root_heur_end` が出た 0.2 秒後に打ち切る。
  EARLYHEUR: の行は result の外の early に残す。集計は analysis/presolinc_20261212/summ.py の ours の段の定め方 (pre_summ.py)。
- 始めに、作業木の src に ENOMOTO_MIP_EARLYHEUR があるかを確かめる。"""
import json, os, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
TL, KILL = 120, "root_heur_end"
K = int(sys.argv[1])
NSH = 4
ALL = json.loads((D / "pre_problems.json").read_text())
# 前の 2 腕 (ours_t1・ours_t4) の秒の和で LPT
prev = {}
for f in sorted((WT / "analysis/presolinc_20261212").glob("res2_s*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["arm"].startswith("ours"):
            prev[r["problem"]] = prev.get(r["problem"], 0.0) + r.get("wall", 0.0)
load, sh = [0.0] * NSH, [[] for _ in range(NSH)]
for p in sorted(ALL, key=lambda q: -prev.get(q, 0.0)):
    i = min(range(NSH), key=lambda x: load[x]); sh[i].append(p); load[i] += prev.get(p, 0.0)
PROBS = sh[K]
OUT = D / f"res_pre_s{K}.jsonl"
if subprocess.run(["git", "-C", str(WT), "grep", "-q", "ENOMOTO_MIP_EARLYHEUR", "--", "src"]).returncode != 0:
    sys.exit("この作業木の src に ENOMOTO_MIP_EARLYHEUR がない")
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
DIRTY = subprocess.run(["git", "-C", str(WT), "diff", "--stat", "HEAD", "--", "src"], capture_output=True, text=True).stdout.strip()
def _cpu():
    m = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
    return f"{m} / {int(next(l.split()[1] for l in open('/proc/meminfo') if l.startswith('MemTotal:'))) / 2**20:.0f} GB"
CPU = _cpu()
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["arm"]))
print("版", COMMIT, "分担", K, "問題", len(PROBS), "見込み", round(load[K] / 60), "分 (前の 2 腕の和、4 腕ならその 2 倍)", flush=True)


def run_ours(mps, th, eh):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_PHASE_INC": "1", "ENOMOTO_MIP_TRACE_INC": "1", "ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": "1",
                "OPENBLAS_NUM_THREADS": "1"})
    if eh:
        env["ENOMOTO_MIP_EARLYHEUR"] = "1"
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                          cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    phases, incs, early, ev = {}, [], [], threading.Event()
    def rd():
        for l in pr.stderr:
            if l.startswith("MIP-PHASE "):
                _, n, t, z = l.split(); phases.setdefault(n, [float(t), float(z)])
                if n == KILL: ev.set()
            elif l.startswith("MIP-INC "):
                _, t, z = l.split(); incs.append([float(t), float(z)])
            elif l.startswith("EARLYHEUR:") and len(early) < 10:
                early.append(l.strip())
    out = []
    th_r = threading.Thread(target=rd, daemon=True); th_r.start()
    th_o = threading.Thread(target=lambda: out.append(pr.stdout.read()), daemon=True); th_o.start()
    killed = None
    while pr.poll() is None:
        if ev.wait(0.2):
            time.sleep(0.2); pr.kill(); killed = KILL; break
        if time.time() - t0 > TL + 60:
            pr.kill(); killed = "wall"; break
    pr.wait(); th_r.join(5); th_o.join(5)
    res = None
    for l in (out[0] if out else "").splitlines():
        if l.startswith("{"):
            try: res = json.loads(l)
            except ValueError: pass
    keep = {k: res.get(k) for k in ("status", "objective", "bound", "time", "nodes", "first_solution_time")} if res else None
    return {"phases": phases, "incs": incs, "early": early, "killed": killed, "result": keep, "returncode": pr.returncode, "wall": round(time.time() - t0, 1)}


for i, p in enumerate(PROBS):
    order = ["def_t1", "eh_t1", "def_t4", "eh_t4"] if i % 2 == 0 else ["eh_t1", "def_t1", "eh_t4", "def_t4"]
    arms = [a for a in order if (p, a) not in done]
    if not arms: continue
    try: mps = rb.fetch(p, WT / ".miplib_cache")
    except Exception as e:  # noqa: BLE001
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "arm": "fetch_error", "error": str(e)[:200]}) + "\n")
        continue
    for a in arms:
        kind, th = a.split("_t"); th = int(th)
        r = run_ours(mps, th, kind == "eh")
        r.update({"problem": p, "arm": a, "threads": th, "tl": TL, "commit": COMMIT, "src_dirty": bool(DIRTY), "cpu": CPU})
        with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
        print(p, a, r.get("killed"), (r.get("result") or {}).get("status"), r["wall"], (r["early"] or [""])[0][:90], flush=True)
