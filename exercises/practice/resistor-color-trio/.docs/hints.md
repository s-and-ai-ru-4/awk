# Hints

## AWK contract and representation

- **Input:** A single line on standard input whose first three whitespace-separated fields (`$1`, `$2`, `$3`) name the resistor color bands (for example, `<<< "orange orange black"` in `test-resistor-color-trio.bats`). Any extra fields (`$4`, `$5`, ...) are ignored.
- **Band ordering:** Band order is positional: `$1` is the tens digit, `$2` is the ones digit, and `$3` is the base-10 exponent (`(v1 * 10 + v2) * 10^v3`). Reordering the three bands changes the resistance.
- **Output and unit scaling:** Prints `"<value> <unit>"` on standard output with exit status `0`, scaling downward by factors of `1000` while the value is non-zero and divisible by `1000` (`ohms`, `kiloohms`, `megaohms`, `gigaohms`).
- **Error requirement:** If any of the first three bands (`$1`, `$2`, or `$3`) is not one of the 10 lowercase band names (`black` through `white`), the program must exit non-zero and emit an error message.

## Walkthrough of selected cases

| Test case | Input (`$1 $2 $3`) | Base value in ohms | Metric scaling | Expected output |
| --- | --- | --- | --- | --- |
| `Orange and orange and black` | `"orange orange black"` | `(3 * 10 + 3) * 10^0 = 33` | `33 % 1000 != 0` (no shift) | `"33 ohms"` |
| `Blue and grey and brown` | `"blue grey brown"` | `(6 * 10 + 8) * 10^1 = 680` | `680 % 1000 != 0` (no shift) | `"680 ohms"` |
| `Red and black and red` | `"red black red"` | `(2 * 10 + 0) * 10^2 = 2000` | `2000 / 1000 = 2` (1 shift -> `kilo`) | `"2 kiloohms"` |

Notice how `Red and black and red` differs from `Blue and grey and brown`: `680` has fewer than three trailing zeros (`680 % 1000 != 0`) so it stays in `ohms`, whereas `2000` is an exact multiple of `1000` (2 from `black` contributing a trailing `0` plus `10^2` from `red`) so it scales to `2 kiloohms`.

## Decision table

| Input condition on `$1`, `$2`, `$3` | Required output | Exit status |
| --- | --- | --- |
| Valid 3 bands; `ohms == 0` (`black black black`) or `ohms % 1000 != 0` | `"<ohms> ohms"` | `0` |
| Valid 3 bands; `ohms > 0` and divisible by `10^3` (`10^6`, `10^9`) | Divide by `1000` repeatedly; `"<scaled> kiloohms"` / `"megaohms"` / `"gigaohms"` | `0` |
| Valid first 3 bands plus extra trailing band(s) (`$4+`) | Compute from `$1`, `$2`, `$3` only; ignore `$4+` | `0` |
| Invalid color name in `$1`, `$2`, or `$3` | Non-empty error message | Non-zero (`1`) |

## Unspecified behavior (outside the contract)

The exercise specification and `test-resistor-color-trio.bats` only define single-line lowercase color names of three or more whitespace-separated fields and do **not** require extra coercion, ordering, or exception rules for:

- **Zero-byte EOF (`printf ''`):** Supplies zero records to AWK, so a bare `{ ... }` block produces no output with exit status `0`.
- **Uppercase or hyphenated inputs (e.g. `"Orange orange black"` or `"orange-orange-black"`):** Case folding and hyphen splitting are not required by the specification; the reference treats them as invalid color tokens.
- **Fewer than three fields (e.g. `"orange orange"`):** `$3` is `""`, which is outside the valid 3-band contract.
- **Multi-line input:** The suite passes one resistor per invocation; behavior across multiple input lines is unspecified.
