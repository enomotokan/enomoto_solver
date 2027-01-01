//! MPS ファイル (Mathematical Programming System 形式) の読み込み。
//!
//! Python の `Model.readModel(path)` (`python/enomoto_solver/model.py`) から
//! `PyModel::read_mps_file` を通して呼ばれる。ファイルを開く・gzip を展開するのは Python 側で、
//! ここは本文を塊ごとに受け取って ([`Lines`]) [`MpsData`] に組み立てるだけ。
//!
//! 本文の全体・名前ごとの `String`・列ごとの表は持たない (analysis/memlp_20270101: thk_63 (行 570 万・列 770 万、1.6 GB のファイル) で、
//! 読み込みの頂が 7.7 GB だった)。名前は 1 本の文字列に詰め ([`Names`])、非零は現れた順の平らな配列に溜めて最後に行ごとに並べる。
//!
//! 読める形:
//! - 自由形式 (空白区切り)。固定欄形式も、名前に空白を含まなければそのまま読める
//!   (MIPLIB・Mittelmann の問題はこの形)。自由形式で読めないとき (名前の重複・欄の数の不一致など) だけ、
//!   データの行を固定欄の桁 (2〜3・5〜12・15〜22・25〜36・40〜47・50〜61 桁) で読み直す
//!   (名前に空白を含む固定欄形式。Netlib の forplan、analysis/forplan_20261123。HiGHS も自由形式の `HMpsFF` で
//!   読めなければ固定形式の `HMPSIO` で読み直す)。読み直しでも読めなければ、自由形式のエラーを返す。
//! - 区切り: `NAME`・`OBJSENSE` (`MAX`/`MIN` を次の行か同じ行に)・`OBJSENSE` の別名
//!   `OBJSENS`・`ROWS`・`COLUMNS` (`'MARKER'` の `'INTORG'`/`'INTEND'` で整数列)・`RHS`・
//!   `RANGES`・`BOUNDS` (`UP`/`LO`/`FX`/`FR`/`MI`/`PL`/`BV`/`LI`/`UI`)・`ENDATA`。
//!   `*` で始まる行は注釈。
//!
//! 約束事は HiGHS の読み込み (`HMpsFF`) にそろえる (計測の台本は HiGHS で読んだ問題を
//! 解いてきたので、同じ問題になるように):
//! - 最初の `N` 行が目的。2 本目以降の `N` 行 (自由行) は捨てる。
//! - 目的の行の右辺 `v` は目的の定数 `-v`。
//! - `MARKER` で囲まれた整数列は、`BOUNDS` に何も書かれなければ `[0, 1]` (二値)。
//!   `BOUNDS` に何か書かれたらその値 (書かれなかった側は既定の `0`・`+inf`)。
//! - `RANGES`: `E` 行は値の符号で上下どちらに広げるかを決め、`L`/`G` 行は絶対値で広げる。
//! - `BOUNDS` の重複した指定 (同じ列の同じ側を 2 回) は後のものを捨てる。
//! - 列の境界・行の右辺・範囲を当てた後の行の両端で、絶対値 1e20 以上の値は無限大とみなす。下限が `+inf`・上限が `-inf` になる
//!   逆向きの値はエラー ([`crate::types::normalize_bounds`])。係数はそのまま。
//! - `UP` で負の値を与え、下限が書かれていなければ下限を `-inf` にする (多くの読み手の約束。
//!   HiGHS は下限 0 のまま)。
//!
//! 半連続 (`SC`)・半整数 (`SI`)・二次の項 (`QUADOBJ` など)・`SOS` は扱えないので、
//! 見つけたらエラーにする。`ROWS` の節が無いファイル (空・注釈だけ・`NAME` だけなど) もエラーにする
//! (変数 0 個の問題として黙って読まない)。`ENDATA` の無いファイルも途中で切れたものとしてエラーにする
//! (切れた後の節が無い別の問題として黙って読まない。analysis/sq47wrong_20261202)。

/// 名前の表: 文字列を 1 本に詰め、名前 → 番号 (足した順) を開番地の表で引く。表は番号 (`u32`) だけを持ち、比べる文字列は本体から読む
#[derive(Debug, Default)]
pub struct Names {
    text: String,
    /// 名前 `i` の終わりの位置 (始まりは前の名前の終わり)
    end: Vec<usize>,
    /// 番号の表 (長さは 2 の冪、空きは `u32::MAX`)。[`Self::close`] で捨て、次に引くときに作り直す
    slots: Vec<u32>,
}

impl Names {
    const FREE: u32 = u32::MAX;

    pub fn len(&self) -> usize {
        self.end.len()
    }

    pub fn get(&self, i: usize) -> &str {
        &self.text[if i == 0 { 0 } else { self.end[i - 1] }..self.end[i]]
    }

    pub fn iter(&self) -> impl Iterator<Item = &str> + '_ {
        (0..self.len()).map(|i| self.get(i))
    }

    fn hash(s: &str) -> u64 {
        let mut h = s.len() as u64;
        for c in s.as_bytes().chunks(8) {
            let mut b = [0u8; 8];
            b[..c.len()].copy_from_slice(c);
            // 積の上と下を混ぜる。下だけでは、8 字の名前の終わりの字 (語の上の桁) が表の位置 (下の桁) に届かない
            let m = (h ^ u64::from_le_bytes(b)) as u128 * 0x9E37_79B9_7F4A_7C15;
            h = m as u64 ^ (m >> 64) as u64;
        }
        h
    }

    /// 名前 `s` の番号、なければ入れるべき空きの位置
    fn slot(&self, s: &str) -> Result<usize, usize> {
        let mask = self.slots.len() - 1;
        let mut k = Self::hash(s) as usize & mask;
        loop {
            match self.slots[k] {
                Self::FREE => return Err(k),
                i if self.get(i as usize) == s => return Ok(i as usize),
                _ => k = (k + 1) & mask,
            }
        }
    }

    fn rebuild(&mut self, cap: usize) {
        self.slots = Vec::new();
        self.slots = vec![Self::FREE; cap];
        for i in 0..self.len() {
            if let Err(k) = self.slot(self.get(i)) {
                self.slots[k] = i as u32;
            }
        }
    }

    pub fn find(&self, s: &str) -> Option<usize> {
        if self.slots.is_empty() { None } else { self.slot(s).ok() }
    }

    /// 名前 `s` を足して番号を返す。もうあれば `Err(番号)`
    fn add(&mut self, s: &str) -> Result<usize, usize> {
        // 表の 3/4 までで使う
        if 4 * (self.len() + 1) > 3 * self.slots.len() {
            self.rebuild((2 * self.slots.len()).max(16));
        }
        match self.slot(s) {
            Ok(i) => Err(i),
            Err(k) => {
                let i = self.len();
                assert!(i < Self::FREE as usize, "too many names");
                self.slots[k] = i as u32;
                self.text.push_str(s);
                self.end.push(self.text.len());
                Ok(i)
            }
        }
    }

    /// 引き終わった: 表と余りを捨てる
    fn close(&mut self) {
        self.slots = Vec::new();
        self.text.shrink_to_fit();
        self.end.shrink_to_fit();
    }

    /// 引く表がなければ作る ([`Self::close`] の後に [`Self::find`] を使う前に呼ぶ)
    pub fn open(&mut self) {
        if self.slots.is_empty() && self.len() > 0 {
            self.rebuild((self.len() * 4 / 3 + 1).next_power_of_two());
        }
    }
}

/// 行ごとの非零 (列番号の昇順) を平らに詰めたもの
#[derive(Debug, Default)]
pub struct MpsRows {
    ptr: Vec<usize>,
    col: Vec<u32>,
    val: Vec<f64>,
}

impl MpsRows {
    pub fn len(&self) -> usize {
        self.ptr.len().saturating_sub(1)
    }

    pub fn row(&self, i: usize) -> impl ExactSizeIterator<Item = (usize, f64)> + '_ {
        let r = self.ptr[i]..self.ptr[i + 1];
        self.col[r.clone()].iter().zip(&self.val[r]).map(|(&j, &v)| (j as usize, v))
    }

    /// 現れた順の (列, 行, 値) から作る。同じ場所の 2 回目からは現れた順に足し、和が 0 のものは落とす
    fn from_entries(m: usize, col: Vec<u32>, row: Vec<u32>, val: Vec<f64>) -> Self {
        let sorted = col.windows(2).all(|w| w[0] <= w[1]);
        let mut ptr = vec![0usize; m + 1];
        for &i in &row {
            ptr[i as usize + 1] += 1;
        }
        for i in 0..m {
            ptr[i + 1] += ptr[i];
        }
        let (mut c, mut v) = (vec![0u32; col.len()], vec![0.0f64; col.len()]);
        // `ptr[i]` を行 `i` の次の書き込み位置に使い、後で 1 つずらして戻す
        for ((&j, &i), &x) in col.iter().zip(&row).zip(&val) {
            let p = &mut ptr[i as usize];
            c[*p] = j;
            v[*p] = x;
            *p += 1;
        }
        drop((col, row, val));
        for i in (1..=m).rev() {
            ptr[i] = ptr[i - 1];
        }
        ptr[0] = 0;
        let mut out = 0;
        let mut buf: Vec<(u32, f64)> = Vec::new();
        let mut start = 0;
        for i in 0..m {
            let end = ptr[i + 1];
            if !sorted {
                buf.clear();
                buf.extend(c[start..end].iter().copied().zip(v[start..end].iter().copied()));
                buf.sort_by_key(|e| e.0);
                for (k, e) in buf.iter().enumerate() {
                    (c[start + k], v[start + k]) = *e;
                }
            }
            let mut k = start;
            while k < end {
                let j = c[k];
                let mut sum = 0.0;
                while k < end && c[k] == j {
                    sum += v[k];
                    k += 1;
                }
                if sum != 0.0 {
                    c[out] = j;
                    v[out] = sum;
                    out += 1;
                }
            }
            start = end;
            ptr[i + 1] = out;
        }
        c.truncate(out);
        v.truncate(out);
        MpsRows { ptr, col: c, val: v }
    }
}

/// 本文を塊ごとに受け取って 1 行ずつ渡す。`fill` は塊を後ろに足し、終わりなら何も足さない
pub struct Lines<'a> {
    fill: Box<dyn FnMut(&mut Vec<u8>) -> Result<(), String> + 'a>,
    buf: Vec<u8>,
    pos: usize,
    eof: bool,
    /// 本文が latin-1 のバイト列か (偽なら UTF-8 の文字列)。真なら改行は `\n`・`\r\n`・`\r` (Python の文字の読み方と同じ)
    latin1: bool,
    wide: String,
}

impl<'a> Lines<'a> {
    pub fn latin1(fill: impl FnMut(&mut Vec<u8>) -> Result<(), String> + 'a) -> Self {
        Lines { fill: Box::new(fill), buf: Vec::new(), pos: 0, eof: false, latin1: true, wide: String::new() }
    }

    fn text(t: &'a str) -> Self {
        let mut t = Some(t);
        let fill = move |b: &mut Vec<u8>| {
            b.extend_from_slice(t.take().unwrap_or("").as_bytes());
            Ok(())
        };
        Lines { latin1: false, ..Self::latin1(fill) }
    }

    fn next(&mut self) -> Result<Option<&str>, String> {
        let mut from = self.pos;
        let (end, next) = loop {
            let cr = self.latin1;
            let hit = self.buf[from..].iter().position(|&b| b == b'\n' || (cr && b == b'\r')).map(|k| from + k);
            match hit {
                // `\r` が塊の最後なら、続きの `\n` を見てから切る
                Some(k) if self.buf[k] == b'\n' || k + 1 < self.buf.len() || self.eof => {
                    break (k, k + 1 + (self.buf[k] == b'\r' && self.buf.get(k + 1) == Some(&b'\n')) as usize);
                }
                None if self.eof => {
                    if self.pos == self.buf.len() {
                        return Ok(None);
                    }
                    break (self.buf.len(), self.buf.len());
                }
                _ => {}
            }
            self.buf.drain(..self.pos);
            self.pos = 0;
            from = hit.map_or(self.buf.len(), |_| self.buf.len() - 1);
            let before = self.buf.len();
            (self.fill)(&mut self.buf)?;
            self.eof = self.buf.len() == before;
        };
        let line = &self.buf[self.pos..end];
        self.pos = next;
        if !self.latin1 {
            return std::str::from_utf8(line).map(Some).map_err(|e| e.to_string());
        }
        if line.is_ascii() {
            return Ok(Some(std::str::from_utf8(line).expect("ASCII")));
        }
        self.wide.clear();
        self.wide.extend(line.iter().map(|&b| b as char));
        Ok(Some(&self.wide))
    }
}

/// 行の種類 (`ROWS` の `N`/`L`/`G`/`E`)。
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum RowKind {
    /// `<=`
    Le,
    /// `>=`
    Ge,
    /// `=`
    Eq,
}

/// 読み込んだ問題。行は `lo <= a·x <= hi` の範囲の形 (片側は `±inf`)。
#[derive(Debug, Default)]
pub struct MpsData {
    /// 問題の名前 (`NAME` の行。なければ空)。
    pub name: String,
    /// 列の名前 (列番号の順)。
    pub col_names: Names,
    /// 列の下限・上限。
    pub col_lb: Vec<f64>,
    pub col_ub: Vec<f64>,
    /// 整数列か。
    pub is_int: Vec<bool>,
    /// 目的の係数 (列ごと)。
    pub cost: Vec<f64>,
    /// 目的の定数。
    pub offset: f64,
    /// 最大化か (`OBJSENSE MAX`)。
    pub maximize: bool,
    /// 行ごとの非零 (列番号, 係数)。
    pub rows: MpsRows,
    /// 行の下限・上限。
    pub row_lo: Vec<f64>,
    pub row_hi: Vec<f64>,
    /// 読み飛ばした箇所の注意 (定義されていない行・列への参照。HiGHS と同じく警告して飛ばす)。
    pub warnings: Vec<String>,
    /// 行の名前 (検査用。目的の行と捨てた自由行は含まない)
    #[cfg(test)]
    row_names: Vec<String>,
}

/// 区切り。
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Section {
    None,
    Name,
    ObjSense,
    Rows,
    Columns,
    Rhs,
    Ranges,
    Bounds,
    End,
}

/// 数の読み取り (失敗・NaN は行番号つきのエラー)。
fn num(tok: &str, line_no: usize) -> Result<f64, String> {
    // Fortran の指数表記 `1.0D3` も読む
    let parsed = if tok.contains(['d', 'D']) { tok.replace(['d', 'D'], "e").parse::<f64>() } else { tok.parse::<f64>() };
    match parsed {
        Ok(v) if !v.is_nan() => Ok(v),
        _ => Err(format!("line {line_no}: cannot read the number {tok:?}")),
    }
}

/// 行の名前の参照先: 目的の行・捨てた自由行。ほかは通常の行の番号
const OBJECTIVE: u32 = u32::MAX;
const FREE_ROW: u32 = u32::MAX - 1;

/// MPS の本文を読む。読めなければ理由を返す。自由形式で読めなければ固定欄形式で読み直す (モジュールの説明)。
/// `open` は本文を始めから読む口を作る (読み直すときにもう一度呼ぶ)
pub fn parse_mps_from<'a>(mut open: impl FnMut() -> Result<Lines<'a>, String>) -> Result<MpsData, String> {
    match parse_mps_with(open()?, false) {
        Ok(d) => Ok(d),
        Err(e) => open().and_then(|l| parse_mps_with(l, true)).map_err(|_| e),
    }
}

/// [`parse_mps_from`] の、本文の文字列を渡す形
pub fn parse_mps(text: &str) -> Result<MpsData, String> {
    parse_mps_from(|| Ok(Lines::text(text)))
}

/// 固定欄形式のデータの行の欄 (1 始まりの桁 2〜3・5〜12・15〜22・25〜36・40〜47・50〜61) を、前後の空白を除いて返す。
/// 空の欄は落とす (自由形式の空白区切りと同じ並びになる。RHS・RANGES の名前の欄が空なら、自由形式の名前なしと同じ)。
/// 最後の欄は 61 桁で切らず行の終わりまで取る (数値が長く書かれた行のため)。
fn fixed_fields(raw: &str) -> Vec<String> {
    const F: [(usize, usize); 6] = [(1, 3), (4, 12), (14, 22), (24, 36), (39, 47), (49, usize::MAX)];
    let b = raw.as_bytes();
    let mut out = Vec::new();
    for &(a, e) in &F {
        if a >= b.len() {
            break;
        }
        let e = e.min(b.len());
        let f = String::from_utf8_lossy(&b[a..e]).trim().to_string();
        if !f.is_empty() {
            out.push(f);
        }
    }
    out
}

/// [`parse_mps`] の本体。`fixed` なら区切りの行でないデータの行を固定欄の桁で読む ([`fixed_fields`])
fn parse_mps_with(mut lines: Lines, fixed: bool) -> Result<MpsData, String> {
    let mut d = MpsData::default();
    let mut sec = Section::None;
    let mut row_kind: Vec<RowKind> = Vec::new();
    // 行の名前 (目的の行・自由行も含む、現れた順) と、その参照先
    let mut row_names = Names::default();
    let mut row_ref: Vec<u32> = Vec::new();
    let mut has_objective = false;
    // `ROWS` の節が一度でも現れたか (読めるデータが無いファイルを見分けるため)
    let mut saw_rows = false;
    let mut in_int = false;
    // 列ごとの「BOUNDS で下限・上限が書かれたか」と「MARKER の整数列で、まだ既定の二値のままか」
    let mut has_lb: Vec<bool> = Vec::new();
    let mut has_ub: Vec<bool> = Vec::new();
    let mut binary_default: Vec<bool> = Vec::new();
    // RANGES で同じ行を 2 回指定したら後のものを捨てる
    let mut ranged: Vec<bool> = Vec::new();
    // 列の非零 (列, 行) の重複は合算する (HiGHS も同じ列・行の 2 回目を足す)
    let (mut e_col, mut e_row, mut e_val): (Vec<u32>, Vec<u32>, Vec<f64>) = Default::default();
    // 前の行の列 (ふつうは同じ列が続くので、名前が同じなら表を引かない)
    let mut last_col: Option<usize> = None;

    let mut line_no = 0;
    while let Some(raw) = lines.next()? {
        line_no += 1;
        let line = raw.trim_end();
        if line.is_empty() || line.starts_with('*') {
            continue;
        }
        let starts_at_col0 = !line.starts_with(|c: char| c.is_whitespace());
        let owned: Vec<String> = if fixed && !starts_at_col0 { fixed_fields(line) } else { Vec::new() };
        let toks: Vec<&str> = if fixed && !starts_at_col0 { owned.iter().map(|s| s.as_str()).collect() } else { line.split_whitespace().collect() };
        if toks.is_empty() {
            continue;
        }
        if starts_at_col0 {
            let key = toks[0].to_ascii_uppercase();
            let next = match key.as_str() {
                "NAME" => Some(Section::Name),
                "OBJSENSE" | "OBJSENS" => Some(Section::ObjSense),
                "ROWS" => Some(Section::Rows),
                "COLUMNS" => Some(Section::Columns),
                "RHS" => Some(Section::Rhs),
                "RANGES" => Some(Section::Ranges),
                "BOUNDS" => Some(Section::Bounds),
                "ENDATA" => Some(Section::End),
                "SOS" | "QUADOBJ" | "QSECTION" | "QMATRIX" | "QCMATRIX" | "INDICATORS" | "GENCONS" | "PWLOBJ" => {
                    return Err(format!("line {line_no}: the section {key} is not supported (only linear problems with continuous and integer columns)"));
                }
                _ => None,
            };
            if let Some(s) = next {
                sec = s;
                if s == Section::Rows {
                    saw_rows = true;
                }
                match s {
                    Section::Name => d.name = toks.get(1).map(|s| s.to_string()).unwrap_or_default(),
                    // `OBJSENSE MAX` を同じ行に書く形 (Gurobi など)
                    Section::ObjSense => {
                        if let Some(v) = toks.get(1) {
                            d.maximize = parse_sense(v, line_no)?;
                        }
                    }
                    Section::End => break,
                    _ => {}
                }
                continue;
            }
            // 区切りの名前でない行が 0 桁目から始まっていても、自由形式ではデータの行として読む
        }
        match sec {
            Section::None | Section::Name | Section::End => {
                return Err(format!("line {line_no}: data line outside of a section: {line:?}"));
            }
            Section::ObjSense => {
                d.maximize = parse_sense(toks[0], line_no)?;
            }
            Section::Rows => {
                if toks.len() < 2 {
                    return Err(format!("line {line_no}: a ROWS line needs a type and a name"));
                }
                let name = toks[1];
                if row_names.find(name).is_some() {
                    return Err(format!("line {line_no}: the row {name:?} is defined twice"));
                }
                let kind = match toks[0].to_ascii_uppercase().as_str() {
                    "N" => {
                        let _ = row_names.add(name);
                        row_ref.push(if has_objective { FREE_ROW } else { OBJECTIVE });
                        has_objective = true;
                        continue;
                    }
                    "L" => RowKind::Le,
                    "G" => RowKind::Ge,
                    "E" => RowKind::Eq,
                    t => return Err(format!("line {line_no}: unknown row type {t:?}")),
                };
                let _ = row_names.add(name);
                row_ref.push(row_kind.len() as u32);
                row_kind.push(kind);
                // 右辺の既定は 0
                let (lo, hi) = match kind {
                    RowKind::Le => (f64::NEG_INFINITY, 0.0),
                    RowKind::Ge => (0.0, f64::INFINITY),
                    RowKind::Eq => (0.0, 0.0),
                };
                d.row_lo.push(lo);
                d.row_hi.push(hi);
                ranged.push(false);
            }
            Section::Columns => {
                // 整数の印: `名前 'MARKER' 'INTORG'` / `'INTEND'`
                if toks.len() >= 3 && toks[1].trim_matches('\'').eq_ignore_ascii_case("MARKER") {
                    let m = toks[2].trim_matches('\'').to_ascii_uppercase();
                    match m.as_str() {
                        "INTORG" => in_int = true,
                        "INTEND" => in_int = false,
                        _ => return Err(format!("line {line_no}: unknown marker {m:?}")),
                    }
                    continue;
                }
                if toks.len() != 3 && toks.len() != 5 {
                    return Err(format!("line {line_no}: a COLUMNS line needs a column name and one or two (row, value) pairs"));
                }
                let cname = toks[0];
                let j = match last_col.filter(|&j| d.col_names.get(j) == cname) {
                    Some(j) => j,
                    None => match d.col_names.add(cname) {
                        Err(j) => j,
                        Ok(j) => {
                            d.cost.push(0.0);
                            d.is_int.push(in_int);
                            d.col_lb.push(0.0);
                            d.col_ub.push(f64::INFINITY);
                            has_lb.push(false);
                            has_ub.push(false);
                            binary_default.push(in_int);
                            j
                        }
                    },
                };
                last_col = Some(j);
                for p in toks[1..].chunks(2) {
                    let v = num(p[1], line_no)?;
                    match row_names.find(p[0]).map(|k| row_ref[k]) {
                        Some(OBJECTIVE) => d.cost[j] += v,
                        Some(FREE_ROW) => {}
                        Some(i) => {
                            e_col.push(j as u32);
                            e_row.push(i);
                            e_val.push(v);
                        }
                        None => d.warnings.push(format!("line {line_no}: the row {:?} is not defined in ROWS; the entry is ignored", p[0])),
                    }
                }
            }
            Section::Rhs | Section::Ranges => {
                // `[名前] 行 値 [行 値]`: 数が偶数なら名前なし、奇数なら先頭が名前
                let pairs = if toks.len() % 2 == 0 { &toks[..] } else { &toks[1..] };
                if pairs.is_empty() || pairs.len() > 4 {
                    return Err(format!("line {line_no}: cannot read the line {line:?}"));
                }
                for p in pairs.chunks(2) {
                    let v = num(p[1], line_no)?;
                    let r = match row_names.find(p[0]) {
                        Some(k) => row_ref[k],
                        None => {
                            d.warnings.push(format!("line {line_no}: the row {:?} is not defined in ROWS; the entry is ignored", p[0]));
                            continue;
                        }
                    };
                    if sec == Section::Rhs {
                        match r {
                            OBJECTIVE => d.offset = -v,
                            FREE_ROW => {}
                            i => {
                                let i = i as usize;
                                match row_kind[i] {
                                    RowKind::Le => d.row_hi[i] = v,
                                    RowKind::Ge => d.row_lo[i] = v,
                                    RowKind::Eq => {
                                        d.row_lo[i] = v;
                                        d.row_hi[i] = v;
                                    }
                                }
                            }
                        }
                    } else {
                        // RANGES は RHS の後に書かれる約束。目的の行・自由行への範囲は捨てる
                        if r != OBJECTIVE && r != FREE_ROW {
                            let i = r as usize;
                            if ranged[i] {
                                continue;
                            }
                            ranged[i] = true;
                            apply_range(&mut d, row_kind[i], i, v);
                        }
                    }
                }
            }
            Section::Bounds => {
                parse_bound(&toks, line_no, &mut d, &mut has_lb, &mut has_ub, &mut binary_default)?;
            }
        }
    }

    // 読めるデータが無いファイル (空・注釈だけ・NAME だけなど) はエラーにする
    if !saw_rows || (row_ref.is_empty() && d.col_names.len() == 0) {
        return Err("no MPS data found (the file is empty or has no ROWS section)".to_string());
    }
    // `ENDATA` が無いファイルもエラーにする (analysis/sq47wrong_20261202): 途中で切れたファイル (取得・展開の中断) を黙って読むと、
    // 切れた後の節 (RHS・BOUNDS など) が無い別の問題になる。square47 は RHS が落ちて右辺が全部 0 になり、x = 0 で「最適値 0」を返した
    // 切れた所が分かるよう、最後の節と行の数も出す (RHS・BOUNDS の無い正しい問題もあるので、節の欠けそのものは誤りにしない)
    if sec != Section::End {
        let last = match sec {
            Section::None => "none",
            Section::Name => "NAME",
            Section::ObjSense => "OBJSENSE",
            Section::Rows => "ROWS",
            Section::Columns => "COLUMNS",
            Section::Rhs => "RHS",
            Section::Ranges => "RANGES",
            Section::Bounds => "BOUNDS",
            Section::End => "ENDATA",
        };
        return Err(format!("no ENDATA line: the file may be truncated (it ends in the {last} section after {line_no} lines)"));
    }
    drop(lines);
    // MARKER の整数列で BOUNDS に何も書かれなかったものは二値
    for j in 0..d.col_names.len() {
        if binary_default[j] {
            d.col_lb[j] = 0.0;
            d.col_ub[j] = 1.0;
        }
    }
    // 1e20 以上の境界・右辺は無限大。RANGES を当てた後の値で見る (HiGHS と同じ)
    for j in 0..d.col_names.len() {
        (d.col_lb[j], d.col_ub[j]) = crate::types::normalize_bounds(d.col_lb[j], d.col_ub[j]).map_err(|e| format!("the column {:?}: {e}", d.col_names.get(j)))?;
    }
    for i in 0..row_kind.len() {
        (d.row_lo[i], d.row_hi[i]) = crate::types::normalize_bounds(d.row_lo[i], d.row_hi[i]).map_err(|e| format!("the row {:?}: {e}", row_ref.iter().position(|&r| r == i as u32).map_or("", |k| row_names.get(k))))?;
    }
    #[cfg(test)]
    {
        d.row_names = row_names.iter().zip(&row_ref).filter(|(_, &r)| r < FREE_ROW).map(|(s, _)| s.to_string()).collect();
    }
    drop(row_names);
    drop(row_ref);
    d.col_names.close();
    // 行の非零を行方向に並べ直す (列番号の昇順)
    d.rows = MpsRows::from_entries(row_kind.len(), e_col, e_row, e_val);
    Ok(d)
}

/// `OBJSENSE` の値 (`MAX`/`MAXIMIZE`/`MIN`/`MINIMIZE`)。
fn parse_sense(tok: &str, line_no: usize) -> Result<bool, String> {
    match tok.to_ascii_uppercase().as_str() {
        "MAX" | "MAXIMIZE" | "MAXIMISE" => Ok(true),
        "MIN" | "MINIMIZE" | "MINIMISE" => Ok(false),
        t => Err(format!("line {line_no}: unknown OBJSENSE {t:?}")),
    }
}

/// `RANGES` の値 `r` を行 `i` に当てる。`E` 行は符号で上下どちらに広げるかを決め、
/// `L` 行は下へ、`G` 行は上へ `|r|` だけ広げる。
fn apply_range(d: &mut MpsData, kind: RowKind, i: usize, r: f64) {
    match kind {
        RowKind::Le => d.row_lo[i] = d.row_hi[i] - r.abs(),
        RowKind::Ge => d.row_hi[i] = d.row_lo[i] + r.abs(),
        RowKind::Eq => {
            if r > 0.0 {
                d.row_hi[i] = d.row_lo[i] + r;
            } else if r < 0.0 {
                d.row_lo[i] = d.row_hi[i] + r;
            }
        }
    }
}

/// `BOUNDS` の 1 行: `型 [名前] 列 [値]`。
#[allow(clippy::too_many_arguments)]
fn parse_bound(
    toks: &[&str],
    line_no: usize,
    d: &mut MpsData,
    has_lb: &mut [bool],
    has_ub: &mut [bool],
    binary_default: &mut [bool],
) -> Result<(), String> {
    let ty = toks[0].to_ascii_uppercase();
    let needs_value = matches!(ty.as_str(), "UP" | "LO" | "FX" | "LI" | "UI");
    let known = needs_value || matches!(ty.as_str(), "FR" | "MI" | "PL" | "BV");
    if !known {
        return Err(format!("line {line_no}: the bound type {ty:?} is not supported"));
    }
    // 名前 (束の名前) は省いてもよい。先頭の次が列の名前なら省かれている
    let rest = &toks[1..];
    let (col, val) = if rest.first().is_some_and(|t| d.col_names.find(t).is_some()) && (if needs_value { rest.len() == 2 } else { rest.len() <= 2 }) {
        (rest[0], rest.get(1).copied())
    } else if rest.len() >= 2 {
        (rest[1], rest.get(2).copied())
    } else {
        return Err(format!("line {line_no}: cannot read the bound line"));
    };
    let j = match d.col_names.find(col) {
        Some(j) => j,
        None => {
            d.warnings.push(format!("line {line_no}: the column {col:?} is not defined in COLUMNS; the bound is ignored"));
            return Ok(());
        }
    };
    let value = if needs_value {
        match val {
            Some(v) => Some(num(v, line_no)?),
            None => return Err(format!("line {line_no}: the bound {ty} needs a value")),
        }
    } else {
        None
    };
    let (sets_lb, sets_ub) = match ty.as_str() {
        "UP" | "UI" | "PL" => (false, true),
        "LO" | "LI" | "MI" => (true, false),
        _ => (true, true), // FX・FR・BV
    };
    // 同じ側の重複は後のものを捨てる
    if (sets_lb && has_lb[j]) || (sets_ub && has_ub[j]) {
        return Ok(());
    }
    match ty.as_str() {
        "BV" => {
            d.is_int[j] = true;
            d.col_lb[j] = 0.0;
            d.col_ub[j] = 1.0;
            binary_default[j] = true;
        }
        "FR" => {
            d.col_lb[j] = f64::NEG_INFINITY;
            d.col_ub[j] = f64::INFINITY;
            binary_default[j] = false;
        }
        "MI" => {
            d.col_lb[j] = f64::NEG_INFINITY;
            binary_default[j] = false;
        }
        "PL" => {
            d.col_ub[j] = f64::INFINITY;
            binary_default[j] = false;
        }
        _ => {
            let v = value.unwrap();
            if ty == "LI" || ty == "UI" {
                d.is_int[j] = true;
            }
            if binary_default[j] {
                // 既定の二値から外れる: 書かれなかった側は 0・+inf
                binary_default[j] = false;
                d.col_lb[j] = 0.0;
                d.col_ub[j] = f64::INFINITY;
            }
            match ty.as_str() {
                "UP" | "UI" => {
                    d.col_ub[j] = v;
                    if v < 0.0 && !has_lb[j] && d.col_lb[j] == 0.0 {
                        d.col_lb[j] = f64::NEG_INFINITY;
                    }
                }
                "LO" | "LI" => d.col_lb[j] = v,
                _ => {
                    d.col_lb[j] = v;
                    d.col_ub[j] = v;
                }
            }
        }
    }
    if sets_lb {
        has_lb[j] = true;
    }
    if sets_ub {
        has_ub[j] = true;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn names(n: &Names) -> Vec<&str> {
        n.iter().collect()
    }

    fn row(d: &MpsData, i: usize) -> Vec<(usize, f64)> {
        d.rows.row(i).collect()
    }

    const SMALL: &str = "\
NAME          TESTLP
* comment
OBJSENSE
    MAX
ROWS
 N  COST
 L  LIM1
 G  LIM2
 E  MYEQN
 L  R4
COLUMNS
    X1        COST         1.0   LIM1         1.0
    X1        LIM2         1.0
    MARKER    'MARKER'     'INTORG'
    Y         COST         2.0   LIM1         1.0
    Y         MYEQN       -1.0
    Z         COST        -1.0   MYEQN        1.0
    MARKER    'MARKER'     'INTEND'
    W         R4           3.0
RHS
    RHS       COST        -5.0
    RHS       LIM1         4.0   LIM2         1.0
    RHS       MYEQN        7.0   R4           9.0
RANGES
    RNG       LIM1         2.5   MYEQN       -2.0
    RNG       R4           1.0
BOUNDS
 UP BND       X1           4.0
 MI BND       W
 LO BND       Z            -3
ENDATA
";

    /// 読めるデータが無いファイル (空・注釈だけ・`NAME` だけ) はエラー: 変数 0 個の問題として黙って読まない
    #[test]
    fn rejects_files_without_rows() {
        for t in ["", "\n\n", "* comment\n\n", "NAME x\n", "NAME x\nENDATA\n"] {
            let e = parse_mps(t).unwrap_err();
            assert!(e.contains("no MPS data found"), "{t:?} -> {e}");
        }
        // `ENDATA` の無いファイルは途中で切れたものとしてエラー (analysis/sq47wrong_20261202)。ENDATA があれば読める
        let t = "NAME x\nROWS\n N obj\n L c\nCOLUMNS\n a obj 1 c 1\nRHS\n rhs c 2\n";
        let e = parse_mps(t).unwrap_err();
        assert!(e.contains("no ENDATA"), "{e}");
        // RHS の前で切れたもの (square47 の形: 右辺が全部 0 の別の問題として読んでいた)
        let e = parse_mps("NAME x\nROWS\n N obj\n E c\nCOLUMNS\n a obj 1 c 1\n").unwrap_err();
        assert!(e.contains("no ENDATA") && e.contains("ends in the COLUMNS section after 6 lines"), "{e}");
        let d = parse_mps(&format!("{t}ENDATA\n")).unwrap();
        assert_eq!((d.row_names.clone(), names(&d.col_names)), (vec!["c".to_string()], vec!["a"]));
    }

    #[test]
    fn reads_small_problem() {
        let d = parse_mps(SMALL).unwrap();
        assert_eq!(d.name, "TESTLP");
        assert!(d.maximize);
        assert_eq!(names(&d.col_names), vec!["X1", "Y", "Z", "W"]);
        assert_eq!(d.cost, vec![1.0, 2.0, -1.0, 0.0]);
        assert_eq!(d.offset, 5.0);
        assert_eq!(d.is_int, vec![false, true, true, false]);
        // X1: UP 4。Y: 整数で BOUNDS なし → 二値。Z: 整数で LO -3 → [-3, inf)。W: MI → (-inf, inf)
        assert_eq!((d.col_lb[0], d.col_ub[0]), (0.0, 4.0));
        assert_eq!((d.col_lb[1], d.col_ub[1]), (0.0, 1.0));
        assert_eq!((d.col_lb[2], d.col_ub[2]), (-3.0, f64::INFINITY));
        assert_eq!((d.col_lb[3], d.col_ub[3]), (f64::NEG_INFINITY, f64::INFINITY));
        assert_eq!(d.row_names, vec!["LIM1", "LIM2", "MYEQN", "R4"]);
        // LIM1: L 4 に範囲 2.5 → [1.5, 4]。LIM2: G 1。MYEQN: E 7 に範囲 -2 → [5, 7]。R4: L 9 範囲 1 → [8, 9]
        assert_eq!((d.row_lo[0], d.row_hi[0]), (1.5, 4.0));
        assert_eq!((d.row_lo[1], d.row_hi[1]), (1.0, f64::INFINITY));
        assert_eq!((d.row_lo[2], d.row_hi[2]), (5.0, 7.0));
        assert_eq!((d.row_lo[3], d.row_hi[3]), (8.0, 9.0));
        assert_eq!(row(&d, 0), vec![(0, 1.0), (1, 1.0)]);
        assert_eq!(row(&d, 2), vec![(1, -1.0), (2, 1.0)]);
        assert_eq!(row(&d, 3), vec![(3, 3.0)]);
    }

    /// 名前に空白を含む固定欄形式 (Netlib の forplan の形、analysis/forplan_20261123): 自由形式では行の名前が重なって読めないので、固定欄の桁で読み直す
    #[test]
    fn fixed_format_with_spaces_in_names() {
        let t = "NAME          FIXSP\nROWS\n N  OB J\n E  DEDO3 1R\n E  DEDO3 2R\n L  CAP A\nCOLUMNS\n    X 1       OB J                1.   DEDO3 1R            1.\n    X 1       CAP A               1.\n    X 2       OB J                2.   DEDO3 2R            1.\n    X 2       CAP A               1.\nRHS\n    RHS       DEDO3 1R            3.   DEDO3 2R            4.\n    RHS       CAP A              10.\nRANGES\n    RNG       CAP A               2.\nBOUNDS\n UP BND       X 1                 5.\nENDATA\n";
        let d = parse_mps(t).unwrap();
        assert_eq!(d.row_names, vec!["DEDO3 1R", "DEDO3 2R", "CAP A"]);
        assert_eq!(names(&d.col_names), vec!["X 1", "X 2"]);
        assert_eq!(d.cost, vec![1.0, 2.0]);
        assert_eq!((d.row_lo.clone(), d.row_hi.clone()), (vec![3.0, 4.0, 8.0], vec![3.0, 4.0, 10.0]));
        assert_eq!((0..d.rows.len()).map(|i| row(&d, i)).collect::<Vec<_>>(), vec![vec![(0, 1.0)], vec![(1, 1.0)], vec![(0, 1.0), (1, 1.0)]]);
        assert_eq!((d.col_lb.clone(), d.col_ub.clone()), (vec![0.0, 0.0], vec![5.0, f64::INFINITY]));
        // 自由形式で読める本文は固定欄で読み直さない (名前の前後の空白で区切る今までの読み方のまま)
        let f = "NAME x\nROWS\n N obj\n L c\nCOLUMNS\n a obj 1 c 1\nRHS\n rhs c 2\nENDATA\n";
        assert_eq!(parse_mps(f).unwrap().row_names, vec!["c"]);
    }

    #[test]
    fn objsense_on_same_line_and_free_rows() {
        let t = "NAME x\nOBJSENSE MAXIMIZE\nROWS\n N obj\n N free\n G c\nCOLUMNS\n a obj 1 free 9\n a c 1\nRHS\n c 2\nBOUNDS\n BV b a\nENDATA\n";
        let d = parse_mps(t).unwrap();
        assert!(d.maximize);
        assert_eq!(d.row_names, vec!["c"]);
        assert_eq!(row(&d, 0), vec![(0, 1.0)]);
        assert_eq!((d.row_lo[0], d.row_hi[0]), (2.0, f64::INFINITY));
        assert!(d.is_int[0]);
        assert_eq!((d.col_lb[0], d.col_ub[0]), (0.0, 1.0));
    }

    /// 絶対値 1e20 以上の境界・右辺・範囲は無限大。逆向きはエラー。どれも HiGHS 1.16.1 で読んだ結果と同じ。係数はそのまま
    #[test]
    fn huge_bounds_are_infinite() {
        let inf = f64::INFINITY;
        let read = |kind: &str, rest: &str| parse_mps(&format!("NAME x\nROWS\n N obj\n {kind} c\nCOLUMNS\n a obj 1e25 c 1e22\n{rest}ENDATA\n"));
        for (kind, rest, want) in [
            ("L", "RHS\n R c 1e30\n", Some((-inf, inf))),
            ("L", "RHS\n R c 1e20\n", Some((-inf, inf))),
            ("L", "RHS\n R c 9.9e19\n", Some((-inf, 9.9e19))),
            ("L", "RHS\n R c -1e30\n", None),
            ("G", "RHS\n R c -1e30\n", Some((-inf, inf))),
            ("G", "RHS\n R c 1e30\n", None),
            ("E", "RHS\n R c 1e30\n", None),
            ("E", "RHS\n R c -1e30\n", None),
            ("L", "RHS\n R c 5\nRANGES\n R c 1e30\n", Some((-inf, 5.0))),
            ("G", "RHS\n R c 5\nRANGES\n R c -1e30\n", Some((5.0, inf))),
            ("E", "RHS\n R c 5\nRANGES\n R c 1e30\n", Some((5.0, inf))),
            ("E", "RHS\n R c 5\nRANGES\n R c -1e30\n", Some((-inf, 5.0))),
            ("L", "RHS\n R c 1e30\nRANGES\n R c 4\n", None),
            ("E", "RHS\n R c 9e19\nRANGES\n R c 9e19\n", Some((9e19, inf))),
        ] {
            let got = read(kind, rest).ok().map(|d| {
                assert_eq!((d.cost[0], row(&d, 0)[0].1), (1e25, 1e22), "係数は変えない");
                (d.row_lo[0], d.row_hi[0])
            });
            assert_eq!(got, want, "{kind} {rest:?}");
        }
        for (b, want) in [
            ("UP B a 1e30", Some((0.0, inf))),
            ("UP B a -1e30", None),
            ("LO B a -1e30", Some((-inf, inf))),
            ("LO B a 1e30", None),
            ("FX B a 1e30", None),
            ("LI B a -1e30", Some((-inf, inf))),
            ("UI B a 1e30", Some((0.0, inf))),
        ] {
            assert_eq!(read("G", &format!("BOUNDS\n {b}\n")).ok().map(|d| (d.col_lb[0], d.col_ub[0])), want, "{b}");
        }
        assert!(read("G", "BOUNDS\n LO B a 1e30\n").unwrap_err().contains("the column \"a\""));
    }

    #[test]
    fn negative_upper_bound_frees_lower() {
        let t = "NAME\nROWS\n N obj\nCOLUMNS\n a obj 1\nBOUNDS\n UP B a -2\nENDATA\n";
        let d = parse_mps(t).unwrap();
        assert_eq!((d.col_lb[0], d.col_ub[0]), (f64::NEG_INFINITY, -2.0));
    }

    #[test]
    fn fortran_exponent_and_undefined_names() {
        let t = "NAME\nROWS\n N obj\n G c\nCOLUMNS\n a obj -1 c 1\n a zz 2\nRHS\n R zz 3\nBOUNDS\n UP B a 1.0D3\n UP B q 1\nENDATA\n";
        let d = parse_mps(t).unwrap();
        assert_eq!(d.col_ub[0], 1000.0);
        assert_eq!(row(&d, 0), vec![(0, 1.0)]);
        assert_eq!(d.warnings.len(), 3);
    }

    #[test]
    fn rejects_unsupported() {
        let t = "NAME\nROWS\n N obj\nCOLUMNS\n a obj 1\nBOUNDS\n SC B a 3\nENDATA\n";
        assert!(parse_mps(t).is_err());
        let t = "NAME\nROWS\n N obj\nCOLUMNS\n a obj 1\nQUADOBJ\n a a 1\nENDATA\n";
        assert!(parse_mps(t).is_err());
    }

    /// 塊ごとに読んでも、塊の大きさ・改行の形によらず、文字列を渡したときと同じに読む。latin-1 の名前はその文字になる
    #[test]
    fn reads_in_chunks() {
        let want = format!("{:?}", parse_mps(&SMALL.replace("X1", "X\u{e9}")).unwrap());
        for nl in ["\n", "\r\n", "\r"] {
            let b: Vec<u8> = SMALL.replace("X1", "X\u{e9}").replace('\n', nl).chars().map(|c| c as u8).collect();
            for size in [1, 2, 3, 7, 64, b.len()] {
                let mut opened = 0;
                let d = parse_mps_from(|| {
                    opened += 1;
                    let mut it = b.chunks(size);
                    Ok(Lines::latin1(move |o| {
                        o.extend_from_slice(it.next().unwrap_or(&[]));
                        Ok(())
                    }))
                });
                assert_eq!(format!("{:?}", d.unwrap()), want, "{nl:?} {size}");
                assert_eq!(opened, 1);
            }
        }
    }

    /// 同じ (列, 行) の重複は足し、和が 0 のものは落とす。列が離れて 2 度現れても行の中は列番号の昇順
    #[test]
    fn sums_duplicates_and_sorts_split_columns() {
        let d = parse_mps("NAME\nROWS\n N obj\n G c\n G e\nCOLUMNS\n a c 1 e 2\n b c 3\n a c 0.5\n b e 4\n b e -4\n a obj 1\nENDATA\n").unwrap();
        assert_eq!((row(&d, 0), row(&d, 1)), (vec![(0, 1.5), (1, 3.0)], vec![(0, 2.0)]));
    }

    /// 名前の表: 伸ばしても、表を捨てて作り直しても、足した順の番号を返す
    /// 番号だけが違う名前で、表の中の探す長さの平均が小さい (散らばりが悪いと読み込みが遅くなる)
    #[test]
    fn names_spread_over_the_table() {
        for (what, name) in [
            ("8 字", (|i| format!("R{i:07}")) as fn(usize) -> String),
            ("7 字", |i| format!("C{i:06}")),
            ("短い", |i| format!("x{i}")),
            ("長い", |i| format!("flow#{}#{:03}", i / 1000, i % 1000)),
            ("前の番号", |i| format!("{i:08}_a")),
        ] {
            let mut t = Names::default();
            let n = 30_000;
            for i in 0..n {
                t.add(&name(i)).unwrap();
            }
            let mask = t.slots.len() - 1;
            let far: usize = t.slots.iter().enumerate().filter(|(_, &i)| i != Names::FREE).map(|(k, &i)| k.wrapping_sub(Names::hash(t.get(i as usize)) as usize) & mask).sum();
            // 一様に散れば、3/4 まで詰めた表でもずれの平均は 1.5
            assert!(far < 3 * n, "{what}: 平均のずれ {}", far as f64 / n as f64);
        }
    }

    #[test]
    fn names_keep_numbers() {
        let mut t = Names::default();
        for i in 0..1000 {
            assert_eq!(t.add(&format!("n{i}")), Ok(i));
        }
        assert_eq!(t.add("n7"), Err(7));
        t.close();
        assert_eq!(t.find("n7"), None);
        t.open();
        assert!((0..1000).all(|i| t.find(&format!("n{i}")) == Some(i)) && t.find("n1000").is_none());
    }
}
