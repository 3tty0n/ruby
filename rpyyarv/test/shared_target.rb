class SharedBase
  def score(i, extra:)
    i + extra
  end
end
class Left < SharedBase; end
class Right < SharedBase; end
class Other < SharedBase
  def score(i, extra:)
    i - extra
  end
end

# Reuse both call sites before and after the targets diverge.
def check_targets(objects, deltas)
  i = 0
  while i < 4000
    n = i % objects.size
    obj = objects[n]
    expected = i + deltas[n]
    raise unless obj.score(i, extra: 2) == expected
    args = [i]
    raise unless obj.score(*args, extra: 2) == expected
    i += 1
  end
end

left = Left.new
right = Right.new
check_targets([left, right], [2, 2])
check_targets([left, right, Other.new], [2, 2, -2])
class Right
  def score(i, extra:)
    i + 2 * extra
  end
end
GC.compact
check_targets([left, right], [2, 4])
class Right
  remove_method :score
end
check_targets([left, right], [2, 2])
def left.score(i, extra:)
  i + 3 * extra
end
check_targets([left, right], [6, 2])
puts :ok
