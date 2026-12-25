"""losers/swath3 (HEAD5 12-25 21:53): swath3 1T が 57caf001f1 で a705edf3b9 より 1.67 倍遅い (../README.md の最後の節) 原因を、
57caf001f1 で疑いの濃い札を 1 つずつ戻して確かめる。札を戻す腕は、どれも 57caf001f1 の既定に環境変数を 1 つ足しただけ (作業木 /home/user/es_tip)。
def と prev (a705edf3b9、作業木 /home/user/es_sbs) の種 1〜4 は ../res_seeds.jsonl に同じ台で測ってあるので、ここでは回さない。"""
BUILD = "57caf001f1fec9192cc8ab4b77d99a21981ab914"
PREV_BUILD = "a705edf3b944c59bbdbe1f1f83879a61677c14b6"
PREV_WT = "/home/user/es_sbs"
ARMS = {
    "pr0": {"ENOMOTO_MIP_PAIRROW": "0"},      # (1) PAIRROW を切る
    "rmcut0": {"ENOMOTO_MIP_RMCUT": "0"},     # (3)
    "nc0": {"ENOMOTO_MIP_NOCONST": "0"},      # (4) 10 個とも前の形
    "rmb50": {"ENOMOTO_MIP_RMB5": "0"},       # (5)
}
CFGS = {"def_t1": {}, "def_t4": {}, "prev_t1": {}, "prev_t4": {}}
for a, e in ARMS.items():
    for th in ("t1", "t4"):
        CFGS[f"{a}_{th}"] = e


def KIND(cfg):
    # 札を戻す腕も、読み込むソルバーは def (57caf001f1) と同じ
    return "prev" if cfg.startswith("prev_") else "def"
