"""割り当ての構造の診断 (段階 1 の 2): python analysis/alldiff_20261201/nodediag.py [--out nodediag.jsonl]

diag.jsonl で構造が見つかった問題を ENOMOTO_MIP_ALLDIFF_DIAG=n で解き (1 スレッドと 4 スレッド、種 1)、木のノードの伝播の後に
マッチングの伝播で増える固定・矛盾の数 (src/mip/alldiff.rs の node_diag、境界は変えない) の終わりの行を拾う。
時間: KEY の 5 問は 600 秒、ほかは 60 秒。止めても同じコマンドで続きから回る (同じ (問題, スレッド) は飛ばす)。
キャッシュに無い問題は取ってきて、回した後に消す。"""
import argparse, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
ap = argparse.ArgumentParser(); ap.add_argument("--out", default=str(D / "nodediag.jsonl")); a = ap.parse_args()
KEY = ["ns1644855", "drayage-100-23", "drayage-25-23", "neos-2746589-doon", "qap10", "academictimetablesmall"]
probs = [json.loads(l)["problem"] for l in open(D / "diag.jsonl") if json.loads(l).get("structs", 0) > 0]
probs = [p for p in KEY if p in probs] + sorted(p for p in probs if p not in KEY)
OUT = Path(a.out)
done = {(r["problem"], r["threads"]) for r in (json.loads(l) for l in (OUT.read_text().splitlines() if OUT.exists() else []) if l.strip())}
PAT = re.compile(r"alldiff node diag: nodes (\d+) fixnodes (\d+) fix0 (\d+) fix1 (\d+) infeas (\d+) free (\d+) secs ([\d.]+)")
for p in probs:
    for th in ("1", "4"):
        if (p, th) in done: continue
        tl = 600 if p in KEY else 60
        cached = (WT / ".miplib_cache" / f"{p}.mps").exists()
        mps = rb.fetch(p, WT / ".miplib_cache")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update({"ENOMOTO_MIP_ALLDIFF_DIAG": "n", "ENOMOTO_MIP_THREADS": th, "ENOMOTO_T_MIP_SEED": "1"})
        t0 = time.time()
        try:
            r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", th],
                               cwd=WT, env=env, capture_output=True, text=True, timeout=tl + 300)
            err, out = r.stderr, r.stdout
        except subprocess.TimeoutExpired as e:
            err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or ""); out = ""
        ms = PAT.findall(err)
        row = {"problem": p, "threads": th, "tl": tl, "wall": round(time.time() - t0, 1)}
        if ms:
            row.update(dict(zip(["nodes", "fixnodes", "fix0", "fix1", "infeas", "free", "secs"], [float(x) if "." in x else int(x) for x in ms[-1]])))
        try: row["result"] = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
        except Exception: row["result"] = None  # noqa: BLE001
        with open(OUT, "a") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(p, th, row.get("nodes"), row.get("fixnodes"), row.get("fix0"), row.get("fix1"), row.get("infeas"), row.get("secs"), flush=True)
        if not cached and th == "4":
            mps.unlink(missing_ok=True)
