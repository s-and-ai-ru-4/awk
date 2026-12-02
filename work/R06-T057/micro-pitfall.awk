BEGIN {
    a = 10 ^ 20
    b = a + 1
    print (a == b) ? "equal" : "different"
}
