BEGIN {
    digit = "8"
    doubled = digit * 2
    print doubled, doubled - (doubled > 9 ? 9 : 0)
    print "x" * 2
}
