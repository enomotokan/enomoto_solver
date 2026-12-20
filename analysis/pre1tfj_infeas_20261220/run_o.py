"""試作 ENOMOTO_MIP_PRE1T_INFFIRST=po (5 節) の P58 1T の計測 (HEAD5 の依頼 2026-12-20): RP_RANGE=始め:終わり python analysis/pre1tfj_infeas_20261220/run_o.py [秒の上限]
- run.py の写し。腕は def (既定、=p が既定になった後) と inffpo (=po)。RP_RANGE (P58 の並びの番号、終わりは含まない。既定は全部) で分担し、
  出力は res_p58o_t1_<始め>_<終わり>.jsonl (分担ごとに別のファイル)。分担は前の計測の時間で半分ずつにした 0:18 (HsTC) と 18:58 (Jhri)。
- 問題は P58 (analysis/actc2_20261210/shards.json の "P58")、1 スレッド、種 1、600 秒。
- (問題) ごとに 2 つの腕を続けて解き (順は問題ごとに入れ替える)、res_p58_t1.jsonl に 1 行ずつ足す。同じ (問題, 腕) があれば飛ばす
  (止まったら同じコマンドで続きから)。引数の秒 (既定は無し) を過ぎたら次の問題に入らずに止まる (2 時間の区切り用)。
- 解き方は analysis/lcgtree_20261209/run.py と同じ (scripts/run_miplib_benchmark.py --worker-ours、ENOMOTO_ を外して腕の設定だけ足す)。
  最初の暫定解の時刻 (first_solution_time) も残す。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
CFGS = {"def": {}, "inffpo": {"ENOMOTO_MIP_PRE1T_INFFIRST": "po"}}
TH, SEED, TL = "1", 1, 600.0
STOP = float(sys.argv[1]) if len(sys.argv) > 1 else None
probs = json.load(open(WT / "analysis/actc2_20261210/shards.json"))["P58"]
a, b = (int(x) for x in os.environ.get("RP_RANGE", f"0:{len(probs)}").split(":"))
OUT = D / f"res_p58o_t1_{a}_{b}.jsonl"
idx = range(a, b)
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"]))
t_start = time.time()
cfgs = list(CFGS)
for i in idx:
    p = probs[i]
    if all((p, c) in done for c in cfgs):
        continue
    if STOP is not None and time.time() - t_start > STOP:
        print("区切りの時間を過ぎたので止める"); break
    mps = rb.fetch(p, WT / ".miplib_cache")
    for c in cfgs[i % 2:] + cfgs[:i % 2]:
        if (p, c) in done: continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(CFGS[c]); env["ENOMOTO_MIP_THREADS"] = TH; env["ENOMOTO_T_MIP_SEED"] = str(SEED); env["OPENBLAS_NUM_THREADS"] = "1"
        t0 = time.time()
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", TH],
                                cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=TL + 300)
            out = pr.stdout
        except subprocess.TimeoutExpired:
            out = ""
        try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
        except Exception: res = {"status": "crash"}  # noqa: BLE001
        row = {"problem": p, "th": TH, "cfg": c, "seed": SEED, "tl": TL, "status": res.get("status"), "time": res.get("time"), "nodes": res.get("nodes"),
               "obj": res.get("objective"), "bound": res.get("bound"), "first_sol_time": res.get("first_solution_time"),
               "first_sol_obj": res.get("first_solution_objective"), "wall": round(time.time() - t0, 2)}
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, c, row["status"], row["time"], row["nodes"], flush=True)
