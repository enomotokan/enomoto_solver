"""cpsatpre の試作 (既定オフ) の前後比べ。README の 5 節。
腕: def (既定)、DOMCOL_ALL (`ENOMOTO_MIP_DOMCOL_ALL=1`: 支配された 0-1 の固定を 10% 未満でも使い、かけ直す)、EQUIV_ALL (`ENOMOTO_MIP_PROBE_EQUIV_ALL=1`)、
SYMAMO (`ENOMOTO_MIP_SYMAMO=1`)、DOMIMPL (`ENOMOTO_MIP_DOMIMPL=1`)、DOMGEN (`ENOMOTO_MIP_DOMGEN=1`)。
腕ごとに効きそうな問題だけを回し、def はその和集合で回す。{1T, 4T} × 種 1 × 60 秒。ログ (`ENOMOTO_MIP_LOG=1`) のうち試作の効きを示す行を残す。

使い方 (リポジトリの根で): python analysis/cpsatpre_20261202/proto.py [組]
  組を省くと上の ARMS (結果は res_proto.jsonl)、`symk` なら SYMAMO の k の形 (生成元を失わない形) と元の形 (結果は res_symk.jsonl)。
  結果は 1 行ずつ追記し、済んだ組は飛ばす (2 時間の上限で止まったら同じコマンドで続ける)。ソルバーは同時に 1 つ。
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ARMS = {
    "DOMCOL_ALL": ({"ENOMOTO_MIP_DOMCOL_ALL": "1"}, ["neos-3083819-nubu", "nu25-pr12", "irish-electricity", "snp-02-004-104", "ns1952667", "fiber"]),
    "EQUIV_ALL": ({"ENOMOTO_MIP_PROBE_EQUIV_ALL": "1"}, ["atlanta-ip", "nu25-pr12", "decomp2", "cbs-cta"]),
    "SYMAMO": ({"ENOMOTO_MIP_SYMAMO": "1"}, ["cod105", "co-100", "s250r10", "neos-1456979", "proteindesign122trx11p8"]),
    "DOMIMPL": ({"ENOMOTO_MIP_DOMIMPL": "1"}, ["neos-3083819-nubu", "nu25-pr12", "physiciansched3-3", "rail01", "fiber"]),
    "DOMGEN": ({"ENOMOTO_MIP_DOMGEN": "1"}, ["nu25-pr12"]),
}
# SYMAMO の k の形 (`ENOMOTO_MIP_SYMAMO=k`): CP-SAT が対称性で固定した 45 問のうち、当方で k の形が固定する 15 問と、元の形で悪くなった 2 問
SYMK = ["supportcase18", "neos-2746589-doon", "cvs16r128-89", "brazil3", "highschool1-aigio", "ns1116954", "ns1208400", "neos-911970",
        "neos-933966", "wachplan", "neos-1354092", "p0201", "neos-3656078-kumeu", "assign1-5-8", "chromaticindex512-7", "cod105", "neos-1456979"]
ARMS_SYMK = {"SYMAMO_k": ({"ENOMOTO_MIP_SYMAMO": "k"}, SYMK), "SYMAMO_1": ({"ENOMOTO_MIP_SYMAMO": "1"}, SYMK)}
THREADS = [1, 4]
SEED = 1
TL = 60
KEEP = re.compile(r"dominated binar|DOMIMPL|SYMAMO|equivalence pass|equivalent binary pairs|DOMCOL_DIAG|MIP: presolve: rows")


def main():
    sys.path.insert(0, str(REPO / "scripts"))
    from run_miplib_benchmark import fetch
    global ARMS
    symk = len(sys.argv) > 1 and sys.argv[1] == "symk"
    if symk:
        ARMS = ARMS_SYMK
    out = HERE / ("res_symk.jsonl" if symk else "res_proto.jsonl")
    done = set()
    if out.exists():
        for l in out.read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                done.add((r["problem"], r["threads"], r["arm"]))
    probs = []
    for _, ps in ARMS.values():
        probs += [p for p in ps if p not in probs]
    for p in probs:
        mps = fetch(p, REPO / ".miplib_cache")
        arms = [("def", {})] + [(a, env) for a, (env, ps) in ARMS.items() if p in ps]
        for th in THREADS:
            for arm, val in arms:
                if (p, th, arm) in done:
                    continue
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
                env["ENOMOTO_MIP_LOG"] = "1"
                env["ENOMOTO_MIP_DOMCOL_DIAG"] = "1"
                env["ENOMOTO_T_MIP_SEED"] = str(SEED)
                env.update(val)
                w = time.time()
                pr = subprocess.run([sys.executable, str(REPO / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps),
                                     "--time-limit", str(TL), "--threads", str(th)], env=env, capture_output=True, text=True)
                res = None
                for line in pr.stdout.splitlines():
                    if line.startswith("{"):
                        try:
                            res = json.loads(line)
                        except json.JSONDecodeError:
                            pass
                keep = [l for l in pr.stderr.splitlines() if KEEP.search(l)][:40]
                row = {"problem": p, "threads": th, "seed": SEED, "arm": arm, "tl": TL, "result": res, "log": keep,
                       "rc": pr.returncode, "wall": round(time.time() - w, 1)}
                if res is None:
                    row["stderr_tail"] = pr.stderr[-2000:]
                with out.open("a") as f:
                    f.write(json.dumps(row) + "\n")
                print(p, th, arm, res and (res["status"], res["objective"], res["bound"], round(res["time"], 1)), flush=True)


if __name__ == "__main__":
    main()
