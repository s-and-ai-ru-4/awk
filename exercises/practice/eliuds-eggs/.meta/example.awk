# Count the eggs: the number of 1 bits in the binary form of the input.
#
# Invariant of the loop: eggs + (number of 1 bits in remaining) always equals
# the number of 1 bits in the original input.  Each step moves the lowest bit
# of `remaining` into the tally and shifts it out, so when `remaining` reaches
# zero the tally is the answer.

function count_eggs(remaining,    eggs) {
    eggs = 0
    while (remaining > 0) {
        eggs += and(remaining, 1)        # lowest bit: 1 if an egg is there
        remaining = rshift(remaining, 1) # drop the bit just counted
    }
    return eggs
}

{
    print count_eggs(0 + $1)
}
