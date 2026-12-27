// HiGHS の前処理だけを通した式を書き出す (根の LP・カット・固定は入らない)。hpre <入力 mps> <出力 mps> [列の番号の書き出し先]
#include "Highs.h"
#include <cstdio>
int main(int c, char** v) { if (c < 3) return 2; Highs h; h.setOptionValue("output_flag", false); h.setOptionValue("threads", 1);
  if (h.readModel(v[1]) == HighsStatus::kError) return 1; h.presolve(); HighsLp p = h.getPresolvedLp(); p.col_names_.clear(); p.row_names_.clear();
  if (c > 3) { FILE* g = fopen(v[3], "w"); for (int i = 0; i < p.num_col_; ++i) fprintf(g, "%d\n", (int)h.getPresolveOrigColsIndex()[i]); fclose(g); }  // 元の列の番号
  Highs w; w.setOptionValue("output_flag", false); w.passModel(p); w.writeModel(v[2]); printf("rows %d cols %d nz %d\n", (int)p.num_row_, (int)p.num_col_, (int)p.a_matrix_.numNz()); }
