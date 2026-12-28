// 使い方: hpre 問題.mps [出力の前置き] — HiGHS の前処理を、規則を 1 つずつ切って (presolve_rule_off = 1 << k) かけ、前処理の後の行・列・非零を出す (k = -1 は全部入り)
#include "Highs.h"
#include "lp_data/HighsModelUtils.h"
#include <cstdio>
int main(int c, char** v) {
  for (int k = -1; k <= (int)kPresolveRuleMax; ++k) {
    Highs h; h.setOptionValue("output_flag", false); h.setOptionValue("threads", 1);
    if (k >= 0) h.setOptionValue("presolve_rule_off", 1 << k);
    if (h.readModel(v[1]) == HighsStatus::kError) return 1;
    h.presolve();
    const HighsLp& p = h.getPresolvedLp();
    printf("HPRE rule_off %d %s rows %d cols %d nnz %d\n", k, k >= 0 ? utilPresolveRuleTypeToString(k).c_str() : "none", (int)p.num_row_, (int)p.num_col_, (int)p.a_matrix_.numNz());
    fflush(stdout);
    // 前置きを渡したら、残った列・行の元の番号を <前置き>_<k>.map に書く ("c 新 元" と "r 新 元")
    if (c > 2) {
      FILE* fm = fopen((std::string(v[2]) + "_" + std::to_string(k) + ".map").c_str(), "w");
      const HighsInt* oc = h.getPresolveOrigColsIndex(); const HighsInt* orr = h.getPresolveOrigRowsIndex();
      for (int j = 0; j < (int)p.num_col_; ++j) fprintf(fm, "c %d %d\n", j, (int)oc[j]);
      for (int i = 0; i < (int)p.num_row_; ++i) fprintf(fm, "r %d %d\n", i, (int)orr[i]);
      fclose(fm);
    }
  }
}
