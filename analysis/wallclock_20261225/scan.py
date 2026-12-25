"""src の中で時計の値を判定や期限に使っている行を抜き出す (表の下書き用)。
python3 scan.py [src] > scan.txt : 「種類 ファイル:行 関数 | 行」。種類は dl (期限を作る)、cmp (経過を比べる)、var (秒の変数を比べる)。
表示だけの行 (eprintln・format・log) とテストと注釈は除く。1 行に収まらない判定は落ちうるので、時計を止めて走らせる確かめ (run_clock.py) と組で使う。"""
import re,sys
from pathlib import Path
root=Path(sys.argv[1] if len(sys.argv)>1 else 'src')
CL=r'(\.elapsed\(\)|Instant::now\(\)|duration_since|cap_clock|real_thread_cpu|clock_secs)'
for f in sorted(root.rglob('*.rs')):
    L=f.read_text().split('\n'); fn=''; test=False
    for i,l in enumerate(L,1):
        s=l.strip()
        m=re.match(r'\s*(?:pub(?:\([a-z: ]+\))?\s+)?(?:unsafe\s+)?(?:const\s+)?fn (\w+)',l)
        if m: fn=m.group(1)
        if re.match(r'mod \w+ \{',l) and '#[cfg(test)]' in ''.join(L[max(0,i-4):i-1]): test=True
        elif test and l=='}': test=False
        if test or s.startswith('//') or re.search(r'eprintln!|println!|format!|write!',s): continue
        c=re.sub(r'//.*$','',s)
        k=None
        if re.search(r'from_secs|from_millis|from_micros|from_nanos|deadline_in\(',c): k='dl'
        elif re.search(CL,c) and re.search(r'[<>]=?\s|\bmin\(|\bmax\(',c.replace('->','').replace('=>','')): k='cmp'
        elif re.search(r'\b\w*(secs|_time|time_|_t0|elapsed|cpu)\w*(\(\))?\b[^;]*\s[<>]=?\s|\s[<>]=?\s[^;]*\b\w*(secs|elapsed|cpu)\w*\b',c.replace('->','').replace('=>','')): k='var'
        if k: print(k,f'{f.relative_to(root)}:{i}',fn,'|',c[:230])
