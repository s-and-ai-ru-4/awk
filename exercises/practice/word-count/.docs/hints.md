# Hints

## Choosing a tokenization approach

AWK's `FPAT` can define what each field *is*: the reference pattern matches a
word, including an optional apostrophe suffix, and then counts those fields.
Another option is to use `split()` with a pattern for separators, then validate
each resulting fragment before counting it. For example, splitting
`Blue fish, blue!` on runs of characters other than letters, digits, or
apostrophes produces the fragments `Blue`, `fish`, `blue`, and empty fragments
around the punctuation. Ignore fragments that do not match the word shape and
lowercase the rest; the result is `blue: 2` and `fish: 1`.

The split-based approach makes delimiter handling explicit, but it materializes
a token array for each input record and needs a separate word-shape check.
Both approaches use an associative array for the counts. Choose the one whose
field or delimiter model is easiest to reason about for the punctuation and
contraction rules in this exercise.
