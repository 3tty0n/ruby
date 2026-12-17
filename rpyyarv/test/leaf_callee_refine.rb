class Leaf
  def initialize(x); @x = x; end
  def c; 42; end
  def x; @x; end
  def x=(v); @x = v; end
  def n; end
end

def hot(l, k)
  t = 0
  k.times { |i| l.x = i; t += l.c + l.x + (l.n ? 1 : 0) }
  t
end

l = Leaf.new(1)
p hot(l, 5000)

module Ref
  refine Leaf do
    def c; 100; end
    def x; -1; end
  end
end

module UseRef
  using Ref
  def self.run(l, k)
    t = 0
    k.times { |i| l.x = i; t += l.c + l.x + (l.n ? 1 : 0) }
    t
  end
end

p UseRef.run(l, 5000)
p hot(l, 5000)
class Leaf
  def n; true; end
end
p hot(l, 100), UseRef.run(l, 100)
