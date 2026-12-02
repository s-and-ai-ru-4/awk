{
    print $1 ", you are the " $2 suffix($2) " customer we serve today. Thank you!"
}

function suffix(number, last_two, last_digit) {
    # The 11th, 12th, and 13th are exceptions to the final-digit rule.
    last_two = substr(number, length(number) - 1)
    if (last_two >= 11 && last_two <= 13)
        return "th"

    last_digit = substr(number, length(number))
    if (last_digit == 1)
        return "st"
    if (last_digit == 2)
        return "nd"
    if (last_digit == 3)
        return "rd"
    return "th"
}
