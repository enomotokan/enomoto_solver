"""SYM_UNION が生成元を実際に変える問題を洗い出す: python analysis/slow_coll_20261219/symfix/unslow/scan_union.py [追加の KEY=VAL ...]
- 対象: shards_union.json の 47 問 (対称性 31 問・16 問) と P58 で、P58 は screen_p58.jsonl で DEPDROP が等式を落とした問題だけ。
- UNION=1 で対称性の検出の直後に止め (ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM)、SYM_UNION の行と最後の対称性の行を残す。1T、上限 120 秒。
- 環境変数 ALL_P58=1 なら P58 の全問 (等式を落とさない問題も) を入れる。SCAN_OUT=ファイル で出力先を変える。
- 結果は scan_union.jsonl (追加の KEY=VAL を渡したときは scan_union_<KEY=VAL...>.jsonl)。止めても続きから回る。"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[3]
extra = dict(a.split("=", 1) for a in sys.argv[1:])
OUT = Path(os.environ["SCAN_OUT"]) if os.environ.get("SCAN_OUT") else D / ("scan_union.jsonl" if not extra else "scan_union_" + "_".join(f"{k.replace('ENOMOTO_MIP_', '')}={v}" for k, v in extra.items()) + ".jsonl")
sh = json.load(open(D.parent / "shards_union.json"))["shards"]
probs = list(dict.fromkeys(x[0] for s in sh[:2] for x in s))
for l in open(D.parent / "screen_p58.jsonl"):
    r = json.loads(l)
    if r.get("cfg") == "def" and (os.environ.get("ALL_P58") or any("dropped" in x and "dropped 0 " not in x for x in r.get("depdrop") or [])) and r["problem"] not in probs:
        probs.append(r["problem"])
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
for p in probs:
    if p in done:
        continue
    mps = WT / ".miplib_cache" / f"{p}.mps"
    if not mps.exists():
        mps = WT / ".miplib_cache" / f"{p}.mps.gz"
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_SYM_UNION": "1", "ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_THREADS": "1",
                "PYTHONPATH": str(WT / "python")}, **extra)
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "120", "--threads", "1"],
                            env=env, capture_output=True, text=True, timeout=600)
        err = pr.stderr
    except subprocess.TimeoutExpired:
        err = "TIMEOUT"
    un = [l for l in err.splitlines() if "SYM_UNION" in l]
    sy = [l for l in err.splitlines() if re.search(r"MIP: symmetry: (\d+) generators, (\d+) orbits|MIP: symmetry: none", l)]
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "union": un[-1].split("SYM_UNION: ")[-1] if un else None, "sym": sy[-1].split("symmetry: ")[-1] if sy else None}) + "\n")
    print(p, un[-1].split("SYM_UNION: ")[-1] if un else "-", flush=True)
