# Alternative approach for acronym: single-pass character-by-character state scanner
# Instead of splitting records into NF fields via FS = "[[:blank:]-]+" and mutating
# each field $i with gsub(/[^[:alpha:]]/, "", $i), this implementation scans the line
# left-to-right one character at a time using a boolean state flag (at_word_start)
# in O(1) auxiliary memory without allocating or rebuilding field arrays.

{
    result = ""
    at_word_start = 1
    len = length($0)

    for (pos = 1; pos <= len; pos++) {
        ch = substr($0, pos, 1)
        if (ch ~ /[[:blank:]-]/) {
            at_word_start = 1
        } else if (ch ~ /[[:alpha:]]/) {
            if (at_word_start) {
                result = result toupper(ch)
                at_word_start = 0
            }
        }
        # Any other non-letter punctuation (e.g. apostrophes, underscores, commas)
        # is ignored without resetting at_word_start.
    }

    print result
}
