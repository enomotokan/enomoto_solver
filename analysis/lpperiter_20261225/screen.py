"""書き出した根の LP (dump.sh の <置き場>/<問題>.mps) を、当方 (TwoStageLp・冷えた始動) と HiGHS (双対単体法、LP の前処理なし・あり) で解き、
反復/秒を比べる。1 スレッド・1 本ずつ。使い方: python3 -I screen.py <置き場> <テストのバイナリ> <秒> <出力.jsonl> [問題 ...]
1 反復あたりの秒は、LP が大きい・終わらない問題では時間で切った所までの平均。腕 (環境変数 ARMS、既定 ours,hph): ours (ENOMOTO_PROF_PHASES_EXT で段の計時つき) / tiny (ours に、1e-14 未満を 0 にする
既存の試作 LU_TINY_HS=1i・LU_BTRAN_TINY=1 を足す) / hph (HiGHS 前処理なし、
highs_analysis_level=8 の段の計時つき) / hoff (計時なし) / hon (前処理あり)。続きから回る。
計測中の印 .git/measuring を置く。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]
lpd, binp, tl, out = Path(sys.argv[1]), sys.argv[2], float(sys.argv[3]), Path(sys.argv[4])
ps = sys.argv[5:] or sorted((f.stem for f in lpd.glob("*.mps")), key=lambda p: (lpd / f"{p}.mps").stat().st_size)
MARK = ROOT / ".git/measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat lpperiter {out.name}\nstart {time.strftime('%F %T')}\n")
atexit.register(lambda: MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n") and MARK.unlink())
signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
(D / "logs").mkdir(exist_ok=True)
done = {(r["p"], r["arm"]) for r in map(json.loads, open(out))} if out.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", LD_LIBRARY_PATH="/usr/local/lib")
for p in ps:
    for arm in os.environ.get("ARMS", "ours,hph").split(","):
        if (p, arm) in done: continue
        t0 = time.time()
        if arm in ("ours", "tiny"):
            cmd = [binp, "cut_lp_debug", "--ignored", "--nocapture"]; env = dict(env0, CUTLP=str(lpd / p), CUTLP_COLD="1", CUTLP_TIME=str(tl), ENOMOTO_PROF_PHASES_EXT="1", **({"ENOMOTO_LU_TINY_HS": "1i", "ENOMOTO_LU_BTRAN_TINY": "1"} if arm == "tiny" else {}))
        else:
            tool = ["analysis/lpiter_20261127/hphase.py", "rel"] if arm == "hph" else ["analysis/rootlp_iter_20261211/hlp.py"]
            cmd = [sys.executable, "-I", str(ROOT / tool[0])] + tool[1:] + [str(lpd / f"{p}.mps"), str(tl)] + (["presolve=on"] if arm == "hon" else []); env = env0
        try: r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=tl * 2 + 300); txt = r.stdout + r.stderr
        except subprocess.TimeoutExpired: txt = ""
        d = {"p": p, "arm": arm}
        with gzip.open(D / "logs" / f"{p}_{arm}.log.gz", "wt") as f: f.write(txt)
        if arm in ("ours", "tiny"):
            m = re.search(r"status=(\w+)\S* iters=(\d+) time=([\d.]+)s", txt)
            if m: d.update(status=m[1], iters=int(m[2]), secs=float(m[3]))
            m = re.search(r"n=(\d+) m=(\d+) nnz=(\d+)", txt)
            if m: d.update(n=int(m[1]), m=int(m[2]), nnz=int(m[3]))
        else:
            l = [l for l in txt.splitlines() if l.startswith("{")]
            if l: h = json.loads(l[-1]); d.update(status=h["status"], iters=h["iters"], secs=h["secs"], phases=h.get("phases"), calls=h.get("calls"))
        if "secs" not in d: d["err"] = txt[-300:]
        elif d["iters"]: d["us"] = round(1e6 * d["secs"] / d["iters"], 1)
        d["wall"] = round(time.time() - t0, 1)
        with open(out, "a") as f: f.write(json.dumps(d, ensure_ascii=False) + "\n")
        print(d, flush=True)
