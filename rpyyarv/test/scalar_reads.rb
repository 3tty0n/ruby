# frozen_string_literal: false

def weighted(x)
  pair = [x, 7]
  doubled = pair.first * 2
  doubled + pair.last
end

def shifted(x, offset)
  pair = [x, 4]
  other = pair
  (pair.first + offset - 3) * other.last
end

def widths
  text = "猫é"
  n = text.length - 1
  n + text.size
end

def late_index(x, index)
  pair = [x, 5]
  shifted = pair.first + 2
  tail = pair[index]
  [shifted, tail]
end

def checked_sum(x)
  pair = [x, 1]
  y = pair.first + 1
  y - pair.last
end

i = 0
while i < 4000
  raise unless weighted(i) == 2 * i + 7
  raise unless shifted(i, 5) == (i + 2) * 4
  raise unless widths == 3
  raise unless late_index(i, 1) == [i + 2, 5]
  raise unless checked_sum(i) == i
  i += 1
end

# Allocation or dispatch during arithmetic must take the original path.
p weighted(1 << 61), weighted(1 << 62), weighted(1.25)
p checked_sum((1 << 62) - 1)
p late_index(3, 0..1)

class Effect
  attr_reader :calls
  def initialize
    @calls = 0
  end
  def +(operand)
    @calls += 1
    10 + operand
  end
end
probe = Effect.new
p late_index(probe, 0..0).first, probe.calls
raise unless probe.calls == 1

# If a reader becomes observable, the earlier arithmetic result and the
# fresh receiver must both reach the original instructions.
class Array
  def last
    11
  end
end
p weighted(8), shifted(1, 3)
