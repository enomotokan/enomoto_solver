"""腕の設定 (ENOMOTO_MIP_ を略した名前 → 値)。def は空。"""
A = {
    "A": {"CUTOFF_SKIP": "1"}, "B": {"FINCLEAN": "1"}, "C": {"CLQUNIT": "a"}, "D": {"CLQACT": "1"},
    "E": {"PATHTIGHT": "1"}, "F": {"CUTSEL_PROBE_TIE_FEWER": "1"}, "G": {"ROOT_OBJCOL": "1", "CUTINC_BOX": "1", "CUTINF_INC": "1"},
    "H": {"IMPLBD_RAW": "1"}, "I": {"GCUTTIGHT": "1"}, "J": {"SBLPP": "1"}, "K": {"CONFSCORE_LITS": "o"}, "L": {"RR2COST": "r"},
    "M": {"PROOFPROP": "i"}, "N": {"HEURBAL": "1"},
}
def env_of(letters):
    """文字の並び (例 "ACF"、"def" と "def2" は既定) から環境変数の辞書"""
    return {} if letters.startswith("def") else {"ENOMOTO_MIP_" + k: v for c in letters for k, v in A[c].items()}
