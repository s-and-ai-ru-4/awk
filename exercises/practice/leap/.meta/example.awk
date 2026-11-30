# Complexity (fixed-domain): O(1) time and O(1) space per single-year record ($1).
# Short-circuit evaluation executes 1 to 3 modulo checks (% 4, % 100, % 400) and
# 1 to 3 comparisons per record (at most 3 modulos total), with no loops or arrays.
$1 % 4 == 0 && ($1 % 100 != 0 || $1 % 400 == 0) {print "true"; next}
{print "false"}
