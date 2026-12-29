"""python3 dcmp.py 並べ替えの置き場: D の時間の比べ (4T・60 秒・直列、既定 a と GSHARE=f の b を交互)。
×1 は受け取りが起きた P58 の問題だけ、q1・q2 は再スタートの記録がある P58 の 25 問 (両腕 REORDER=0)。先に走る腕は問題ごとに入れ替える。
結果 dres.jsonl (続きから)。b の標準エラーから GSHARE f の行を拾う。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; WT = Path(os.environ.get("CC_WT", R)); Q = Path(sys.argv[1]); P = json.loads((D / "problems.json").read_text()); OUT = D / "dres.jsonl"
done = {(r["s"], r["p"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
G = Path(subprocess.check_output(["git", "-C", str(R), "rev-parse", "--absolute-git-dir"], text=True).strip()) / "measuring"
G.write_text(f"pid {os.getpid()}\nwhat carrycount D\n")
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
pat = re.compile(r"GSHARE f: global bound versions applied (\d+), columns narrowed (\d+), FJ runs on the narrowed box (\d+) \(improvements (\d+)\), main incumbents injected (\d+)")
try:
    for si, s in enumerate(("x1", "q1", "q2")):
        for i, p in enumerate(P["dx1"] if s == "x1" else P["dq"]):
            for arm in ("ab" if (i + si) % 2 == 0 else "ba"):
                if (s, p, arm) in done: continue
                f = R / ".miplib_cache" / f"{p}.mps" if s == "x1" else Q / f"{p}_{s}.mps"
                e = base | ({"ENOMOTO_MIP_GSHARE": "f"} if arm == "b" else {}) | ({} if s == "x1" else {"ENOMOTO_MIP_REORDER": "0"}); t = time.time()
                r = subprocess.run([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(f), "60", "4", "1e-4"], cwd="/", env=e, capture_output=True, text=True, errors="replace")
                try: o = json.loads(r.stdout.strip().splitlines()[-1])
                except (ValueError, IndexError): o = {"status": f"rc {r.returncode}"}
                with open(OUT, "a") as h: h.write(json.dumps(dict(s=s, p=p, arm=arm, wall=round(time.time() - t, 2), restarts=len(re.findall(r"^MIP: restart \d+ \(", r.stderr, re.M)), g=[list(map(int, x)) for x in pat.findall(r.stderr)], **o)) + "\n")
finally: G.unlink(missing_ok=True)
print("済み D")
