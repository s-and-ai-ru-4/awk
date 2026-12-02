# Hints

## Choosing an approach

Two common AWK representations solve `crypto-square` cleanly with the same normalized input (`tolower` after stripping non-alphanumeric characters):

1. **Field-accumulator transposition (`NF=0` + `$chunk`)** — used in the reference implementation.
   - **Data representation:** Each output column is stored directly in AWK positional fields `$1`..`$cols`. After resetting `NF = 0`, a single flat pass over `i = 0 .. rows * cols - 1` appends each character (or `" "` padding when `i >= len`) to `$(1 + i % cols)`. A bare `print` then joins the fields using `OFS` (defaulting to `" "`).
   - **When it is clearer:** When you want concise, idiomatic AWK that avoids manual space joining and emits an empty line automatically when `len == 0` (`NF == 0`).
   - **Memory / work:** Single `O(rows * cols)` pass using `O(rows * cols)` storage inside `$0`'s field array, with a reliance on `OFS == " "` and `sqrt(len)` for rectangle sizing.

2. **Explicit array + nested `(col, row)` transposition** — an independent alternative.
   - **Data representation:** Splits the normalized string into a character array `chars[1..len]` and builds each column chunk in an outer `col = 1..c` loop and inner `row = 0..r-1` loop via `pos = row * c + col`, concatenating chunks explicitly with `" "` (and guarding `len == 0` to print `""`).
   - **When it is clearer:** When you want to keep `$0`, `NF`, and `OFS` untouched, avoid floating-point `sqrt()` sizing, or make the column-by-column reading order and trailing-space padding explicit while debugging.
   - **Memory / work:** Also `O(r * c)` time, but uses extra `O(len)` array memory (`chars[]`) plus string concatenation buffers for each chunk and output line.

## Small worked example

- **Empty / punctuation-only input:** `""` and `"... --- ..."` both normalize to length `0`, producing an empty ciphertext `""` (0 columns, 0 rows).
- **Single lowercase letter:** `"A"` normalizes to `"a"` (length `1`, `r = 1`, `c = 1`), giving `"a"`.
- **Padded rectangle (`"Chill out."`):**
  - Normalized text: `"chillout"` (`len = 8`), so `c = 3`, `r = 3` (`3 * 3 = 9 >= 8`).
  - Rows (`3 x 3`): `"chi"`, `"llo"`, `"ut "` (1 trailing space in the final cell).
  - Reading down columns left-to-right yields 3 chunks of length 3: `"clu hlt io "`.
