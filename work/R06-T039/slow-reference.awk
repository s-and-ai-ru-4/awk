# Deliberately slow: lets the check interrupt a run while Bats is executing.
BEGIN { system("sleep 30") }
