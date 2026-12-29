"""ログの暫定解の時刻を、求解の始めからの秒に直す。再スタートと段分けの求解のたびにログの時計は 0 に戻るので、前の区切りの長さを足す。
inc(log の文字列) -> ([(秒, 値, 出どころ)], 最後の区切りまでの秒)"""
import re
END = re.compile(r"\((\d+\.\d\d)s\)$"); NEW = re.compile(r"MIP: new incumbent (\S+) at node \d+ \((\S+)s\) \[(.*?)\]")
def inc(e):
    off = top = 0.0; out = []; L = e.splitlines()
    for i, l in enumerate(L):
        m = NEW.search(l)
        # 区切り: 再スタートの後の始めの解、または前処理の始まり直し (時計が 0 から出直す)
        t = float(m[2]) if m else float(END.search(l)[1]) if l.startswith("MIP: ") and END.search(l) and re.search(r"cut round|root heuristic|root LP:|after root|ROOTSTOP|early root|restart \d+ \(", l) else None
        if re.match(r"MIP: restart \d+ \(", l): off += t; top = 0.0; continue
        if m and i + 1 < len(L) and "start solution from before the restart" in L[i + 1]:
            if top > t: off += top; top = 0.0
        if t is not None: top = max(top, t)
        if m: out.append((round(off + t, 2), float(m[1]), m[3]))
    return out, off + top
