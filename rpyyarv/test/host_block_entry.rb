# Blocks entered from CRuby iterators (array.c, hash.c, enum.c, Kernel):
# every way out of the block, blocks that keep their frame, recursion and
# re-entry through one block, external enumeration, GC and compaction
# while the host holds the yielded words.

N = 200

# Plain shapes: one word, two words, a lone Array (autosplat), more words
# than parameters, fewer, and a keyword-taking block.
r = []
N.times do |i|
  r << [1, 2, 3].none? { |x| x > i }
  h = {a: 1, b: i}
  s = 0
  h.each_pair { |k, v| s += v }
  r << s
  r << [[1, 2], [3, 4]].each_with_object([]) { |(a, b), acc| acc << a + b }
  r << [[1, 2, 3]].map { |a, b| [a, b] }
  r << {x: 1}.map { |pair| pair }
  r << [1, 2].each_slice(1).map { |a, b, c| [a, b, c] }
  r << [1, 2].sum { |x, y = 5| x + y }
end
p r.uniq.size, r.last(7)

# break, next, redo, throw and raise out of a block a C method yields to.
r = []
N.times do |i|
  r << [1, 2, 3].each_with_index.map { |x, j| next x * 10 if j == 1; x }
  r << [1, 2, 3].none? { |x| break :broke if x == 2; false }
  r << {a: 1, b: 2}.each_pair { |k, v| break k if v == 2 }
  r << catch(:out) { [1, 2, 3].reverse_each.none? { |x| throw :out, x * 3 if x == 2 } }
  begin
    [1, 2].each_with_object(nil) { |x, _| raise IndexError, "at #{x}" if x == 2 }
  rescue IndexError => e
    r << e.message
  end
  tries = 0
  r << [5].map { |x| tries += 1; redo if tries < 3; x + tries }
end
p r.uniq

# ensure inside the block runs on every way out.
log = []
N.times do |i|
  [1].none? { begin; break if i % 3 == 0; raise "x" if i % 3 == 1; ensure; log << i % 3; end }
rescue RuntimeError
  log << :rescued
end
p log.tally

# A block that captures its frame: a Proc, a lambda and a binding made
# inside it outlive the C call and still see the block's locals.
procs = []
N.times do |i|
  [i].each_with_object(procs) do |x, acc|
    y = x * 2
    acc << proc { x + y } << lambda { y - x } << binding
  end
end
p procs.each_slice(3).map { |pr, la, b| [pr.call, la.call, b.local_variable_get(:y)] }.last(3)
GC.start
p procs.each_slice(3).sum { |pr, la, b| pr.call + la.call + b.local_variable_get(:x) }

# Recursion through the same block: the block calls a method that hands
# the same block to the C iterator again.
def walk(tree, &blk)
  tree.each_with_object(nil) { |node, _| node.is_a?(Array) ? walk(node, &blk) : blk.call(node) }
end
acc = []
N.times { walk([1, [2, [3, [4]]], 5]) { |v| acc << v } }
p acc.size, acc.first(5)

def depth_sum(n, &blk)
  return 0 if n == 0
  [n].sum { |x| blk.call(x) + depth_sum(n - 1, &blk) }
end
p depth_sum(50) { |x| x }

# A block re-entered from a nested C iterator, the inner block yielding to
# the outer one.
out = []
N.times do |i|
  [1, 2].each_with_object(out) do |x, o|
    {a: x}.each_pair { |k, v| [v, i].none? { |w| o << w; false } }
  end
end
p out.size, out.last(4)

# External enumeration: Enumerator#next runs the C iterator on a fiber;
# the block entry happens on that fiber's stack.
e = {a: 1, b: 2, c: 3}.each_pair
p [e.next, e.next, e.next]
begin
  e.next
rescue StopIteration
  p :stop
end
r = []
N.times do
  en = [3, 1, 2].each_with_index
  r << [en.next, en.peek, en.next]
end
p r.uniq
f = Fiber.new do
  [1, 2, 3].each_with_object([]) { |x, a| a << Fiber.yield(x * 10) }
end
r = [f.resume]
r << f.resume(:a) << f.resume(:b) << f.resume(:c)
p r
lazy = (1..Float::INFINITY).lazy.map { |x| x * 2 }.select { |x| x % 3 == 0 }
p lazy.first(4)

# GC and compaction while a C iterator holds the words it yields.
keep = []
N.times do |i|
  strs = Array.new(8) { |j| "s#{i}-#{j}" }
  strs.each_with_object(keep) do |s, k|
    GC.start if i % 50 == 0 && s.end_with?("-3")
    GC.compact if GC.respond_to?(:compact) && i % 97 == 0 && s.end_with?("-5")
    k << s.dup if s.end_with?("-7")
  end
end
p keep.size, keep.last

# A define_method body made from a block that went out to C, so the
# handle Proc is the method body; super from it, and its self.
class Base1
  def greet(x) = "base #{x}"
end
class Sub1 < Base1
  def self.make(&blk) = define_method(:greet, &blk)
  make { |x| "sub #{x} " + super(x) }
end
p Sub1.new.greet(1)
sym_blk = proc { |a| a * 3 }
Sub1.define_method(:triple, &sym_blk)
p Sub1.new.triple(4)

# instance_exec and instance_eval rebind self for a block C yields to.
class Box; def initialize(v) = @v = v; end
r = []
N.times { |i| r << Box.new(i).instance_exec(2) { |m| @v * m } }
p r.sum
