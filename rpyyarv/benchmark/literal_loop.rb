# frozen_string_literal: false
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
