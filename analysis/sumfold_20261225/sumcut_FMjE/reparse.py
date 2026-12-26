"""res.jsonl の済んだ行を、logs/ のログから run.py の parse で読み直す (解き直しの秒の足し戻し)。python reparse.py [--write]"""
import gzip, json, sys
from run import OUT, LOGS, parse

rows = [json.loads(l) for l in open(OUT)]
for r in rows:
    tl = r['tl']
    lines = gzip.open(LOGS / f"{r['arm']}_{r['n']}_s{r['seed']}_t{int(tl)}.log.gz", 'rt').read().splitlines()
    new = parse(lines, r, tl)
    ch = {k: (r.get(k), v) for k, v in new.items() if r.get(k) != v}
    print(r['n'][:14], r['arm'], r['seed'], ch)
    r.update(new)
if '--write' in sys.argv:
    tmp = OUT.with_suffix('.tmp')
    tmp.write_text(''.join(json.dumps(r) + '\n' for r in rows))
    tmp.replace(OUT)
