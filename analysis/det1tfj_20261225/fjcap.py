"""根の FJ の上限 (DET1T の J) が、前の形で上限に当たっていた問題の解を失わせないかの確かめ (HEAD5、2026-12-26)。
python3 analysis/det1tfj_20261225/fjcap.py <秒の区切り> → fjcap.jsonl (続きから)。1T・種 1・制限時間 600 秒 (FJ の上限は 5 秒) で、根の FJ が終わったら止める。
問題: 手元の mps の大きい方から (300 MB 超は除く) 40 問 + P58。前の形 (R) で根の FJ が 1.5 秒以上かかった問題だけ、直した形 (J) も回す。
rows = 根の前後の FJ2 の行 (手数・解の有無・目的値・止まり方・秒)、inc = 止めるまでの暫定解の行。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; V = Path("/home/user/es_v") / os.environ.get("VER", "j1"); O = D / os.environ.get("OUT", "fjcap.jsonl")
STOP = float(sys.argv[1]); T0 = time.time(); ONE = os.environ["ONE_PY"]
B = Path("/home/user/mps_bench"); C = WT / ".miplib_cache"
big = [f.stem for f in sorted(B.glob("*.mps"), key=lambda f: -f.stat().st_size) if f.stat().st_size < 3e8][:40]
P58 = json.load(open(WT / "analysis/actc2_20261210/shards.json"))["P58"]
M = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat det1tfj fjcap\n")
RE = re.compile(r"FJ2: .*?(\d+) steps, effort (\d+).*?least violated rows (\d+), found (\w+) \(objective (\S+)\), stopped by ([^,]+),.*?([\d.]+)s\s*$")


def run(p, a):
    f = next((x for x in (B / f"{p}.mps", C / f"{p}.mps", C / f"{p}.mps.gz") if x.exists()), None)
    if f is None: return {"problem": p, "arm": a, "err": "no mps"}
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(V / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_FJ_DEBUG="1",
               ENOMOTO_MIP_DET1T="onilkWPFGR" + ("J" if a == "J" else ""))
    t = time.time(); lines = []; end = "eof"
    pr = subprocess.Popen(["timeout", "240", sys.executable, ONE, str(V / "scripts"), str(f), "1", "600"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace", start_new_session=True)
    for l in pr.stderr:
        if "FJ2:" in l or "FJ-old" in l or "new incumbent" in l: lines.append(l.rstrip()[:400])
        if "SHRINK presolve end" in l: end = "root"; break
    try: os.killpg(pr.pid, 9)
    except ProcessLookupError: pass
    pr.wait()
    rows = [list(m.groups()) for l in lines if (m := RE.search(l))]
    return {"problem": p, "arm": a, "end": end, "rows": rows, "raw": [l for l in lines if "work" in l], "inc": [l[:200] for l in lines if "new incumbent" in l], "wall": round(time.time() - t, 1)}


try:
    done = {(r["problem"], r["arm"]): r for r in map(json.loads, O.read_text().splitlines())} if O.exists() else {}
    ONLY = os.environ.get("ONLY", "").split()
    for p in ONLY or dict.fromkeys(P58 + big):
        for a in os.environ.get("ARMS", "RJ"):
            if (p, a) in done: continue
            if a == "J" and not ONLY and max([float(x[-1]) for x in done.get((p, "R"), {}).get("rows", [])] or [0]) < 1.5: continue
            if time.time() - T0 > STOP: print("区切り"); raise SystemExit
            r = run(p, a); done[(p, a)] = r
            with open(O, "a") as f: f.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(p, a, r.get("end"), r.get("rows"), r.get("wall"), flush=True)
    print("all-done")
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
