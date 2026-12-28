"""列の少ない問題を 1T で 1 つずつ解き、腕ごとの秒・ノード・下界と、ノードの処理の区間計時を残す。
python3 run.py <版の python/> <結果.jsonl> <秒> <種,..> <問題,..> <腕,..>
順は 種 → 問題 → 腕 (同じ (問題, 種) の腕を続けて回す。腕の順は種ごとにずらす)。済んだ (腕, 問題, 種, 秒) は飛ばす。並列にしない。
腕 prof は既定 + ENOMOTO_MIP_NODEPROF=k + ENOMOTO_MIP_XPROF (解き方は変えない)。NODEPROF・NODEKIND・区間計時の行は <結果>.log/ に残す。"""
import json, os, subprocess, sys, time
P, O, TL, SEEDS, PR, ARMS = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4].split(","), sys.argv[5].split(","), sys.argv[6].split(",")
R = "/home/user/enomoto_solver"; M = "ENOMOTO_MIP_"; T = "ENOMOTO_T_MIP_"
A = {
 "def": {}, "def2": {}, "prof": {M + "NODEPROF": "k", M + "XPROF": "1"},
 "nolns": {T + "LNS_FREQ": "1000000000000000"},          # 木の大近傍探索 (ALNS) を呼ばない
 "nosep": {M + "NO_TREE_SEP": "1"},                      # 木の分離をしない (HiGHS 型の適応分離)
 "noproof": {M + "NO_DUAL_PROOF": "1"},                  # 双対証明 (境界で刈れた葉) を作らない
 "nolit": {M + "NO_LIT_CONFLICTS": "1"},                 # リテラルの衝突の節を溜めない
 "noconf": {M + "NO_CONFLICTS": "1", M + "NO_LIT_CONFLICTS": "1"},
 "nozi": {M + "NO_ZIROUND": "1"},                        # 毎ノードの ZI round
 "nodive": {M + "NO_NODE_DIVE": "1"},
 "sb4": {T + "SB_LOOKAHEAD": "4", T + "SB_ITERMULT": "2"},  # 強分枝を浅く
 "sb0": {T + "SB_MAXCAND": "0"},                         # 強分枝をしない
}
for a in ARMS:
    if a not in A: A[a] = dict(kv.split("=", 1) for kv in a.split("+"))
done = set()
if os.path.exists(O): done = {(d["arm"], d["p"], d["seed"], d["tl"]) for d in map(json.loads, open(O))}
os.makedirs(O + ".log", exist_ok=True)
for k, s in enumerate(SEEDS):
    for p in PR:
        for a in ARMS[k % len(ARMS):] + ARMS[:k % len(ARMS)]:
            if (a, p, s, TL) in done: continue
            env = {k_: v for k_, v in os.environ.items() if not k_.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=P, ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_LOG="1", **A[a])
            t = time.time()
            r = subprocess.run([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/{p}.mps", "--time-limit", str(TL), "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
            d = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "err": r.stderr[-400:]})
            L = r.stderr.splitlines(); nd = [l[5:] for l in r.stderr.splitlines() if l.startswith("MIP: node diag")]
            open(f"{O}.log/{p}.{a}.s{s}.t{TL:g}.txt", "w").write("\n".join(l if l.startswith("TKSCAN") else l[:600] for i, l in enumerate(L) if l.startswith(("NODEPROF", "NODEKIND", "TKSCAN")) or i >= len(L) - 400))
            q = dict(arm=a, p=p, seed=s, tl=TL, status=d.get("status"), time=d.get("time"), nodes=d.get("nodes"), obj=d.get("objective"), bound=d.get("bound"), wall=round(time.time() - t, 1), diag=nd[-1:], load=os.getloadavg()[0], err=d.get("err"))
            open(O, "a").write(json.dumps(q, ensure_ascii=False) + "\n"); print(p, a, s, q["status"], q["time"], q["nodes"], q["obj"], q["bound"], flush=True)
print("RUNDONE")
