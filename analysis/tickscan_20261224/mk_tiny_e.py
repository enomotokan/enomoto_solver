"""B (TINY_SKIP=e) の P58・1T・300 秒・種 3・4 の作業表。python3 mk_tiny_e.py 1: 済んだ組 (res_tiny300.jsonl の切・1) の e だけ → jobs_tinye_a.json、
残りの組の切・e (先に回す腕を組ごとに入れ替える) → jobs_tinye_b.json。
python3 mk_tiny_e.py 2: res_tinye_a.jsonl の道筋 (状態・ノード数・反復・目的値) が切とも 1 とも違う組を、切・e で測り直す → jobs_tinye_c.json。
反復は logs/ のログの最後の lp_iters を読む (計測した台で回す)。同じだった組は、道筋の同じ腕の秒をその組の e の秒として res_tinye_reuse.jsonl に書く (切の行も写す)。"""
import gzip, json, os, re, sys
D = os.path.dirname(os.path.abspath(__file__)) + "/"
E = {"ENOMOTO_SIMPLEX_TINY_SKIP": "e", "THREADS": 1}; O = {"THREADS": 1}
rd = lambda f: [json.loads(l) for l in open(D + f)]
old = {(r["tag"], r["problem"], r["seed"]): r for r in rd("res_tiny300.jsonl")}
ps = list(dict.fromkeys(j[0] for j in json.load(open(D + "jobs_ab_t1.json"))))
done = [(p, s) for s in (3, 4) for p in ps if ("def_t1x300", p, s) in old and ("tiny_t1x300", p, s) in old]
pair = lambda p, s, i, t: (lambda a: a if i % 2 else a[::-1])([[p, "ours", s, 300, "def" + t, O], [p, "ours", s, 300, "e" + t, E]])
def wr(f, x): json.dump(x, open(D + f, "w")); print(f, len(x))
if sys.argv[1] == "1":
    wr("jobs_tinye_a.json", [[p, "ours", s, 300, "eonly_t1x300", E] for p, s in done])
    wr("jobs_tinye_b.json", [j for s in (3, 4) for i, p in enumerate(ps) if (p, s) not in done for j in pair(p, s, i + s, "_t1x300")])
else:
    def iters(r):
        v = re.findall(r"lp_iters +([0-9]+)", gzip.open(f"{D}logs/{r['tag']}_{r['problem']}_s{r['seed']}_ours.log.gz", "rt").read())
        assert v, r["problem"]; return int(v[-1])
    def key(r):
        x = r["result"]
        # 時間切れは同じ道筋でも切れる所が違うので、比べられない (測り直す)
        return None if x.get("status") not in ("optimal", "infeasible") else (x["status"], x.get("objective"), x.get("nodes"), iters(r))
    c = []; f = open(D + "res_tinye_reuse.jsonl", "w"); n = 0
    for i, r in enumerate(rd("res_tinye_a.jsonl")):
        k = (r["problem"], r["seed"]); d, t = old[("def_t1x300",) + k], old[("tiny_t1x300",) + k]
        m = next((x for x in (d, t) if key(r) is not None and key(x) == key(r)), None)
        if m is None: c += pair(*k, i, "_t1x300"); continue
        n += 1; f.write(json.dumps(d) + "\n" + json.dumps({**m, "tag": "e_t1x300", "reuse": m["tag"]}) + "\n")
    print("使い回し", n, "組"); wr("jobs_tinye_c.json", c)
