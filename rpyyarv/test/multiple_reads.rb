# frozen_string_literal: false

def alias_sum(x)
  pair = [x, x + 1]
  other = pair
  a = pair.first
  b = other.last
  a + b
end

def endpoints(x)
  pair = [x, x + 1]
  pair.first + pair.last
end

def indexed(x, index)
  pair = [x, :tail]
  a = pair[0]
  b = pair[index]
  [a, b]
end

def sizes
  text = "é猫"
  a = text.size
  b = text.length
  h = {one: 1}
  c = h.size
  d = h.empty?
  [a, b, c, d]
end

def overwrite_index(x)
  index = 0
  pair = [1, x]
  index = pair.first
  pair[index]
end

def escaped(x)
  pair = [x, 2]
  other = pair
  a = other.last
  other[0] = :changed
  [a, pair.first, pair.equal?(other)]
end

def late_miss(x)
  pair = [x, :last]
  other = pair
  a = pair.first
  b = other.last
  [a, b]
end

i = 0
while i < 4000
  raise unless alias_sum(i) == 2 * i + 1 && endpoints(i) == 2 * i + 1
  raise unless indexed(i, -1) == [i, :tail]
  raise unless sizes == [2, 2, 1, false]
  raise unless overwrite_index(i) == i
  raise unless escaped(i) == [2, :changed, true]
  raise unless late_miss(i) == [i, :last]
  i += 1
end
# A range on the second read must run the ordinary Array reader.
p indexed(5, 0..1)
GC.compact
class Array
  def last
    self
  end
end

i = 0
while i < 4000
  raise unless late_miss(i) == [i, [i, :last]]
  i += 1
end

class Array
  def first
    self
  end
end
both = late_miss(2)
raise unless both[0].equal?(both[1])
raise if both[0].equal?(late_miss(2)[0])
p both
