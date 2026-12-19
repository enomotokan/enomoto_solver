"""coll2017 (MIPLIB 2017 collection の benchmark 以外で HiGHS と比べる、利用者の依頼・HEAD5 2026-12-19) の問題を選ぶ:
python analysis/coll2017_20261219/select.py [--fetch]
- 入力 (--fetch で MIPLIB のサイトから取り直す。なければ raw/ の写しを使う):
  - downloads/collection-v1.test (1065 問)、downloads/benchmark-v2.test (240 問)、downloads/miplib2017-v38.solu (正解の値。2026-12-19 の最新)
  - tag_collection.html (問題ごとの状態 easy/hard/open・列・行・非零の数・タグ) → meta.json に読む
- 選び方 (README 1 節に根拠):
  1. collection から benchmark を除く (825 問)。
  2. 正しさを確かめられるもの: solu が =opt= で状態が easy、または solu が =inf= (状態は問わない)。
     =opt= でも状態が hard のもの (どのソルバーも 1 時間では解けていない) は、600 秒ではほぼ両腕とも時間切れで比べにならないので外す (extra に残す)。
  3. タグ numerics (数値の怪しい印) を外す。
  4. 非零の数 ≤ NNZ_CAP。
- 出力: problems.json ({"all": [...], "extra_hard_opt": [...], "rule": ...})、solu.json (選んだ問題の {"kind": "opt"|"inf", "value": ...})、meta.json (1065 問)。"""
import json, re, sys, urllib.request
from pathlib import Path
D = Path(__file__).resolve().parent
RAW = D / "raw"
NNZ_CAP = 2_000_000
FILES = {"collection-v1.test": "downloads/collection-v1.test", "benchmark-v2.test": "downloads/benchmark-v2.test",
         "miplib2017-v38.solu": "downloads/miplib2017-v38.solu", "tag_collection.html": "tag_collection.html"}
if "--fetch" in sys.argv:
    RAW.mkdir(exist_ok=True)
    for f, u in FILES.items():
        with urllib.request.urlopen("https://miplib.zib.de/" + u, timeout=120) as r:
            (RAW / f).write_bytes(r.read())


def names(f):
    return [x.replace(".mps.gz", "") for x in (RAW / f).read_text().split()]


coll, bench = names("collection-v1.test"), set(names("benchmark-v2.test"))
sol = {}
for l in (RAW / "miplib2017-v38.solu").read_text().splitlines():
    a = l.split()
    if len(a) >= 2: sol[a[1]] = (a[0].strip("="), float(a[2]) if len(a) > 2 else None)
s = (RAW / "tag_collection.html").read_text()
body = s[s.find("<tbody>"):s.find("</tbody>")]
txt = lambda x: re.sub(r"<[^>]+>", "", x).replace("\n", " ").strip()
num = lambda x: int(txt(x)) if txt(x).isdigit() else None
meta = {}
for r in re.findall(r'<tr class="(?:odd|even)">(.*?)</tr>', body, re.S):
    td = re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)
    meta[txt(td[0])] = dict(status=txt(td[1]), n=num(td[2]), nb=num(td[3]), ni=num(td[4]), nc=num(td[5]), m=num(td[6]), nnz=num(td[7]),
                           tags=re.findall(r'label-([A-Za-z0-9_]+)"', td[11]))
assert len(meta) == len(coll) == 1065 and len(bench) == 240, (len(meta), len(coll), len(bench))
cand = [p for p in coll if p not in bench]
ok = lambda p: "numerics" not in meta[p]["tags"] and meta[p]["nnz"] is not None and meta[p]["nnz"] <= NNZ_CAP
sel = [p for p in cand if ok(p) and ((sol[p][0] == "opt" and meta[p]["status"] == "easy") or sol[p][0] == "inf")]
extra = [p for p in cand if ok(p) and sol[p][0] == "opt" and meta[p]["status"] != "easy"]
rule = f"collection − benchmark ({len(cand)}) で、(solu =opt= かつ easy) または solu =inf=、タグ numerics なし、非零 ≤ {NNZ_CAP}"
(D / "problems.json").write_text(json.dumps({"rule": rule, "all": sel, "extra_hard_opt": extra}, ensure_ascii=False, indent=0) + "\n")
(D / "solu.json").write_text(json.dumps({p: {"kind": sol[p][0], "value": sol[p][1]} for p in sel + extra}, indent=0) + "\n")
(D / "meta.json").write_text(json.dumps(meta, separators=(",", ":")) + "\n")
print(rule)
print(f"選んだ {len(sel)} 問 (opt {sum(sol[p][0] == 'opt' for p in sel)}・inf {sum(sol[p][0] == 'inf' for p in sel)})、外した hard の opt {len(extra)} 問")
