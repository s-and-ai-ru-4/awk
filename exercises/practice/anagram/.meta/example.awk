# These variables are initialized on the command line (using '-v'):
# - key

BEGIN {
    PROCINFO["sorted_in"] = "@val_str_asc"
    lower_key = tolower(key)
    comparitor = encode(lower_key)
}

# split creates one array entry per character. The configured sorted_in
# traversal orders those entries by value before concatenation; the work
# therefore includes ordering n characters (typically O(n log n)), plus
# the linear pass and the cost of building the resulting string.
function encode(word,    letters, i, encoded) {
    split(word, letters, "")
    for (i in letters)
        encoded = encoded letters[i]
    return encoded
}

# process the candidate words
{lower_word = tolower($0)}
lower_word != lower_key && encode(lower_word) == comparitor
