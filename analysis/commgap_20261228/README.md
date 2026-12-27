# commgap: 商用ソルバーが短く解き、当方が 600 秒で解けない問題の原因分け (2026-12-28、HEAD5 の依頼、Gkoa)

まず調べだけ (計測なし)。手元の記録と公開の表 (Mittelmann) を突き合わせる。

## 1. 一覧の作り方 (`list.py` → `list.txt`)

- 当方: analysis/rel240f_20261223 の def_t4・def_t1 (版 6e171bfd5、種 1、600 秒、mip_rel_gap = 0)。
- 公開の表: analysis/bench_pos_20261202/raw/modified.*.res (2026-11-20 版、12 スレッド・7200 秒、Ryzen 9 5900X)。秒は表のまま (橋の係数で直さない)。
- 手元の HiGHS・SCIP: analysis/rel240d_20261209 の highs_t4 (HiGHS 1.16.1、4T)・scip_t1 (SCIP 10.0.2、1T)、600 秒、種 1。
- 最適値: analysis/rel240c_20261204/solu.json。
- 条件: 当方 4T が 600 秒で解けず、COPT が表で 120 秒以内に解いた問題。**41 問** (うち Optverse も 600 秒以内が 29 問)。
- 手元の HiGHS 4T が 600 秒で解いたのは 9 問 (brazil3・csched007・k1mushroom・neos-2075418-temuka・neos-3216931-puriri・neos-4763324-toguru・
  nexp-150-20-8-5・s250r10・satellites2-60-fs、FVQq の「HiGHS より遅い問題」と重なるので印だけ)。手元の SCIP 1T が解いたのは k1mushroom だけ。
  **残りの 32 問は手元の HiGHS・SCIP も 600 秒で解けない**。これを主に見る。
- 当方 1T が解いたのは triptim1 だけ (294 秒。4T は暫定解なしで時間切れ)。

## 2. 型 (4T の終わりの記録から)

- 主ずれ = |暫定解 − 最適| / max(1, |最適|)、双ずれ = |最適 − 下界| / max(1, |最適|)、根閉 = (根の下界 − 根の LP の値) / (最適 − 根の LP の値)。
- 型: (a) 解は出ているが下界が動かない (双ずれが大きい)、(b) 解が出ない・悪い (主ずれが双ずれ以上)、(c) 根や LP が重くて木に入れない
  (根の LP が 60 秒を超えるか、ノードが 1 以下)、(d) ノードは回るが多すぎる (両方のずれが小さく、ノードが 2 万を超える)。
  list.py の仮の当てを、数を見て手で直した (graphdraw-domain・neos-5107597-kakapo・traininstance2 はノードが多いが双ずれが 27〜100% なので a、
  proteindesign122trx11p8・neos-4647030-tutaki は両方のずれが 1% 以下だが主ずれの方が大きいので b)。
- 列の意味は list.txt の頭。COPT〜SCPCO は表の秒 (× は 7200 秒で解けず)、hl4・sc1 は手元の 600 秒。

| 型 | 数 | 問題 (太字は手元の HiGHS 4T が解く = FVQq と重なる) |
|---|---|---|
| a 下界が動かない | 15 | co-100 (双 36%)、graphdraw-domain (27%、78 万ノード)、**k1mushroom** (24%、根の LP 23 秒)、map10 (15%)、map16715-04 (151%)、neos-3555904-turama (19%)、neos-4300652-rahue (96%)、**neos-4763324-toguru** (6%)、neos-5107597-kakapo (81%)、neos-5188808-nattai (11%)、neos-5195221-niemur (0.4%)、proteindesign121hz512p9 (2.4%)、**satellites2-60-fs** (53%)、splice1k1 (314%)、traininstance2 (100%、17 万ノード) |
| b 解が出ない・悪い | 13 | 解なし: neos-2746589-doon、neos-3988577-wolgan、peg-solitaire-a3 (下界は最適)、triptim1 (下界は最適、1T は解く)。悪い: academictimetablesmall (主 41 = 4100%、下界は最適)、**brazil3** (408%)、**neos-3216931-puriri** (98%、初解 200 秒)、satellites2-40 (195%)、neos-848589 (24%、7 ノード)、**nexp-150-20-8-5** (11%)、**s250r10** (5.4%、6 ノード)、proteindesign122trx11p8 (0.9%、双 0.8%)、neos-4647030-tutaki (0.01%、双 0.002%) |
| c 根・LP が重い | 7 | **neos-2075418-temuka** (根の LP 305 秒、解なし)、ns1644855 (162 秒、解なし、下界は最適)、ns1760995 (197 秒)、savsched1 (475 秒)、supportcase19 (根の LP が終わらない、解なし)、supportcase42 (261 秒)、neos-4532248-waihi (63 秒、416 ノード、双 88%) |
| d ノードが多すぎる | 6 | blp-ic98 (主 0.8%・双 1.4%、13.5 万ノード)、**csched007** (双 1.1%、23 万)、n3div36 (双 4%、4 万)、radiationm18-12-05 (0.01%、5.5 万)、uccase12 (双 2.3e-6、3.7 万)、uct-subprob (双 4.8%、16 万) |

- 差の許しの注意: 当方の rel240f は mip_rel_gap = 0 で、商用の既定は 1e-4 (COPT の RelGap)。uccase12 (ずれの和 2.3e-6) は 1e-4 なら解けた扱いになる
  (いつ 1e-4 を切ったかは記録にない)。neos-4647030-tutaki (1.2e-4)・radiationm18-12-05 (1.7e-4) は 1e-4 の直前。表の COPT との差のうち 1〜3 問はこれ。
- 暫定解が出ない問題と NESTHS (CENTRALLS が試作中、cmflsp50・doon・irish で効く): 解なしは doon・wolgan・peg-solitaire-a3・triptim1 (4T だけ)・
  temuka・ns1644855・supportcase19 の 7 問。doon は効くと分かっている。peg-solitaire-a3・ns1644855・triptim1 は下界がもう最適なので、解が出れば
  そのまま解ける。temuka・ns1644855・supportcase19 は根の LP が重く、解の前に木に入れないので、NESTHS が根の LP を待たずに回るかで見込みが変わる。
  wolgan は未確認。悪い解の b (academictimetablesmall・satellites2-40・puriri・brazil3) も、暫定解の改善が直に効く型。
