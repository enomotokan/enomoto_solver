"""LCGHARM の w の既定化の材料 (HEAD5 の依頼 2026-12-10): def と w を P58 4T・lcgproof 4T で直接並べる。python analysis/lcgharm_20261210/run3.py
(run2.py の写し。腕は def・w だけ、組は p58 (60 秒) と lcgproof (120 秒) の種 1〜3、結果は res3.jsonl。入っている enomoto_solver が
この作業場のものかを始めに確かめる (手元の efizow の版の確かめの後に戻し忘れないように)。)
--- 以下は run2.py の説明
- 腕 (どれも 4T、LCGTHREAD の文字で。w は全部の腕に入れる):
  w = efizow (案 2 だけ。解き方は既定と同じ)、wp = efizowp (案 1)、wc = efizowc (案 3)、wpc = efizowpc (案 1 + 3)。
  def = 既定 (w なし) は neos5・neos-911970 の種 1〜8 だけに足す (w の手間の減りを見る)。
- 組: vol = neos5・neos-911970 (揺れが大きい) を種 1〜8、60 秒。lcgproof = analysis/lcgproof_20261207/picked.json の 19 問を種 1〜3、120 秒
  (nolcg では 300 秒だったが、19 問 × 4 腕 × 3 種で 19 時間を越えるので 120 秒にした。時間切れの問題は終わりの下界で比べる)。
  watch = bnatt400 を種 1〜3、120 秒 (FinV の 1T の LCGBANK `y` で時間切れになった)。
  p58 = P58 (analysis/cbcimpl_20261029/probs.py) を種 1〜3、60 秒 (vol の 2 問は vol で回すので除く)。
- どの腕にも診断 ENOMOTO_MIP_LCGHARM=1 を足す (解き方は変えない)。結果は res2.jsonl。同じ (組, 問題, 腕, 種) の行は飛ばす (版は行の src に書く)。
- 12-10: 8d2db400f の c に、止めるときに同じ所を回り続ける傷があった。その版の wc・wpc の行は res2_cbug.jsonl に移し、直した 003509c77 で
  回し直す。8d2db400f → 003509c77 の src の差は、c の直しと、既定切の ROOTLPP の x だけ (w・wp の道筋は同じ) なので、w・wp の行はそのまま使う。"""
import gzip, json, os, random, re, resource, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
import probs  # noqa: E402

# w の既定化 (efizo → efizow) の後に回すので、def は前の既定 efizo を明示して入れる (w は今の既定 = 印なし)
ARMS = {"def": "efizo", "w": None}
VOL = ["neos5", "neos-911970"]
LP = [x["problem"] for x in json.loads((WT / "analysis/lcgproof_20261207/picked.json").read_text())["picked"]]
JOBS = [("p58", p, [1, 2, 3], 60, ["def", "w"]) for p in probs.PROBS]
JOBS += [("lcgproof", p, [1, 2, 3], 120, ["def", "w"]) for p in LP]
# 引数に組の名前 (p58 か lcgproof) を渡すと、その組だけを回し、結果は res3_<組>.jsonl に書く (台を分けて回す用。同じ問題の def と w は同じ台で回る)
if len(sys.argv) > 1:
    JOBS = [j for j in JOBS if j[0] == sys.argv[1]]
    OUT = D / f"res3_{sys.argv[1]}.jsonl"
else:
    OUT = D / "res3.jsonl"
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
_cur = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, cwd="/").stdout.strip()
if not _cur.startswith(str(WT)):
    sys.exit(f"入っている enomoto_solver ({_cur}) がこの作業場のものでない。pip install -e . をし直す")
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
if subprocess.run(["git", "-C", str(WT), "diff", "--quiet", "HEAD", "--", "src"]).returncode != 0:
    sys.exit("src にコミットしていない変更がある")
SRC = subprocess.run(["git", "-C", str(WT), "log", "-1", "--format=%h", "--abbrev=9", "--", "src"], capture_output=True, text=True).stdout.strip() or SRC

done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            if r["result"].get("status") not in ("crash", "fetch_error"):
                done.add((r["set"], r["problem"], r["arm"], r["seed"]))

PAT = re.compile(r"^LCGTHREAD: \{|LCGHARM|MIP: literal conflicts: added|MIP: restart|LCGTHREAD: closed")


def run(arm, seed, tl, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    if ARMS[arm]: env["ENOMOTO_MIP_LCGTHREAD"] = ARMS[arm]
    env.update({"ENOMOTO_MIP_THREADS": "4", "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_LCGHARM": "1"})
    r0 = resource.getrusage(resource.RUSAGE_CHILDREN); t0 = time.time(); killed = False
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "4"],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            time.sleep(0.5)
            if time.time() - t0 > tl + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0); err = ef.read()
    r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    res["lines"] = [l.strip()[:3000] for l in err.splitlines() if PAT.search(l)][-12:]
    res["cpu"] = round(r1.ru_utime - r0.ru_utime + r1.ru_stime - r0.ru_stime, 2)
    return res, err, round(time.time() - t0, 1)


for st, p, seeds, tl, arms0 in JOBS:
    for seed in seeds:
        arms = list(arms0); random.Random(f"{p}|{seed}").shuffle(arms)
        for arm in arms:
            if (st, p, arm, seed) in done: continue
            mps = rb.fetch(p, WT / ".miplib_cache")
            res, err, wall = run(arm, seed, tl, mps)
            with gzip.open(LOGS / f"r3_{p}_{arm}_s{seed}_{SRC}.log.gz", "wt") as fo: fo.write(err)
            with open(OUT, "a") as f:
                f.write(json.dumps({"set": st, "problem": p, "arm": arm, "seed": seed, "tl": tl, "src": SRC, "result": res, "wall": wall, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
            print(st, p, arm, seed, res.get("status"), res.get("objective"), res.get("time"), flush=True)
