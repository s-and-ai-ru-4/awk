BEGIN {
    len = split(num, digits, "")
    print len, digits[1] + 0, digits[2] ^ len, (digits[1] == 3 ? "numeric-eq" : "not-eq")
}
