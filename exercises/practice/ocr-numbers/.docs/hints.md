# Debugging hint

When an OCR digit is returned as `?`, compare the three input rows column by column with the exact three-row key used by the reference. A single missing pipe or underscore changes the key; keep the fourth (blank) row out of the lookup key.

## Avoiding glyph-mapping assumptions

Do not confuse glyphs that differ by a single middle or bottom-left segment (for example, `0` has a space in the middle cell and a pipe on the bottom-left, whereas `9` has an underscore in the middle cell and a space on the bottom-left).

Diagnostic 3x4 input to distinguish `0` from `9` and unreadable glyphs:

```text
 _ 
| |
|_|
   
```

Expected output: `0`.

By contrast, a 3x4 input with an incomplete pattern such as:

```text
   
  _
  |
   
```

is valid in size (4 rows, 3 columns) and must output `?` rather than guessing a digit.