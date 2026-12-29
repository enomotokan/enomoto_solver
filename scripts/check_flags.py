#!/usr/bin/env python3
"""計測の前に、使う札 (環境変数) がその版に本当にあるかを確かめる。無い札は黙って無視され、腕が既定の回し直しになるため。

使い方: python3 scripts/check_flags.py <版> ENOMOTO_MIP_XXX[=値] ...   (無い札があれば名前を出して exit 1)
<版> は .so、.so を含むフォルダ、git のコミットのどれか。コミットなら src の文字列 "名前" との完全一致。
コミットを渡すのを勧める。.so は文字列の区切りが残らず、長い別の札の頭と見分けられないことが多い (そのときは「頭だけの一致かもしれない」と出す。exit は 0)。
Python から: from check_flags import check; missing, doubt = check(版, 名前の並び)。値の文字が今も使われているかは見ない。"""
import re, subprocess, sys
from pathlib import Path

def check(where, names):
    names = [n.split("=")[0] for n in names]; p = Path(where); missing = []; doubt = []
    if p.exists():
        fs = [p] if p.is_file() else sorted(p.rglob("*.so"))
        if not fs: sys.exit(f".so が無い: {p}")
        b = b"\0".join(f.read_bytes() for f in fs)
        for n in names:
            nx = [b[m.end():m.end() + 1] for m in re.finditer(re.escape(n.encode()), b)]
            if not nx: missing.append(n)
            elif all(re.match(rb"[A-Z0-9_]", c) for c in nx): doubt.append(n)
    else:
        root = Path(__file__).resolve().parents[1]
        if subprocess.run(["git", "-C", root, "cat-file", "-e", f"{where}^{{commit}}"], capture_output=True).returncode: sys.exit(f"フォルダでもコミットでもない: {where}")
        for n in names:
            if subprocess.run(["git", "-C", root, "grep", "-qF", f'"{n}"', where, "--", "src"]).returncode: missing.append(n)
    return missing, doubt

if __name__ == "__main__":
    if len(sys.argv) < 3: sys.exit(__doc__)
    m, d = check(sys.argv[1], sys.argv[2:])
    for n in d: print(f".so には有るが、頭だけの一致かもしれない: {n}")
    for n in m: print(f"この版に無い札: {n}")
    if not m: print(f"{len(sys.argv) - 2} 個とも有る" if not d else "無い札はなし")
    sys.exit(bool(m))
