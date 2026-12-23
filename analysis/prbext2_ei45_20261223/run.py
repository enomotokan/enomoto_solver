"""PRBEXT2=ef の確かめの続き (HEAD5 の依頼 2026-12-23、det1tfg_20261222/README.md 9.4 節の続き)。主の作業木の根で:
    OPENBLAS_NUM_THREADS=1 python3 analysis/prbext2_ei45_20261223/run.py 段
段:
- `a`: triptim7・timtab1CUTS (prbext_pre の後ろ半分で def が前処理を終えない・p0 だけ解けた問題) を def・ef・p0 × 種 1〜3、600 秒。
  3 腕とも版 d1e8e4149 (段 `a2` で efg を足す。res_ef.jsonl と同じ。行の列挙の毎行の期限は前処理の期限を過ぎた後だけ効く)。出力 res_a.jsonl
- `s`: timtab1CUTS (600 秒)・mzzv42z (300 秒) を同じ版 0ac84d078 の def (腕の名 defg) と efg で種 1〜3。出力 res_s.jsonl
- `g`: Gzxc から引き取った 4 問 (reblock420・neos-4260495-otere・opm2-z12-s8・neos-4408804-prosna) を def・efg・p0 × 120 秒・種 1、3 腕とも 0ac84d078。
  行に Gzxc の run_efg_Gzxc.py と同じ欄 (ext_n・ext_first_p・p_secs・p_passes・prb) を足す。出力 res_g.jsonl
- `t4`: mzzv42z を 4T で def・efg × 種 1〜3、300 秒 (版 0ac84d078)。出力 res_t4.jsonl
- `r`: reblock420 を 1T で def・efg × 種 1〜2、300 秒 (版 0ac84d078)。出力 res_r.jsonl
- `d`: P58 1T の洗い出し。版 d1e8e4149 の既定・種 1・30 秒・ログあり。ef で変わる延長 (列の探りの延長 `the column sweep runs past`、
  最初でない P の行の列挙の延長 `the enumeration runs past ... first P false`) の行が出た問題を「道筋が違う」とする
  (p58_detect.py と同じ判定)。出力 res_detect.jsonl
- `p`: `d` で道筋が違った問題 (sweep か enum_later が 1 以上) を def (変更前の版 0c634b81b) と ef (d1e8e4149、ENOMOTO_MIP_PRBEXT2=ef) で
  P_TL 秒 (既定 300)・種 1。efg (版 0ac84d078、ENOMOTO_MIP_PRBEXT2=efg) も足し、efg は enum_first だけの問題でも回す (HJZ2)。同じ問題の腕は続けて回す。出力 analysis/det1tfg_20261222/prbext/res_p58_t1_ef_Ei45.jsonl (HJZ2 の指定)
作業木: ES_EF (既定 /home/user/es_ef、d1e8e4149 をビルド) と ES_D0 (既定 /home/user/es_d0、0c634b81b をビルド)。
どの腕にも ENOMOTO_MIP_LOG=1 (道筋は変えない) を付け、ログは logs/ に gzip で残す。止めても同じコマンドで続きから回る (crash・killed は回し直す)。"""
import gzip, json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
ES_EF = Path(os.environ.get("ES_EF", "/home/user/es_ef"))
ES_D0 = Path(os.environ.get("ES_D0", "/home/user/es_d0"))
ES_EFG = Path(os.environ.get("ES_EFG", "/home/user/es_efg"))
CACHE = ROOT / ".miplib_cache"
P58 = json.load(open(ROOT / "analysis/actc2_20261210/shards.json"))["P58"]
STAGE = sys.argv[1]
# 腕 → (作業木, 環境変数)
ARMS = {"def": (ES_EF, {}), "ef": (ES_EF, {"ENOMOTO_MIP_PRBEXT2": "ef"}), "p0": (ES_EF, {"ENOMOTO_MIP_PRBEXT": "0"}),
        "efg": (ES_EFG, {"ENOMOTO_MIP_PRBEXT2": "efg"}), "defg": (ES_EFG, {})}
if STAGE == "p":
    ARMS["def"] = (ES_D0, {})  # 段 p の def は変更前の版 (HEAD5 の指示)
TH = 1
if STAGE == "t4":
    TH = 4
if STAGE in ("g", "t4", "r"):
    ARMS["def"] = (ES_EFG, {}); ARMS["p0"] = (ES_EFG, {"ENOMOTO_MIP_PRBEXT": "0"})  # 段 g は 3 腕とも 0ac84d078
for wt, want in ((ES_EF, "d1e8e41496"), (ES_D0, "0c634b81b1"), (ES_EFG, "0ac84d0785")):
    h = subprocess.run(["git", "-C", str(wt), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
    if h != want:
        sys.exit(f"{wt} の版が {h} で {want} でない")
    if subprocess.run(["git", "-C", str(wt), "diff", "--quiet", "HEAD", "--", "src", "Cargo.toml", "Cargo.lock"]).returncode != 0:
        sys.exit(f"{wt} の src にコミットしていない変更がある")

if STAGE == "a":
    OUT = D / "res_a.jsonl"
    JOBS = []
    for p in ("triptim7", "timtab1CUTS"):
        for s in (1, 2, 3):
            arms = ["def", "ef", "p0"]
            k = (s - 1) % 3
            JOBS += [(p, s, 600, a) for a in arms[k:] + arms[:k]]  # 腕の順は種ごとに回す
elif STAGE == "a2":
    OUT = D / "res_a.jsonl"  # 段 a の続き: efg (版 0ac84d078、HJZ2 の依頼) を同じ 2 問 × 種 1〜3、600 秒
    JOBS = [(p, s, 600, "efg") for p in ("triptim7", "timtab1CUTS") for s in (1, 2, 3)]
elif STAGE == "s":
    OUT = D / "res_s.jsonl"  # 同じ版 0ac84d078 の def (腕の名 defg) と efg を種 1〜3 で (HEAD5 の依頼)。道筋 (ノード数) が一致するかを見る
    JOBS = []
    for p, tl in (("timtab1CUTS", 600), ("mzzv42z", 300)):
        for s in (1, 2, 3):
            JOBS += [(p, s, tl, a) for a in (["defg", "efg"] if s % 2 else ["efg", "defg"])]
elif STAGE == "g":
    OUT = D / "res_g.jsonl"  # Gzxc から引き取った「遅くなる疑い」の 4 問 (HEAD5 の手配)。def・efg・p0 × 120 秒・種 1、版 0ac84d078
    ORD = [("def", "efg", "p0"), ("efg", "p0", "def"), ("p0", "def", "efg")]
    JOBS = [(p, 1, 120, a) for i, p in enumerate(["reblock420", "neos-4260495-otere", "opm2-z12-s8", "neos-4408804-prosna"]) for a in ORD[i % 3]]
elif STAGE == "t4":
    OUT = D / "res_t4.jsonl"  # mzzv42z の 4T、def・efg × 種 1〜3、300 秒、版 0ac84d078 (HEAD5 の依頼。reblock420・otere の 4T は H7if)
    JOBS = [("mzzv42z", s, 300, a) for s in (1, 2, 3) for a in (["def", "efg"] if s % 2 else ["efg", "def"])]
elif STAGE == "r":
    OUT = D / "res_r.jsonl"  # reblock420 の 1T、def・efg × 種 1〜2、300 秒、版 0ac84d078 (120 秒で def の下界が少し良かった差が残るか)
    JOBS = [("reblock420", s, 300, a) for s in (1, 2) for a in (["def", "efg"] if s % 2 else ["efg", "def"])]
elif STAGE == "d":
    OUT = D / "res_detect.jsonl"
    JOBS = [(p, 1, 30, "def") for p in P58]
elif STAGE == "p":
    OUT = ROOT / "analysis/det1tfg_20261222/prbext/res_p58_t1_ef_Ei45.jsonl"  # HJZ2 の指定の置き場
    TL_P = int(os.environ.get("P_TL", "300"))
    det = [json.loads(l) for l in open(D / "res_detect.jsonl")]
    moved = [r["problem"] for r in det if r["sweep"] or r["enum_later"]]
    efgc = [r["problem"] for r in det if r["sweep"] or r["enum_later"] or r["enum_first"]]  # efg は first P の延長でも変わりうる (HJZ2)
    JOBS = []
    for i, p in enumerate(efgc):
        arms = (["def", "ef", "efg"] if p in moved else ["ef", "efg"])
        k = i % len(arms)
        JOBS += [(p, 1, TL_P, a) for a in arms[k:] + arms[:k]]
else:
    sys.exit("段は a・d・p")

RE_PRE = re.compile(r"MIP: SHRINK presolve end: restart 0, t ([0-9.]+)s")
RE_IN = re.compile(r"MIP: solving the root LP \(([0-9.]+)s\)")
RE_OUT = re.compile(r"MIP: root LP [-+0-9.eE]+ \(\d+ iters, ([0-9.]+)s\)")


def first(rx, lines):
    for l in lines:
        m = rx.search(l)
        if m:
            return float(m.group(1))
    return None


done = set()
if OUT.exists():
    for l in open(OUT):
        d = json.loads(l)
        if d["result"].get("status") not in ("crash", "killed"):
            done.add((d["problem"], d["seed"], d["tl"], d["arm"]))
M = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat prbext2 ef {STAGE} → {OUT}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
try:
    for p, s, tl, a in JOBS:
        if (p, s, tl, a) in done:
            continue
        mps = rb.fetch(p, CACHE)
        wt, extra = ARMS[a]
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(extra)
        env.update({"PYTHONPATH": str(wt / "python"), "ENOMOTO_MIP_THREADS": str(TH), "ENOMOTO_T_MIP_SEED": str(s),
                    "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1"})
        t0 = time.time(); killed = False
        with tempfile.TemporaryFile("w+") as ef:
            pr = subprocess.Popen([sys.executable, str(wt / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(TH)],
                                  cwd="/", env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
            while pr.poll() is None:
                time.sleep(0.5)
                if time.time() - t0 > tl + 300:
                    pr.kill(); killed = True; break
            out, _ = pr.communicate()
            ef.seek(0); err = ef.read()
        lines = err.splitlines()
        try:
            res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
        except Exception:  # noqa: BLE001
            res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}
        sweep = [l for l in lines if "PRBEXT: the column sweep runs past" in l]
        enum = [l for l in lines if "PRBEXT: the enumeration runs past" in l]
        row = {"problem": p, "seed": s, "tl": tl, "threads": TH, "arm": a, "result": res,
               "src": {ES_D0: "0c634b81b1", ES_EF: "d1e8e41496", ES_EFG: "0ac84d0785"}[wt], "pre": first(RE_PRE, lines), "lp_in": first(RE_IN, lines), "lp_out": first(RE_OUT, lines),
               "sweep": len(sweep), "enum_first": sum("first P true" in l for l in enum), "enum_later": sum("first P false" in l for l in enum),
               "ext": [l[:300] for l in sweep + enum][:4], "ext_n": len(sweep) + len(enum), "ext_first_p": sum("first P true" in l for l in enum),
               "p_secs": round(sum(float(m[1]) for m in re.finditer(r"PRELCG P pass \d+: probed \d+ of \d+ \(([0-9.]+)s", err)), 3),
               "p_passes": len(re.findall(r"PRELCG P pass \d+:", err)),
               "prb": [l[:300] for l in lines if "PRELCG P pass" in l or "PRBENUM b:" in l or "PRBEXT:" in l][-8:], "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}
        (D / "logs").mkdir(exist_ok=True)
        with gzip.open(D / "logs" / f"{STAGE}_{p}_s{s}_t{tl}_{a}.log.gz", "wt") as f:
            f.write(err)
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, s, tl, a, res.get("status"), res.get("nodes"), round(res.get("time") or 0, 1), "pre", row["pre"], "lp_in", row["lp_in"],
              "ext", row["sweep"], row["enum_first"], row["enum_later"], flush=True)
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"):
        M.unlink()
print("all-done")
