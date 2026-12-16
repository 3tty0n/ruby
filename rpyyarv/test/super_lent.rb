# super with a block written at the site. Onto a host method the block is
# lent for the call and kept only when the host holds on to it
# (host_entry.org). Some targets below are prelude methods (Array#each,
# #find, #select, #all?, #map, #reject): break must end the super there too.

# Yields only: the lent Proc goes back to the pool after each call.
class Walk < Array
  def each_with_index
    sum = 0
    super { |x, i| sum += x * (i + 1) }
    sum
  end

  def cycle(n)
    sum = 0
    super(n) { |x| sum += x }
    sum
  end

  def each
    sum = 0
    super { |x| sum += x }
    sum
  end
end
w = Walk[1, 2, 3, 4, 5]
p w.each_with_index, w.cycle(2), w.each

# Kept by the host: Hash#initialize stores the default proc, Enumerator
# stores its generator. Many lent calls in between must not disturb them.
class Defaults < Hash
  def initialize(tag)
    super() { |h, k| h[k] = "#{tag}:#{k}" }
  end
end
class Gen < Enumerator
  def initialize(n)
    super() { |y| n.times { |i| y << i * n } }
  end
end
hs = (1..40).map { |i| Defaults.new(i) }
gs = (1..40).map { |i| Gen.new(i % 5 + 1) }
200.times { w.each_with_index; w.cycle(1) }
GC.start
GC.compact if GC.respond_to?(:compact)
p hs.map { |h| h[:a] }.last(3), hs[7][:zz], hs[7].default_proc.lambda?
p gs.first(5).map(&:to_a)
p gs[3].next, gs[3].next, gs[3].peek

# break, next, throw, raise and ensure out of a lent block (host targets),
# then break out of prelude targets.
class Ctl < Array
  def detect
    super { |x| break x * 100 if x > 2; false }
  end

  def each_slice(n)
    out = []
    super(n) { |sl| next if sl.first == 3; out << sl }
    out
  end

  def cycle(n)
    k = 0
    catch(:stop) do
      super(n) { |x| k += x; throw :stop, k if k >= 20 }
      :none
    end
  end

  def partition
    super { |x| raise ArgumentError, "bad #{x}" if x == 3; true }
  rescue ArgumentError => e
    e.message
  end

  def min_by
    super { |x| -x }
  ensure
    $ensured = true
  end

  def find
    super { |x| break x * 1000 if x > 3; false }
  end

  def all?
    super { |x| break :stopped if x == 2; true }
  end
end
c = Ctl[1, 2, 3, 4, 5]
p c.detect, c.each_slice(2), c.cycle(3), c.partition, c.min_by, $ensured
p c.find, c.all?

# The frame of the method that supers is captured from inside the block.
class Capture < Array
  def collect_procs
    procs = []
    v = 10
    each_with_index { |x, i| procs << proc { x + v + i } }
    objs = each_with_object([]) { |x, acc| acc << x }
    v = 20
    [procs.map(&:call), objs, flat_map]
  end

  def each_with_index
    super { |x, i| yield x, i }
  end

  def each_with_object(memo)
    super(memo) { |x, acc| yield binding.local_variable_get(:x) + 1, acc }
  end

  def flat_map
    keep = []
    scale = 3
    super { |x| keep << -> { x * scale }; [x] }
    scale = 4
    keep.map(&:call)
  end
end
p Capture[1, 2, 3].collect_procs

# Recursion: the block re-enters the same method, whose super lends again.
class Tree < Array
  def total
    s = 0
    each_entry { |x| s += x.is_a?(Tree) ? x.total : x }
    s
  end

  def each_entry
    super { |x| yield x }
  end
end
t = Tree[1, Tree[2, Tree[3, 4], 5], Tree[6, Tree[Tree[7]]]]
p t.total, t.total

# A nested host iterator inside a lent block, and a Fiber that suspends in it.
class Nest < Array
  def pairs
    out = []
    each_entry { |a| [:x, :y].each_with_index { |s, i| out << [a, s, i] } }
    out
  end

  def each_entry
    super { |x| yield x }
  end
end
p Nest[1, 2].pairs
f = Fiber.new do
  Nest[7, 8, 9].each_entry { |x| Fiber.yield x }
  :done
end
p f.resume, f.resume, f.resume, f.resume
en = Nest[4, 5].to_enum(:each_entry)
p en.next, en.next

# define_method through super: the body Proc must be kept.
class Definer < Module
  def define_method(name)
    super(name) { |*a| [name, a] }
  end
end
m = Definer.new
m.define_method(:hello)
m.define_method(:bye)
class UsesDefiner; end
UsesDefiner.include(m)
GC.start
200.times { w.cycle(1) }
p UsesDefiner.new.hello(1, 2), UsesDefiner.new.bye

# instance_exec through super.
class Exec
  def instance_exec(*a)
    super(*a) { |x| [self.class, x] }
  end
end
p Exec.new.instance_exec(5)

# Allocation and compaction during the lent call.
class Churn < Array
  def each_entry
    super do |x|
      GC.start if x % 50 == 0
      GC.compact if x == 100 && GC.respond_to?(:compact)
      Array.new(20) { x.to_s }
    end
  end
end
Churn.new(200) { |i| i }.each_entry
p :churned

# The block keeps working after the method returned, when the host kept it.
class Keep < Hash
  def initialize
    counter = 0
    super() { |h, k| counter += 1; h[k] = counter }
  end
end
k = Keep.new
p k[:a], k[:b], k[:a], k[:c]
