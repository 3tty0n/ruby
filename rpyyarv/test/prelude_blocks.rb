# Prelude block iterators (Array#sum/find/reject/rindex/delete_if/select!,
# Enumerable#all?/each_cons/max_by, Range#bsearch, Mutex#synchronize)
# against CRuby's C ones. Hash#each_value/reject/delete_if/transform_keys
# and the Enumerable three on a Hash stay CRuby's; their sections check that
# they still answer, raise and see updates as CRuby does. Output must be
# identical under CRuby, rpyyarv and rpyyarv-jit; every section also runs
# enough times to be traced, and must answer the same each time.

def try
  [:ok, yield]
rescue Exception => e
  [e.class, e.message]
end

def insp(e)
  e.inspect
end

class Multi
  include Enumerable
  def each
    yield 1, :x
    yield 2, :y
    yield
    yield [3, :z]
    self
  end
end

class Single
  include Enumerable
  def initialize(*a) = @a = a
  def each(&b) = (@a.each(&b); self)
end

class SizedEach
  include Enumerable
  def each
    yield 1
    yield 2
    yield 3
    self
  end
  def size = 3
end

class BadSize < SizedEach
  def size = :many
end

class RaisingSize < SizedEach
  def size = raise("size called")
end

class Sub < Array; end
class SubEach < Array
  def each
    super { |x| yield x * 10 }
  end
end
class HSub < Hash; end
class HSubEach < Hash
  def each
    super { |k, v| yield k, v * 2 }
  end
end

class Cmp
  attr_reader :n
  def initialize(n) = @n = n
  def <=>(o) = o.is_a?(Cmp) ? @n <=> o.n : nil
  def ==(o) = o.is_a?(Cmp) && o.n == @n
  def inspect = "C#{@n}"
end

# --- Array#sum ---------------------------------------------------------

def sums
  r = []
  r << [1, 2, 3].sum { |x| x * 2 }
  r << [1, 2, 3].sum(10) { |x| x * 2 }
  r << [].sum { |x| x }
  r << [].sum(5) { |x| x }
  r << [].sum(5.0) { |x| x }
  r << [2**62, 2**62, 2**62].sum { |x| x }
  r << [2**64, 1, -2**64].sum { |x| x }
  r << [4611686018427387903, 1].sum { |x| x }
  r << [1, 2].sum { |x| Rational(x, 3) }
  r << [1, 2].sum(Rational(1, 2)) { |x| x }
  r << [Rational(1, 2), Rational(1, 2)].sum { |x| x }
  r << [1, 2].sum(1r) { |x| 2 }
  r << ([0.1] * 10).sum { |x| x }
  r << ([0.1] * 10).sum
  r << ([0.1] * 10).sum(0.0) { |x| x }
  r << [0.1, 0.2, 0.3].sum { |x| x }
  r << [3, 0.1, 0.2, 0.3].sum { |x| x }
  r << [0.1, 3, 0.2, Rational(1, 3), 2**70].sum { |x| x }
  r << [1, 2].sum { |x| x + 0.5 }
  r << [1, 2].sum(0.5) { |x| x }
  r << [1e100, 1.0, -1e100].sum { |x| x }
  r << [Float::NAN, 1.0].sum { |x| x }.nan?
  r << [1.0, Float::NAN].sum { |x| x }.nan?
  r << [Float::INFINITY, 1.0].sum { |x| x }
  r << [1.0, Float::INFINITY, 2.0].sum { |x| x }
  r << [Float::INFINITY, -Float::INFINITY].sum { |x| x }.nan?
  r << [-Float::INFINITY, 1.0, -Float::INFINITY].sum { |x| x }
  r << [Float::INFINITY, Float::NAN].sum { |x| x }.nan?
  r << [Float::NAN, Float::INFINITY].sum { |x| x }.nan?
  r << [1.5, 2].sum { |x| x }
  r << try { [1.5, "a"].sum { |x| x } }
  r << try { [1.5, 2.5, "a"].sum { |x| x } }
  r << try { [1, "a"].sum { |x| x } }
  r << try { [1, nil].sum { |x| x } }
  r << try { ["a", "b"].sum("") { |x| x } }
  r << try { ["a", "b"].sum { |x| x } }
  r << try { [[1], [2]].sum([]) { |x| x } }
  r << try { [1, 2].sum(nil) { |x| x } }
  r << try { [1, 2].sum("x") { |x| x } }
  r << [Complex(1, 2), 3].sum { |x| x }
  r << [1, 2].sum(Complex(1, 1)) { |x| x }
  r << [1.0, Complex(1, 1)].sum { |x| x }
  r << [1, 2.0, "1/2".to_r].sum { |x| x }
  r << try { [1, 2, 3].sum(1, 2) { |x| x } }
  r << try { [1, 2, 3].sum(1, 2) }
  r << [1, 2, 3].sum
  r << [1, 2, 3].sum(10)
  r << [0.1, 0.2, 0.3].sum
  r << [0.1, 0.2, 0.3].sum(1)
  r << ["a", "b"].sum("")
  r << [1, 2, 3].sum(&:succ)
  r << [1, 2, 3].sum(&->(x) { x * 3 })
  r << [1, 2, 3].sum(&:to_f)
  r << [[1, 2], [3, 4]].sum { |a, b| a * b }
  r << [[1, 2], [3, 4]].sum { |a| a.first }
  r << ["1", "22"].sum { |s| s.size }
  # The block runs once per element, in order, whatever the types.
  log = []
  r << [1, 2.5, 3, "x"].sum("") { |x| log << x; x.to_s }
  r << log
  log = []
  r << [1, 2, 3].sum { |x| log << x; x }
  r << [1.0, 2, 3].sum { |x| log << x; x }
  r << [1, 2.5, 3].sum(0.0) { |x| log << x; x }
  r << log
  log = []
  r << [1, 2.5, 3].sum(0.0) { |x| log << x; x * 2 }
  r << log
  # break / next / exceptions
  r << [1, 2, 3].sum { |x| break :out if x == 2; x }
  r << [1, 2, 3].sum { |x| next 7 if x == 2; x }
  r << [1, 2.0, 3].sum { |x| break :out2 if x == 3; x }
  r << try { [1, 2, 3].sum { |x| raise "boom" if x == 3; x } }
  r << try { [1.5, 2, 3].sum { |x| raise IndexError, "boom" if x == 3; x } }
  # mutation of the receiver while it is summed
  a = [1, 2, 3]
  r << a.sum { |x| a << 10 if a.size < 5; x }
  a = [1, 2, 3, 4]
  r << a.sum { |x| a.pop; x }
  a = [1.5, 2, 3, 4]
  r << a.sum { |x| a.pop; x }
  a = [1, 2, 3]
  r << a.sum { |x| a.clear; x }
  # subclasses, redefinition, send
  r << Sub.new([1, 2, 3]).sum { |x| x * 2 }
  r << SubEach.new([1, 2, 3]).sum { |x| x * 2 }
  r << [1, 2, 3].send(:sum) { |x| x * 2 }
  r << [1, 2, 3].public_send(:sum, 1) { |x| x * 2 }
  r << [1, 2, 3].method(:sum).call { |x| x * 2 }
  r << [1, 2, 3].method(:sum).unbind.bind([4, 5]).call { |x| x * 2 }
  r << Array.instance_method(:sum).bind_call([1, 2]) { |x| x }
  r << [1, 2, 3].freeze.sum { |x| x }
  r
end

class SumSuper < Array
  def sum(*a, &b) = [:sub, super]
end

def sums_super
  [SumSuper.new([1, 2]).sum { |x| x + 1 }, SumSuper.new([1, 2]).sum, SumSuper.new([1.5, 2]).sum(1) { |x| x }]
end

# --- Array#find ---------------------------------------------------------

def finds
  r = []
  a = [1, 2, 3, 4]
  r << a.find { |x| x > 2 }
  r << a.detect { |x| x > 9 }
  r << a.find(-> { :none }) { |x| x > 9 }
  r << a.find(proc { :none }) { |x| x > 2 }
  r << a.find(nil) { |x| x > 9 }
  r << a.find(-> { nil }) { |x| x > 9 }
  r << a.find(-> { false }) { |x| x > 9 }
  r << try { a.find(1) { |x| x > 9 } }
  r << try { a.find(Object.new) { |x| x > 9 } }.first
  r << try { a.find(1, 2) { |x| x } }
  r << insp(try { a.find(1, 2) })
  r << insp(a.find)
  r << insp(a.detect)
  r << a.find(-> { 1 }).class
  r << a.find.next
  r << a.detect.size
  r << a.find.each { |x| x == 3 }
  r << a.find(-> { :z }).each { |x| x == 33 }
  r << a.find { |x| break :b if x == 2; false }
  r << a.find { |x| next false if x == 2; x == 3 }
  r << try { a.find { |x| raise "boom" if x == 2; false } }
  r << [].find { |x| x }
  r << [].find(-> { 5 }) { |x| x }
  r << [nil, false, 0].find { |x| x }
  r << [[1, 2], [3, 4]].find { |a, b| b == 4 }
  r << [[1, 2], [3, 4]].find { |a| a.first == 3 }
  r << a.find(&:even?)
  r << a.find(&->(x) { x == 4 })
  # a growing and a shrinking receiver
  g = [1, 2]
  r << g.find { |x| g << x + 10 if g.size < 6; x > 12 }
  s = [1, 2, 3, 4]
  r << s.find { |x| s.pop; x > 2 }
  r << Sub.new([1, 2, 3]).find { |x| x > 1 }
  r << SubEach.new([1, 2, 3]).find { |x| x > 1 }
  r << a.send(:find) { |x| x > 1 }
  r << a.method(:find).call { |x| x > 1 }
  r << a.method(:detect).unbind.bind([7, 8]).call { |x| x > 7 }
  r
end

# --- Array#reject -------------------------------------------------------

def rejects
  r = []
  a = [1, 2, 3, 4, 5]
  r << a.reject { |x| x.odd? }
  r << a.reject { |x| true }
  r << a.reject { |x| false }
  r << [].reject { |x| true }
  r << [nil, false, 1].reject { |x| x }
  r << a.reject { |x| next true if x == 2; false }
  r << a.reject { |x| break :b if x == 3; false }
  r << try { a.reject { |x| raise "boom" if x == 3; false } }
  r << a
  r << insp(a.reject)
  r << a.reject.size
  r << a.reject.with_index { |x, i| i > 1 }
  r << Sub.new([1, 2, 3]).reject { |x| x == 2 }.class
  r << SubEach.new([1, 2, 3]).reject { |x| x == 20 }
  r << a.frozen?
  r << [1, 2, 3].freeze.reject { |x| x == 2 }
  r << [[1, 2], [3, 4]].reject { |a, b| b == 4 }
  r << [[1, 2], [3, 4]].reject { |a| a == [1, 2] }
  r << a.reject(&:even?)
  r << a.reject(&->(x) { x > 2 })
  g = [1, 2, 3]
  r << g.reject { |x| g << x * 10 if g.size < 6; false }
  s = [1, 2, 3, 4, 5]
  r << s.reject { |x| s.pop; false }
  c = [1, 2, 3]
  r << c.reject { |x| c.clear; false }
  r << try { a.reject(1) { } }
  r << a.send(:reject) { |x| x > 2 }
  r << a.method(:reject).call { |x| x > 2 }
  r
end

# --- Array#rindex -------------------------------------------------------

def rindexes
  r = []
  a = [1, 2, 3, 2, 1]
  r << a.rindex { |x| x == 2 }
  r << a.rindex { |x| x == 9 }
  r << a.rindex(2)
  r << a.rindex(9)
  r << a.rindex(Float::NAN)
  n = Float::NAN
  r << [n].rindex(n)
  r << [1.0].rindex(1)
  r << [].rindex { true }
  r << [].rindex(1)
  r << insp(a.rindex)
  r << a.rindex.size
  r << a.rindex.with_index { |x, i| x == 2 }
  r << try { a.rindex(1, 2) }
  r << try { a.rindex(1, 2) { } }
  r << a.rindex { |x| break :b }
  r << a.rindex { |x| next false }
  r << try { a.rindex { |x| raise "boom" } }
  r << a.rindex(&:nil?)
  r << a.rindex(&->(x) { x == 3 })
  r << [[1, 2], [3, 4]].rindex { |a, b| b == 2 }
  r << [nil, nil].rindex(nil)
  r << [false].rindex { |x| x }
  s = [1, 2, 3, 4, 5]
  r << s.rindex { |x| s.clear; false }
  s = [1, 2, 3, 4, 5]
  r << s.rindex { |x| s.pop; x == 2 }
  s = [1, 2, 3, 4, 5]
  r << s.rindex { |x| s.shift; x == 1 }
  s = [1, 2, 3]
  r << s.rindex { |x| s.push(5, 6); x == 2 }
  r << Sub.new([1, 2, 1]).rindex { |x| x == 1 }
  r << a.send(:rindex) { |x| x == 3 }
  r << a.method(:rindex).call { |x| x == 3 }
  o = Object.new
  def o.==(x) = true
  r << [1, 2, 3].rindex(o)
  r << [o, 2].rindex(5)
  r
end

# --- Array#delete_if / select! ------------------------------------------

def delete_ifs
  r = []
  a = [1, 2, 3, 4, 5, 6]
  r << a.delete_if { |x| x.even? }
  r << a
  r << a.delete_if { |x| false }
  r << a.delete_if { |x| true }
  r << a
  r << [].delete_if { |x| true }
  r << insp([1, 2].delete_if)
  r << [1, 2, 3].delete_if.size
  r << [1, 2, 3, 4].delete_if.with_index { |x, i| i.odd? }
  # break and exceptions keep what was filtered and leave the tail alone
  a = [1, 2, 3, 4, 5, 6]
  r << a.delete_if { |x| break :b if x == 4; x.odd? }
  r << a
  a = [1, 2, 3, 4, 5, 6]
  r << try { a.delete_if { |x| raise "boom" if x == 5; x.even? } }
  r << a
  a = [1, 2, 3, 4]
  r << try { a.delete_if { |x| raise "first" } }
  r << a
  a = [1, 2, 3, 4]
  r << a.delete_if { |x| next true if x == 1; false }
  a = [1, 2, 3, 4]
  r << catch(:t) { a.delete_if { |x| throw :t, :thrown if x == 3; true } }
  r << a
  # frozen receivers
  f = [1, 2, 3].freeze
  r << try { f.delete_if { |x| false } }
  r << try { f.delete_if { |x| true } }
  r << try { [].freeze.delete_if { |x| true } }
  r << insp(f.delete_if)
  # the block freezes or shrinks or grows the receiver
  a = [1, 2, 3, 4]
  r << try { a.delete_if { |x| a.freeze if x == 3; x.even? } }
  r << a
  a = [1, 2, 3, 4, 5]
  r << a.delete_if { |x| a.pop; x == 1 }
  r << a
  a = [1, 2, 3, 4, 5]
  r << a.delete_if { |x| a.clear if x == 3; false }
  r << a
  a = [1, 2, 3]
  r << a.delete_if { |x| a << 9 if a.size < 5; x == 1 }
  r << a
  a = [1, 2, 3, 4, 5]
  r << a.delete_if { |x| a.shift if x == 2; x.odd? }
  r << a
  r << try { [1, 2].delete_if(1) { } }
  # select! / filter! / keep_if / reject!
  a = [1, 2, 3, 4, 5, 6]
  r << a.select! { |x| x.even? }
  r << a
  r << a.select! { |x| true }
  r << a.filter! { |x| true }
  r << a.select! { |x| false }
  r << a
  r << [].select! { |x| true }
  r << insp([1, 2].select!)
  r << insp([1, 2].filter!)
  r << [1, 2, 3].select!.size
  a = [1, 2, 3, 4, 5, 6]
  r << a.select! { |x| break :b if x == 4; x.odd? }
  r << a
  a = [1, 2, 3, 4, 5, 6]
  r << try { a.filter! { |x| raise "boom" if x == 5; x.even? } }
  r << a
  f = [1, 2, 3].freeze
  r << try { f.select! { |x| true } }
  r << try { f.filter! { |x| false } }
  r << try { [].freeze.select! { |x| true } }
  r << insp(f.select!)
  a = [1, 2, 3, 4]
  r << try { a.select! { |x| a.freeze if x == 3; x.odd? } }
  r << a
  a = [1, 2, 3, 4, 5]
  r << a.select! { |x| a.pop; x != 1 }
  r << a
  a = [1, 2, 3, 4, 5]
  r << a.select! { |x| a.clear if x == 3; true }
  r << a
  r << [[1, 2], [3, 4]].select! { |a, b| b == 4 }
  r << [3, 4].select!(&:even?)
  r << [3, 4].select!(&->(x) { x == 3 })
  r << Sub.new([1, 2, 3]).select! { |x| x > 1 }.class
  r << Sub.new([1, 2, 3]).delete_if { |x| x > 1 }.class
  r << [1, 2, 3].dup.keep_if { |x| x > 1 }
  r << [1, 2, 3].dup.reject! { |x| x > 1 }
  r << [1, 2, 3].dup.reject! { |x| x > 5 }
  r << [1, 2, 3].send(:select!) { |x| false }
  r << [1, 2, 3].method(:delete_if).call { |x| x == 2 }
  r << [1, 2, 3].method(:filter!).call { |x| x == 2 }
  r
end

# --- Enumerable#all? ------------------------------------------------------

def alls
  r = []
  h = { a: 1, b: 2 }
  r << h.all? { |k, v| v > 0 }
  r << h.all? { |k, v| v > 1 }
  r << h.all? { |kv| kv.is_a?(Array) }
  r << h.all? { |k| k.is_a?(Symbol) }
  r << h.all? { |*a| a.size == 1 }
  r << h.all? { |k, v = 5, z = 6| v.is_a?(Integer) }
  r << h.all?
  r << {}.all?
  r << {}.all? { false }
  r << h.all?(Array)
  r << h.all?([:a, 1])
  r << h.all?(Symbol)
  r << insp(h.all?(&:frozen?))
  r << h.all?(&->(kv) { kv.size == 2 })
  r << try { h.all?(&->(k, v) { v > 0 }) }
  r << h.all? { |k, v| break :b }
  r << h.all? { |k, v| next true }
  r << try { h.all? { |k, v| raise "boom" } }
  r << try { h.all?(1, 2) }
  r << (1..4).all? { |x| x > 0 }
  r << (1..4).all? { |x| x > 1 }
  r << (1..4).all?(Integer)
  r << (1..4).all?(2..4)
  r << (1...1).all? { false }
  r << ("a".."c").all? { |x| x < "d" }
  r << (1..).all? { |x| x < 5 }
  r << (1..3).each_entry.all? { |x| x > 0 }
  r << Struct.new(:a, :b).new(1, 2).all? { |x| x > 0 }
  r << Struct.new(:a, :b).new(1, nil).all?
  r << [1, 2].each.all? { |x| x > 0 }
  r << [[1, 2], [3, 4]].each.all? { |a, b| b > a }
  r << [1, nil].each_with_index.all? { |x, i| i < 2 }
  r << [1, 2].each_with_index.all? { |x, i| x > i }
  r << [1, 2].each_with_index.all? { |x| x.is_a?(Array) }
  # a user each yielding several values, none, and an array
  m = Multi.new
  r << m.all? { |*a| a.size < 3 }
  r << m.all? { |a| a.nil? || a.is_a?(Integer) || a.is_a?(Array) }
  r << m.all? { |a, b| true }
  log = []
  m.all? { |*a| log << a; true }
  r << log
  log = []
  m.all? { |a, b| log << [a, b]; true }
  r << log
  log = []
  m.all? { |a| log << a; true }
  r << log
  r << m.all?
  r << m.all?(Integer)
  log = []
  m.all?(Class.new { define_method(:===) { |x| log << x; true } }.new)
  r << log
  r << Single.new(1, 2, 3).all? { |x| x > 0 }
  r << Single.new(1, nil, 3).all?
  r << Single.new(1, 2, 3).all?(1..3)
  r << Single.new.all?
  r << Single.new(1, 2, 3).all? { |x| break x if x == 2; true }
  r << Single.new(1, 2, 3).all?(&:odd?)
  # redefined each, subclasses
  r << HSub[a: 1].all? { |k, v| v == 1 }
  r << HSubEach[a: 1].all? { |k, v| v == 2 }
  r << SubEach.new([1, 2]).all? { |x| x > 5 }
  r << Sub.new([1, 2]).all? { |x| x > 0 }
  # growing receiver
  g = [1, 2]
  r << g.each.all? { |x| g << 5 if g.size < 4; x < 9 }
  g = [1, 2, 3, 4]
  r << g.each.all? { |x| g.pop; true }
  r << h.send(:all?) { |k, v| v }
  r << h.method(:all?).call { |k, v| v }
  r << Enumerable.instance_method(:all?).bind_call(Single.new(1)) { |x| x }
  r
end

# --- Enumerable#each_cons -------------------------------------------------

def each_conses
  r = []
  a = [1, 2, 3, 4, 5]
  out = []
  r << a.each_cons(2) { |x, y| out << x * y }
  r << out
  out = []
  a.each_cons(2) { |x| out << x }
  r << out
  r << out.map(&:object_id).uniq.size
  out = []
  a.each_cons(3) { |*x| out << x }
  r << out
  out = []
  a.each_cons(3) { |x, *y| out << [x, y] }
  r << out
  out = []
  a.each_cons(1) { |x| out << x }
  r << out
  out = []
  a.each_cons(5) { |x| out << x }
  r << out
  out = []
  a.each_cons(6) { |x| out << x }
  r << out
  r << a.each_cons(9) { }
  r << [].each_cons(1) { }
  out = []
  a.each_cons(2) { |x| out << x.frozen? }
  r << out
  # mutating the yielded array does not leak into the next window
  out = []
  a.each_cons(2) { |x| x << :m; out << x.dup }
  r << out
  out = []
  a.each_cons(3) { |x, y, z| out << x + y + z }
  r << out
  # errors
  r << try { a.each_cons(0) { } }
  r << try { a.each_cons(-1) { } }
  r << try { a.each_cons(0) }
  r << try { a.each_cons }
  r << try { a.each_cons(1, 2) { } }
  r << try { a.each_cons(nil) { } }
  r << try { a.each_cons("2") { } }
  r << try { a.each_cons(2**70) { } }
  out = []
  r << try { a.each_cons(2.9) { |x| out << x } }
  r << out
  out = []
  r << try { a.each_cons(2r) { |x| out << x } }
  r << out
  # no block
  r << insp(a.each_cons(2))
  r << a.each_cons(2).size
  r << a.each_cons(5).size
  r << a.each_cons(9).size
  r << [].each_cons(2).size
  r << a.each_cons(2).to_a
  r << a.each_cons(2).map { |x, y| y - x }
  r << a.each_cons(2).with_index.map { |(x, y), i| [x, y, i] }
  r << a.each_cons(2).next
  r << Single.new(1, 2, 3).each_cons(2).size
  r << SizedEach.new.each_cons(2).size
  # break / next / exceptions
  r << a.each_cons(2) { |x, y| break [x, y] if x == 2 }
  r << a.each_cons(2) { |x, y| next }
  r << try { a.each_cons(2) { |x, y| raise "boom" if x == 3 } }
  # hashes, ranges, structs, user enumerables
  out = []
  { a: 1, b: 2, c: 3 }.each_cons(2) { |x, y| out << [x, y] }
  r << out
  out = []
  { a: 1, b: 2, c: 3 }.each_cons(2) { |x| out << x }
  r << out
  out = []
  (1..5).each_cons(2) { |x, y| out << x + y }
  r << out
  out = []
  Single.new(1, 2, 3, 4).each_cons(3) { |x| out << x }
  r << out
  out = []
  Multi.new.each_cons(2) { |x| out << x }
  r << out
  out = []
  Multi.new.each_cons(2) { |x, y| out << [x, y] }
  r << out
  out = []
  Multi.new.each_cons(5) { |x| out << x }
  r << out
  out = []
  r << SizedEach.new.each_cons(2) { |x| out << x }.class
  r << out
  out = []
  r << SizedEach.new.each_cons(4) { |x| out << x }.class
  r << out
  out = []
  r << BadSize.new.each_cons(2) { |x| out << x }.class
  r << out
  out = []
  r << BadSize.new.each_cons(9) { |x| out << x }.class
  r << out
  r << try { RaisingSize.new.each_cons(2) { } }
  out = []
  Sub.new([1, 2, 3]).each_cons(2) { |x| out << x }
  r << out
  out = []
  SubEach.new([1, 2, 3]).each_cons(2) { |x| out << x }
  r << out
  out = []
  HSubEach[a: 1, b: 2].each_cons(2) { |x| out << x }
  r << out
  out = []
  g = [1, 2, 3]
  g.each_cons(2) { |x| out << x; g << 9 if g.size < 5 }
  r << out
  out = []
  s = [1, 2, 3, 4, 5]
  s.each_cons(2) { |x| out << x; s.pop }
  r << out
  out = []
  Struct.new(:a, :b, :c).new(1, 2, 3).each_cons(2) { |x| out << x }
  r << out
  out = []
  Set[1, 2, 3].each_cons(2) { |x, y| out << [x, y] }
  r << out
  out = []
  [1, 2, 3].each.each_cons(2) { |x| out << x }
  r << out
  out = []
  [1, 2, 3].each_slice(2).each_cons(1) { |x| out << x }
  r << out
  out = []
  (1..3).each_entry.each_cons(2) { |x| out << x }
  r << out
  r << Set[1, 2, 3].max_by { |x| -x }
  r << Set[1, 2, 3].all? { |x| x > 0 }
  r << Set[1, 2, 3].all?(Integer)
  r << Set[1, 2, 3].all?
  r << [1, 2, 3].each.all? { |x| x > 2 }
  r << [3, 4].each_with_index.max_by { |x, i| i }
  r << a.each_cons(2).equal?(a)
  r << a.each_cons(2) { }.equal?(a)
  r << a.send(:each_cons, 2) { }.size
  r << a.method(:each_cons).call(2) { |x| }.size
  r << Enumerable.instance_method(:each_cons).bind_call(Single.new(1, 2, 3), 2) { |x| }.class
  r
end

# --- Enumerable#max_by ----------------------------------------------------

def max_bys
  r = []
  a = %w[apple fig banana kiwi plum cherry]
  r << a.max_by { |x| x.size }
  r << a.max_by { |x| -x.size }
  r << a.max_by(&:size)
  r << a.max_by { |x| 1 }
  r << [[1, :a], [1, :b]].max_by { |x, y| x }
  r << [3, 1, 2].max_by { |x| x }
  r << [].max_by { |x| x }
  r << [5].max_by { |x| x.to_s }
  r << [1, 2.5, 2].max_by { |x| x }
  r << [1, 2.5, 3r].max_by { |x| x }
  r << [1, 2, 3].max_by { |x| x.to_f }
  r << [2**70, 2**65, 5].max_by { |x| x }
  r << ["b", "a", "c"].max_by { |x| x }
  r << [:b, :a].max_by { |x| x }
  r << [[1, 2], [1, 3]].max_by { |x| x }
  r << [1, 2, 3].max_by { |x| [x % 2, x] }
  r << [Cmp.new(1), Cmp.new(3), Cmp.new(2)].max_by { |x| x }
  r << [1, 2, 3].max_by { |x| Cmp.new(x) }
  r << try { [1, 2, 3].max_by { |x| x == 2 ? nil : x } }
  r << try { [1, 2, 3].max_by { |x| x == 1 ? nil : x } }
  r << try { [1, 2].max_by { |x| x == 1 ? "a" : 1 } }
  r << try { [1, 2].max_by { |x| x == 1 ? 1 : "a" } }
  r << try { [1, 2].max_by { |x| x == 1 ? 1.5 : :a } }
  r << try { [1, 2].max_by { |x| x == 1 ? :a : 1 } }
  r << try { [1, 2].max_by { |x| x == 1 ? Object : 1 } }
  r << try { [1, 2].max_by { |x| x == 1 ? nil : nil } }
  r << try { [Float::NAN, 1.0].max_by { |x| x } }
  r << try { [1.0, Float::NAN].max_by { |x| x } }
  r << try { [Cmp.new(1), 3].max_by { |x| x } }
  r << try { [3, Cmp.new(1)].max_by { |x| x } }
  r << insp(a.max_by)
  r << a.max_by.size
  r << a.max_by.each { |x| x.size }
  r << a.max_by(2) { |x| x.size }
  r << a.max_by(0) { |x| x.size }
  r << a.max_by(9) { |x| x.size }
  r << a.max_by(nil) { |x| x.size }
  r << try { a.max_by(-1) { |x| x.size } }
  r << try { a.max_by("x") { |x| x.size } }
  r << insp(a.max_by(2))
  r << try { a.max_by(1, 2) { } }
  r << a.max_by { |x| break :b if x == "banana"; x.size }
  r << a.max_by { |x| next 0 }
  r << try { a.max_by { |x| raise "boom" if x == "kiwi"; x.size } }
  h = { a: 3, b: 9, c: 1 }
  r << h.max_by { |k, v| v }
  r << h.max_by { |kv| kv[1] }
  r << h.max_by { |k| k.to_s }
  r << h.max_by(2) { |k, v| v }
  r << h.max_by { |*a| a.size }
  r << (1..5).max_by { |x| (x - 3).abs }
  r << ("a".."e").max_by { |x| x }
  r << Struct.new(:a, :b).new(5, 2).max_by { |x| -x }
  r << { a: 1 }.each_pair.max_by { |k, v| v }
  r << [[1, 2], [3, 4]].each.max_by { |a, b| b }
  r << [4, 5].each_with_index.max_by { |x, i| -i }
  r << [4, 5].each_with_index.max_by { |x| x.last }
  m = Multi.new
  r << m.max_by { |*a| a.size }
  r << m.max_by { |a| a.inspect }
  r << m.max_by { |a, b| b.inspect }
  log = []
  m.max_by { |*a| log << a; a.size }
  r << log
  log = []
  m.max_by { |a| log << a; 0 }
  r << log
  r << Single.new(3, 1, 2).max_by { |x| x }
  r << Single.new.max_by { |x| x }
  r << SubEach.new([1, 2, 3]).max_by { |x| -x }
  r << HSubEach[a: 1, b: 2].max_by { |k, v| v }
  r << Sub.new([1, 5, 2]).max_by { |x| x }
  r << a.max_by(&->(x) { x.size })
  g = [1, 2, 3]
  r << g.max_by { |x| g << 9 if g.size < 5; x }
  s = [1, 2, 3, 4, 5]
  r << s.max_by { |x| s.pop; x }
  r << a.send(:max_by) { |x| x.size }
  r << a.method(:max_by).call { |x| x.size }
  r
end

# --- Hash#each_value / reject / delete_if / transform_keys (CRuby's) -------

def hashes
  r = []
  h = { a: 1, b: 2, c: 3 }
  out = []
  r << h.each_value { |v| out << v * 2 }.equal?(h)
  r << out
  out = []
  h.each_value { |*v| out << v }
  r << out
  out = []
  h.each_value { |v, w| out << [v, w] }
  r << out
  r << {}.each_value { |v| raise "never" }
  r << insp(h.each_value)
  r << h.each_value.size
  r << h.each_value.to_a
  r << h.each_value.next
  r << h.each_value { |v| break :b }
  r << h.each_value { |v| next }
  r << try { h.each_value { |v| raise "boom" } }
  r << try { h.each_value(1) { } }
  r << h.each_value(&:odd?).class
  r << { a: [1, 2], b: [3, 4] }.each_value { |a, b| }.size
  out = []
  { a: [1, 2], b: [3, 4] }.each_value { |a, b| out << b }
  r << out
  out = []
  h.each_value(&->(v) { out << v })
  r << out
  r << HSub[a: 1].each_value { }.class
  r << h.frozen?
  r << h.dup.freeze.each_value { |v| v }.size
  r << Hash.new(5).each_value { |v| v }.size
  r << Hash.new { |hh, k| 1 }.each_value { |v| v }.size
  r << { 1 => :a, 2.0 => :b, "s" => :c, nil => :d, [1] => :e }.each_value.to_a
  # replacing and deleting while walking
  d = { a: 1, b: 2, c: 3 }
  out = []
  d.each_value { |v| out << v; d[:a] = 10 }
  r << out
  r << d
  # reject
  r << h.reject { |k, v| v > 1 }
  r << h.reject { |k, v| true }
  r << h.reject { |k, v| false }
  r << {}.reject { |k, v| true }
  r << h.reject { |k| k == :a }
  r << h.reject { |*a| a == [:a, 1] }
  r << h.reject { |kv| kv.nil? }
  r << h.reject { |k, v = 7, z = 8| v == 7 }
  r << insp(h.reject)
  r << h.reject.size
  r << h.reject.each { |k, v| v == 1 }
  r << h.reject { |k, v| break :b }
  r << h.reject { |k, v| next true }
  r << try { h.reject { |k, v| raise "boom" } }
  r << try { h.reject(1) { } }
  r << h.reject(&->(k, v) { v == 2 })
  r << try { h.reject(&->(kv) { true }) }
  r << try { h.reject(&:nil?) }
  r << HSub[a: 1, b: 2].reject { |k, v| v == 1 }.class
  r << HSub[a: 1, b: 2].reject { |k, v| v == 1 }
  r << Hash.new(5).merge(a: 1).reject { |k, v| false }.default
  r << Hash.new { |hh, k| 1 }.merge(a: 1).reject { |k, v| false }.default_proc
  r << h.dup.compare_by_identity.reject { |k, v| false }.compare_by_identity?
  r << h.reject { |k, v| false }.compare_by_identity?
  s1 = "k"
  ci = {}.compare_by_identity
  ci[s1] = 1
  ci["k".dup] = 2
  r << ci.reject { |k, v| v == 5 }.size
  r << ci.reject { |k, v| v == 1 }.size
  r << ci.reject { |k, v| false }.keys.first.equal?(s1)
  sk = { "x" => 1, "y" => 2 }
  r << sk.reject { |k, v| v == 2 }.keys.map(&:frozen?)
  r << sk.reject { |k, v| false }.keys.first.equal?(sk.keys.first)
  r << h.freeze.reject { |k, v| v == 1 }
  r << h.reject { |k, v| v == 1 }.frozen?
  h = { a: 1, b: 2, c: 3 }
  r << h.reject { |k, v| h[:z] = 1 if false; v == 2 }
  r << h.reject { |k, v| h[k] = v + 1; false }
  r << h
  # delete_if
  h = { a: 1, b: 2, c: 3, d: 4 }
  r << h.delete_if { |k, v| v.even? }.equal?(h)
  r << h
  r << h.delete_if { |k, v| false }
  r << h.delete_if { |k, v| true }
  r << h
  r << {}.delete_if { |k, v| true }
  r << insp({ a: 1 }.delete_if)
  r << { a: 1, b: 2 }.delete_if.size
  r << { a: 1, b: 2 }.delete_if.each { |k, v| v == 1 }
  h = { a: 1, b: 2, c: 3, d: 4 }
  r << h.delete_if { |k, v| break :b if k == :c; true }
  r << h
  h = { a: 1, b: 2, c: 3, d: 4 }
  r << try { h.delete_if { |k, v| raise "boom" if k == :c; true } }
  r << h
  h = { a: 1, b: 2, c: 3 }
  r << h.delete_if { |k| k == :a }
  r << h.delete_if { |*a| a.size == 2 }
  r << h
  h = { a: 1, b: 2, c: 3 }
  r << h.delete_if { |k, v = 7, z = 8| v == 7 }
  fh = { a: 1 }.freeze
  r << try { fh.delete_if { |k, v| false } }
  r << try { fh.delete_if { |k, v| true } }
  r << try { {}.freeze.delete_if { |k, v| true } }
  r << insp(fh.delete_if)
  r << try { { a: 1 }.delete_if(1) { } }
  r << HSub[a: 1, b: 2].delete_if { |k, v| v == 1 }.class
  r << Hash.new(5).merge(a: 1).delete_if { |k, v| true }.default
  h = { a: 1, b: 2, c: 3 }
  r << h.delete_if { |k, v| h.delete(:c) if k == :a; v == 99 }.size
  h = { a: 1, b: 2, c: 3 }
  r << h.delete_if(&->(k, v) { v == 2 })
  sk = { "x" => 1, "y" => 2 }
  r << sk.delete_if { |k, v| v == 2 }
  ck = { 1 => :a, 1.0 => :b }
  r << ck.delete_if { |k, v| k == 1 }
  # transform_keys
  h = { a: 1, b: 2, c: 3 }
  r << h.transform_keys { |k| k.to_s }
  r << h.transform_keys { |k| :z }
  r << h.transform_keys { |k| k.to_s.freeze }.keys.map(&:frozen?)
  r << h.transform_keys { |k| "str" }.keys.first.frozen?
  r << h.transform_keys(&:to_s)
  r << h.transform_keys(&->(k) { k.to_s })
  r << h.transform_keys { |*k| k }
  r << h.transform_keys { |k, v| v }
  r << h.transform_keys { |k| next :n }
  r << {}.transform_keys { |k| raise "never" }
  r << h.transform_keys { |k| break :b }
  r << try { h.transform_keys { |k| raise "boom" } }
  r << insp(h.transform_keys)
  r << h.transform_keys.size
  r << h.transform_keys.each { |k| k.to_s }
  r << h.transform_keys({ a: :x })
  r << h.transform_keys({ a: :x }) { |k| k.to_s }
  r << h.transform_keys({ a: :x, b: :x })
  r << insp(h.transform_keys({ a: :x }))
  r << try { h.transform_keys(1) { } }
  r << try { h.transform_keys(1, 2) { } }
  r << try { h.transform_keys(nil) { |k| k } }
  r << h.transform_keys.with_index { |k, i| i }
  r << HSub[a: 1].transform_keys { |k| k.to_s }.class
  r << Hash.new(5).merge(a: 1).transform_keys { |k| k }.default
  r << Hash.new(5).merge(a: 1).transform_keys { |k| k }.compare_by_identity?
  r << h.dup.compare_by_identity.transform_keys { |k| k }.compare_by_identity?
  r << h.freeze.transform_keys { |k| k.to_s }
  r << h.transform_keys { |k| k.to_s }.frozen?
  r << { 1 => :a, 2 => :b }.transform_keys { |k| k.to_s * 2 }
  r << { 1 => :a, 2 => :b }.transform_keys { |k| 1 }
  r << { "a" => 1 }.transform_keys { |k| k.dup }.keys.first.frozen?
  r << { a: 1 }.transform_keys { |k| [k] }
  r << h.send(:transform_keys) { |k| k.to_s }
  r << h.method(:transform_keys).call { |k| k.to_s }
  r << h.send(:reject) { |k, v| v == 1 }
  hh = { a: 1, b: 2 }
  r << hh.method(:each_value).call { }.class
  r << hh.send(:delete_if) { false }.class
  r
end

def inherited_and_redefined
  r = []
  c = Class.new(Array) do
    def each
      super { |x| yield x + 1 }
    end
  end
  r << c.new([1, 2, 3]).all? { |x| x > 1 }
  r << c.new([1, 2, 3]).each_cons(2).to_a
  r << c.new([1, 2, 3]).max_by { |x| -x }
  r << c.new([1, 2, 3]).find { |x| x > 1 }
  r << c.new([1, 2, 3]).sum { |x| x }
  r << c.new([1, 2, 3]).reject { |x| x > 1 }
  r << c.new([1, 2, 3]).rindex { |x| x == 3 }
  r << c.new([1, 2, 3]).delete_if { |x| x == 3 }
  # a singleton each on one Hash
  h = { a: 1, b: 2 }
  def h.each(&b) = super { |k, v| b.call(k, v * 100) }
  r << h.all? { |k, v| v > 50 }
  r << h.each_cons(2).to_a
  r << h.max_by { |k, v| v }
  r << h.each_value.to_a
  r << h.reject { |k, v| v > 5 }
  r
end

def bsearches
  r = []
  probe = lambda do |range, &b|
    log = []
    res = try { range.bsearch { |x| log << x; b.call(x) } }
    [res, log]
  end
  r << probe.call(0..100) { |x| x >= 37 }
  r << probe.call(0...100) { |x| x >= 37 }
  r << probe.call(0..100) { |x| x >= 1000 }
  r << probe.call(0..100) { |x| true }
  r << probe.call(0..100) { |x| false }
  r << probe.call(0..100) { |x| nil }
  r << probe.call(0..100) { |x| 50 <=> x }
  r << probe.call(0..100) { |x| 500 <=> x }
  r << probe.call(0..100) { |x| (50 <=> x).to_f }
  r << probe.call(0..100) { |x| Rational(50 <=> x, 3) }
  r << probe.call(0..100) { |x| 2**70 * (50 <=> x) }
  r << probe.call(0..100) { |x| Float::NAN }
  r << probe.call(0..100) { |x| :sym }
  r << probe.call(0..100) { |x| "s" }
  r << probe.call(0..100) { |x| Object }
  r << probe.call(-50..50) { |x| x >= -7 }
  r << probe.call(-50..-1) { |x| x >= -7 }
  r << probe.call(-9..3) { |x| x >= 0 }
  r << probe.call(-3..9) { |x| x >= 0 }
  r << probe.call(-1..1) { |x| 0 <=> x }
  r << probe.call(5..5) { |x| true }
  r << probe.call(5...5) { |x| true }
  r << probe.call(5..4) { |x| true }
  r << probe.call(5..6) { |x| x >= 6 }
  r << probe.call(-4611686018427387904..4611686018427387903) { |x| x >= 5 }
  r << probe.call(0..4611686018427387903) { |x| x >= 4611686018427387900 }
  r << probe.call(-4611686018427387904..0) { |x| x >= -4611686018427387900 }
  r << probe.call(2**64..2**64 + 100) { |x| x >= 2**64 + 17 }
  r << probe.call(0..2**64) { |x| x >= 2**63 }
  r << probe.call(-2**64..2**64) { |x| x >= 0 }
  r << probe.call(0.0..10.0) { |x| x >= 3.5 }
  r << probe.call(0..10.0) { |x| x >= 3.5 }
  r << probe.call(0..) { |x| x >= 1000 }
  r << probe.call(..100) { |x| x >= -1000 }
  r << probe.call("a".."z") { |x| true }
  r << probe.call(nil..nil) { |x| true }
  r << probe.call(1.5..) { |x| true }
  r << insp((0..10).bsearch)
  r << (0..10).bsearch.size
  r << (0..10).bsearch.each { |x| x >= 4 }
  r << try { (0..10).bsearch(1) { } }
  r << (0..100).bsearch { |x| break :b }
  r << (0..100).bsearch { |x| next true }
  r << try { (0..100).bsearch { |x| raise "boom" } }
  r << (0..100).bsearch(&->(x) { x >= 3 })
  r << (0..100).bsearch(&:zero?)
  r << (0..100).bsearch { |x| 100 <=> x }
  r << ((0..100).step(1).bsearch { |x| x >= 3 } rescue :nostep)
  r << (0..100).send(:bsearch) { |x| x >= 3 }
  r << (0..100).method(:bsearch).call { |x| x >= 3 }
  r
end

def array_extras
  r = []
  a = [1, 2, 3, 4, 5]
  out = []
  r << a.reverse_each { |x| out << x }.equal?(a)
  r << out
  r << [].reverse_each { |x| raise "never" }
  r << insp(a.reverse_each)
  r << a.reverse_each.size
  r << a.reverse_each.to_a
  r << a.reverse_each { |x| break x * 10 if x == 3 }
  r << a.reverse_each { |x| next }.equal?(a)
  r << try { a.reverse_each { |x| raise "boom" if x == 3 } }
  r << try { a.reverse_each(1) { } }
  out = []
  s = [1, 2, 3, 4, 5]
  s.reverse_each { |x| out << x; s.clear if x == 4 }
  r << out
  out = []
  s = [1, 2, 3, 4, 5]
  s.reverse_each { |x| out << x; s.pop if x == 4 }
  r << out
  out = []
  s = [1, 2, 3]
  s.reverse_each { |x| out << x; s.push(9, 9) if x == 3 && out.size == 1 }
  r << out
  out = []
  s = [1, 2, 3, 4, 5]
  s.reverse_each { |x| out << x; s.shift(2) if x == 5 }
  r << out
  out = []
  [[1, 2], [3, 4]].reverse_each { |x, y| out << [x, y] }
  r << out
  r << Sub.new([1, 2]).reverse_each { }.class
  r << a.send(:reverse_each) { }.class
  # map! / collect!
  m = [1, 2, 3]
  r << m.map! { |x| x * 2 }.equal?(m)
  r << m
  r << m.collect! { |x| x + 1 }
  r << [].map! { |x| raise "never" }
  r << insp([1].map!)
  r << insp([1].collect!)
  r << [1, 2].map!.size
  m = [1, 2, 3]
  r << m.map! { |x| break :b if x == 2; x * 10 }
  r << m
  m = [1, 2, 3]
  r << try { m.map! { |x| raise "boom" if x == 3; x * 10 } }
  r << m
  f = [1, 2].freeze
  r << try { f.map! { |x| x } }
  r << try { [].freeze.map! { |x| x } }
  r << insp(f.map!)
  m = [1, 2, 3]
  r << try { m.map! { |x| m.freeze if x == 2; x * 10 } }
  r << m
  m = [1, 2, 3]
  r << m.map! { |x| m.pop if x == 1; x + 100 }
  r << m
  m = [1, 2, 3]
  r << m.map! { |x| m << 9 if m.size < 5; x + 100 }
  r << m
  m = [1, 2, 3]
  r << m.map! { |x| m.clear if x == 1; x }
  r << m
  r << [[1, 2], [3, 4]].map! { |a, b| a + b }
  r << [1, 2].map!(&:to_s)
  r << [1, 2].map!(&->(x) { x + 1 })
  r << Sub.new([1, 2]).map! { |x| x + 1 }.class
  r << try { [1].map!(1) { } }
  # Array#bsearch / bsearch_index
  probe = lambda do |arr, meth = :bsearch, &b|
    log = []
    res = try { arr.send(meth) { |x| log << x; b.call(x) } }
    [res, log]
  end
  big = (0..40).map { |i| i * 3 }
  %i[bsearch bsearch_index].each do |meth|
    r << probe.call(big, meth) { |x| x >= 50 }
    r << probe.call(big, meth) { |x| x >= 1000 }
    r << probe.call(big, meth) { |x| true }
    r << probe.call(big, meth) { |x| false }
    r << probe.call(big, meth) { |x| nil }
    r << probe.call(big, meth) { |x| 60 <=> x }
    r << probe.call(big, meth) { |x| 61 <=> x }
    r << probe.call(big, meth) { |x| (60 <=> x).to_f }
    r << probe.call(big, meth) { |x| Rational(60 <=> x, 7) }
    r << probe.call(big, meth) { |x| 2**70 * (60 <=> x) }
    r << probe.call(big, meth) { |x| 1.0 / 0 }
    r << probe.call(big, meth) { |x| Float::NAN }
    r << probe.call(big, meth) { |x| :sym }
    r << probe.call(big, meth) { |x| "s" }
    r << probe.call([], meth) { |x| true }
    r << probe.call([5], meth) { |x| true }
    r << probe.call([5], meth) { |x| 0 }
    r << probe.call(%w[a b c d], meth) { |x| x >= "c" }
    r << probe.call([1.5, 2.5], meth) { |x| x >= 2 }
    r << insp([1, 2].send(meth))
    r << [1, 2].send(meth).size
    r << [1, 2, 3].send(meth).each { |x| x >= 2 }
    r << try { [1, 2].send(meth, 1) { } }
    r << [1, 2, 3].send(meth) { |x| break :b }
    r << try { [1, 2, 3].send(meth) { |x| raise "boom" } }
    r << [1, 2, 3].send(meth, &->(x) { x >= 2 })
    r << [1, 2, 3].send(meth, &:zero?)
    s = [1, 2, 3, 4, 5, 6, 7, 8]
    r << s.send(meth) { |x| s.clear if x == 4; x >= 6 }
    s = [1, 2, 3, 4, 5, 6, 7, 8]
    r << s.send(meth) { |x| s.pop; x >= 6 }
    r << Sub.new([1, 2, 3]).send(meth) { |x| x >= 2 }
  end
  r << [1, 2, 3].bsearch { |x| x >= 2 }
  r << [1, 2, 3].method(:bsearch).call { |x| x >= 2 }
  r << [1, 2, 3].method(:bsearch_index).call { |x| x >= 2 }
  r
end

# What stays CRuby's (a pattern or mapping argument, an odd size, a Float
# start) must still unwind and report through the wrapper block that reaches it.
def fallbacks
  r = []
  m = Multi.new
  r << try { m.all?(&->(a) { true }) }
  r << try { m.all?(&->(*a) { true }) }
  r << try { m.max_by(&->(*a) { a.size }).class }
  r << try { m.each_cons(2, &->(a) { 0 }).class }
  r << try { { a: 1 }.all?(&->(k, v) { true }) }
  r << try { { a: 1 }.max_by(&->(k, v) { 0 }) }
  r << try { { a: 1 }.max_by(&->(kv) { 0 }) }
  r << try { [[1, 2]].each.all?(&->(a, b) { true }) }
  r << try { [1, 2].sum(0.0) { break :b } }
  r << try { [1, 2].sum(0.0) { raise "x" } }
  r << try { [1, 2].max_by(2) { break :b } }
  r << try { [1, 2].max_by(2) { raise "x" } }
  r << try { (0.0..1.0).bsearch { break :b } }
  r << try { (0.0..1.0).bsearch { raise "x" } }
  r << try { (0..).bsearch { break :b } }
  r << try { (..0).bsearch { |x| x >= -5 } }
  r << try { { a: 1 }.transform_keys({ a: :b }) { break :b } }
  r << try { { a: 1 }.transform_keys({}) { |k| raise "x" } }
  r << try { { a: 1 }.transform_keys({}) { |k| k.to_s } }
  r << try { [1, 2].each_cons(2.0) { break :b } }
  r << try { [1, 2].each_cons(2.0) { raise "x" } }
  r << try { [1, 2].each_cons(2.9) { |x| x } }
  r << try { [1, 2].each_cons("a") { break :b } }
  r << try { [1, 2].rindex(1) { break :b } }
  r << try { [1, 2].all?(1) { break :b } }
  r << try { { a: 1 }.all?(Array) { break :b } }
  r << [[1, 2], [3, 4]].method(:detect).original_name
  r << [].method(:filter!).original_name
  r << [].method(:collect!).original_name
  r << [].method(:detect).owner
  r << [1, 2, 3].detect { |x| break :b }
  r << [1, 2, 3].detect { |x| x > 1 }
  r << [1, 2, 3].dup.filter! { |x| x > 1 }
  r << [1, 2, 3].dup.collect! { |x| x + 1 }
  r << { a: 1 }.each_pair.to_a
  # a user alias of a method the prelude owns keeps working both ways
  c = Class.new(Array) do
    alias_method :my_find, :find
    alias_method :my_sum, :sum
    alias my_reject reject
  end
  r << c.new([1, 2, 3]).my_find { |x| x > 1 }
  r << c.new([1, 2, 3]).my_sum { |x| x * 2 }
  r << c.new([1, 2, 3]).my_sum
  r << c.new([1, 2, 3]).my_reject { |x| x > 1 }
  r << insp(c.new([1, 2]).my_find)
  r << insp(c.new([1, 2]).my_reject)
  r << [[1, 2], [3]].map(&:sum)
  r << [[1, 2], [3]].map(&:find).map(&:class)
  r << [[1, 2], [3]].map(&:reject).map(&:class)
  r << [[1, 2], [3]].map(&:max_by).map(&:class)
  r << [{ a: 1 }].map(&:each_value).map(&:class)
  r << [{ a: 1 }].map(&:delete_if).map(&:class)
  r << [[1, 2], [3]].map(&:bsearch).map(&:class)
  r << [[1, 2], [3]].map(&:map!).map(&:class)
  r
end

# A Hash walked under CRuby's iteration lock: a new key raises, a deleted
# key is not visited, an updated value is seen. Hash#each itself (a prelude
# snapshot loop of its own) is not checked here.
def hash_mutations
  r = []
  mk = -> { { a: 1, b: 2, c: 3 } }
  %i[each_value reject delete_if transform_keys all? max_by each_cons].each do |m|
    h = mk.call
    r << m
    r << try { m == :each_cons ? h.each_cons(2) { |x| h.store(:z, 1) } : h.send(m) { |*a| h.store(:z, 1); true } }
    r << h
    h = mk.call
    out = []
    m == :each_cons ? h.each_cons(2) { |x| out << x; h.delete(:c) } : h.send(m) { |*a| out << a; h.delete(:c); false }
    r << out << h
    h = mk.call
    out = []
    m == :each_cons ? h.each_cons(2) { |x| out << x; h.store(:c, 99) } : h.send(m) { |*a| out << a; h.store(:c, 99); false }
    r << out << h
  end
  # Written-out sends, not through send: the decline is per call site.
  h = mk.call
  r << try { h.all? { |k, v| h.store(:y, 0); true } }
  h = mk.call
  r << try { h.max_by { |k, v| h.store(:y, 0); v } }
  h = mk.call
  r << try { h.each_cons(2) { |x| h.store(:y, 0) } }
  h = HSub[a: 1, b: 2]
  r << try { h.all? { |k, v| h.store(:y, 0); true } }
  h = mk.call
  out = []
  h.max_by { |k, v| out << v; h.store(:c, 99) if k == :a; v }
  r << out
  r
end

# A subclass's own #delete, #lock, #[] and #length are what C never calls.
class HDel < Hash
  def delete(k) = raise("subclass delete called")
end

def delete_override
  r = []
  h = HDel[a: 1, b: 2, c: 3]
  r << h.delete_if { |k, v| v.odd? }
  r << h
  r
end

def mutexes
  r = []
  m = Mutex.new
  r << m.synchronize { 42 }
  r << m.locked?
  r << m.synchronize { m.locked? }
  r << m.synchronize { m.owned? }
  r << m.synchronize { |*a| a }
  r << m.synchronize { break :b }
  r << m.locked?
  r << m.synchronize { next :n }
  r << try { m.synchronize { raise "boom" } }
  r << m.locked?
  r << try { m.synchronize { m.synchronize { 1 } } }
  r << m.locked?
  r << catch(:t) { m.synchronize { throw :t, :thrown } }
  r << m.locked?
  r << try { m.synchronize }
  r << try { m.synchronize(1) { } }
  r << m.locked?
  r << m.synchronize(&-> { :lam })
  r << try { m.synchronize { m.unlock; :unlocked } }
  r << m.locked?
  r << [Mutex.new, Mutex.new].map { |x| x.synchronize { x.locked? } }
  m2 = Mutex.new
  r << m.synchronize { m2.synchronize { [m.locked?, m2.locked?] } }
  r << Thread::Mutex.instance_method(:synchronize).bind_call(m2) { :bound }
  r << m.send(:synchronize) { :sent }
  r << m.method(:synchronize).call { :called }
  c = Class.new(Mutex) { def lock = (@n = (@n || 0) + 1; super) }
  cm = c.new
  r << cm.synchronize { :sub }
  r << cm.instance_variable_get(:@n)
  r
end

SECTIONS = %i[sums sums_super finds rejects rindexes delete_ifs alls each_conses max_bys hashes
              hash_mutations bsearches array_extras fallbacks delete_override mutexes
              inherited_and_redefined]

SECTIONS.each do |name|
  first = send(name)
  first.each_with_index { |v, i| puts "#{name} #{i}: #{v.inspect}" }
  stable = true
  1000.times { stable &&= (send(name) == first) }
  puts "#{name} stable: #{stable}"
end

# Redefining the method itself wins over the prelude.
class Array
  def rindex(*) = :redefined
  def delete_if = :redefined_delete_if
end
class Hash
  def each_value = :redefined_each_value
end
module Enumerable
  def max_by = :redefined_max_by
end
p [1].rindex { true }, [1].delete_if { true }, { a: 1 }.each_value { }, Single.new(1).max_by { 1 }
p [1, 2].max_by { |x| x }
