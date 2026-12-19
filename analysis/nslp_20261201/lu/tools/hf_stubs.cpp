// 計測台用の最小スタブ (HFactor の build に関係しない記録・行列の補助)
#include "io/HighsIO.h"
#include "util/HighsSparseMatrix.h"
void highsLogDev(const HighsLogOptions&, const HighsLogType, const char*, ...) {}
void highsLogUser(const HighsLogOptions&, const HighsLogType, const char*, ...) {}
void HighsSparseMatrix::clear() {}
void HighsSparseMatrix::ensureColwise() {}
