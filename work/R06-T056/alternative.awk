{
    text = $0
    gsub(/[^[:alnum:]]/, "", text)
    text = tolower(text)
    len = length(text)
    if (len == 0) {
        print ""
        next
    }

    c = 1
    while (c * c < len) {
        c++
    }
    r = (c * (c - 1) >= len) ? c - 1 : c

    split(text, chars, "")
    out = ""
    for (col = 1; col <= c; col++) {
        chunk = ""
        for (row = 0; row < r; row++) {
            pos = row * c + col
            chunk = chunk (pos <= len ? chars[pos] : " ")
        }
        out = (col == 1 ? chunk : out " " chunk)
    }
    print out
}
