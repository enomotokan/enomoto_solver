"""roottime の試し: 前処理・根の段の打ち切りを既存の診断の印で変え、解くまで (または根の終わりまで) の秒を見る。
  python3 e.py 腕 問題 [問題 ...] → res_e.jsonl・logs/<問題>_e_<腕>.log.gz
1T・種 1・時間の上限 600 秒 (gapsplit とそろえる)。`ENOMOTO_MIP_LOG=1`・`ENOMOTO_MIP_DEBUG_PRETIME=1`。腕は ARMS。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D))
import r  # noqa: E402
OUT = D / "res_e.jsonl"
ARMS = {
    "def": {},
    "enum_m": {"ENOMOTO_MIP_PRBENUM": "m"},                 # 列挙を PRELCG の仕事量の上限から外し、行の数 400・空振り 6 の上限 (HiGHS と同じ) で止める
    "enum_old": {"ENOMOTO_MIP_PRBENUM": "0", "ENOMOTO_MIP_ENUM_ADAPT": "0", "ENOMOTO_MIP_ENUM_PRESOLVE": "all"},  # PRELCG の中の列挙を切り、旧来の前処理の列挙を上限なしで
    "enum_loop": {"ENOMOTO_MIP_PRBENUM": "0", "ENOMOTO_MIP_ENUM_ADAPT": "0", "ENOMOTO_MIP_ENUM_PRESOLVE": "all", "ENOMOTO_MIP_ENUM_WHERE": "loop"},  # 同じく、プロービングと列挙を成果が出なくなるまで繰り返す
    "rbal_h": {"ENOMOTO_MIP_RBAL": "h"},   # 試作 RBAL の ① (根の発見法の枠を界の手間と釣り合わせる)
    "rbal_c": {"ENOMOTO_MIP_RBAL": "c"},   # 試作 RBAL の ② (根のカットを伸び ÷ 手間の釣り合いで止める)
    "rbal_1": {"ENOMOTO_MIP_RBAL": "1"},   # 両方
    "prbgain": {"ENOMOTO_MIP_PRBGAIN": "1"},   # 試作 PRBGAIN (③: PRELCG P の上限を得で延ばす)
    "prbext": {"ENOMOTO_MIP_PRBEXT": "1"},     # 上の改名 (旧名 PRBGAIN は prelcg.rs の古い試作と同名で、prbgain の腕は二つの試作が同時に入っていた)
    "enum_all": {"ENOMOTO_MIP_ENUM_PRESOLVE": "all", "ENOMOTO_MIP_PRBENUM": "m"},  # 列挙の上限を全部外す
}


def run(arm, p):
    g = r.G.get(p, {"To": 300.0}); mps = r.rb.fetch(p, r.WT / ".miplib_cache")
    env = dict(r.env0, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="1", **ARMS[arm])
    cap = min(600.0, g["To"] * 1.5) + 30.0
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(r.WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"],
                            env=env, capture_output=True, text=True, timeout=cap)
        out, err = pr.stdout, pr.stderr; stopped = False
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or ""); err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or ""); stopped = True
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    with gzip.open(r.LOGS / f"{p}_e_{arm}.log.gz", "wt") as f: f.write(err)
    pt = re.search(r"^PRETIME total=([0-9.]+)", err, re.M)
    tr = re.search(r"^TRSTAT: tree start outer ([0-9.]+)", err, re.M)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "arm": arm, "env": ARMS[arm], "stopped": stopped, "result": res, "presolve": float(pt[1]) if pt else None,
                            "tree_start": float(tr[1]) if tr else None, "wall": round(time.time() - t0, 1), "host": r.HOST, "src": r.SRC,
                            "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, arm, "stopped" if stopped else (res or {}).get("status"), (res or {}).get("time"), "presolve", pt[1] if pt else None, flush=True)


if __name__ == "__main__":
    r.MARK.write_text(f"pid {os.getpid()}\nwhat roottime 試し\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    try:
        arm = sys.argv[1]
        for p in sys.argv[2:]: run(arm, p)
    finally:
        try:
            if r.MARK.read_text().startswith(f"pid {os.getpid()}\n"): r.MARK.unlink()
        except OSError: pass
