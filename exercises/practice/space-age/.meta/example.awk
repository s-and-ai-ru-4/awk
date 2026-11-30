# Complexity & Invariant:
# - Time: O(1) per record; Space: O(1) auxiliary memory.
# - Domain bound: Fixed 8-planet associative array (earth_ratio) initialized once in BEGIN (9 assignments),
#   followed by 1 hash lookup, 2 floating-point divisions, and 1 printf per valid input record (13 AWK ops total).
# - Invariant: Every valid planet key in earth_ratio maps to a strictly positive orbital period ratio in Earth years
#   (relative to 31,557,600 seconds), ensuring division is well-defined and total work is independent of age magnitude.
BEGIN {
    seconds_per_earth_year = 31557600

    earth_ratio["Mercury"] = 0.2408467
    earth_ratio["Venus"] = 0.61519726
    earth_ratio["Earth"] = 1.0
    earth_ratio["Mars"] = 1.8808158
    earth_ratio["Jupiter"] = 11.862615
    earth_ratio["Saturn"] = 29.447498
    earth_ratio["Uranus"] = 84.016846
    earth_ratio["Neptune"] = 164.79132
}

{
    if (earth_ratio[$1]) {
        printf("%.2f\n", ($2 / seconds_per_earth_year) / earth_ratio[$1])
    } else {
        print $1 " is not a planet" > "/dev/stderr"
        exit 1
    }
}
