# A native hot in a loop keeps its answer right across a redefinition.
def probe(h, s, a, k) = [h[k], h.key?(k), s.getbyte(0), a.join, 1 == 1]

h = {a: 1}
s = "ab"
a = %w[x y]
before = 3000.times.map { probe(h, s, a, :a) }.uniq
class Hash
  def [](k) = :aref
  def key?(k) = :key
end
class String
  def getbyte(i) = :byte
end
class Array
  def join(*) = :join
end
class Integer
  def ==(o) = :eq
end
after = 3000.times.map { probe(h, s, a, :a) }.uniq
p before, after

# A probe whose #eql? is Ruby still reaches it from the native lookup.
class Key
  attr_reader :n
  def initialize(n) = @n = n
  def hash = @n.hash
  def eql?(o) = (o.is_a?(Key) || o.is_a?(Integer)) && o.hash == hash
end
$calls = 0
class Integer
  def eql?(o) = ($calls += 1; o.is_a?(Key) ? o.n == self : super)
end
d = {Key.new(1) => :k}
p 3000.times.map { d.delete(1) }.compact, $calls > 0

# The same through a prepended module: a chain move, not a def.
module Loose
  def eql?(o) = ($calls += 1; o.is_a?(Key) ? o.n == self : super)
end
$calls = 0
before = 3000.times.map { {Key.new("2") => :s}.delete("2") }.uniq
String.prepend(Loose)
p before, 3000.times.map { {Key.new("2") => :s}.delete("2") }.uniq, $calls > 0
