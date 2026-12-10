"""CWREFIT (衝突の重みのシグモイドの中心・幅の見直し) の計測: python analysis/cwrefit_20261210/run.py <名前> <スレッド> <種,...> <設定,...> [問題,...]
- 問題を省けば P58 (scipslow の shards_P.json) と lcgproof 19 問 (lcgdup の picked.json) の和。秒の上限は lcgproof の問題が 300 秒、ほかは 60 秒
  (hynormw の LCGACT の 4T の比べと同じ。両方に入る問題は lcgproof の 300 秒だけで回す)。
- 設定は CFGS の名前。(問題, 種) ごとに設定を続けて解き (順は問題と種でずらす)、res_<名前>.jsonl に 1 行ずつ足す。同じ (問題, 設定, 種) は飛ばす。
- どの回にも診断 `ENOMOTO_MIP_FEAT_DIAG=500` と `ENOMOTO_MIP_LOG=1` を付け (解き方は変えない。misc07 1T でノード数の一致を確かめた)、0 番のスレッドの `FEAT snapshot` (主の木のノード 500) と `FEAT end` を行に残す。
- 段 0a の診断 `MIP: CONFBUMP diag` (0 番のスレッド、解析 1 回の説明の長さの分布と点数に足した量の内訳) を行の confbump に残す。
- 解き方は lcgtree の run.py と同じ (scripts/run_miplib_benchmark.py --worker-ours、ENOMOTO_T_MIP_SEED)。"""
import json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
CFGS = {
    "def": {},
    "off": {"ENOMOTO_MIP_CONFLICT_WEIGHT_RAMP": "0"},
    "actc": {"ENOMOTO_MIP_LCGACT": "c"},
    # 段 0b: 衝突の点数の付け方 (試作 `ENOMOTO_MIP_CONFBUMP`・既存の `ENOMOTO_MIP_CONFSCORE_LITS`)
    "a": {"ENOMOTO_MIP_CONFBUMP": "a"},
    "b": {"ENOMOTO_MIP_CONFBUMP": "b"},
    "c": {"ENOMOTO_MIP_CONFSCORE_LITS": "o"},
    # 段 2 の b の付け方の側 (HEAD5 経由の利用者の判断: b を既定の候補として段 2・3 でも確かめる)
    "boff": {"ENOMOTO_MIP_CONFBUMP": "b", "ENOMOTO_MIP_CONFLICT_WEIGHT_RAMP": "0"},
    "bactc": {"ENOMOTO_MIP_CONFBUMP": "b", "ENOMOTO_MIP_LCGACT": "c"},
}
P58 = sorted({x[0] for s in json.loads((WT / "analysis/scipslow_20261119/shards_P.json").read_text())["shards"] for x in s})
LP = [x["problem"] for x in json.loads((WT / "analysis/lcgdup_20261208/picked.json").read_text())["picked"]]
ALL = sorted(set(P58) | set(LP))
def tl_of(p): return 300.0 if p in LP else 60.0
def feat(l):
    d = dict(re.findall(r"(\w+)=(\S+)", l))
    for k, v in list(d.items()):
        try: d[k] = float(v) if "." in v or "e" in v else int(v)
        except ValueError: pass
    return d
if __name__ == "__main__":
    name, th = sys.argv[1], sys.argv[2]
    seeds = [int(s) for s in sys.argv[3].split(",")]
    cfgs = sys.argv[4].split(",")
    probs = sys.argv[5].split(",") if len(sys.argv) > 5 and sys.argv[5] else ALL
    OUT = D / f"res_{name}.jsonl"
    done = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            if l.strip():
                r = json.loads(l); done.add((r["problem"], r["cfg"], r["seed"]))
    for seed in seeds:
        for i, p in enumerate(probs):
            mps = rb.fetch(p, WT / ".miplib_cache")
            tl = tl_of(p)
            order = cfgs[(i + seed) % len(cfgs):] + cfgs[:(i + seed) % len(cfgs)]
            for c in order:
                if (p, c, seed) in done: continue
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
                env.update(CFGS[c]); env["ENOMOTO_MIP_THREADS"] = th; env["ENOMOTO_T_MIP_SEED"] = str(seed); env["ENOMOTO_MIP_FEAT_DIAG"] = "500"; env["ENOMOTO_MIP_LOG"] = "1"
                t0 = time.time()
                with tempfile.TemporaryFile("w+") as ef:
                    try:
                        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", th],
                                            cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=tl + 300)
                        out = pr.stdout
                    except subprocess.TimeoutExpired:
                        out = ""
                    ef.seek(0)
                    snap = end = cb = None
                    for l in ef:
                        if l.startswith("MIP: CONFBUMP diag (tid 0)"): cb = l.strip()[len("MIP: CONFBUMP diag (tid 0): "):]
                        if l.startswith("FEAT ") and "tid=0 " in l:
                            if l.startswith("FEAT snapshot"): snap = feat(l)
                            elif l.startswith("FEAT end"): end = feat(l)
                try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
                except Exception: res = {"status": "crash"}  # noqa: BLE001
                with open(OUT, "a") as f:
                    f.write(json.dumps({"problem": p, "th": th, "cfg": c, "seed": seed, "tl": tl, "status": res.get("status"), "time": res.get("time"), "nodes": res.get("nodes"),
                                        "obj": res.get("objective"), "bound": res.get("bound"), "wall": round(time.time() - t0, 2), "feat500": snap, "feat_end": end, "confbump": cb}) + "\n")
                print(p, th, c, seed, res.get("status"), res.get("time"), flush=True)
