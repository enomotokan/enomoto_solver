"""根の終わりの LP に一般形を当てた伸びの数え: python3.13 count.py 作業所 秒 並列 手[,手..] @used|@hold|問題... → count.jsonl (済みは飛ばす)。
手は 1 つずつ別に当てる (g1・g1x・g2)。根の LP の書き出し (rootdump.py) がまだの問題は、出るまで待つ (書き出しが動いている間だけ)。"""
import json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W, TL, J, H = Path(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3]), sys.argv[4].split(","); F = D / "count.jsonl"
sets = json.load(open(D / "sets.json")); P = [q for p in sys.argv[5:] for q in (sets[p[1:]] if p[0] == "@" else [p])]; lock = threading.Lock()
done = {(r["p"], r["hand"], r["tl"]) for r in map(json.loads, open(F))} if F.exists() else set(); env = os.environ | dict(OPENBLAS_NUM_THREADS="1")
def ready(): return {r["p"]: r["lp"] and r["pre"] for r in map(json.loads, open(D / "root.jsonl"))}
def f(t):
    p, h = t
    try: o = subprocess.run(["python3.13", str(D / "tools/try1.py"), str(W), p, h, "root", str(TL)], capture_output=True, text=True, timeout=3 * TL + 60, env=env); r = json.loads(o.stdout.splitlines()[-1]) if o.stdout.strip() else dict(err=(o.stderr.strip().splitlines() or ["?"])[-1][-200:])
    except subprocess.TimeoutExpired: r = dict(err="時間切れ")
    r |= dict(p=p, hand=h, tl=TL)
    with lock: open(F, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
    return p, h, r.get("gain"), r.get("why"), r.get("over"), r.get("err")
todo = [(p, h) for p in P for h in H if (p, h, TL) not in done]
with ThreadPoolExecutor(J) as E:
    while todo:
        ok = ready(); now = [t for t in todo if t[0] in ok]; todo = [t for t in todo if t[0] not in ok]
        for r in E.map(f, [t for t in now if ok[t[0]]]): print(*r, flush=True)
        if todo and not now:
            if subprocess.run(["pgrep", "-f", "rootdump.py"], capture_output=True).returncode: print("書き出しがない:", len(todo)); break
            time.sleep(20)
