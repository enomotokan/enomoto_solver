#!/usr/bin/env python3
"""PRELCG の P を外して含意を戻した腕の効き目 (nodesep 5.20 節、HEAD5 の依頼)。

使い方: python3 arm.py out.jsonl 問題,... 腕,... 種,... 秒
- 腕: def (既定) / np (ENOMOTO_MIP_PRELCG=AQJUK: P を外し、プロービングを前の形に。含意が戻る) /
  npvb (np + ENOMOTO_MIP_VB_IMPL=1: 含意を連続列の可変上下界にも使う) /
  fn (ENOMOTO_MIP_PRBSIMPLE=fn: P のまま、LCG のプロービングで連続列の変化を記録する。既定の fcn から c を外す) / fnvb (fn + VB_IMPL=1) /
  pi (ENOMOTO_MIP_PRBIMPL=1: 既定の fcn のまま、連続列の変化を片側の含意にだけ残す試作) / pivb (pi + VB_IMPL=1) /
  fnsel (fn + ENOMOTO_MIP_IMPLBD_SELECT=1: implied bound カットも選びを通す) /
  fn2・fn3・fn23 (fn + 試作 ENOMOTO_MIP_IBYLD=s・r・sr: implbd の採り方を成果で決める、5.20 節の設計の 2・3)。
- どの腕も診断 ENOMOTO_MIP_DEBUG_SEPPROF (根の分離器ごとの候補・採った数) と ENOMOTO_MIP_DEBUG_PROBE_IMPLIED (含意の数) を付ける
  (出すだけ。SEPPROF は時刻を読むので秒にわずかに効く。3 腕とも同じ)。
- 1T、ENOMOTO_MIP_LOG=1、開始解・打ち切り値なし。ログ全体を logs/arm/ に gz で残す。
"""
import gzip
import json
import os
import re
import subprocess
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

OUT = Path(sys.argv[1])
PROBS = sys.argv[2].split(",")
ARMS = sys.argv[3].split(",")
SEEDS = [int(s) for s in sys.argv[4].split(",")]
TL = int(sys.argv[5])
LOG = D / "logs" / "arm"
LOG.mkdir(parents=True, exist_ok=True)
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
done = {(r["problem"], r["arm"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
ENV = {"def": {}, "np": {"ENOMOTO_MIP_PRELCG": "AQJUK"}, "npvb": {"ENOMOTO_MIP_PRELCG": "AQJUK", "ENOMOTO_MIP_VB_IMPL": "1"},
       "fn": {"ENOMOTO_MIP_PRBSIMPLE": "fn"}, "fnvb": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_VB_IMPL": "1"},
       "pi": {"ENOMOTO_MIP_PRBIMPL": "1"}, "fnsel": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IMPLBD_SELECT": "1"},
       "fn2": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IBYLD": "s"}, "fn3": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IBYLD": "r"},
       "fn23": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IBYLD": "sr"}, "pivb": {"ENOMOTO_MIP_PRBIMPL": "1", "ENOMOTO_MIP_VB_IMPL": "1"}}


def parse(err):
    d = {}
    m = re.findall(r"SEPPROF restarts (\d+) rounds (\d+) \(ms/round\)", err)
    cc = re.findall(r"SEPPROF restarts \d+   cands/chosen per round:(.*)", err)
    # 最初の SEPPROF の塊 (外側の根) を使う
    if m and cc:
        rounds = int(m[0][1])
        d["root_rounds"] = rounds
        for name, c, h in re.findall(r" (\w+) ([\d.]+)/([\d.]+) \(face", cc[0]):
            d[f"root_{name}"] = [round(float(c) * rounds), round(float(h) * rounds)]
    ib = re.findall(r"(\d+) implied bounds kept", err) or re.findall(r"(\d+) implied bounds \(", err)
    d["implied"] = int(ib[0]) if ib else None
    pre = re.findall(r"MIP: solving the root LP \(([\d.]+)s\)", err)
    d["pre_secs"] = float(pre[0]) if pre else None
    vb = re.findall(r"VB_IMPL: (\d+) variable bounds", err)
    d["vb_impl"] = int(vb[0]) if vb else None
    return d


for p in PROBS:
    mps = WT / ".miplib_cache" / f"{p}.mps"
    if not mps.exists():
        mps = rb.fetch(p, WT / ".miplib_cache")
    for s in SEEDS:
        for a in ARMS:
            if (p, a, s) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_LOG="1",
                       ENOMOTO_MIP_DEBUG_SEPPROF="1", ENOMOTO_MIP_DEBUG_PROBE_IMPLIED="1", **ENV[a])
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps),
                                 "--time-limit", str(TL), "--threads", "1"], cwd="/", env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash", "returncode": pr.returncode, "err": pr.stderr[-400:]}
            res.pop("x", None)
            res.pop("trace", None)
            rec = {"problem": p, "arm": a, "seed": s, "tl": TL, "commit": commit, "result": res, "diag": parse(pr.stderr)}
            with gzip.open(LOG / f"{p}_{a}_s{s}.log.gz", "wt") as f:
                f.write(pr.stderr)
            with open(OUT, "a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(p, a, s, res.get("status"), res.get("time"), res.get("nodes"), res.get("root_bound"), json.dumps(rec["diag"]), flush=True)
print("ALLDONE")
