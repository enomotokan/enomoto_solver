"""README の ```python の塊を順に全部動かす: readme_ex.py README.md。数のない塊のために n・c・w・cap を先に置く。path などの要る塊は注を出す。"""
import re, sys, textwrap, traceback, os, tempfile
import enomoto_solver; print("読んだ版", enomoto_solver.__file__, enomoto_solver._core.__file__)
T = open(sys.argv[1], encoding="utf-8").read(); os.chdir(tempfile.mkdtemp())
open("problem.mps", "w").write("NAME T\nROWS\n N o\n L c\nCOLUMNS\n    x  o  -1  c  1\nRHS\n    R  c  3\nENDATA\n")
import gzip, shutil; g = "/home/user/enomoto_solver/.miplib_cache/neos-911970.mps"  # README の readModel の例の問題
shutil.copyfileobj(open(g, "rb"), gzip.open("neos-911970.mps.gz", "wb"))
ns = dict(n=3, c=[5, 4, 3], w=[2, 3, 1], cap=4); bad = 0
for i, m in enumerate(re.finditer(r"^( *)```python\n(.*?)^ *```", T, re.M | re.S)):
    s = textwrap.dedent(m[2]); print(f"--- 塊 {i} ({T[:m.start()].count(chr(10)) + 1} 行目)", flush=True)
    try: exec(compile(s, f"塊{i}", "exec"), ns)
    except Exception: bad += 1; traceback.print_exc(limit=1, file=sys.stdout)
    want = re.findall(r"print\(.*?\)\s*#\s*(.+)", s)
    if want: print("   README の注:", want)
print("落ちた塊", bad)
