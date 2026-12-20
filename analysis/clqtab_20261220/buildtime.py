"""クリーク表の試作 `ENOMOTO_MIP_CLQTAB` の作る時間とメモリ (HEAD5 の依頼 2026-12-20 の (2))。
問題ごとに旧来 (def) と表 (tab) で、根の前で止めて (`ENOMOTO_MIP_DEBUG_PRETIME=stop`)、前処理の中で衝突グラフを作ったすべての回の時間
(`PRETIME_FINE` の `clq_build`)・根まで (`total`)・前処理 (`@presolve_mip`)・子のプロセスの最大 RSS (wait4 の ru_maxrss) を取る。
1 スレッド、種 1、上限 600 秒、1 問 600 秒で打ち切る。
使い方: python buildtime.py [問題 ...]  → buildtime.jsonl に (問題, 設定) ごとに 1 行 (途中から再開できる)。"""
import json, os, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

PROBS = sys.argv[1:] or [
    # 作る時間が根までの 10% を超える問題 (analysis/cliquetable_20261220 §4)
    "nursesched-medium-hint03", "nursesched-medium04", "nursesched-sprint02", "nursesched-sprint-hidden09", "nursesched-sprint-late03",
    "gmut-75-50", "gmut-76-40", "gmut-76-50", "neos-4555749-wards", "t1722", "neos-4533806-waima", "ds", "neos-941313", "cod105",
    # 上限を越える長い行の多い問題 (表の大きさ・neighbors の展開のメモリ)
    "nw04", "air03", "eil33-2", "square41", "square47", "eilA101-2", "supportcase6", "s100", "s250r10", "co-100",
    "proteindesign121hz512p9", "proteindesign122trx11p8", "neos-4531126-vouga", "satellites3-25",
]
CFGS = {"def": {}, "tab": {"ENOMOTO_MIP_CLQTAB": "1"}}
TL, WALL = 600, 600
out = D / "buildtime.jsonl"
done = {(r["problem"], r["cfg"]) for r in map(json.loads, open(out))} if out.exists() else set()
cache = WT / ".miplib_cache"
for p in PROBS:
    had = (cache / f"{p}.mps").exists()
    mps = rb.fetch(p, cache)
    for cfg, extra in CFGS.items():
        if (p, cfg) in done:
            continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_MIP_DEBUG_PRETIME_FINE="1", **extra)
        t0 = time.time()
        pr = subprocess.Popen([sys.executable, "-u", str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        killer = threading.Timer(WALL, pr.kill)
        killer.start()
        pt, ext = None, None
        for line in pr.stdout:
            if line.startswith("PRETIME "):
                pt = dict(tok.partition("=")[::2] for tok in line.split()[1:])
            elif "MIP: clique extension:" in line:
                ext = line.strip()[:300]
        killer.cancel()
        _, status, ru = os.wait4(pr.pid, 0)
        pr.returncode = os.waitstatus_to_exitcode(status)
        res = {"problem": p, "cfg": cfg, "rc": pr.returncode, "wall": round(time.time() - t0, 1), "maxrss_mb": ru.ru_maxrss // 1024, "pretime": pt, "ext": ext}
        with open(out, "a") as f:
            f.write(json.dumps(res) + "\n")
        cb = (pt or {}).get("clq_build")
        print(p, cfg, "clq_build", cb, "total", (pt or {}).get("total"), "rss", res["maxrss_mb"], "wall", res["wall"], "rc", res["rc"], flush=True)
    if not had:
        mps.unlink(missing_ok=True)
