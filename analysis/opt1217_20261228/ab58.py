"""python3 ab58.py <問題の表 json [[問題, スレッド], ...]> <出力> [上限の秒 300]: 当てはまる問題だけ、既定と 3 つの札の入を続けて回し、始める側を入れ替える (種 1、1 本ずつ)。続きから回る"""
import json, os, sys
os.environ.setdefault("V", "oc7")
import r
F = dict(ENOMOTO_MIP_ROOT_OBJCOL="1", ENOMOTO_MIP_CUTINC_BOX="1", ENOMOTO_MIP_CUTINF_INC="1"); O = sys.argv[2]; TL = int(sys.argv[3]) if len(sys.argv) > 3 else 300
done = {tuple(json.loads(l)["key"]) for l in open(O)} if os.path.exists(O) else set()
for k, (p, t, *s) in enumerate(json.load(open(sys.argv[1]))):
    s = s[0] if s else 1
    for a in (("def", "on") if k % 2 else ("on", "def")):
        key = [p, s, t, a]
        if tuple(key) in done: continue
        try: x = r.run(p, s, t, F if a == "on" else {}, TL)
        except IndexError: x = {"status": "crash"}
        open(O, "a").write(json.dumps(dict(key=key, status=x["status"], time=x.get("time"), nodes=x.get("nodes"), obj=x.get("objective"), bound=x.get("bound"))) + "\n")
