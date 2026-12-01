"""nodewarm (README) の比べの設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド (run.py の TH)。
形は analysis/t1primal_20261126/cfg.py と同じ (summ.py・plan.py・run.py はその写し)。
- rm: 試作 `ENOMOTO_MIP_RESTORE_MAP=b` (待ち行列のノードの保存した基底で効いていて外されたカットを足し直し、保存した基底をそのまま置く) +
  `ENOMOTO_MIP_HL2_D2=r` (足し直した行は効かなくなったらすぐ外す)。
- nc: 試作 `ENOMOTO_MIP_NODECAP0=1` (木の最初のノードの LP の上限の平均に根の LP を使う)。
- P (plan.py → shards_P.json): MIPLIB の 58 問 × 種 1〜3 × {def_t1, rm_t1, def_t4, rm_t4}、60 秒。"""
RM = {"ENOMOTO_MIP_RESTORE_MAP": "b", "ENOMOTO_MIP_HL2_D2": "r"}
CFGS = {"def_t1": {}, "def_t4": {}, "rm_t1": dict(RM), "rm_t4": dict(RM),
        "nc_t1": {"ENOMOTO_MIP_NODECAP0": "1"}, "nc_t4": {"ENOMOTO_MIP_NODECAP0": "1"}}
# A (NODECAP0) の L: 木の最初のノードの LP が切られるのは T1PRIMAL を入れたときだけ (nc/screen2.out) なので、tp と heurfp + tp に足して比べる
TP = {"ENOMOTO_MIP_T1PRIMAL": "1"}
HFTP = {"ENOMOTO_MIP_HEUR_ADAPT": "1mkr", "ENOMOTO_MIP_FP_STAGE3_LS": "a", "ENOMOTO_MIP_T1PRIMAL": "1"}
NC = {"ENOMOTO_MIP_NODECAP0": "1"}
CFGS.update({"tp_t1": dict(TP), "tpnc_t1": {**TP, **NC}, "hftp_t1": dict(HFTP), "hftpnc_t1": {**HFTP, **NC}})
P1 = {1: ("rm", CFGS["rm_t1"], True, True, "nodewarm_20261129")}
# A の比べ (summ.py の P1 を差し替えて使う: NW_SUMM=nc)
import os as _os
if _os.environ.get("NW_SUMM") == "nc":
    P1 = {1: ("tpnc", CFGS["tpnc_t1"], True, False, "nodewarm_20261129"), 2: ("hftpnc", CFGS["hftpnc_t1"], True, False, "nodewarm_20261129")}
PLAN = ["def_t1", "rm_t1", "def_t4", "rm_t4"]
# Fnaw (主単体法 `ENOMOTO_MIP_PRIMAL_DEL=1`、analysis/primal_20261129) と合わせた 4 つの並べ (新しい既定 = RESTORE_MAP=b + HL2_D2=r の上):
# {既定, 既定 + pd, RESTORE_MAP=0, RESTORE_MAP=0 + pd}。P の 13 問 (pdef_summary.txt) は 1T・60 秒 (shards_F_P.json)、
# 30n20b8 は既定と heurfp + tp で 600 秒 (shards_F_L.json。hftp_t1 は res_L_nc.jsonl の回を使う)。
PD = {"ENOMOTO_MIP_PRIMAL_DEL": "1"}
R0 = {"ENOMOTO_MIP_RESTORE_MAP": "0"}
CFGS.update({"pd_t1": dict(PD), "r0_t1": dict(R0), "r0pd_t1": {**R0, **PD},
             "hftppd_t1": {**HFTP, **PD}, "hftpr0_t1": {**HFTP, **R0}, "hftpr0pd_t1": {**HFTP, **R0, **PD}})
if _os.environ.get("NW_SUMM") == "f":
    P1 = {1: ("pd", CFGS["pd_t1"], True, False, ""), 2: ("r0", CFGS["r0_t1"], True, False, ""), 3: ("r0pd", CFGS["r0pd_t1"], True, False, "")}
# 10 節の試作 `ENOMOTO_MIP_PRESOLVE_DEPEQ=1` (一次従属な等式を前処理で除く) の P: 58 問 × 種 1〜3 × {def_t1, dq_t1, def_t4, dq_t4}、60 秒 (shards_DQ.json)。
# 集計は NW_SUMM=dq python summ.py res_DQ_s*.jsonl
DQ = {"ENOMOTO_MIP_PRESOLVE_DEPEQ": "1"}
CFGS.update({"dq_t1": dict(DQ), "dq_t4": dict(DQ)})
if _os.environ.get("NW_SUMM") == "dq":
    P1 = {1: ("dq", CFGS["dq_t1"], True, True, "nodewarm_20261129")}
# 12 節の試作 (前処理で従属な等式を消す `ENOMOTO_MIP_DEPDROP=p` + 伝播向けの集約 `ENOMOTO_MIP_PROPAGG=1`) の P:
# 58 問 × 種 1〜3 × {def, pa, dp, dppa} × {1T, 4T}、60 秒 (shards_PA.json)。集計は NW_SUMM=pa python summ.py res_PA_s*.jsonl
PA = {"ENOMOTO_MIP_PROPAGG": "1"}
DP = {"ENOMOTO_MIP_DEPDROP": "p"}
CFGS.update({"pa_t1": dict(PA), "pa_t4": dict(PA), "dp_t1": dict(DP), "dp_t4": dict(DP), "dppa_t1": {**DP, **PA}, "dppa_t4": {**DP, **PA}})
if _os.environ.get("NW_SUMM") == "pa":
    P1 = {1: ("pa", CFGS["pa_t1"], True, True, "nodewarm_20261129"), 2: ("dp", CFGS["dp_t1"], True, True, "nodewarm_20261129"),
          3: ("dppa", CFGS["dppa_t1"], True, True, "nodewarm_20261129")}
# 13 節の試作 (案イ: 従属な等式を MIP の行・LP から消し、多品種フローの網の検出と cut-set の集約の材料にだけ残す `ENOMOTO_MIP_DEPDROP=c`) の P:
# 58 問 × 種 1〜3 × {def, dc} × {1T, 4T}、60 秒 (shards_DC.json)。集計は NW_SUMM=dc python summ.py res_DC_s*.jsonl
DC = {"ENOMOTO_MIP_DEPDROP": "c"}
CFGS.update({"dc_t1": dict(DC), "dc_t4": dict(DC)})
if _os.environ.get("NW_SUMM") == "dc":
    P1 = {1: ("dc", CFGS["dc_t1"], True, True, "nodewarm_20261129")}
# 悪化の切り分け (analysis/depdrop3_20261201): DEPDROP=s・消す行を替えた s・LP で自由にする形・行の順を逆にした既定・s の前の順
D3S = {"ENOMOTO_MIP_DEPDROP": "s"}
CFGS.update({"ds_t1": dict(D3S), "dspr_t1": {**D3S, "ENOMOTO_MIP_DEPDROP_PICK": "rev"}, "dsa_t1": {"ENOMOTO_MIP_DEPDROP": "sa"},
             "rrev_t1": {"ENOMOTO_MIP_DEBUG_ROWREV": "1"}, "dsrrev_t1": {**D3S, "ENOMOTO_MIP_DEBUG_ROWREV": "1"}})
# 根の LP の尺度の比べ (analysis/nslp_20261201 の 13 節): ROOTLP_SCALE_IMPROVE = 1 (改善するならかける、行 1 万以上)・2 (改善するならかける、行数の条件なし)・
# r (条件なしで一律に修正 Ruiz)。4 スレッド (名前が _t1 で終わらない)。分担表 shards_SC.json
CFGS.update({"sc1": {"ENOMOTO_MIP_ROOTLP_SCALE_IMPROVE": "1"}, "sc2": {"ENOMOTO_MIP_ROOTLP_SCALE_IMPROVE": "2"}, "scr": {"ENOMOTO_MIP_ROOTLP_SCALE_IMPROVE": "r"}})
# 根の LP の尺度の値 r (条件なしで一律に修正 Ruiz、analysis/nslp_20261201 の 13 節) の P: 58 問 × 種 1〜3 × {def, scr} × {1T, 4T}、60 秒 (shards_SR.json)。
# 集計は NW_SUMM=sr python summ.py res_SR_s*.jsonl
SR = {"ENOMOTO_MIP_ROOTLP_SCALE_IMPROVE": "r"}
CFGS.update({"scr_t1": dict(SR), "scr_t4": dict(SR)})
if _os.environ.get("NW_SUMM") == "sr":
    P1 = {1: ("scr", CFGS["scr_t1"], True, True, "nodewarm_20261129")}
# 根の LP の同時実行に尺度つきの写しを加える試作 (analysis/scalerace_20261201): ENOMOTO_MIP_ROOTLP_SCALE_RACE=1。4 スレッドだけ
# (1 スレッドは同時実行がないので既定と同じ)。P: 58 問 × 種 1〜3 × {def_t4, srace_t4}、60 秒 (shards_SRC.json)。集計は NW_SUMM=srace python summ.py res_SRC_s*.jsonl
CFGS.update({"srace_t4": {"ENOMOTO_MIP_ROOTLP_SCALE_RACE": "1"}})
if _os.environ.get("NW_SUMM") == "srace":
    P1 = {1: ("srace", CFGS["srace_t4"], False, True, "nodewarm_20261129")}
# 1 スレッドの G5SEQ で、上限 L の後に尺度なしの続きと尺度つきの写しを反復の数で交互に解く試作 (analysis/scalerace_20261201):
# ENOMOTO_MIP_G5SEQ_SCALE=1。P: 58 問 × 種 1〜3 × {def_t1, g5s_t1}、60 秒 (shards_G5S.json)。集計は NW_SUMM=g5s python summ.py res_G5S_s*.jsonl
CFGS.update({"g5s_t1": {"ENOMOTO_MIP_G5SEQ_SCALE": "1"}})
if _os.environ.get("NW_SUMM") == "g5s":
    P1 = {1: ("g5s", CFGS["g5s_t1"], True, False, "nodewarm_20261129")}
