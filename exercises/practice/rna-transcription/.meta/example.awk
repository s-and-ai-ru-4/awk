BEGIN {
    FS = ""
    complement["G"] = "C"
    complement["C"] = "G"
    complement["A"] = "U"
    complement["T"] = "A"
}

{
    print transcribe_strand()
}

function transcribe_strand(    i, nucleotide, rna_strand) {
    rna_strand = ""
    # Invariant: rna_strand holds the RNA complement of the first i - 1 validated DNA nucleotides.
    for (i = 1; i <= NF; i++) {
        nucleotide = $i
        if (!(nucleotide in complement)) {
            print "Invalid nucleotide detected." > "/dev/stderr"
            exit 1
        }
        rna_strand = rna_strand complement[nucleotide]
    }
    return rna_strand
}
