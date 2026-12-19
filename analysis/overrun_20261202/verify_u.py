"""`OVERRUN_DL=1u` の確かめ: verify.py と同じ形 (上限 120 秒、種 1) で、設定 dlu (`ENOMOTO_MIP_OVERRUN_DL=1u`) を res_v.jsonl に足す。
既定・dl の行は verify.py の行 (同じ機械、ビルドは 7059175b8 相当。u は値の確かでない暫定解の研磨を受け取るときに前へ寄せる)。"""
import sys
from pathlib import Path
sys.argv = [sys.argv[0]]
D = Path(__file__).resolve().parent
src = (D / "verify.py").read_text().replace('CFGS = {"def": {}, "dl": {"ENOMOTO_MIP_OVERRUN_DL": "1"}}', 'CFGS = {"dlu": {"ENOMOTO_MIP_OVERRUN_DL": "1u"}}')
src = src.replace('PROBS = [', 'PROBS = ["neos-5049753-cuanza", "neos-5114902-kasavu", "snp-02-004-104", "dano3_5"]\n_P0 = [')
exec(compile(src, str(D / "verify.py"), "exec"))
