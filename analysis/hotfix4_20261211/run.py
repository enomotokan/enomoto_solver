"""HOTFIX4 (HOTSPOT の候補 1〜4) の前後の比べ。リポジトリの根から: timeout 6900 python analysis/hotfix4_20261211/run.py 組
組: p58 = P58 × 種 1〜3 × 1T・4T × 3 版 (60 秒)、focus = pk1・mzzv42z・30n20b8・h80x6320d (HOTFIX4)・noswot・timtab1 (INCRAUDIT) × 1T・4T × 3 回 × 3 版 (種 1、60 秒)、
ii = P58 × 種 1〜3 × 1T・4T × D・DQ・DC (道筋が変わりうる試作、60 秒)、
v3 = mzzv42z × base・v3 (HOTSPOT の行番号表つきの版) × 3 回 (1T、種 1、60 秒)。
版は PYTHONPATH の先頭に置く所で切り替える (INST: before = 6d7419a26、C = HOTFIX4 の候補 1〜3 (42baf02f5 で cuts.rs を 6d7419a26 に戻したもの)、
D = C + INCRAUDIT の直し (2〜5、試作 1・6 は既定で切)。after = 候補 4 も込みの 42baf02f5 (res_focus_cand4.jsonl だけ))。ENOMOTO_* は外し、
種は ENOMOTO_T_MIP_SEED、OPENBLAS_NUM_THREADS=1。前と後を交互に回す (問題ごとに順を入れ替える)。済んだ行は飛ばす (同じ命令で続きから)。
結果は res_<組>.jsonl (1 行 1 回、cpu の欄に機械)。"""
import json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis" / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402

S = "/tmp/claude-0/-home-user-enomoto-solver/bd5a46ac-8ff9-5b08-a008-d1cf7563b4a5/scratchpad"
INST = {"before": f"{S}/inst-before", "after": f"{S}/inst-after", "C": f"{S}/inst-C", "D": f"{S}/inst-D", "base": f"{S}/inst-base", "v3": f"{S}/inst-v3"}
INST["DQ"] = INST["DC"] = INST["D"]
# 組 ii (INCRAUDIT の道筋が変わりうる試作): DQ = D + 正確な和の重み (試作 1)、DC = D + カットオフを見る間隔 32 (試作 6、既定 8)
ARM_ENV = {"DQ": {"ENOMOTO_MIP_QWEIGHT_EXACT": "1"}, "DC": {"ENOMOTO_T_EXT_CUTOFF_EVERY": "32"}}
ARMS = ("before", "C", "D")
ARMS_II = ("D", "DQ", "DC")


def rot(k, arms=ARMS):
    """3 つの版の順を k で回す (前・後の順の偏りを消す)"""
    k %= len(arms)
    return arms[k:] + arms[:k]
TL = 60


def cpu():
    for l in open("/proc/cpuinfo"):
        if l.startswith("model name"):
            return l.split(":", 1)[1].strip()


def plan(kind):
    rows = []
    if kind == "p58":
        for seed in (1, 2, 3):
            for th in (1, 4):
                for i, p in enumerate(PROBS):
                    rows += [(p, v, th, seed, 0) for v in rot(i + seed + th)]
    elif kind == "ii":
        for seed in (1, 2, 3):
            for th in (1, 4):
                for i, p in enumerate(PROBS):
                    rows += [(p, v, th, seed, 0) for v in rot(i + seed + th, ARMS_II)]
    elif kind == "focus":
        for rep in (1, 2, 3):
            for th in (1, 4):
                for i, p in enumerate(["pk1", "mzzv42z", "30n20b8", "h80x6320d", "noswot", "timtab1"]):
                    rows += [(p, v, th, 1, rep) for v in rot(i + rep)]
    elif kind == "v3":
        for rep in (1, 2, 3):
            vs = ("base", "v3") if rep % 2 else ("v3", "base")
            rows += [("mzzv42z", v, 1, 1, rep) for v in vs]
    return rows


def main(kind):
    out = Path(__file__).parent / f"res_{kind}.jsonl"
    done = set()
    if out.exists():
        for l in open(out):
            r = json.loads(l)
            done.add((r["problem"], r["ver"], r["threads"], r["seed"], r["rep"]))
    rows = plan(kind)
    print(f"{kind}: {len(rows)} 回、済み {len(done)}、版 {INST}", flush=True)
    c = cpu()
    for key in rows:
        if key in done:
            continue
        p, v, th, seed, rep = key
        env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(PYTHONPATH=INST[v], ENOMOTO_T_MIP_SEED=str(seed), OPENBLAS_NUM_THREADS="1")
        env.update(ARM_ENV.get(v, {}))
        cmd = [sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(ROOT / ".miplib_cache" / f"{p}.mps"),
               "--time-limit", str(TL), "--threads", str(th)]
        t = time.time()
        try:
            pr = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=TL * 3 + 60)
            res = json.loads(pr.stdout.strip().splitlines()[-1]) if pr.stdout.strip() else {"status": "crash", "rc": pr.returncode, "err": pr.stderr[-300:]}
        except subprocess.TimeoutExpired:
            res = {"status": "killed"}
        except Exception as e:  # noqa: BLE001
            res = {"status": "crash", "err": repr(e)[:300]}
        row = {"problem": p, "ver": v, "threads": th, "seed": seed, "rep": rep, "tl": TL, "result": res, "wall": round(time.time() - t, 1), "cpu": c}
        with open(out, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, v, th, seed, rep, res.get("status"), round(res.get("time") or 0, 2), res.get("nodes"), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
