# 差の大きい問題・根の LP の重い問題を、直列で 1 回測り直す (1T・600 秒・種 1)。続けて 4T の道筋の一致 (P58 の 3 問)
cd "$(dirname "$0")"
python3 mipab.py mip_serial.jsonl 1 600 1 triptim1 neos-5052403-cygnet seymour1 dano3_3 dano3_5 qap10 mcsched bab6 ns1760995; echo SERIAL_DONE
