"""projcut の対象の元 (測る前に固定、2027-01-01)。P58 と、COPT に負けている問題 (../oracle_20261231/groups.json の組 A・組 B)。
このうち、前処理の後に等式が残り、根のカットの回が 1 回以上書き出せたものを全部使う (結果を見て入れ替えない)。"""
import json
from pathlib import Path
A = Path(__file__).resolve().parents[1]
P58 = json.load(open(A / "lcggain_20261208/p58.json"))
G = json.load(open(A / "oracle_20261231/groups.json"))
LOSE = [p for p in G["A"] + G["B"] if p not in P58]
ALL = P58 + LOSE
