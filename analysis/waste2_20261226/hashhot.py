"""ハッシュの表 (SipHash の計算と hashbrown の探索・挿入) に使った CPU 秒を、呼び元の src の関数ごとに集める (perf cpu-clock 499 Hz、フレームポインタつきの診断ビルド $WT)。
python3 hashhot.py run <秒> <並列> <問題,...> → hashhot/<問題>.json、python3 hashhot.py table [上位の数]
標本の内側から外へたどり、最初の src/ の行より内側に sip・hash_one・hashbrown・make_hash の関数があれば「ハッシュ」とする (1 行に展開された分も llvm-symbolizer で見る)。"""
import collections, glob, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = Path(os.environ.get("WT", "/home/user/es_lc")); PD = os.environ.get("PERFDIR", "/home/user/perf_w2"); HZ = 499
PERF = sorted(glob.glob("/usr/lib/linux-tools*/perf") + glob.glob("/usr/lib/linux-tools/*/perf"))[-1]; O = D / "hashhot"; O.mkdir(exist_ok=True)
PAT = re.compile(r"sip13|SipHasher|sip::|hash_one|hashbrown|make_hash|DefaultHasher")
def one(p, tl):
    if (O / f"{p}.json").exists(): return
    data = f"{PD}/hh_{p}.data"; so = (WT / "python/enomoto_solver").glob("_core*.so"); so = next(so).resolve()
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1")
    subprocess.run([PERF, "record", "-F", str(HZ), "-g", "--call-graph", "fp", "-o", data, "--", sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(D.parents[1] / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(tl), "--threads", "1"], env=env, capture_output=True, cwd="/")
    delta = next(int(m[2], 16) - int(m[1], 16) for l in subprocess.run(["readelf", "-lW", str(so)], capture_output=True, text=True).stdout.splitlines() if (m := re.match(r"\s+LOAD\s+(0x\w+)\s+(0x\w+).* R E ", l)))
    out = subprocess.run([PERF, "script", "--no-demangle", "-i", data, "-F", "ip,sym,symoff,dso,dsoff"], capture_output=True, text=True).stdout; os.remove(data)
    ch = collections.Counter()
    for b in out.split("\n\n"):
        c = []
        for l in b.splitlines():
            m = re.match(r"\s*[0-9a-f]+\s+(.+?)(?:\+0x[0-9a-f]+)?\s+\(([^()]*?)(?:\+0x([0-9a-f]+))?\)$", l)
            if m and "_core" in m[2] and m[3]: c.append(int(m[3], 16) + delta - (1 if c else 0))
        if c: ch[tuple(c[:12])] += 1
    ads = sorted({a for c in ch for a in c})
    r = subprocess.run(["llvm-symbolizer", "--obj=" + str(so), "--inlines", "--demangle"], input="\n".join(map(hex, ads)) + "\n", capture_output=True, text=True).stdout
    fr = {a: list(zip(g.strip().splitlines()[0::2], g.strip().splitlines()[1::2])) for a, g in zip(ads, r.split("\n\n"))}
    H = collections.Counter(); tot = sum(ch.values())
    for c, n in ch.items():
        hit = False
        for a in c:
            done = False
            for fn, loc in fr.get(a, []):
                m = re.search("/" + re.escape(WT.name) + r"/(src/[^:]*):(\d+)", loc)
                if m and m[1] not in ("src/fixhash.rs", "src/ticks.rs"):
                    if hit: H[f"{m[1]}:{m[2]} {re.sub(r'<.*', '', fn.split('::')[-1]) or fn[-40:]}"] += n
                    done = True; break
                if PAT.search(fn) or m: hit = True
            if done: break
    json.dump({"problem": p, "cpu": tot / HZ, "hash": sum(H.values()) / HZ, "at": [[k, round(v / HZ, 2)] for k, v in H.most_common(25)]}, open(O / f"{p}.json", "w"), indent=0)
    print(p, round(tot / HZ), round(sum(H.values()) / HZ, 1), H.most_common(3), flush=True)
if sys.argv[1] == "run":
    with ThreadPoolExecutor(int(sys.argv[3])) as ex: list(ex.map(lambda p: one(p, float(sys.argv[2])), sys.argv[4].split(",")))
else:
    J = [json.load(open(f)) for f in sorted(glob.glob(str(O / "*.json")))]; A = collections.defaultdict(dict)
    for j in J:
        for k, v in j["at"]: A[k][j["problem"]] = v / j["cpu"]
    print("| 問題 | CPU 秒 | ハッシュ |\n|---|---|---|")
    for j in sorted(J, key=lambda j: -j["hash"] / j["cpu"]): print(f"| {j['problem']} | {j['cpu']:.0f} | {100 * j['hash'] / j['cpu']:.1f}% |")
    print("\n| 呼び元 | 最大の割合 | 問題ごと |\n|---|---|---|")
    for k, d in sorted(A.items(), key=lambda t: -max(t[1].values()))[:int(sys.argv[2]) if len(sys.argv) > 2 else 20]:
        print(f"| `{k}` | {100 * max(d.values()):.1f}% | " + ", ".join(f"{p} {100 * v:.1f}%" for p, v in sorted(d.items(), key=lambda t: -t[1])[:4]) + " |")
