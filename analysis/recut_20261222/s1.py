"""recut 段 1 (見込みの調べ): 木の途中で書き出した問題で根のカットのループを新しく回し、界を比べる。
  python3 s1.py 種 問題 [問題 ...] → res_s1.jsonl・logs/

1. 書き出しの求解 (既定、1T、種、600 秒、`ENOMOTO_MIP_DIAG_RECUTDUMP`): 木に入って `AT` 秒 (既定 60,200,400) に、問題 (元の境界 base・
   大域の境界 fix・fix にプールのカットを足した pool) と深いノード 40 個を書き出す (時点は HEAD5 の指示で 60・400 秒に減らした。200 秒は差が出た問題だけ) (src/mip/recutdiag.rs)。MPS は作業用の置き場 (W) に置き、
   コミットしない。
2. 書き出した各時刻で、次の腕を解く (1T・種 1・`ENOMOTO_MIP_FOLD=0`・打ち切り値は書き出した時点の刈りの上限)。
   `ENOMOTO_MIP_DIAG_RECUTEVAL` で、根の後に初めて根まで戻った所の根の界と、深いノードの境界を当てた LP の値を取って終える。
   - b: pool を前処理なし・再スタートなし・根のカットのラウンド 0 (プールのカットを戻しただけ。ROOTRECUT と同じ)
   - c: base を前処理なし・再スタートなしで (固定なしで新しく分離)。時刻によらないので問題ごとに 1 回 (base が同じなら)
   - d: fix を前処理なし・再スタートなしで (固定を入れて新しく分離)
   - e: pool を前処理なし・再スタートなしで (プールのカットも持ったまま、固定を入れて新しく分離)
   - dp: fix を前処理あり・再スタートありで (実際の作り直しに近い。列が変わるのでノードは測らない)
   - c500・d500: c・d に `ENOMOTO_T_MIP_CUT_ROUNDS=500`・`ENOMOTO_T_MIP_CUT_PHASE2_ROUNDS=500` (根のカットのラウンドの上限を外した腕、GcYE の試作)
   大域の固定・締めが 0 の時点では d・dp・d500 を省く (fix = base)。
   `RECUT_MODE=dump` で書き出しだけ (固定の数を先に数える)、`=eval` で書き出し済みの問題を測るだけ。
   (a) 元の根の界は書き出しの求解の root_bound。
"""
import gzip, hashlib, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = D / "res_s1.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
W = Path(os.environ.get("RECUT_W", "/tmp/recut_w")); W.mkdir(parents=True, exist_ok=True)
AT = os.environ.get("RECUT_AT", "60,400")
MODE = os.environ.get("RECUT_MODE", "all")  # dump: 書き出しだけ (固定の数を数える)、eval: 書き出し済みの問題を測るだけ、all: 両方
ARMS_ONLY = os.environ.get("RECUT_ARMS")
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"
HOST = os.environ.get("RECUT_HOST", "?")
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
R500 = {"ENOMOTO_T_MIP_CUT_ROUNDS": "500", "ENOMOTO_T_MIP_CUT_PHASE2_ROUNDS": "500"}
NOPRE = {"ENOMOTO_MIP_NO_PRESOLVE": "1", "ENOMOTO_T_MIP_MAX_RESTARTS": "0"}
EV_ARMS = {  # 腕: (ファイル, 印)
    "b": ("pool", dict(NOPRE, ENOMOTO_T_MIP_CUT_ROUNDS="0")),
    "c": ("base", NOPRE),
    "d": ("fix", NOPRE),
    "e": ("pool", NOPRE),
    "dp": ("fix", {}),
    "c500": ("base", dict(NOPRE, **R500)),
    "d500": ("fix", dict(NOPRE, **R500)),
}


def solve(mps, env, tl, log):
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"],
                            env=env, capture_output=True, text=True, timeout=tl + 300)
        out, err = pr.stdout, pr.stderr; stopped = False
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or ""); err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or ""); stopped = True
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    with gzip.open(log, "wt") as f: f.write(err)
    return res, err, stopped, round(time.time() - t0, 1)


def put(rec):
    rec.update(host=HOST, src=SRC, at=time.strftime("%m-%d %H:%M:%S"))
    with open(OUT, "a") as f: f.write(json.dumps(rec) + "\n")


def dump(p, seed):
    mps = rb.fetch(p, WT / ".miplib_cache")
    pre = W / f"{p}_s{seed}"
    env = dict(env0, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(seed),
               ENOMOTO_MIP_DIAG_RECUTDUMP=str(pre), ENOMOTO_T_MIP_DIAG_RECUTDUMP_AT=AT)
    res, err, stopped, wall = solve(mps, env, 600, LOGS / f"{p}_s{seed}_dump.log.gz")
    tr = re.search(r"^TRSTAT: tree start outer ([0-9.]+)", err, re.M)
    dumps = re.findall(r"MIP: RECUTDUMP: wrote (\S+)_\*\.mps at tree ([0-9.]+)s", err)
    put({"problem": p, "seed": seed, "arm": "dump", "result": res, "stopped": stopped, "wall": wall, "tree_start": float(tr[1]) if tr else None,
         "dumps": [d[0] for d in dumps]})
    print(p, seed, "dump", (res or {}).get("status"), (res or {}).get("bound"), "dumps", len(dumps), flush=True)
    return [d[0] for d in dumps]


def evaluate(p, seed, tag, arm, seen_c):
    f, extra = EV_ARMS[arm]
    mps = Path(f"{tag}_{f}.mps")
    info = json.load(open(f"{tag}_info.json"))
    t = re.search(r"_t(\d+)$", tag)[1]
    if arm in ("d", "dp", "d500") and not (info["fixed_int"] + info["fixed_cont"] + info["tight_int"] + info["tight_cont"]):
        return  # 大域の固定・締めがなければ fix は base と同じ ((d) は (c) と同じ)
    if arm in ("c", "c500"):
        h = hashlib.sha1(mps.read_bytes()).hexdigest()
        if (arm, h) in seen_c:
            return
        seen_c.add((arm, h))
    env = dict(env0, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_FOLD="0",
               ENOMOTO_MIP_CUTOFF=repr(info["cutoff"]) if info["cutoff"] is not None else "inf",
               ENOMOTO_MIP_DIAG_RECUTEVAL=f"{tag}_nodes.txt", **extra)
    res, err, stopped, wall = solve(mps, env, 600, LOGS / f"{p}_s{seed}_t{t}_{arm}.log.gz")
    m = re.search(r"^MIP: RECUTEVAL root (\S+) rows (\d+) \(problem (\d+)\) pool (\d+) restarts (\d+) t (\S+)", err, re.M)
    nodes = [float(x) for x in re.findall(r"^MIP: RECUTEVAL node \d+ depth \d+ lb \S+ lp (\S+)", err, re.M)]
    skipped = bool(re.search(r"^MIP: RECUTEVAL skipped", err, re.M))
    put({"problem": p, "seed": seed, "t": int(t), "arm": arm, "info": info, "root": float(m[1]) if m else None, "rows": int(m[2]) if m else None,
         "root_t": float(m[6]) if m else None, "restarts": int(m[5]) if m else None, "nodes": nodes, "node_skipped": skipped,
         "status": (res or {}).get("status"), "bound": (res or {}).get("bound"), "objective": (res or {}).get("objective"), "stopped": stopped, "wall": wall})
    print(p, seed, t, arm, "root", m[1] if m else None, "tree_lb", info["tree_lb"], "nodes", len(nodes), (res or {}).get("status"), wall, flush=True)


if __name__ == "__main__":
    MARK.write_text(f"pid {os.getpid()}\nwhat recut 段 1\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    try:
        seed = int(sys.argv[1])
        for p in sys.argv[2:]:
            if MODE == "eval":
                tags = sorted({str(x)[:-len("_info.json")] for x in W.glob(f"{p}_s{seed}_t*_info.json")}, key=lambda x: int(x.rsplit("_t", 1)[1]))
            else:
                tags = dump(p, seed)
            if MODE == "dump":
                continue
            seen_c = set()
            for tag in tags:
                for arm in EV_ARMS:
                    if ARMS_ONLY and arm not in ARMS_ONLY.split(","):
                        continue
                    evaluate(p, seed, tag, arm, seen_c)
    finally:
        try:
            if MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
        except OSError: pass
