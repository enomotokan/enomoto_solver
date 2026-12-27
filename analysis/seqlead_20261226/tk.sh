# 写しの手間を数える札 (G5SEQ_TICKS) と SAME だけの腕: 5 問を直列、続けて P58 の 27 問 (racelist.json の P58 の分) を種 1・2 (1T・600 秒): bash tk.sh <P58 の一覧>
cd "$(dirname "$0")"
ARMS=d,tk,s python3 mipab.py tk_serial.jsonl 1 600 1 triptim1 neos-5052403-cygnet ns1760995 dano3_3 dano3_5; echo SERIAL_DONE
ARMS=d,tk python3 mipab.py tk_p58.jsonl 3 600 1,2 $(cat $1); echo P58_DONE
