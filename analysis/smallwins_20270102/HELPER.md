# 手伝いの台の手引き (SMALLWINS、2027-01-02)

閉じた「わずかに良い手」の秒を測る仕事の分担。計測だけで、判定・選び・src の変更はしない。台番号 (2・3・4) は HEAD5 が決める。1 は SMALLWINS の台。
何を測っているかは `README.md` の 2・4 節。質問・異常は SMALLWINS (session_01HrNYnHcsMoD37f5CtTYtNS) へ send_message で。

## 0. 決まり

- `CLAUDE.md` と `../reform_20261229/README.md` の「共通の決まり」を読む。返答・記録・コミット文は日本語。成果物にモデル名を書かない。native-milp のコードは読まない。
- push は `bash scripts/push_checked.sh ccr-1beed81b-ex0uhq` だけ (`bash` を付ける。実行の許可ビットがない)。main・ほかのブランチ・PR・rebase・force push は禁止。
- **計測中の台では、ビルド・cargo test・push・ほかの計算・重い検索 (grep -r、git log -S など) をしない。** 計測は 1 本ずつ直列。push は計測の区切りでだけ行う。
- drop_caches と `ENOMOTO_MIP_DYNCOUNT=1` は禁止。止めてよいのは自分が始めたプロセスだけ (PID で)。許可で止められたら回り道をせず報告する。
- `sets.json` の `hold60` (判定用の 60 問) は走らせない。下の命令には入っていない。

## 1. 用意 (1 回だけ。計測の前に)

```bash
cd /home/user/enomoto_solver && git fetch origin ccr-1beed81b-ex0uhq && git merge --no-edit FETCH_HEAD
pip install -q highspy==1.16.1 numpy scipy
# 計測の版は 10c5337c4 に固定する。リポジトリの先端の src は動くので、計測には使わない
git worktree add --detach /home/user/wt0 10c5337c4
(cd /home/user/wt0 && cargo build --release 2>&1 | tail -2)
SO=_core$(python3 -c "import sysconfig; print(sysconfig.get_config_var('EXT_SUFFIX'))")
cp -r /home/user/wt0/python /home/user/v0_python && cp /home/user/wt0/target/release/lib_core.so /home/user/v0_python/enomoto_solver/$SO
git -C /home/user/wt0 rev-parse HEAD | tee /home/user/v0_python/COMMIT        # 10c5337c45656805354c0126050a5ced9ae2b6b2
# 問題 (自分の分だけ。N は台番号)
cd analysis/smallwins_20270102 && python3 fetch.py N
python3 setup_check.py /home/user/v0_python
```

- **版の確かめは `setup_check.py` の `CHECK OK` で行う。** `.so` の sha256 はビルドの場所で変わるので、一致を求めない (1 台目は `4650e11c1fc71b8b…`、`pip install -e .` で組んだもの)。
  `setup_check.py` は 8 組を解いて、節の数・目的値・下界が 1 台目の記録と同じかを見る (2 分ほど)。この手順は 1 台目でも `/home/user/wt0` で通して、CHECK OK を確かめた (ビルドは 5 分半)。
- `CHECK NG` のときは計測を始めず、`lscpu | grep 'Model name'` と出力を SMALLWINS へ送る。CPU の命令 (AVX-512 など) の違いでも数字がずれうる。
- 並べ替えた問題は、計測の命令が初めに `/home/user/mps_perm/` に自分で作る。

## 2. 段 3b (1T・300 秒。すぐ始めてよい。1 台あたりの見込みは 3 節の表)

```bash
mkdir -p /home/user/sw_live && cd /home/user/enomoto_solver/analysis/smallwins_20270102
python3 ab.py run /home/user/v0_python /home/user/sw_live/s3b.jsonl 300 1 jobs3b_mN.json 105
```

- 最後の数字 105 は、新しい走を始めるのをやめるまでの分。裏の命令の 2 時間の上限に掛からないための値。裏で流し、終わりの知らせを待つ。
- 終わりの行が `STOP (時間)` か、`RUNDONE` でも `jobs3b_mN.json` の走の数に足りなければ、push してから**同じ命令をもう一度**。済んだ走は飛ばし、途中で切れた組は同じ順の続きから回る。
- 途中で落ちたときも同じ命令で続けられる。`s3b.jsonl` の最後の行が JSON として壊れていたら、その行だけ消す。

## 3. 段 4 (1T と 4T、300 秒。**SMALLWINS が「段 4 を始めてよい」と知らせてから**)

段 3b の結果で手が減ると組が変わるので、先に回さない。知らせが来たら fetch・merge して、

```bash
python3 ab.py run /home/user/v0_python /home/user/sw_live/s4_t1.jsonl 300 1 jobs4_mN_t1.json 105   # 終わるまで繰り返す
python3 ab.py run /home/user/v0_python /home/user/sw_live/s4_t4.jsonl 300 4 jobs4_mN_t4.json 105   # 1T が全部済んでから
```

割り振りと見込みの時間 (`split.py` の出力。4T の見込みは rel240g の記録からの推測):

```
段 3b 時間 {1: 2.9, 2: 2.2, 3: 2.2, 4: 2.2} 1 台目に固定 21
段 4 時間 (1T + 4T) {1: 12.2, 2: 12.2, 3: 12.2, 4: 12.2} 1T の走 976 4T の走 2340
  段 4 1T 台 1: 組 32 走 246 見込み 4.5 時間
  段 4 1T 台 2: 組 34 走 268 見込み 6.3 時間
  段 4 1T 台 3: 組 32 走 246 見込み 3.8 時間
  段 4 1T 台 4: 組 32 走 216 見込み 5.0 時間
  段 4 4T 台 1: 組 32 走 576 見込み 7.7 時間
  段 4 4T 台 2: 組 34 走 612 見込み 5.9 時間
  段 4 4T 台 3: 組 32 走 576 見込み 8.3 時間
  段 4 4T 台 4: 組 32 走 576 見込み 7.2 時間
台 1 3b: app1-1 beasleyC3 beavma cbs-cta dcmulti khb05250 mas74 mas76 mc11 mushroom-best neos-3046615-murg neos-911970 ns1208400 ns1830653 nu25-pr12 p200x1188c roll3000 sp150x300d swath1 timtab1 traininstance6 
     4: app1-1 binkar10_1 blend2 drayage-25-23 gmu-35-40 mc11 neos-3046615-murg neos-3083819-nubu neos-4738912-atrato neos-631710 noswot ns1208400 physiciansched6-2 rocI-4-11 sp150x300d uccase12
台 2 3b: 30n20b8 blend2 eil33-2 exp-1-500-5-5 fhnw-binpack4-4 gmu-35-40 h80x6320d mzzv42z neos-1456979 neos-860300 neos-957323 noswot pk1 rout 
     4: 30n20b8 beasleyC3 beavma cbs-cta dcmulti eil33-2 fiball fiber glass4 mas74 mik-250-20-75-4 n5-3 neos-1445765 neos-957323 ns1830653 nursesched-sprint02 timtab1
台 3 3b: binkar10_1 bnatt400 fiball fiber glass4 mik-250-20-75-4 misc07 n5-3 neos-5195221-niemur neos17 neos5 nursesched-sprint02 qnet1 rocI-4-11 supportcase7 
     4: fhnw-binpack4-4 h80x6320d irp khb05250 misc07 mzzv11 neos17 nu25-pr12 p200x1188c pg pg5_34 qiu roll3000 rout swath1 traininstance6
台 4 3b: drayage-25-23 flugpl irp mzzv11 neos-1445765 neos-2978193-inde neos-3083819-nubu neos-4738912-atrato neos-631710 neos859080 pg pg5_34 physiciansched6-2 qiu swath3 uccase12 
     4: bnatt400 exp-1-500-5-5 flugpl mas76 mushroom-best mzzv42z neos-1456979 neos-2978193-inde neos-860300 neos-911970 neos5 neos859080 pk1 qnet1 supportcase7 swath3
```

## 4. 結果の置き場と push (区切りごと、2 時間以内)

生きた結果はリポジトリの外の `/home/user/sw_live/` に置き、区切りで写しを入れる。

```bash
cd /home/user/enomoto_solver && for s in s3b s4_t1 s4_t4; do [ -f /home/user/sw_live/$s.jsonl ] && cp /home/user/sw_live/$s.jsonl analysis/smallwins_20270102/res_${s}_mN.jsonl; done
git add analysis/smallwins_20270102/res_*_mN.jsonl && git commit -m "SMALLWINS の手伝い (台 N): <段> の途中の結果 <走の数>"   # 末尾の 2 行は自分の決まりに従う
bash scripts/push_checked.sh ccr-1beed81b-ex0uhq
```

- 1 つのファイルには 1 台だけが書く (名前に台番号)。ほかの台のファイルや README は触らない。
- 段ごとに終わったら、走の数と、`status` が `optimal`・`time_limit`・`infeasible` 以外の行 (`crash`・`hang`)、`python3 ab.py sum <結果.jsonl> 300` が出す「最適値と違う」を SMALLWINS へ送る。秒の良し悪しの判定は送らなくてよい。
