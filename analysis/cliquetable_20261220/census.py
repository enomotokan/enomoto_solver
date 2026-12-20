"""クリーク表の下調べ (HEAD5 の依頼 2026-12-20): 診断 ENOMOTO_MIP_DEBUG_CLQEXTTAB の CLQEXTTAB 行 (クリーク行の拡張の衝突グラフを作った所) と、
ENOMOTO_MIP_DEBUG_PRETIME=stop の PRETIME 行 (根の前で止める、clq_build は PRETIME_FINE の区間) を集める。
設定: ENOMOTO_MIP_CLQEXT_ROWS=1 (試作の既定化の後の形)、1 スレッド、種 1、時間の上限 600 秒 (前処理の予算は普段と同じ)。
1 問は 300 秒で打ち切る。一覧は problems.json の order (P58 → rel240 → collection の非零 200 万以下)。
使い方: python census.py [開始 [終わり]]  → census.jsonl に問題ごとに 1 行 (途中から再開できる)。
環境変数 CENSUS_OUT で書く先 (既定 census.jsonl)、CENSUS_LIST で問題の一覧 (JSON の並び) を変えられる
(閉じた双子の数え直し 8ee14e09b の hash の不具合を直した後の再測定に使う)。
取ってきた問題は、rel240・P58 のもの以外は使った後に消す (ディスクの節約)。"""
import json, os, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
P = json.loads((D / "problems.json").read_text())
a = int(sys.argv[1]) if len(sys.argv) > 1 else 0
b = int(sys.argv[2]) if len(sys.argv) > 2 else len(P["order"])
if os.environ.get("CENSUS_LIST"):
    P["order"] = json.loads(Path(os.environ["CENSUS_LIST"]).read_text())
    b = len(P["order"]) if len(sys.argv) <= 2 else b
out = D / os.environ.get("CENSUS_OUT", "census.jsonl")
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
TL, WALL = 600, 300
cache = WT / ".miplib_cache"
for p in P["order"][a:b]:
    if p in done:
        continue
    had = (cache / f"{p}.mps").exists()
    t0 = time.time()
    try:
        mps = rb.fetch(p, cache)
    except Exception as e:  # noqa: BLE001
        with open(out, "a") as f:
            f.write(json.dumps({"problem": p, "set": P["set"][p], "error": str(e)[:200]}) + "\n")
        continue
    t_fetch = time.time() - t0
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_CLQEXT_ROWS="1", ENOMOTO_MIP_DEBUG_CLQEXTTAB="1",
               ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_MIP_DEBUG_PRETIME_FINE="1")
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, "-u", str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                          cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    killer = threading.Timer(WALL, pr.kill)
    killer.start()
    res = {"problem": p, "set": P["set"][p], "tab": [], "pretime": None}
    for line in pr.stdout:
        if line.startswith("CLQEXTTAB "):
            c = json.loads(line[10:])
            c["t"] = round(time.time() - t0, 2)
            res["tab"].append(c)
        elif line.startswith("PRETIME "):
            kv = {}
            for tok in line.split()[1:]:
                k, _, v = tok.partition("=")
                kv[k] = v
            res["pretime"] = kv
    killer.cancel()
    pr.wait()
    res["rc"] = pr.returncode
    res["killed"] = time.time() - t0 >= WALL - 1
    res["wall"] = round(time.time() - t0, 1)
    res["fetch_s"] = round(t_fetch, 1)
    with open(out, "a") as f:
        f.write(json.dumps(res) + "\n")
    if not had and P["set"][p] == "coll":
        mps.unlink(missing_ok=True)
    t = res["tab"][0] if res["tab"] else {}
    print(p, res["set"], "edges", t.get("edges"), "tab", t.get("tab_lits"), "cap", t.get("cap_lits", 0) + t.get("cap_edges", 0) if t else None,
          "build", t.get("build_s"), "pre", (res["pretime"] or {}).get("total"), "wall", res["wall"], flush=True)
