# AWK field values and numeric coercion

The reference reads the input through `$1`. AWK fields are text values, but when a field is used in a numeric comparison (`$1 < 1`) or arithmetic expression (`n / 2`, `3 * n + 1`, `n % 2`), AWK applies its numeric-string conversion rules.

Try this executable micro-example:

```sh
gawk 'BEGIN { field = "16"; print field / 2 }'
```

Expected output:

```text
8
```

Here the string value `"16"` is converted to the number `16` for division. In the Collatz reference, the same rule lets `$1` participate in `$1 < 1`, `% 2`, and `n / 2` without an explicit conversion function.

## Pitfall: numeric coercion is not input validation

When AWK converts a string to a number, it parses any leading numeric prefix and stops at the first non-numeric character (defaulting to `0` if there is no leading number). Try this contrasting micro-example:

```sh
gawk 'BEGIN { field = "16abc"; print (field < 1), field / 2 }'
```

Expected output:

```text
0 8
```

Because `"16abc"` starts with `16`, AWK coerces it to `16`: `field < 1` evaluates to `0` (false) and `field / 2` evaluates to `8`, silently ignoring `"abc"`. By contrast, `"16"` is a valid positive integer while `"16abc"` is malformed text, so `$1 < 1` catches `0` and `-15` (and pure non-numeric text like `"abc"` which coerces to `0`), but cannot reject trailing garbage on its own.

Language reference: [GNU awk manual — Conversion of Strings and Numbers](https://www.gnu.org/software/gawk/manual/html_node/Strings-And-Numbers.html).
