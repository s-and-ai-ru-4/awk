{
    token_count = split($0, tokens, /[^[:alnum:]']+/)
    for (i = 1; i <= token_count; i++)
        if (tokens[i] ~ /^[[:alnum:]]+('[[:alpha:]]+)?$/)
            count[tolower(tokens[i])]++
}
END {
    for (word in count)
        printf "%s: %d\n", word, count[word]
}
