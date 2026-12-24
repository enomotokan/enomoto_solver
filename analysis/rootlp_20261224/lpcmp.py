"""書き出した根の LP を、HiGHS 3 通りと当方 3 通りで直列に解く (README の 2 節)。1 スレッド。
使い方 (リポジトリの根から): python3 analysis/rootlp_20261224/lpcmp.py <LP の置き場> <テストの実行ファイル> <秒> 問題 ...
  hs0 = HiGHS 双対単体法・前処理なし、hs1 = 同・前処理つき (HiGHS の MIP の根と同じ形)、hipm = HiGHS 内点法 + クロスオーバー・前処理つき、
  os0 = 当方の MIP の LP の二段解法 (前処理なし・冷えた始動、cut_lp_debug)、os1 = 当方の LP の経路の単体法 (前処理つき)、
  oipm = 当方の LP の経路の内点法 + クロスオーバー (前処理つき)。済んだ組はとばす。"""
import json, os, re, subprocess, sys, time
D, TB, T, ps = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
H = os.path.dirname(os.path.abspath(__file__)); out = f'{H}/res_lpcmp.jsonl'
done = {(d['p'], d['arm']) for d in map(json.loads, open(out))} if os.path.exists(out) else set()
env = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}; env['OPENBLAS_NUM_THREADS'] = '1'
hl = f'{H}/../rootlp_iter_20261211/hlp.py'
while subprocess.run(['pgrep', '-x', 'rustc|cargo'], capture_output=True).stdout: time.sleep(5)  # ビルドと重ねない
# ARMS='hs1,os1;hs0,os0' のように、; で区切った組ごとに全部の問題を回す (先の組を全問で先に済ませる)
for G in os.environ.get('ARMS', 'hs1,os1,hs0,os0,oipm,hipm').split(';'):
  for p in ps:
      f = f'{D}/{p}.mps'
      A = {'hs1': [sys.executable, hl, f, T, 'presolve=on'], 'os1': [sys.executable, f'{H}/lpours.py', f, T, 'simplex'],
           'hs0': [sys.executable, hl, f, T], 'os0': [TB, '--ignored', '--nocapture', '--exact', 'simplex::cut_lp_debug::cut_lp_debug'],
           'oipm': [sys.executable, f'{H}/lpours.py', f, T, 'ipm_crossover'], 'hipm': [sys.executable, hl, f, T, 'presolve=on', 'solver=ipm']}
      for a in G.split(','):
          c = A[a]
          if (p, a) in done: continue
          e = dict(env)
          if a == 'os0': e.update(CUTLP=f'{D}/{p}', CUTLP_COLD='1', CUTLP_TIME=T, LD_LIBRARY_PATH='/usr/local/lib')
          t = time.time()
          try: r = subprocess.run(c, env=e, capture_output=True, text=True, timeout=float(T) * 1.5 + 120); s = r.stdout; s2 = r.stderr
          except subprocess.TimeoutExpired: s = s2 = ''
          if a == 'os0':
              m = re.search(r'status=(\w+) iters=(\d+) time=([\d.]+)s.*obj=(\S+)', s + s2)
              d = dict(status=m[1], iters=int(m[2]), secs=float(m[3]), obj=float(m[4]) if m[4] not in ('NaN', 'inf') else None) if m else dict(status='fail', err=(s + s2)[-300:])
          else:
              l = [x for x in s.splitlines() if x.startswith('{')]
              d = json.loads(l[-1]) if l else dict(status='fail', err=s2[-300:])
          d.update(p=p, arm=a, tl=float(T), wall=round(time.time() - t, 1), at=time.strftime('%m-%d %H:%M'))
          open(out, 'a').write(json.dumps(d, ensure_ascii=False) + '\n'); print(json.dumps(d, ensure_ascii=False), flush=True)
