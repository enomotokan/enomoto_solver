"""当たる問題だけの交互の比べ: python3 ab.py res.jsonl。既定と 3 つの札の入を続けて回し、始める側を入れ替える (1 本ずつ)"""
import json, os, sys
os.environ.setdefault("V", "objcol6")
import r
F = dict(ENOMOTO_MIP_ROOT_OBJCOL="1", ENOMOTO_MIP_CUTINC_BOX="1", ENOMOTO_MIP_CUTINF_INC="1"); k = 0
done = {tuple(json.loads(l)["key"]) for l in open(sys.argv[1])} if os.path.exists(sys.argv[1]) else set()
for s in (1, 2, 3):
    for p in ("neos-911970", "nu25-pr12", "gt2"):
        for q in ("", "__q1", "__q2"):
            for t in (1, 4):
                k += 1
                for a in (("def", "on") if k % 2 else ("on", "def")):
                    key = [p + q, s, t, a]
                    if tuple(key) in done or not os.path.exists(r.C + p + q + ".mps"): continue
                    x = r.run(p + q, s, t, F if a == "on" else {}, 120)
                    open(sys.argv[1], "a").write(json.dumps(dict(key=key, status=x["status"], time=x["time"], nodes=x["nodes"], obj=x["objective"])) + "\n")
