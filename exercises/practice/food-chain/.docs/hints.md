# Hints

## Understanding the verse contract

Each verse (`1` through `8`) starts with the opening line for that animal and its specific exclamation line, then follows one of three continuation rules:

1. **`fly` (`1`):** Stops immediately after its two lines because its exclamation (`I don't know why she swallowed the fly. Perhaps she'll die.`) is already the closing refrain.
2. **`horse` (`8`):** Stops immediately after `She's dead, of course!` with no cumulative chain and no closing fly refrain.
3. **`spider` through `cow` (`2`–`7`):** Walks backward through the previous animals (`She swallowed the <outer> to catch the <inner>.`) and ends with the `fly` refrain — **with one special case**: whenever the inner target animal is `spider` (first encountered in verse `3`, `bird`), the line must include the relative clause `" that wriggled and jiggled and tickled inside her"` before the period.

## Small diagnostic input

If verses `1` (`fly`) and `2` (`spider`) pass while later verses fail, test verse `3` (`bird`) in isolation:

```sh
gawk -f food-chain.awk -v start=3 -v end=3
```

Notice the third line of expected output:

```text
I know an old lady who swallowed a bird.
How absurd to swallow a bird!
She swallowed the bird to catch the spider that wriggled and jiggled and tickled inside her.
She swallowed the spider to catch the fly.
I don't know why she swallowed the fly. Perhaps she'll die.
```

Verses `1` and `2` never catch the `spider` inside a `She swallowed ... to catch ...` line, so only `bird` (`start=3 -v end=3`) and higher cumulative verses expose a missing relative-clause special case for `spider`.
