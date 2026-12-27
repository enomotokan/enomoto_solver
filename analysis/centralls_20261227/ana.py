"""結果の表: python3 ana.py res.jsonl [札に含まれる文字]。解・最初の解・丸めの点の数・手間・受理をログから並べる"""
import gzip, json, re, sys
for l in open(sys.argv[1]):
    r = json.loads(l); q = r["result"]
    if len(sys.argv) > 2 and sys.argv[2] not in r["tag"]: continue
    try: t = gzip.open(f"logs/{r['tag']}_{r['problem']}_s{r['seed']}_{r['solver']}.log.gz", "rt").read()
    except OSError: t = ""
    g = lambda p: ";".join(m if isinstance(m, str) else "/".join(m) for m in re.findall(p, t)) or "-"
    f = lambda x, n: "-" if x is None else f"{x:.{n}g}"
    print(f"{r['problem']:20}{r['tag'].split('_')[0]:10} s{r['seed']} {q['status']:10} t={q.get('time') or 0:6.1f} obj={f(q.get('objective'),9):>12} bd={f(q.get('bound'),9):>12} n={q.get('nodes')} "
          f"1st={f(q.get('first_solution_time'),4)}:{f(q.get('first_solution_objective'),7)} rlp={f(q.get('root_lp_time'),3)} "
          f"点={g(r'interior rounding: (\d+) rounded points tried, found (\w+)')} 区間={g(r'CENTRALLS n: (\d+) of (\d+) int')} "
          f"e={g(r'CENTRALLS e: ran after \d+ cut rounds, work ([\d.]+)')} 受理={g(r'new incumbent (\S+) at node \d+ \(([\d.]+)s\) \[interior')} warn={q.get('warn')}")
