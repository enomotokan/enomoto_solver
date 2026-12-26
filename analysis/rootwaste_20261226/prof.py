"""(../memlp_20261224/prof.py の写し。直したのは: .so の場所 SODIR と行番号表の worktree の名前 SRCWT を分ける、ENOMOTO_MIP_LOG=1 のログを $PERFDIR に gz で残す、直列で回す)
1 問を perf record (cpu-clock、499 Hz、フレームポインタの鎖) で解き、標本を「メモリの仕事の種類 × 呼んだ自前の行」で数える。
python3 prof.py <スレッド> <秒> <並列> <問題,...> [札]
- 前提: CARGO_PROFILE_RELEASE_DEBUG=line-tables-only RUSTFLAGS="-C force-frame-pointers=yes" で作った python/ の .so。
- 種類: set (memset)・copy (memcpy/memmove)・alloc (確保と解放)・fault (カーネルの中、ほとんどがページの用意と返却)・hash (hashbrown の中)・own (それ以外)
- 自前の行: インライン展開と呼び出しの鎖を内側からたどり、はじめの src/ の行。段 (sect) は鎖の中の一番内側の領域で決める。
- 出力 out/<札><問題>_<スレッド>t.json: {result, total, rows: [[種類, 段, サブ MIP の深さ, 行, 関数, 標本の数], ...]}
perf.data と結果は $PERFDIR に置き (コミットしない)、あれば解かずに集計だけやり直す。集計の置き場は $OUTDIR (既定 out/)。割合を見る走なので並列でよい (秒の比べには使わない)。"""
import collections, glob, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = Path(os.environ.get("WT", D.parents[1]))
PERF = sorted(glob.glob("/usr/lib/linux-tools/*/perf"))[-1]
TH, TL, PAR, PROBS = int(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3]), sys.argv[4].split(",")
PD = os.environ["PERFDIR"]
TAG = sys.argv[5] if len(sys.argv) > 5 else ""
SO = next((Path(os.environ.get("SODIR", WT / "python/enomoto_solver"))).glob("_core*.so")).resolve()
SRCWT = os.environ.get("SRCWT", WT.name)
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(Path(os.environ.get("SODIR", WT / "python/enomoto_solver")).parent), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS=str(TH))
DELTA = next(int(m[2], 16) - int(m[1], 16) for l in subprocess.run(["readelf", "-lW", str(SO)], capture_output=True, text=True).stdout.splitlines() if (m := re.match(r"\s+LOAD\s+(0x\w+)\s+(0x\w+).* R E ", l)))
SECT = [("lp", "src/simplex/"), ("pre", "src/mip/pre"), ("cuts", "src/mip/separation"), ("cuts", "src/mip/cuts"), ("heur", "src/mip/heur"), ("heur", "src/mip/fj"),
        ("heur", "src/mip/localmip"), ("lcg", "src/mip/lcg"), ("lcg", "src/mip/conflict"), ("dom", "src/mip/domain"), ("tree", "src/mip/solver"), ("mip", "src/mip/"), ("other", "src/")]
def kind(sym):
    s = sym.lower()
    if "memset" in s: return "set"
    if "memmove" in s or "memcpy" in s: return "copy"
    if re.search(r"^_?mi_|malloc|calloc|realloc|^_*(int_)?free|cfree|madvise|munmap|mmap|brk|splitalloc|__rust_(de)?alloc|mi_free|unlink_chunk|consolidate", s): return "alloc"
    return None
def one(p):
    data = f"{PD}/{TAG}{p}_{TH}t.data"; rj = data + ".json"
    if not os.path.exists(rj):
      pr = subprocess.run([PERF, "record", "-F", "499", "-g", "--call-graph", "fp", "-o", data, "--", sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours",
                         str(next(q for q in (Path("/home/user/enomoto_solver/.miplib_cache") / f"{p}.mps", Path("/home/user/mps_bench") / f"{p}.mps") if q.exists())), "--time-limit", str(TL), "--threads", str(TH)], env=env0, capture_output=True, text=True, cwd="/")
      import gzip; gzip.open(data + ".log.gz", "wt").write(pr.stderr + "\n" + pr.stdout)
      json.dump(next((json.loads(l) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), None), open(rj, "w"))
    res = json.load(open(rj))
    out = subprocess.run([PERF, "script", "--no-demangle", "-i", data, "-F", "ip,sym,symoff,dso,dsoff"], capture_output=True, text=True).stdout
    chains = collections.Counter()
    for blk in out.split("\n\n"):
        c = []
        for l in blk.splitlines():
            m = re.match(r"\s*[0-9a-f]+\s+(.+?)(?:\+0x[0-9a-f]+)?\s+\(([^()]*?)(?:\+0x([0-9a-f]+))?\)$", l)
            if not m: continue
            if "_core" in m[2] and m[3]: c.append(int(m[3], 16) + DELTA - (1 if c else 0))
            else: c.append(("K:" if m[2].startswith("[") else "") + m[1])
        if c: chains[tuple(c)] += 1
    ads = sorted({a for c in chains for a in c if isinstance(a, int)})
    r = subprocess.run(["llvm-symbolizer", "--obj=" + str(SO), "--inlines", "--demangle"], input="\n".join(hex(a) for a in ads) + "\n", capture_output=True, text=True).stdout
    fr = {}
    for a, g in zip(ads, r.split("\n\n")):
        L = g.strip().splitlines(); fr[a] = [(L[i], re.sub(r" \(discrim.*", "", L[i + 1])) for i in range(0, len(L) - 1, 2)]
    rows = collections.Counter(); tot = sum(chains.values())
    for c, n in chains.items():
        k = None
        own = None; subs = 0; sect = None
        for i, a in enumerate(c):
            if isinstance(a, str):
                if k is None: k = "fault" if a.startswith("K:") else kind(a)
                continue
            for fn, loc in fr.get(a, []):
                if k is None and i == 0: k = kind(fn)
                m = re.search("/" + re.escape(SRCWT) + r"/(src/.*)$", loc)
                if not m:
                    if own is None and k is None and "mimalloc" in loc: k = "alloc"
                    if own is None and k is None and re.search("hashbrown|core/src/hash", loc): k = "hash"
                    continue
                if own is None and not m[1].startswith("src/lib.rs"): own = (m[1].rsplit(":", 1)[0], re.sub(r"<_core::simplex::mip_lp::TwoStageLp>", "", fn)[:90])
                elif own and own[1].startswith("{closure") and len(own) == 2 and not fn.startswith("{closure"): own = (own[0], own[1][:12] + "<" + re.sub(r".*::", "", fn)[:60])
                if sect is None and not m[1].startswith("src/lib.rs") and not m[1].startswith("src/ticks"): sect = next(s for s, q in SECT if m[1].startswith(q))
                if re.search(r"solve_sub|submip|sub_mip", fn): subs += 1
        rows[(k or "own", sect or "-", min(subs, 1), *(own or ("(外) " + next((x for x in c if isinstance(x, str)), "?"), "")))] += n
    tag = f"{TAG}{p}_{TH}t"
    json.dump({"result": res, "total": tot, "rows": [[*k, n] for k, n in rows.most_common()]}, open(Path(os.environ.get("OUTDIR", D / "out")) / f"{tag}.json", "w"), ensure_ascii=False)
    by = collections.Counter()
    for (k, s, *_), n in rows.items(): by[k] += n
    print(p, res and res.get("status"), res and res.get("nodes"), res and round(res.get("time", 0), 1), {k: round(100 * v / max(tot, 1), 1) for k, v in by.most_common()}, flush=True)
with ThreadPoolExecutor(PAR) as ex: list(ex.map(one, PROBS))
