"""下界の伸びを時刻つきで取る。

python timeline.py 出力.jsonl ログの置き場 元の MPS の置き場 書き出しの置き場 スレッド数 問題:腕:秒 ...
  腕は def (既定、元の問題) か of・pf (畳んだ形)。ENOMOTO_MIP_LOG=1 の行に、届いた時刻 (MPS を読み終えて解き始めた最初の行から) を付ける。
  腕の後ろに +nd を付けると、前処理の双対の縮小 (目的に依る固定・支配・等式化・対称性の破り) を切る。暫定解による締めは切らない。
  +np は前処理と対称性を全部切る。+lc は根のカットの手間の上限を、時間の上限の 1 割から 6 割に延ばす。
  +s1・+s2 は乱数の種 (ENOMOTO_T_MIP_SEED)。札は def+lc+s1 のように重ねられる。
  下界は、根の LP・カットの回ごとの LP の値・根の下界・木の lb の行から取る。再スタートの後の行も同じ時計で並ぶ。
  カットの回の値は目的の刻みで切り上げる前の LP の値なので、刻みのある問題では実際の下界より低く出る。
"""
import json, os, re, subprocess, sys, time
B = os.path.dirname(os.path.abspath(__file__)) + '/bounds.py'
F = r'([-+0-9.]+e[-+]?\d+|-?inf)'
ND = dict(ENOMOTO_DBG_SKIP='dualfix', ENOMOTO_MIP_DOMCOL='0', ENOMOTO_MIP_DUALEQ='0', ENOMOTO_MIP_DUALEQ_CS='0', ENOMOTO_INEQ_SINGLETON='0',
          ENOMOTO_MIP_VUBAGG='0', ENOMOTO_MIP_NO_DUAL_IMPLINT='1', ENOMOTO_MIP_OBJCLQ='0', ENOMOTO_MIP_NO_SYMMETRY='1', ENOMOTO_MIP_CLRSYM='0')
EXT = {'nd': ND, 'np': dict(ENOMOTO_MIP_NO_PRESOLVE='1', ENOMOTO_MIP_NO_SYMMETRY='1', ENOMOTO_MIP_CLRSYM='0', ENOMOTO_MIP_FOLD='0'), 'lc': dict(ENOMOTO_T_MIP_CUT_TIME_FRAC='0.6'),
       's1': dict(ENOMOTO_T_MIP_SEED='1'), 's2': dict(ENOMOTO_T_MIP_SEED='2')}
PAT = [(k, re.compile(p)) for k, p in (
    ('lp', r'^MIP: root LP ' + F + r' \('), ('cut', r'^MIP: cut round \d+: \d+ cuts .* obj ' + F),
    ('root', r'^MIP: ROOTLPP: .*root bound \S+ -> ' + F), ('tree', r'^MIP: +[0-9.]+s nodes .* lb ' + F))]
if __name__ == '__main__':
    out, ld, mb, dd, th = sys.argv[1:6]
    env = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
    env.update(OPENBLAS_NUM_THREADS='1', ENOMOTO_MIP_THREADS=th, ENOMOTO_MIP_LOG='1')
    done = {(r['n'], r['arm'], r['th']) for r in map(json.loads, open(out))} if os.path.exists(out) else set()
    for job in sys.argv[6:]:
        n, arm, tl = job.split(':')
        if (n, arm, th) in done: continue
        while os.path.exists(ld + '/hold'): open(ld + '/held', 'w').close(); time.sleep(1)  # push の間は切れ目で待つ
        base = arm.split('+')[0]; f = f'{mb}/{n}.mps.gz' if base == 'def' else f'{dd}/{n}.{base}.mps'
        p = subprocess.Popen([sys.executable, B, '--one', f, tl, '0'], env=env | {k: v for x in arm.split('+')[1:] for k, v in EXT[x].items()}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
        t0 = None; best = -float('inf'); step = []; res = {}; inc = []
        with open(f'{ld}/{n}.{arm}.{th}t.log', 'w') as h:
            for l in p.stdout:
                if t0 is None: t0 = time.perf_counter()
                t = time.perf_counter() - t0; h.write(f'{t:9.3f} {l}')
                if l.startswith('{"sense"'): res = json.loads(l); continue
                for k, q in PAT:
                    m = q.match(l)
                    if m and (v := float(m[1])) != float('inf') and v > best + 1e-7 * (1 + abs(v)): best = v; step.append((round(t, 3), v, k))
        _, st, ru = os.wait4(p.pid, 0)
        r = dict(n=n, arm=arm, th=th, tl=float(tl), rss_gb=round(ru.ru_maxrss / 2**20, 2), exit=st, **res, step=step)
        with open(out, 'a') as h: h.write(json.dumps(r) + '\n')
