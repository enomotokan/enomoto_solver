# DLSTRICT と成分分解の後退の直し・期限の際の解 (2026-12-02、親 HEAD5 の依頼)

## 1. 後退と直し (9b093a6aa)

- **後退:** ae0653ea5 で既定 1 になった `ENOMOTO_MIP_DLSTRICT` の `e` (LP の入口で期限を過ぎていれば打ち切る) のせいで、
  lectsched-5-obj・academictimetablesmall の 4T・60 秒が解なしで終わっていた (analysis/cpsat_20261202 の 6 節で見つけた)。
- **原因:**
  - lectsched-5-obj は成分分解 (COMPSPLIT) で分かれ、解く成分は 2 つ。
  - 成分の持ち時間は大きさの比の持ち分なので、小さい成分には 0 秒近くしか回らない。その成分は前処理だけで持ち時間を過ぎ、`e` が根の LP の入口ですぐ打ち切って、解なしで終わる。
  - 大きい成分が残りの時間 (54 秒) をほぼ使うので、時間切れの成分を解き直す段にも時間が残らず、全体の解がなくなる。
  - 以前は、小さい LP なら持ち時間を少し越えても解けていた。
- **直し:** src/mip/compsplit.rs の `dl_override`。
  - 成分の求解の中 (`IN_CHILD`) では、DLSTRICT の 4 つの部品 (`e`・`p`・`w`・`f`) が見る期限を、外側の求解の期限にする。
  - 外側の期限は `try_solve` の始めの時刻 + 残りの時間 (呼び出し側の期限があれば早い方)。
  - 成分の持ち時間は配分の目安で、時間制限そのものではない。外側の期限は厳密に守る。新しい閾値はない。
  - 成分の中の木の従のスレッドは、この印を持たないので成分の持ち時間を見る (根は成分の求解のスレッドで解く)。
- **確かめ (run.py → res.jsonl、run_fix.out・run_dl0.out):**
  - 成分分解を通る 12 問を 1T/4T・種 1・60 秒で解いた。直した既定でも `DLSTRICT=0` (前の形) でも、全部解あり。
  - 時間の越えは 0.01〜0.13 秒で、2 つの形に差はない。
  - lectsched-5-obj の 4T は 29・29・36、academictimetablesmall の 4T は 3289 × 3 (直す前は解なし)。
  - cargo test 433 通過、fuzz (release019 の 7 組) 誤答 0、check_default 全部一致。
    - 途中で markshare_4_0 が違ったのは、取り込んだ 316bca60b (FJ_OBJSIGN の既定化) のため。基準の書き直しの後は一致。

## 2. 影響を受ける問題の見分け (which.py → which.jsonl)

- 直しが効くのは成分分解の成分の求解の中だけ。なので影響を受けうるのは「前処理の後に COMPSPLIT で 2 つ以上の成分に分かれる問題」。
- 240 問 (combo2 の problems.json の all) を `ENOMOTO_MIP_COMPSPLIT=d` で前処理まで回し、`COMPSPLIT:` の行が出るかを見た。
  - 1 スレッドで 3 本並べて回した。academictimetablesmall だけ 4T。
  - 分かれるかは前処理の後の問題で決まる。
- **分かれる問題 (12 問):**

| 問題 | 成分 | 写し | 解く成分 |
|---|---:|---:|---:|
| academictimetablesmall | 5 | 3 | 2 |
| lectsched-5-obj | 8 | 6 | 2 |
| mzzv42z | 2 | 0 | 2 |
| n5-3 | 6 | 1 | 5 |
| icir97_tension | 3 | 0 | 3 |
| neos-5052403-cygnet | 6 | 0 | 6 |
| physiciansched6-2 | 14 | 9 | 5 |
| seymour | 2 | 0 | 2 |
| physiciansched3-3 | 8 | 5 | 3 |
| supportcase33 | 7 | 0 | 7 |
| seymour1 | 2 | 0 | 2 |
| supportcase12 | 318 | 0 | 318 |

- supportcase19 は前処理が 300 秒で終わらず、分かれるかは不明。
- 一覧は rel240 の取りまとめ役 (GGo5) に送った。

## 3. neos-1171737 の期限の際の解 (直さない、仕様の範囲)

- **現象:** 4T・60 秒で、暫定解の履歴 (`MIP-INC`) の最良 (−192) より悪い解 (−190) が返る回がある (4 回中 1 回。logs/neos-1171737_4t_run1.txt.gz)。
- **流れ:**
  1. −192 の解は従のスレッドの ALNS-CP が 59.59 秒に見つけ、主に届いて暫定解になった (受け渡しは漏れていない)。
  2. その解の連続部分を決める「整数を固定した LP」は、期限で打ち切られた (`fixed-integer LP: TimeLimit (417 iters)`)。そのため解の値は確かでない。
  3. 終わりの研磨 (`POLISH_WARM`) は、値が確かでない解について、見積りを足した値が確かめた解 (−190、`warm_verified`) より悪くなりうるなら、確かめた解を返す (src/mip/solver.rs の `WarmPolish::NotSolved` の枝)。
     ログでは `uncertain at the end 1 (returned the verified solution 1 …)`。
- **結論:** 解の受け渡しの誤りではない。値の確かな解を返すための既定の決まりが、期限の直前に見つかった解に働いた。DLSTRICT とも関係しない (その分岐は期限の扱いを変えない)。
  - 期限を越えて LP を解けば −192 を確かめられるが、「時間制限を厳密に守る」と引き換えになるので直さない。
  - `MIP-INC` の履歴は確かめる前の値を出すので、この回だけ返る値と食い違う (analysis/cpsat_20261202 の summ.py の判定で外れる組になる)。
