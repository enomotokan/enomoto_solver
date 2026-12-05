"""前処理の順を変えた推論の合わせの計測 (analysis/presolveorder_20261204、親 HEAD5 の依頼):
python analysis/presolveorder_20261204/run.py dump       前処理だけを回して書き出す (res_dump.jsonl。書き出しは logs/ に gzip で置き、問題の 10 回が
  そろったら summ.record で数えて summ.jsonl・bounds/ に残し、書き出しは消す)
python analysis/presolveorder_20261204/run.py solve 名前… 合わせた境界を入れて解く (res_solve.jsonl。境界は bounds/<問題>.txt、summ.py が作る)
- 問題: P の 58 問 (analysis/cbcimpl_20261029/probs.py) と前処理が長い 6 問。1 スレッド・種 1・時間の上限 60 秒 (前処理の期限はこれに比例)。
- 形: D = 既定の前処理 (双対の簡約・対称性を含む。前処理の前の置き換え ENOMOTO_MIP_FOLD・ENOMOTO_MIP_VUBAGG だけは切る)、P = 双対の簡約・対称性・被約費用を切った前処理 (PRIMAL_ENV)。
  それぞれ並べ替えの種 0 (並べ替えない = 既定の順) と 1〜4 (診断 ENOMOTO_MIP_DIAG_PREORDER、行・列を種から決まる順に並べ替える)。
- 書き出しは診断 ENOMOTO_MIP_DIAG_PREDUMP (src/mip/mod.rs の diag_predump)。書いたらプロセスが終わるので求解はしない。
- 止めても同じコマンドで続きから回る。ソルバーは同時に 1 つ。"""
import gzip, json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
import summ  # noqa: E402
from probs import PROBS  # noqa: E402
LONG = ["ex9", "supportcase6", "neos-3555904-turama", "mzzv11", "nursesched-medium-hint03", "splice1k1"]
ALL = PROBS + [p for p in LONG if p not in PROBS]
ORDERS = [0, 1, 2, 3, 4]
# 双対の簡約 (実行可能解を削る) を切る: LP 前処理の双対の段・支配される列の固定・対称性 (軌道の固定を含む)・双対による等式化・
# 根の被約費用の固定・VBCLQ の e (解の目的値の上限による固定)
PRIMAL_ENV = {
    "ENOMOTO_DBG_SKIP": "dualfix,dualfreeineq,dualpropagate,dualtightineq,forcingcol,mipdualprop",
    "ENOMOTO_MIP_DOMCOL": "0", "ENOMOTO_MIP_NO_SYMMETRY": "1", "ENOMOTO_MIP_ORBPP": "0", "ENOMOTO_MIP_DUALEQ": "0",
    "ENOMOTO_MIP_NO_EARLY_REDCOST": "1", "ENOMOTO_MIP_SYMPRE": "0",
    "ENOMOTO_MIP_VBCLQ": "0",
}
# 前処理の前の置き換えは、どちらの形でも切る:
# - 畳み込み (ENOMOTO_MIP_FOLD、対称性で列をまとめて前処理の前に列を減らす) は元の列の番号に戻せない
# - 双対の集約 (ENOMOTO_MIP_VUBAGG、前処理の前に x_j を y に置き換え、x_j を 0 に固定した形で解く) は、書き出しでは x_j が
#   「0 に固定」に見え、最適解を切る固定として合わせに入る (切らなかった 1 回目の計測では physiciansched6-2 で 521 列。
#   合わせた境界で解くと実行不能。old_vubagg_on/ と README)
PRECHG = {"ENOMOTO_MIP_FOLD": "0", "ENOMOTO_MIP_VUBAGG": "0"}
MODES = {"D": PRECHG, "P": {**PRIMAL_ENV, **PRECHG}}
TL = 60
LOGS = D / "logs"


def rss_mb(pid):
    try:
        for l in open(f"/proc/{pid}/status"):
            if l.startswith("VmRSS:"): return int(l.split()[1]) / 1024
    except OSError:
        pass
    return 0.0


def worker(mps, extra, tl=TL):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(extra); env["ENOMOTO_MIP_THREADS"] = "1"; env["ENOMOTO_T_MIP_SEED"] = "1"
    t0 = time.time(); peak = 0.0; killed = False
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            peak = max(peak, rss_mb(pr.pid)); time.sleep(0.2)
            if time.time() - t0 > tl + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0); err = ef.read()
    return out, err, pr.returncode, killed, round(peak), round(time.time() - t0, 2)


def fetch(p):
    for _ in range(5):
        try: return rb.fetch(p, WT / ".miplib_cache")
        except Exception: time.sleep(30)  # noqa: BLE001
    return None


def dump():
    OUT = D / "res_dump.jsonl"
    done = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            r = json.loads(l); done.add((r["problem"], r["mode"], r["order"]))
    LOGS.mkdir(exist_ok=True)
    for p in ALL:
        mps = None
        for mode, menv in MODES.items():
            for o in ORDERS:
                if (p, mode, o) in done: continue
                mps = mps or fetch(p)
                f = LOGS / f"{p}_{mode}{o}.txt"
                f.unlink(missing_ok=True)
                env = dict(menv); env["ENOMOTO_MIP_DIAG_PREDUMP"] = str(f); env["ENOMOTO_MIP_DIAG_PREORDER"] = str(o)
                out, err, rc, killed, peak, wall = worker(mps, env)
                head = None
                if f.exists():
                    with open(f) as fi: head = fi.readline().split()
                    with open(f, "rb") as fi, gzip.open(str(f) + ".gz", "wb") as fo: fo.write(fi.read())
                    f.unlink()
                row = {"problem": p, "mode": mode, "order": o, "rc": rc, "killed": killed, "peak_mb": peak, "wall": wall,
                       "status": head[1] if head else ("killed" if killed else "nodump"),
                       "secs": float(head[5]) if head else None, "ticks": float(head[6]) if head else None,
                       "m": int(head[2]) if head else None, "n": int(head[3]) if head else None, "nnz": int(head[4]) if head else None,
                       "at": time.strftime("%m-%d %H:%M:%S")}
                if not head: row["err_tail"] = err[-300:]
                with open(OUT, "a") as fo: fo.write(json.dumps(row) + "\n")
                print(p, mode, o, row["status"], row["secs"], peak, wall, flush=True)
        # 10 回そろったら数えて summ.jsonl に足し、書き出しを消す
        mm = {}
        for l in OUT.read_text().splitlines():
            r = json.loads(l)
            if r["problem"] == p: mm[(r["mode"], r["order"])] = r
        SUMM = D / "summ.jsonl"
        have = {json.loads(l)["problem"] for l in SUMM.read_text().splitlines()} if SUMM.exists() else set()
        if len(mm) == 2 * len(ORDERS) and p not in have:
            rec = summ.record(p, mm, True)
            with open(SUMM, "a") as fo: fo.write(json.dumps(rec) + "\n")
            for f in LOGS.glob(f"{p}_*.txt.gz"): f.unlink()


def solve(names):
    OUT = D / "res_solve.jsonl"
    done = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            r = json.loads(l); done.add((r["problem"], r["cfg"]))
    for p in names:
        mps = fetch(p)
        for cfg in ("def", "merged"):
            if (p, cfg) in done: continue
            env = {} if cfg == "def" else {"ENOMOTO_MIP_DIAG_PREBOUNDS": str(D / "bounds" / f"{p}.txt")}
            out, err, rc, killed, peak, wall = worker(mps, env)
            try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
            except Exception: res = {"status": "killed" if killed else "crash", "returncode": rc}  # noqa: BLE001
            tl = [l for l in err.splitlines() if "DIAG_PREBOUNDS" in l]
            with open(OUT, "a") as fo:
                fo.write(json.dumps({"problem": p, "cfg": cfg, "result": res, "peak_mb": peak, "wall": wall, "prebounds": tl[-1] if tl else None}) + "\n")
            print(p, cfg, res.get("status"), res.get("time"), res.get("root_bound"), flush=True)


if __name__ == "__main__":
    {"dump": lambda: dump(), "solve": lambda: solve(sys.argv[2:])}[sys.argv[1]]()
