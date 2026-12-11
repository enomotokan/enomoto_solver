# primal4t: 4T で解探しの弱い問題を今の既定で測り直し、0.2.1 からの退行の原因を調べる (2026-12-10)

親 (HEAD5) の依頼 (利用者の承認済み)。取りまとめ: FnawU。

背景: rel240c (analysis/rel240c_20261204、版 3ebfad861、600 秒、種 1) の 4T で、解なし、または最適値から 10% 以上離れた問題があり、
一部は PyPI 0.2.1 の 4T より悪い。利用者は多スレッドで動かす前提。

## 1. 版と設定

- **BUILD = 7e562b37e** (全分担で同じ。run.py が src・python・Cargo.*・pyproject.toml の差を確かめ、違えば止まる)。
  依頼では FcsJ の根の一括の既定化 (PRELCG・ROOTLCG・RR2・ROOTLPP=twx) が push 済みならその先端を使うことになっていたが、
  2026-12-10 23:40 UTC の時点では push されていない (src で PRELCG・ROOTLCG・ROOTLPP はどれも `env_str!` の既定オフ) ので、
  その時点の先端 7e562b37e で始めた。rel240c の版 (3ebfad861) の後に入った既定化 (LCGTHREAD の w など、docs/improvement_history.md) を含む。

| 名前 | 中身 |
|---|---|
| `v021_t4` | PyPI の enomoto-solver 0.2.1 の既定、4 スレッド (`<repo>/.v021env`、wheel は枝 wheels-v021 のもの。PyPI からは入れない) |
| `def_t4` | BUILD の既定、4 スレッド |

- 600 秒、種 1〜3 (`ENOMOTO_T_MIP_SEED`)。
- 記録: 行の result (status・objective・time など)、def の暫定解の履歴 result.trace ([[秒, 値], ...]、`ENOMOTO_MIP_TRACE_INC`。
  最初の解の時刻・目的値は trace の最初、最終の目的値は objective)。0.2.1 にはこの診断がないので、v021 は最終の値だけ。
- 解を出した部品: 本計測では取らない。`ENOMOTO_MIP_LOG` の `MIP: new incumbent … [部品]` で分かるが、ログの有無で分かれる箇所
  (fold.rs など) があり道筋が変わりうるので、rel240c とそろえた本計測には付けない。段 2 で候補の問題だけログ付きで別に回す。

## 2. 問題 (46 問、problems.json)

- 解なし 19 (`nosol`): rel240c の def_t4 で解なし。
- 10% 以上 23 (`far10`): 最適値 (solu.json) から 10% 以上離れた。
- 0.2.1 より少し悪い 4 (`worse021`)。

## 3. 分担と手順

`plan.py 5` → `shards.json` (276 回、見積り各 9〜9.8 時間): 問題ごとに分け、同じ問題の 6 回 (種 3 × 腕 2) は同じ分担で続けて回す
(同じ (問題, 種) の 2 腕は続けて、腕の順は交互)。

| 分担 | 台 |
|---|---|
| 0 | FnawU |
| 1 | GZRx |
| 2 | GcYE |
| 3 | FMjE |
| 4 | FKBv |

各台 (分担 K) の手順 (rel240c の README 2 節と同じ形。版だけ違う):
```bash
# 1. ほかの計測が動いていないこと (ps aux | grep run.py) を確かめる
# 2. 作業木 (worktree) を作り、BUILD のソースにする
cd /home/user/enomoto_solver && git fetch origin ccr-1beed81b-ex0uhq
git worktree add --detach /home/user/es_primal4t FETCH_HEAD    # (rel240c の作業木 /home/user/es_rel240c を使い回してもよい: cd して git checkout -f --detach FETCH_HEAD)
cd /home/user/es_primal4t
git checkout 7e562b37e -- src python Cargo.toml Cargo.lock pyproject.toml
git diff --stat 7e562b37e -- src python Cargo.toml Cargo.lock pyproject.toml   # 空であること
ln -s /home/user/enomoto_solver/.miplib_cache .miplib_cache     # (なければ自動で取る)
# 3. ビルドと確かめ
pip install -e .
python analysis/protoscreen_20261124/check_default.py          # 「全部一致」
# 4. PyPI 0.2.1 の venv (.v021env)。rel240c の作業木を使い回すなら既にある。なければ rel240c の README 2 節の 4 (wheel は枝 wheels-v021、
#    sha256 50372d9388e7f685252dad0057679f9136161410e9c8d7464d4b1f2513751d3f、PyPI からは入れない)
# 5. 計測 (2 時間の上限で止まったら同じコマンドで回し直す。setsid・nohup は使わない)
timeout 6900 python analysis/primal4t_20261211/run.py K        # → analysis/primal4t_20261211/res_sK.jsonl (作業木の中)
python analysis/primal4t_20261211/prog.py                      # 進み
```
- 計測の途中でビルドし直さない。作業木の src・python を変える取り込みもしない。ソルバーは同時に 1 つ。
- 結果の取り込み: 本体のチェックアウトに写して `git add -f` で commit し、`bash scripts/push_checked.sh ccr-1beed81b-ex0uhq` で push する
  (cargo test が走ることがあるので、計測の回の合間 (2 時間の上限で止まった後、回し直す前) に行う)。
- 台の再起動で機械が変わることがある (行の cpu 欄)。同じ (問題, 種) の 2 腕が 2 台に分かれたら、その組を `--retake=印` で取り直す。

## 4. 結果 (段 1、276 回、5 台。分担 0 FnawU・1 GZRx・2 GcYE・3 FMjE・4 FKBv)

- 集計: `python analysis/primal4t_20261211/summ.py` (全行 → `summ_out.txt`)。「悪い」は 3 種のうち負けが勝ちより多く、負けが 2 以上。
- crash: rail02 の 0.2.1 ×3 (OOM、2 回目も -9 で確定)・savsched1 の今の既定 ×3 (約 13.6 GB で OOM、確定)。kasavu の 0.2.1 の種 1・3 は 900 秒で殺した。
- 組ごとの解あり: nosol (19 問 × 3) 0.2.1 10・今 22 / far10 (23 問 × 3) 67・66 / worse021 (4 問 × 3) 12・12。
- 0.2.1 より悪い 16 問: peg-solitaire-a3・square47・kumeu・brazil3・puriri・neos-848589・irish-electricity・roi5alpha10n8・toguru・momentum1・
  savsched1・ns1760995・kakapo・nexp-150-20-8-5・turia・nattai。良い 15 問: physiciansched3-3・gfd-schedulen180 (今は約 115 秒で最適)・rail01・
  cryptanalysis・ns1644855・satellites2-40・nursesched・square41・supportcase10・mad・waihi・comp21-2idx・s100・kasavu・dws008-01。
- 2 勝 1 敗・1 勝 2 敗の問題は揺れの中とみる (brazil3 は 0.2.1 自身が段 1 の種 3 で 24 (最適)、段 2 のログつきの同じ種で 159)。
- primalset の物差し (`python analysis/primalset_20261211/summ.py res_s*.jsonl res_retake_sc19.jsonl --base v021_t4` → `primalset_out.txt`):

  | 腕 | 組 | 解あり | 最初の解 SGM | PI 平均 | 最終の主ギャップ平均 |
  |---|---:|---:|---:|---:|---:|
  | 今の既定 (def_t4) | 138 | 100 | 55.3 秒 | 0.8119 | 0.5071 |
  | 0.2.1 (v021_t4) | 138 | 89 | 75.4 秒 | (取れない) | 0.5730 |

  0.2.1 は暫定解の時刻の列 (trace) を出さないので PI は 1 と数えられ、比べられない。最初の解と最終の主ギャップは今の既定が良い。

- はっきりした退行 (3 種とも、または差が揺れより大きい):

  | 問題 | 0.2.1 (4T) | 今の既定 (4T) |
  |---|---|---|
  | square47 | 3 種とも 16 (最適)、約 375 秒 | 解なし、ノード 0、下界 −inf |
  | peg-solitaire-a3 | 種 1・2 で最適 | 解なし |
  | puriri | 3 種とも 81380 | 91315 / 150960 / 140955 |
  | savsched1 | 約 30000 | OOM |
  | brazil3 | 28 / 33 / 24 (最適) | 79 / 33 / 76 |
  | nexp-150-20-8-5 | 241 / 232 / 233 | 242 / 259 / 267 |

## 5. 段 2: 退行の原因 (ログつきの 1 回ずつ、`s2/logrun.py`。ログは `s2/logs/`、GZRx の 6 本と要約 `s2/logs/s2b_gzrx.out` を含む)

`MIP: new incumbent … [部品]` の行で、どの部品が解を出したかを並べた。

### 5.1 square47: 根の LP が終わらない (既知、reg4t_20261202 §6–8 と同じ)
- 0.2.1: 根の LP 8640 反復・199 秒 → 根のヒューリスティクスの trivial (30、361 秒)・clique (16、419 秒)。
- 今: `memory guard: copies not made: worker 1, FJ 1, race 1 (limit 14.34 GB)`、`LCGTHREAD: no memory for the LCG thread's copy`。
  根の LP は同時実行の写しなしの 1 つの解き方で 28702 反復・538 秒でも終わらず、根のヒューリスティクスに入らない。
- 12-04 に「記録に残すだけ」と決まった件 (MEMGUARD の写しの見積り) がそのまま残っている。新しい原因ではない。

### 5.2 savsched1: LCG スレッドがメモリを持ち続けて OOM (新しい退行、rel240c の 3ebfad861 の後)
- GZRx のログ (種 1): 今の既定は 320 秒で Local-MIP から 3696.1 (0.2.1 の 31054 よりずっと良い) を出すが、根のカットの周の途中 533 秒で OOM。
- `s2/memrun.sh` で RSS を 5 秒ごとに取った (この台、種 1、600 秒、`s2/mem/`):

  | 腕 | RSS の山 | 推移 | 600 秒の値 |
  |---|---:|---|---:|
  | 今の既定 (LCGTHREAD=efizow) | 12.7 GB | 根の LP の間 4.4 GB → 420 秒ごろから約 40 MB/秒で増え続ける | 3712 |
  | LCGTHREAD=0 (LCG スレッドなし) | 4.4 GB | 平ら (後半 2.7〜2.9 GB) | 3702.1 (545 秒に 3465.8 を見つけたが返していない、§7) |
  | LCGTHREAD=efizo (12-10 の前の形) | 10.8 GB | 同じく増え続ける | 3724.4 |

- 増えるのは LCG スレッド (12-06 に既定化、analysis/lcgthread_20261206) があるときだけ。12-10 の `w` の既定化は元ではない。
  rel240c の 3ebfad861 (12-04) には LCG スレッドがなく 3.8 GB だった。この台は 600 秒の内に 13.6 GB に届かなかったが、
  段 1 の 2 台 (GZRx・FKBv) では 533 秒前後で OOM。
- LCG スレッドを切ると、解の質は落ちず (返した値 3702.1、見つけた値 3465.8) メモリは平ら。LCG スレッドが何を溜めているか (節・含意の表など) はまだ見ていない。

### 5.3 puriri・momentum1・nexp: 根の locks が当たらなくなった (サブ MIP の解き方の後退ではない)
- puriri (種 2): 0.2.1 は根の locks から 81380 (156 秒)。今は locks の固定率 0.83 でサブ MIP が実行不能 (0.5 秒)。
  deep_puriri_20261203 の見立てと同じ。今は木と ALNS-CP で 111330 まで出す。
- momentum1 (種 3): 0.2.1 は locks のサブ MIP (固定率 0.67、自由 1874 列) が 500 ノードの内に 224677 を出す (64 秒) → 木の ALNS-CP で 147644。
  今は固定率 0.66・自由 1890 列のサブ MIP が 500 ノードで解なし → 木の ALNS-CP が 424 秒からで 166885。
- nexp (種 3): 0.2.1 は locks のサブ MIP (固定率 0.65、自由 7765 列) が 102 ノードで 417 → twoopt で 340、続いて解発見スレッドが 255 → RINS 248
  → 木で 232。今は **同じ固定率・同じ自由 7765 列** のサブ MIP が 500 ノードで解なし、RINS 313 → 木で 251。
  解発見スレッドは暫定解が FJ のものだけのとき起こす (`fj_poor`) が、今は 3.6 秒に木の丸めが 384 を出していて起きない。
- 書き出したサブ問題 (`ENOMOTO_MIP_SUBMIP_DUMP`、nexp の locks は自由整数 5720 列) を単独の MIP として 1 スレッド・120 秒で解くと
  (`s2/subsolve.sh` → `s2/mem/subsolve.out`)、0.2.1 も今も 0.3〜0.4 秒で最初の解を出す。目的 ≤ 383 の行を足しても同じ (`s2/mem/subcut.out`)。
- **段 2 の続き (HEAD5 の依頼、二分探索の前の確かめ): サブ MIP の解き方の後退はない。** 診断の印 `ENOMOTO_MIP_DEBUG_AS_SUBMIP=1`
  (0.2.1 にもある。根のサブ MIP と同じ形で解く) と `ENOMOTO_MIP_NODE_LIMIT=500`・`ENOMOTO_MIP_CUTOFF` で、同じサブ問題を両方の版で解いた
  (1 スレッド、種 1〜3、`s2/mem/assub.out`・`s2/mem/m1v.out`):

  | サブ問題 | 打ち切り | 0.2.1 | 今 |
  |---|---|---|---|
  | nexp の locks (今の版の書き出し) | 383.0004 (今の版の実際の値) | 3 種とも 250 ノードで解なし | 3 種とも 250 ノードで解なし (下界も同じ) |
  | 同上 | 427.5 (0.2.1 の実際の値に近い) | 403 / 399 / 399 | 403 / 399 / 399 |
  | momentum1 の locks (今の版の書き出し、自由整数 415) | 533875.1 | 解なし | 解なし |
  | momentum1 の locks (**0.2.1 の書き出し**、自由整数 399) | 533875.1 | 250 ノードで解なし | 46 ノードで 211827 |

  - nexp: 両方の版がサブ問題で同じ動き。違いは打ち切り値だけ。今の版は 3.6 秒に木の丸めで 384 を持っているので、locks は 383 より良い解を
    求められて出せない。0.2.1 は 428 (Local-MIP) しか持っていなかったので 417 が通り、twoopt 340 → 解発見スレッド 255 (暫定解が FJ 側だけの
    ときに起きる。今は木の丸めの解があるので起きない) とつながった。早く良い解を持ったことで、後の連鎖が起きなくなった道の違い。
  - momentum1: 0.2.1 のサブ問題は今の版でも解ける (むしろ良い)。今の版の前処理の後の問題 (行 10081、0.2.1 は 10919) から作る locks の
    サブ問題が解を持たないだけ。puriri と同じく「locks が当たるかは前処理の後の問題の小さな違いで入れ替わる」(deep_puriri_20261203 §3.1)。
  - (今の版の momentum1 の書き出しのうち 2 本は前処理で実行不能になる。境界 1e-9 の列などで、書き出しの精度の問題の見込み。比べには使っていない。)
- → nexp・momentum1 に、二分探索で探せる 1 つのコミットの後退はない。直しは作らない。

### 5.4 peg-solitaire-a3・brazil3・揺れの範囲の問題
- peg (種 2): 0.2.1 は木 (別スレッド) がノード 1837 (313 秒) で最適 1 を見つけて終わる。今は 12617 ノードで解なし。根の下界は同じ 1 で、
  実行可能解を探すだけの問題。今の既定は 3 種とも解なし (0.2.1 は 2 種)、木の探索の運の差を越えて悪いが、部品の差は見えない。
- brazil3: 0.2.1 自身が種 3 で 24 (段 1) と 159 (段 2) に分かれる。今の既定は段 2 の種 3 で 47 (段 1 は 76)。揺れが大きく、原因の部品は言えない。
- ns1760995 (GZRx、種 2): 0.2.1 は木の ALNS-CP rins が 247 秒・ノード 201 で −425.4。今は根の LP 29.5 秒・ノード 4 で −253.6 のまま。
  木に入るのが遅く、ALNS-CP まで届かない。kakapo (種 1) は段 2 では今の既定が良い (5220 対 5625)。momentum1・kakapo は rel240c の種 1 では
  今の既定が良かった。

### 5.5 まとめと直しの案 (既定は変えない。利用者の判断)
1. savsched1 の OOM: LCG スレッドのメモリ。案 = LCG スレッドの持ち物に MEMGUARD の勘定 (上限に近づいたら溜めるのをやめる・捨てる) を足す。
2. nexp・momentum1: サブ MIP の解き方は後退していない (§5.3 の表)。nexp は早く良い解を持ったため locks の打ち切りが厳しくなった道の違い、
   momentum1 は前処理の後の問題の違いで locks の当たりが入れ替わったもの。直しは作らない (記録だけ)。
3. square47 は MEMGUARD の既知の件 (12-04 に記録だけと決定)。
4. peg・brazil3・ns1760995 は木の探索の運・揺れの寄与が大きく、部品の後退とは言い切れない。

## 6. 試作 `ENOMOTO_MIP_FINDGATE` (HEAD5 の依頼、既定は空 = 切。コミット 56e7329c5)
依頼: (1) 解発見スレッドを起こす条件を、暫定解の出どころ (FJ・Local-MIP だけか) ではなく停滞や手間で決める (決め打ちのしきい値なし)。
(2) locks のサブ MIP が打ち切り値で解なしになるとき、打ち切りを緩めた解を twoopt などの種に使えるか。

- 文字 `a`: 出どころ・ギャップの門なしで、根で暫定解があれば解発見スレッドを起こす (外側の根のみ、サブ MIP では働かない)。
- 文字 `s`: 根の最初の LP の時点の暫定解の値 (`findgate_z0`) から良くなっていないときだけ起こす (停滞。しきい値なし)。
- 文字 `l`: 根の並列の locks のサブ MIP を打ち切り値なし (外の境界の受け取りもなし) で解き、返った解が暫定解より悪ければ
  oneopt → twoopt → oneopt で磨き、暫定解より良くなったときだけ受け取る。
- 既定の道筋: `check_default.py` 6 問すべて一致 (この試作の上で、印なし)。

### 6.1 FnawU の台で 3 問 (4T・種 1・600 秒、`s2/logrun.py`、ログは scratchpad のみ)

| 問題 | 既定 | a | s | l |
|---|---:|---:|---:|---:|
| nexp-150-20-8-5 | 249 | 249 | 241 | 248 |
| momentum1 | 166863 | 237601 | 527426 (§7: 154068 を見つけたが返していない) | 128392 |
| neos-3216931-puriri | 130975 | 131145 | 131285 | 131035 |

門が開いたか・何が起きたか:
- nexp: 既定でも Local-MIP の解だけなので解発見スレッドは起きる (51 秒に 256)。`a` は 5.6 秒に木が 290 を出した後に開いたが、
  解発見スレッドは解なし (0.4 秒で終わる)。`s` は再スタートの後の根で開いた (再スタートの根で `findgate_z0` を置き直すので、
  再スタートの直後は必ず「良くなっていない」になる。停滞の判定としては欠陥)。`l` は locks が打ち切りなしで 1791 を返し、
  磨いて 586 (暫定解 307 より悪く、使わず)。
- momentum1: `a`・`s` とも門は開かず (見立て: 暫定解が 170 秒の vbounds まで無く、解発見スレッドを起こす所を過ぎている。確かめていない)。
  `l` でも locks は打ち切りなしで 145 秒・20 ノードで解なし (打ち切り値のせいではない)。腕の差 (128392〜527426) は 4T の揺れと §7。
- puriri: `a` は 161 秒に開いたが解発見スレッドは解なし。`s` は開かず。`l` は locks の固定で問題が実行不能 (0.04 秒、打ち切り値に関係なし。§5.3 と同じ)、門は働く場面がない。
  (この 1 本は 16:12〜16:15 の約 3 分、同じ台で cargo のビルドが重なった。値は他の腕と同じ幅)

まとめ: 見込みは薄い。(1) 門を広げても、この 3 問では解発見スレッドそのものが解を出さない (nexp の 256 は既定でも出る)。
(2) 打ち切りなしの locks は、解なし (momentum1) か、磨いても暫定解に届かない質の悪い解 (nexp 1791 → 586) を返す。
腕の差は 4T の道筋の揺れの範囲 (momentum1 は 1 種で 1.3 倍の幅)。56 問の台は勧めない。

### 6.2 EwwjY の腕 4 (壊して直すループ、analysis/blocklns_20261211 の `ENOMOTO_MIP_BLOCKLNS`) と重なる所
- `l` の「質の悪い locks の解を種にして直す」は、BLOCKLNS の違反の段 (暫定解なしから行の塊ごとに固定して直す) と役が同じ。
  BLOCKLNS は違反を減らす向きに塊を選び、ALNS-CP の Adaptive で腕を選ぶので、oneopt・twoopt だけの `l` より一般的。
- `a`・`s` の「停滞したら主解の探索に手を回す」は、BLOCKLNS の改善の段 (暫定解のまわりで壊して直す) を起こす条件と同じ問い。
  停滞の判定 (根の LP からの改善の有無) は、再スタートで基準を置き直さない形にしないと誤って開く (6.1 の nexp `s`)。
- 両方を試すなら BLOCKLNS の側に寄せ、FINDGATE は取り下げてよい。

## 7. 締め切りの直後に届いた良い解を、終わりの研磨で捨てて古い解を返す (既定の道筋、別件の見つけ)
- momentum1 (`FINDGATE=s`、4T): 木のスレッドを止めた後 (589.24 秒) 主が受け箱から ALNS-CP の解を受け取り 154068 まで下げたが、
  返した値は 527426。終わりの研磨 (`POLISH_WARM`) で「値の確かでない解」(印 Unknown) になり、期限を過ぎていたので
  研磨の LP を解かず (`ENOMOTO_MIP_OVERRUN240=p`・`ENOMOTO_MIP_OVERRUN_DL=1u` の既定で期限つき → NotSolved、0.000 秒)、
  確かめ済みの解 (`warm_verified`) 527426 に戻した (solver.rs の `finish` の WarmPolish::NotSolved の枝)。
  ログ: `POLISH_WARM ... uncertain at the end 1 (returned the verified solution 1, polished without the deadline 1 in 0.000s)`。
- savsched1 (`LCGTHREAD=0`、§5.2): 545 秒に Local-MIP の 3465.8 を受け取ったが、同じ枝で 3702.1 を返した。
- 段 2 のログと 6.1 の 12 本では、この 2 本。どちらも解は「見つけたのに返さない」ので、解の質の比べ (primalset の PI など) を損なう。
- 直しの案 (既定を変えるので利用者の判断): 確かめ済みの解が今の解 (見積りを足した値) より大きく悪いときは、期限を過ぎていても
  研磨の LP を 1 回だけ期限なしで解く (上限の超過はその 1 回分)、または今の解を双対の見積りを足した値で返す。
