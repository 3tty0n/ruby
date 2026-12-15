# frozen_string_literal: false

def pick(a, b, i)
  [a, b][i]
end

def with_effects(log, i)
  [log << 1, log << 2][i]
end

def choose(i)
  [1, 2][i]
end

def count(x)
  [x, x].length
end

def compare(x)
  x == "token"
end

def write(x)
  x << "token"
end

def escape(x)
  [x, x]
end

a = Object.new
b = Object.new
out = ""
items = []
4000.times do |i|
  index = i & 1
  raise unless pick(a, b, index).equal?(index == 0 ? a : b)
  raise unless choose(index) == index + 1 && count(a) == 2
  raise unless [a, b].size == 2
  raise unless compare("token") && !compare("other")
  write(out)
  items << escape(i)
  # A consumer taking a single element still evaluates all producers.
  log = []
  raise unless with_effects(log, index).equal?(log) && log == [1, 2]
  last_pair = index + 6
  raise unless [a, b, a, b, a, b, a, b][last_pair].equal?(index == 0 ? a : b)
  raise unless [a, b, a, b, a, b, a, b, a].size == 9
  raise unless [][index].nil?
end
p out.length, items.first, items.last
p pick(a, b, -1).equal?(b), pick(a, b, -3), choose(2), choose(-2)
p pick(1, 2, 0..1), choose(0..1)
p items.first.equal?(items.last)
p write([])

# A host side copy must keep its original length and elements.
copy = items.dup
items << "extra"
GC.compact
p items.length, copy.length, copy.last, items.last
begin
  write("".freeze)
rescue FrozenError
  puts "frozen"
end

# The same hot sites now have to materialize a fresh receiver or argument.
class Array
  def length
    :overridden
  end
  def [](i)
    self
  end
end
p count(1), pick(1, 2, 0), choose(0)
p choose(0).equal?(choose(0))

class String
  def ==(arg)
    arg
  end
  def <<(arg)
    arg
  end
end
p compare("token").equal?(compare("token"))
p write("").equal?(write(""))
