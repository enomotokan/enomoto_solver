"""試作 GAP1_FFADAPT を candp2_20261203 の組 (P 58 問 × 種 1〜3、1T・60 秒) で既定と比べる:
REGRESS_SRC=<コミット> python analysis/regress_20261205/run_p.py [設定,...]
- 問題・種・秒は analysis/candp2_20261203/shards.json の行 (設定の名前は見ない) から取る。
- (問題, 種) ごとに設定を続けて回す (同じ機械の同じころに並べるため)。結果は res_p.jsonl に 1 行ずつ足す。
- 止めても同じコマンドで続きから回る (同じ (問題, 設定, 種, 版) の行があれば飛ばす)。
- 1 回の求解は analysis/candp2_20261203/run.py と同じ形 (scripts/run_miplib_benchmark.py --worker-ours、上限 + 300 秒で打ち切り)。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

CFGS = {
    "def_t1": {},                                         # 既定 (GAP1 = uw)
    "ffe_t1": {"ENOMOTO_MIP_GAP1_FFADAPT": "e"},          # 試作の比べ方 e
    "ffb_t1": {"ENOMOTO_MIP_GAP1_FFADAPT": "b"},          # 試作の比べ方 b
    "gap1u_t1": {"ENOMOTO_MIP_GAP1": "u"},                # w なし
}
SRC = os.environ.get("REGRESS_SRC", "?")
cfgs = sys.argv[1].split(",") if len(sys.argv) > 1 else ["def_t1", "ffe_t1"]
OUT = D / "res_p.jsonl"
rows = [r for sh in json.loads((WT / "analysis/candp2_20261203/shards.json").read_text())["shards"] for r in sh]
jobs = sorted({(p, s, tl) for p, _, s, tl in rows}, key=lambda x: (x[1], x[0]))

done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if not l.strip(): continue
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "fetch_error"):
            done.add((r["problem"], r["cfg"], r["seed"], r["src"]))


def rss_mb(pid):
    try:
        for l in open(f"/proc/{pid}/status"):
            if l.startswith("VmRSS:"): return int(l.split()[1]) / 1024
    except OSError:
        pass
    return 0.0


def run(cfg, seed, mps, tl):
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update(CFGS[cfg]); env["ENOMOTO_MIP_THREADS"] = "1"; env["ENOMOTO_T_MIP_SEED"] = str(seed)
    env["ENOMOTO_MIP_LOG"] = "1"  # GAP1 FF の行を出すため (両方の設定に付ける)
    t0 = time.time(); peak = 0.0; killed = False
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            peak = max(peak, rss_mb(pr.pid)); time.sleep(0.5)
            if time.time() - t0 > tl + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0)
        ff = [l.strip() for l in ef if l.startswith("MIP: GAP1 FF")]
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    res["ff"] = ff[-1] if ff else None
    return res, round(peak), round(time.time() - t0, 1)


for p, seed, tl in jobs:
    for cfg in cfgs:
        if (p, cfg, seed, SRC) in done: continue
        mps = rb.fetch(p, WT / ".miplib_cache")
        res, peak, wall = run(cfg, seed, mps, tl)
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "src": SRC, "result": res, "max_rss_mb": peak, "wall": wall,
                                "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, cfg, seed, res.get("status"), res.get("time"), flush=True)
