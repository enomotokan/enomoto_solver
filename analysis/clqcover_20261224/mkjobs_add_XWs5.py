"""CLQEXT_COVERED=1 の追加計測 (1T 種 3〜6、300 秒) の作業表。腕の順は種で入れ替える。python3 mkjobs_add_XWs5.py 問題 .. > jobs_add_XWs5.json"""
import json, sys
A = [("def_cqt1", {}), ("cov_cqt1", {"ENOMOTO_MIP_CLQEXT_COVERED": "1"})]
print(json.dumps([[p, "ours", s, 300, t, e] for s in (3, 4, 5, 6) for p in sys.argv[1:] for t, e in (A if s % 2 else A[::-1])]))
