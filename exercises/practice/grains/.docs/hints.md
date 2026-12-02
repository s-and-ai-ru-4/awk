# Choosing an approach for the grains exercise

There are two useful ways to represent the doubling rule:

- **Exponentiation (reference):** calculate the square directly as `2 ^ (square - 1)`. For square 3, this is `2 ^ 2 = 4`. It is compact and expresses the mathematical rule directly in `O(1)` arithmetic operations.
- **Repeated doubling (alternative):** start with one grain in a scalar accumulator (`grains = 1`) and multiply by two once for each step from square 1 to the requested square. For square 3: start at `1`, double to `2` (square 2), then double to `4` (square 3).

## Data representation and trade-offs

- **Numeric precision:** Standard IEEE 754 doubles lose exact integer precision above `2^53`, whereas the 64th square is `2^63` (`9223372036854775808`) and the board total is `2^64 - 1` (`18446744073709551615`). Both approaches require GNU awk's arbitrary-precision mode (`gawk -M`) for the board total so integer digits are preserved without rounding.
- **Extra work and memory:** Exponentiation computes the answer in constant time (`O(1)`). Repeated doubling performs `O(square)` multiplications (up to 64 iterations for `total`), so it trades extra loop iterations for a step-by-step recurrence; neither approach allocates array memory (both use `O(1)` scalar state).
- **When each is clearer:** The direct formula is shorter when only the final count is needed; the loop is clearer when teaching the recurrence or extending the program to log intermediate per-square counts. Both approaches must preserve the valid range (`1..64`) and report errors to `/dev/stderr`.
