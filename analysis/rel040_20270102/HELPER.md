# r60 の手伝いの手順 (手伝い 1・2。計測だけ、src は変えない)

r60 を半分ずつ (`r60_h1.txt`・`r60_h2.txt`、30 問ずつ、過去の秒で割り振り、1 台およそ 8 時間)、A (0.3.11、`8aef13d8ba`) と B3 (`picks_B3.txt` の版 = 公開の候補。中身 `caaf62bfcdd9`) で測る。4T・1T、上限 300 秒、種 1、並べ替えなし、環境変数なし。
同じ問題の 2 つの版は同じ台で続けて直列に回し、先に回す方を交互に替える (`tools/run.py`)。

**3 つの段で進める。** (あ) 用意 A = 今すぐ。(い) 用意 B = REL040 の「B3 が決まった」の後。(う) 計測 = REL040 の「突き合わせが通った」の後。

1. 台: 4 コア・15GB 以上で、ほかの仕事がないこと。`nproc`・`free -g`・`lscpu | grep "Model name"` を報告に書く。
2. 枝 `ccr-1beed81b-ex0uhq` を最新にする (段ごとに毎回)。`analysis/reform_20261229/README.md` の「共通の決まり」と `CLAUDE.md` を読む。
3. (あ) `nohup setsid bash analysis/rel040_20270102/tools/helper.sh prepA <1|2> > /home/user/prepA.log 2>&1 &`。A のビルドと 30 問の取り寄せ。最後に「用意 A 済み」。失敗したら回り道をせず REL040 へログを送る。
   (い) 同じ形で `prepB` (`/home/user/prepB.log`)。`B3: 中身 ……` のハッシュが REL040 の連絡の値と同じこと (違えば始めずに知らせる)。2 行の JSON の `so` が互いに違うこと。最後に「用意 B 済み」。
4. (う) 計測: `nohup setsid bash analysis/rel040_20270102/tools/helper.sh run <1|2> > /dev/null 2>&1 &`。105 分ごとに切れ目で止まり、`runs_h<番号>.jsonl` を push して自分で続ける。
5. 計測中はこの台でビルド・cargo test・手での push・重い処理をしない。drop_caches は禁止。止めてよいのは自分が始めたプロセスだけ。`touch /home/user/rel040/STOP` で切れ目に止まり、もう一度 4 を打てば続きから回る。
6. 進みは `/home/user/rel040/run.log` と `wc -l /home/user/rel040/runs.jsonl` (全部で 120 走)。`終わり rc=0` で済み。
7. 途中で `python3 analysis/rel040_20270102/tools/tab.py r60` の最後の「答えの誤り・異常終了」が 0 でなければ、すぐ REL040 と HEAD5 へ知らせる。速さの判定は REL040 が 2 台を合わせてする (途中の値で判定しない)。
