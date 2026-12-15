# frozen_string_literal: false
# Exercise transient array reads, string operands, and references that escape
# into a growing array. Only the checksum should depend on the loop count.
items = []
out = ""
token = "token"
sum = 0
i = 0
while i < 1_000_000
  j = i & 1
  sum += [i, 2][j] + [i, 2].length + [5, 6][j]
  out << "x" if token == "token"
  items << token
  i += 1
end
puts sum + out.length + items.size
