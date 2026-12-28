"""python3 phys.py <出力>: physiciansched6-2 の 4T を、札ごとに分けて 既定・札 1 だけ・札 2+3 で続けて回す (×1・q1・q2 × 種 1〜4、始める側をずらす、1 本ずつ)。続きから回る"""
import json, os, sys
os.environ.setdefault("V", "oc7")
import r
A = [("def", {}), ("f1", dict(ENOMOTO_MIP_ROOT_OBJCOL="1")), ("f23", dict(ENOMOTO_MIP_CUTINC_BOX="1", ENOMOTO_MIP_CUTINF_INC="1"))]
O = sys.argv[1]
done = {tuple(json.loads(l)["key"]) for l in open(O)} if os.path.exists(O) else set()
k = 0
for s in (1, 2, 3, 4):
    for q in ("", "__q1", "__q2"):
        k += 1
        for i in range(3):
            a, e = A[(i + k) % 3]; key = ["physiciansched6-2" + q, s, 4, a]
            if tuple(key) in done: continue
            x = r.run(key[0], s, 4, e, 300)
            open(O, "a").write(json.dumps(dict(key=key, status=x["status"], time=x.get("time"), nodes=x.get("nodes"), obj=x.get("objective"))) + "\n")
