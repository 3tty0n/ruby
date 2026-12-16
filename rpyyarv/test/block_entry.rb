# Sends with a block to CRuby methods through the resolved entry: break,
# next, exceptions, redefinition, include, singleton, method_missing.

def sums(a)
  t = 0
  a.each { |x| t += x }
  t
end

def run_blocks
  a = [1, 2, 3]
  h = {a: 1, b: 2}
  out = []
  300.times do
    out << sums(a)
    out << a.map { |x| x * 2 }
    out << h.transform_keys { |k| k.to_s }
    out << h.each_value.sum
    out << "abcabc".gsub(/b/) { |m| m.upcase }
    out << a.inject { |s, x| s + x }
    out << a.each_with_object([]) { |x, acc| acc << x }
    out << a.map(&:to_s)
    out << h.select { |k, v| v > 1 }
  end
  out.uniq
end
p run_blocks

# break and next leave through the host frame.
def brk(a) = a.each { |x| break x * 10 if x == 2 }
def nxt(a) = a.map { |x| next 0 if x == 2; x }
r = []
300.times { r << brk([1, 2, 3]) << nxt([1, 2, 3]) }
p r.uniq

# An exception in the block propagates and ensure runs.
log = []
300.times do |i|
  begin
    [1].each { |x| raise ArgumentError, "boom" if i.odd? }
    log << :ok
  rescue ArgumentError => e
    log << :rescued
  ensure
    log << :ensure
  end
end
p log.tally
begin
  [1].each { raise "deep" }
rescue => e
  p e.message
end

# Redefinition after caching.
class Bag
  include Enumerable
  def initialize(*a) = @a = a
  def each(&b) = @a.each(&b)
end
r = []
bag = Bag.new(1, 2, 3)
300.times { r << bag.map { |x| x + 1 } }
class Array
  alias_method :__orig_each, :each
  def each(&b)
    __orig_each { |x| b.call(x * 100) }
    self
  end
end
300.times { r << bag.map { |x| x + 1 } }
300.times { s = 0; [1, 2].each { |x| s += x }; r << s }
class Array
  alias_method :each, :__orig_each
end
300.times { s = 0; [1, 2].each { |x| s += x }; r << s }
p r.uniq

# A module prepended onto Hash after caching.
r = []
h = {a: 1}
300.times { r << h.map { |k, v| v } }
module MapP
  def map(&b) = [:pre, *super]
end
Hash.prepend(MapP)
300.times { r << h.map { |k, v| v } }
p r.uniq

# A singleton method with a block on one receiver only.
a1 = [1, 2]
a2 = [1, 2]
def a2.select = [:single]
r = []
300.times { r << a1.select { true } << a2.select { true } }
p r.uniq

# method_missing with a block, reached when the method is gone.
class MMB
  def method_missing(n, *a, &b) = [n, b.call]
  def respond_to_missing?(*) = true
end
r = []
300.times { r << MMB.new.zap { 1 } }
p r.uniq

# A private CRuby method called without a receiver, with a block.
r = []
300.times { r << loop { break :looped } }
300.times { r << catch(:t) { throw :t, :caught } }
p r.uniq

# A block passed through to a C method that yields twice and keeps the Proc.
saved = []
300.times { |i| saved << Hash.new { |hh, k| hh[k] = k * i } }
p saved.last[3]

GC.start
GC.compact if GC.respond_to?(:compact)
p run_blocks.size
