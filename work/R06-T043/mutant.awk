BEGIN {name = "you"}
      {name = $0}
END   {print "One for " name ", one for me."}
