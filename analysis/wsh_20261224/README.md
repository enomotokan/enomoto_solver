# P58 で RR2FIX の WSh を既定にできるかの確かめ (2026-12-24、HEAD5 の依頼、FKBv)

候補 w (`RR2FIX=WS`) は mik-250-20-75-4 で本当に遅くしていた (../cand_20261224/README.md)。
そこで WS を直した形 WSh (2ec133292、JCST) と比べて、どちらを既定にするかを決める。WSh は、W の手間の下限から最初の根の発見法の時間を除く。

- 版: 1cab956e30。
- 腕 (`ENOMOTO_MIP_RR2FIX`): `0`・`WS` (今の既定)・`WSh`。ほかの変数は既定のまま。300 秒。

## 診断 `ENOMOTO_MIP_DIAG_CAND3=1` (`diag_cand3.patch`、作業木 /home/user/es_wsh)

出力だけを足し、道筋は変えない。
外側の根の再スタートの判定 (ROOTRESTART2 の cut round・resume check・heur resume check・expected・end) のたびに、3 つの設定ならそれぞれどう決めたかを 1 行に出す。

`CAND3 <tag>: restarts r 0 <b> WS <b> WSh <b>[ DIFF| BLOCKED] (w 0/WS/WSh の木の手間, s 非零/整数列の割合, c 再スタートの手間)`

- 判断の式は `rr2_value` と同じ (w × s ≥ c)。
- 判断が分かれた所で `rstprev` が通さないときは BLOCKED と書く。そのときは 3 つとも再スタートしないので、道筋に差は出ない。
- 最初の根の発見法の時刻 (`RR2_HEUR`) は、診断がついていれば腕によらず記録する。読むのは WSh の腕と診断だけ。
- 3 つの道筋は、最初に判断が分かれる所までは同じ。そのため、どれか 1 つの腕で走らせて DIFF が出なければ、(1T なら) 3 腕とも同じ道筋になる。

道筋が変わらないことの確かめ (1T・種 1、`res_chk_FKBv.jsonl`):
mik-250-20-75-4・misc07・drayage-25-23・pk1 で、腕 0 と WSh のそれぞれについて、診断の有無でノード数と目的値が同じだった
(5483・1966・679・211344)。

## 問題の選び方

- 腕 0 に診断をつけ、P58 (`p58.json`) を種 1 で 1T (`jobs_sel_t1.json`) と 4T (`jobs_sel_t4.json`) で 1 回ずつ回す。
- どちらかで DIFF が出た問題を選ぶ。4T でだけ働く問題を取りこぼさないよう、4T でも選ぶ。
- 選ばなかった問題は、比を 1 と数える。
