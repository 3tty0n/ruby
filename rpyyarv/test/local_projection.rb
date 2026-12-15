# frozen_string_literal: false

def pick_local(x, index)
  pair = [x, :end]
  pair[index]
end

def add_local(x, sum)
  pair = [x, x + 1]
  sum + pair.last
end

def string_local
  str = "é猫"
  str.size
end

def hash_local(x)
  h = {a: 1, b: 2}
  x + h.length
end

def retained(x)
  pair = [x, x + 1]
  pair.last
  pair
end

def observed(x)
  pair = [x, :visible]
  pair.last
  binding.local_variable_get(:pair)
end

def captured(x)
  pair = [x, x + 1]
  pair.last
  proc { pair }
end

def indexed_by_self
  pair = [1, 2]
  pair[pair]
end

def conditional(x)
  pair = [:original]
  pair = [x, :new] if x
  pair.last
end

def guarded(x)
  pair = [x, :last]
  pair.last
end

i = 0
while i < 4000
  raise unless add_local(i, 3) == i + 4
  raise unless pick_local(i, 0) == i && pick_local(i, -1) == :end
  raise unless hash_local(i) == i + 2 && string_local == 2
  raise unless retained(i) == [i, i + 1]
  if i % 100 == 0
    raise unless observed(i) == [i, :visible]
  end
  raise unless captured(i).call == [i, i + 1]
  raise unless conditional(false) == :original && conditional(i) == :new
  raise unless guarded(i) == :last
  i += 1
end

# The new index type forces the reader to see the original array.
p pick_local(42, 0..1)
begin
  indexed_by_self
  raise "used previous local as index"
rescue TypeError
  puts "type error"
end

class Array
  def last
    self
  end
end

GC.compact
i = 0
while i < 4000
  a = guarded(i)
  raise unless a == [i, :last] && !a.equal?(guarded(i))
  i += 1
end
p guarded(42)
