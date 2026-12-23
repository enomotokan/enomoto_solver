"""記録済みのログ (12-22 以降に足されたもの) から、PRELCG P の行の列挙の秒と PRBEXT の延長の有無を問題ごとに集める。リポジトリの根から:
    python3 -I analysis/worse031_20261223/enum_scan.py ログの一覧のファイル > enum_scan.jsonl
1 行 = 1 本のログ。enum = P の各回の列挙の秒の最大、ext = 延長が起きたか、pw = 終わりの pwork の最大、first = 1 回目の P の列挙の秒。"""
import gzip, json, re, sys
from concurrent.futures import ProcessPoolExecutor
P = re.compile(r"PRELCG P pass \d+: .*?pwork ([\d.e+]+);.*?enumeration ([\d.]+)s")


def one(f):
    try:
        t = (gzip.open if f.endswith(".gz") else open)(f, "rt", errors="replace").read(3_000_000)
    except OSError:
        return None
    # サブ MIP の P は大きさで見分けられないので、最大と 1 回目の両方を残す
    m = [(float(a), float(b)) for a, b in P.findall(t)]
    if not m: return None
    return {"f": f, "ext": "PRBEXT: the enumeration runs past" in t, "enum": max(b for _, b in m), "first": m[0][1], "pw": max(a for a, _ in m), "n": len(m)}


if __name__ == "__main__":
    fs = [l.strip() for l in open(sys.argv[1]) if l.strip()]
    with ProcessPoolExecutor(3) as ex:
        for r in ex.map(one, fs, chunksize=40):
            if r: print(json.dumps(r))
