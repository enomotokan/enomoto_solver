"""4T の段ごとの遊んでいるコアの実測 (HEAD5 の依頼、wasteaudit 6 節)。
使い方 (作業木の根から): python idlephase.py run <置き場> <秒> 問題 ... [-- 環境変数=値 ...]
                         python idlephase.py summ <置き場> [問題 ...]
run: 問題を 4 スレッド・種 1・ENOMOTO_MIP_LOG=1 で解き、
  - 標準エラーの行に壁時計の時刻を付けて <置き場>/<問題>.log に書き、
  - 0.1 秒ごとに /proc/<pid>/task/*/stat の utime+stime (スレッドごと、刻み 10 ms) を <置き場>/<問題>.cpu.jsonl に書く。
  ENOMOTO_ で始まる呼んだ側の環境変数は外す (既定の確かめ)。
summ: ログの行から段の境を決め、段ごとに 使った CPU 秒 / (4 × 壁時計の秒) を出す。遊び = 1 - それ。
  段: 読込 (起動から最初の MIP: の行) / 前処理 (→ "solving the root LP"。PRECHAIN の FJ・Local-MIP のスレッドが前処理の中で
      終わったら、そこから後を "前処理 (PRECHAIN の後)" に分ける) / 根の LP (→ "root LP <値> (") /
      カットの周 (→ "cut loop done") / 根の発見法など (→ 木の始め。ただし裏のカットの待ちを除く) /
      裏のカットの待ち ("background cuts: determ: waited w" の行の時刻から w 秒前まで) / 木 ("TRSTAT: tree start" → "solve returned"。3 秒より
      長ければ始めの 1 秒と終わりの 1 秒を別に数える) /
      終わり ("solve returned" → 終了)。
  再スタートで段の行が 2 回出るときは、最初の根の段だけを段に数え、再スタートの後の根は "再スタート後" にまとめる。"""
import json, os, re, subprocess, sys, threading, time
from pathlib import Path

NCORE = 4


def run(out, secs, probs, extra):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="4", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", OPENBLAS_NUM_THREADS="1")
    env.update(extra)
    tick = os.sysconf("SC_CLK_TCK")
    for p in probs:
        mps = Path(".miplib_cache") / f"{p}.mps"
        t0 = time.monotonic()
        pr = subprocess.Popen([sys.executable, "scripts/run_miplib_benchmark.py", "--worker-ours", str(mps), "--time-limit", str(secs), "--threads", "4"],
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
        logf = open(out / f"{p}.log", "w")
        def pump():
            for line in pr.stderr:
                logf.write(f"{time.monotonic() - t0:.3f}\t{line}")
            logf.flush()
        th = threading.Thread(target=pump, daemon=True); th.start()
        res = []
        th2 = threading.Thread(target=lambda: res.append(pr.stdout.read()), daemon=True); th2.start()
        with open(out / f"{p}.cpu.jsonl", "w") as cf:
            while pr.poll() is None:
                t = time.monotonic() - t0
                d = {}
                try:
                    for tid in os.listdir(f"/proc/{pr.pid}/task"):
                        try:
                            s = open(f"/proc/{pr.pid}/task/{tid}/stat").read()
                        except OSError:
                            continue
                        name = s[s.index("(") + 1:s.rindex(")")]
                        f = s[s.rindex(")") + 2:].split()
                        d[tid] = [name, (int(f[11]) + int(f[12])) / tick]
                except OSError:
                    break
                cf.write(json.dumps({"t": round(t, 3), "th": d}) + "\n")
                time.sleep(0.1)
        th.join(); th2.join(); logf.close()
        tail = [l for l in (res[0] if res else "").splitlines() if l.startswith("{")]
        r = json.loads(tail[-1]) if tail else {}
        (out / f"{p}.json").write_text(json.dumps(r))
        print(f"{p}: {r.get('status')} nodes {r.get('nodes')} time {r.get('time')}", flush=True)


MARK = [
    ("solve_root", re.compile(r"MIP: solving the root LP")),
    ("root_done", re.compile(r"MIP: root LP -?[0-9.]+e?[-+0-9]* \(")),
    ("cut_done", re.compile(r"MIP: cut loop done")),
    ("tree", re.compile(r"TRSTAT: tree start")),
    ("ret", re.compile(r"MIP: solve returned")),
    ("prechain_end", re.compile(r"MIP: PRECHAIN thread \d+: .*ended at|MIP: PRECHAIN K: stopping")),
]
BGW = re.compile(r"MIP: background cuts: determ: waited ([0-9.]+)s")
PHASES = ["読込", "前処理", "前処理 (PRECHAIN の後)", "根の LP", "カットの周", "根の発見法など", "裏のカットの待ち", "木の始め 1 秒", "木", "木の終わり 1 秒", "終わり", "再スタート後"]


def cpu_series(path):
    # スレッドごとの増えを足して単調な累積にする (スレッドが終わると /proc から消えるため。消える直前の 0.1 秒の分は落ちる)
    ts, tot, groups = [], [], []
    last = {}; acc = 0.0; gacc = {}
    for l in open(path):
        r = json.loads(l)
        for tid, (name, c) in r["th"].items():
            inc = max(0.0, c - last.get(tid, 0.0)); last[tid] = c
            acc += inc
            k = re.sub(r"-?\d+$", "", name)
            gacc[k] = gacc.get(k, 0.0) + inc
        ts.append(r["t"]); tot.append(acc); groups.append(dict(gacc))
    return ts, tot, groups


def at(ts, vals, t):
    # t の時点の累積 (直前の標本の値)
    import bisect
    i = max(0, bisect.bisect_right(ts, t) - 1)
    return vals[i]


def phases_of(log):
    first = None; marks = {}; bg = None; ret_t = None; end_t = None
    for line in open(log):
        t, _, s = line.partition("\t"); t = float(t); end_t = t
        if first is None and s.startswith("MIP"):
            first = t
        for k, rx in MARK:
            if rx.search(s) and k not in marks:
                marks[k] = t
        m = BGW.search(s)
        if m and bg is None:
            bg = (t - float(m.group(1)), t)
    return first, marks, bg, end_t


def summ(out, probs):
    out = Path(out)
    probs = probs or sorted(p.name[:-4] for p in out.glob("*.log"))
    allrows = {}
    for p in probs:
        first, mk, bg, end_t = phases_of(out / f"{p}.log")
        ts, tot, groups = cpu_series(out / f"{p}.cpu.jsonl")
        if not ts: continue
        end_t = max(end_t or 0, ts[-1])
        # 境の列 (なかった段は長さ 0)
        b = [0.0, first or 0.0]
        for k in ["solve_root", "root_done", "cut_done", "tree", "ret"]:
            b.append(mk.get(k, b[-1]))
        b.append(end_t)
        if "tree" not in mk:
            # 根で解けて木に入らなかった: 根の後は全部 "根の発見法など" に数える
            b[5] = b[6]
        pe = mk.get("prechain_end")
        if pe is not None and b[1] < pe < b[2]:
            segs = [("読込", b[0], b[1]), ("前処理", b[1], pe), ("前処理 (PRECHAIN の後)", pe, b[2])]
        else:
            segs = [("読込", b[0], b[1]), ("前処理", b[1], b[2])]
        segs += [("根の LP", b[2], b[3]), ("カットの周", b[3], b[4])]
        if bg and b[4] <= bg[0] <= b[5]:
            segs += [("根の発見法など", b[4], bg[0]), ("裏のカットの待ち", bg[0], bg[1]), ("根の発見法など", bg[1], b[5])]
        else:
            segs += [("根の発見法など", b[4], b[5])]
        if b[6] - b[5] > 3.0:
            segs += [("木の始め 1 秒", b[5], b[5] + 1.0), ("木", b[5] + 1.0, b[6] - 1.0), ("木の終わり 1 秒", b[6] - 1.0, b[6])]
        else:
            segs += [("木", b[5], b[6])]
        segs += [("終わり", b[6], b[7])]
        rows = {}
        for name, a, z in segs:
            if z <= a: continue
            used = max(0.0, at(ts, tot, z) - at(ts, tot, a))
            r = rows.setdefault(name, [0.0, 0.0, {}])
            r[0] += z - a; r[1] += used
            ga, gz = at(ts, groups, a), at(ts, groups, z)
            for k in gz:
                r[2][k] = r[2].get(k, 0.0) + max(0.0, gz[k] - ga.get(k, 0.0))
        allrows[p] = rows
        print(f"== {p} (壁時計 {end_t:.1f} 秒)")
        for name in PHASES:
            if name not in rows: continue
            w, u, g = rows[name]
            top = ", ".join(f"{k} {v:.1f}" for k, v in sorted(g.items(), key=lambda x: -x[1])[:4] if v > 0.05)
            print(f"  {name}: 壁 {w:6.1f} 秒、CPU {u:6.1f} 秒、遊び {1 - u / (NCORE * w):5.1%}、遊んだコア秒 {NCORE * w - u:6.1f}  [{top}]")
    # 合計
    agg = {}
    for rows in allrows.values():
        for name, (w, u, _) in rows.items():
            a = agg.setdefault(name, [0.0, 0.0]); a[0] += w; a[1] += u
    print("== 合計 (遊んだコア秒の大きい順)")
    for name, (w, u) in sorted(agg.items(), key=lambda x: -(NCORE * x[1][0] - x[1][1])):
        print(f"  {name}: 壁 {w:7.1f} 秒、遊び {1 - u / (NCORE * w):5.1%}、遊んだコア秒 {NCORE * w - u:7.1f}")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "run":
        a = sys.argv[2:]
        extra = {}
        if "--" in a:
            i = a.index("--"); extra = dict(x.split("=", 1) for x in a[i + 1:]); a = a[:i]
        run(a[0], a[1], a[2:], extra)
    else:
        summ(sys.argv[2], sys.argv[3:])
