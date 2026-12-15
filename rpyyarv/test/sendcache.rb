# Reuse each site across a redefinition and a change of dynamic name.
class SendTarget
  def first(x, k:)
    x + k
  end

  def second(x, k:)
    x - k
  end
end

def check_sites(obj, name, expected, dynamic)
  args = [5]
  raise unless obj.first(5, k: 2) == expected
  raise unless obj.first(*args, k: 2) == expected
  raise unless obj.send(name, 5, k: 2) == dynamic
  raise unless obj.public_send(name, *args, k: 2) == dynamic
end

obj = SendTarget.new
check_sites(obj, :first, 7, 7)
check_sites(obj, :second, 7, 3)

class SendTarget
  def first(x, k:)
    x * k
  end
end

check_sites(obj, :first, 10, 10)
check_sites(obj, :second, 10, 3)

# Keep the first class hot while changing a secondary receiver.
class OtherTarget < SendTarget
end

other = OtherTarget.new
check_sites(other, :first, 10, 10)
class OtherTarget
  def first(x, k:)
    x + 2 * k
  end
end
check_sites(obj, :first, 10, 10)
check_sites(other, :first, 9, 9)

# A per-object change must not affect the other instance of the same class.
another = OtherTarget.new
def other.first(x, k:)
  x - 2 * k
end
check_sites(other, :first, 1, 1)
check_sites(another, :first, 9, 9)
puts 'ok'
