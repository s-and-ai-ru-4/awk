$1 == "total" {
    # The sum is 2^64 - 1; use gawk -M for arbitrary precision.
    grains = 1
    for (square = 1; square <= 64; square++)
        grains *= 2
    print grains - 1
    next
}
$1 < 1 || $1 > 64 {
    print "square must be between 1 and 64" > "/dev/stderr"
    exit 1
}
{
    grains = 1
    for (square = 1; square < $1; square++)
        grains *= 2
    print grains
}
