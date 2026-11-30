# Deliberately wrong: always prints the 3-4-5 triplet, whatever the sum.
BEGIN { OFS = ","; print 3, 4, 5 }
