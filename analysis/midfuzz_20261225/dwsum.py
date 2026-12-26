# DWBOUND の結果の集計: python3 dwsum.py 結果.jsonl...  (問数・異常終了・時間・時間切れ・発火の問数・role rests の最大)
import json, sys
for f in sys.argv[1:]:
    R = list(map(json.loads, open(f))); F = lambda k: sum(bool((r.get('feat') or {}).get(k)) for r in R)
    print(f, len(R), 'exit', sum(r.get('exit', 0) != 0 for r in R), 'time', round(sum(r.get('time', 0) for r in R)), 'TL', sum(r.get('time', 0) >= 59 for r in R),
          'start', F('dwbs'), 'turn', F('dwturn'), 'role', F('dwrole'), 'rests', F('dwrest'), 'lb', F('dwlb'), 'sol', F('dwsol'), 'proves', F('dwpr'),
          'max_rests', max((r.get('feat') or {}).get('dwrest', 0) for r in R))
