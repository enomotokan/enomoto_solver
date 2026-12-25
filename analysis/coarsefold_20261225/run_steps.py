"""steps.py を問題・規則ごとに直列に回す: python run_steps.py 出力.jsonl 書き出しの置き場 段の数 割合 規則,規則 問題 ...
1 段の秒は既定の根の秒 T (steps_ref.json) を 10〜300 秒に収めたもの。済んだ (問題, 規則) は飛ばし、途中で切れた組は消してやり直す。
元の形は前処理の後 (/home/user/sf_dump/<問題>.p.mps、sumfold の dump.sh の書き出し)。"""
import json, os, subprocess, sys
H = os.path.dirname(os.path.abspath(__file__))
out, dd, K, per, rules = sys.argv[1:6]
ref = json.load(open(H + '/steps_ref.json'))
for n in sys.argv[6:]:
    for rule in rules.split(','):
        rows = [json.loads(l) for l in open(out)] if os.path.exists(out) else []
        mine = [r for r in rows if r['name'] == n and r['rule'] == rule]
        if any(r.get('done') for r in mine): continue
        if mine:
            with open(out, 'w') as h:
                for r in rows:
                    if not (r['name'] == n and r['rule'] == rule): h.write(json.dumps(r) + '\n')
        tl = min(max(ref[n]['T'], 10.0), 300.0)
        subprocess.run([sys.executable, H + '/steps.py', out, dd, rule, K, per, str(tl), f'/home/user/sf_dump/{n}.p.mps', n])
        with open(out, 'a') as h: h.write(json.dumps(dict(name=n, rule=rule, done=True)) + '\n')
