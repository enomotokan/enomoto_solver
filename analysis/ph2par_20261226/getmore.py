"""P58 にも手元にもない固定費・ネットワーク・ロットサイズ型を MIPLIB から取る。python3 getmore.py"""
import sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "scripts"))
import run_miplib_benchmark as rb
N = "ran12x21 ran13x13 bienst1 bienst2 fixnet6 beasleyC1 beasleyC2 mtest4ma k16x240b p500x2988 nexp-50-20-1-1 nexp-50-20-4-2 nexp-150-20-1-5 set3-09 set3-10 set3-15 set3-16 set3-20 dale-cook g200x740 h50x2450 r50x360 n13-3 n7-3 n9-3 n12-3 n6-3 n370b bg512142 dg012142 vpm2 modglob pp08a pp08aCUTS gesa2 b2c1s1 tr12-15 a1c1s1 a2c1s1 lrn neos-4954357-bednja uct-subprob ns1690781 set3-15 berlin_5_8_0 mod011 rentacar gsvm2rl3 gsvm2rl5 fixnet4 p100x588b r80x800 n5-3 ta1-UUM ta2-UUE cost266-UUE sp100x200 exp-1-500-5-1".split()
ok, ng = [], []
for n in dict.fromkeys(N):
    try: rb.fetch(n, R / ".miplib_cache"); ok.append(n)
    except Exception as e: ng.append((n, str(e)[:60]))
print("取れた", len(ok), *ok); print("取れない", len(ng), *ng)
