# super from a Ruby method into a CRuby-defined one, through the resolved
# entry: arities, blocks, keywords, redefinition, include, prepend, raise.

class H < Hash
  def [](k) = super(k.to_s)
  def fetch(k, *rest, &b) = super(k.to_s, *rest, &b)
  def merge(*others, &b) = super
  def initialize(*a, &b)
    super
    @made = true
  end
end

class S < String
  def start_with?(*a) = super
  def sub(*a, &b) = super
  def byteindex(a, b) = super(a, b)
end

class A < Array
  def push(*a) = super
  def each(&b) = super
  def values_at(a, b, c) = super(a, b, c)
end

def run_supers
  h = H.new
  h["a"] = 1
  out = []
  2000.times { out << h[:a] }
  out << h.fetch(:a)
  out << h.fetch(:b, 9)
  out << h.fetch(:c) { |k| "blk #{k}" }
  out << h.merge({"z" => 3}) { |k, a, b| a + b }.size
  out << h.merge({"a" => 3}) { |k, a, b| a + b }["a"]
  s = S.new("hello")
  200.times { out << s.start_with?("he") }
  out << s.sub(/l+/) { |m| m.upcase }
  out << s.byteindex("l", 3)
  a = A.new
  200.times { |i| a.push(i) }
  out << a.values_at(0, 1, 199)
  sum = 0
  a.each { |x| sum += x }
  out << sum
  out.uniq
end

p run_supers

# Keywords pass through super into a C method.
class KH < Hash
  def initialize(**kw) = super(**kw)
  def to_h(**kw, &b) = super(&b)
end
p KH.new(capacity: 10).size
p KH.new.to_h { |k, v| [k, v] }

# Redefinition of the target after caching.
class Base0; end
class Mid < String
  def upcase(*a) = super
end
m = Mid.new("abc")
r = []
300.times { r << m.upcase }
class String
  alias_method :__orig_upcase, :upcase
  def upcase(*a) = "redefined #{__orig_upcase(*a)}"
end
300.times { r << m.upcase }
class String
  alias_method :upcase, :__orig_upcase
end
300.times { r << m.upcase }
p r.uniq

# A module included between the caller and the C method after caching.
class Ar < Array
  def first(*a) = super
end
ar = Ar.new([1, 2, 3])
r = []
300.times { r << ar.first }
module Fst
  def first(*a) = [:mod, super]
end
Ar.include(Fst)
300.times { r << ar.first }
p r.uniq

# A raising C method: the exception propagates, ensure runs, backtrace shows
# the Ruby caller.
class Ah < Array
  def fetch(i) = super
end
ah = Ah.new([1])
log = []
300.times do |i|
  begin
    log << ah.fetch(i % 2 == 0 ? 0 : 5)
  rescue IndexError => e
    log << e.class
  ensure
    log << :ensure
  end
end
p log.tally
begin
  ah.fetch(10)
rescue IndexError => e
  p e.message
  p e.backtrace_locations.first.label
end

# A singleton receiver: its own class, still a super into Array#size.
sa = Ah.new([1, 2])
def sa.size = super + 100
r = []
200.times { r << sa.size }
p r.uniq

# method_missing reached by super: the target is absent, the generic path.
class MM < BasicObject
  def method_missing(n, *a) = [:mm, n]
end
class MM2 < MM
  def frob = super
end
r = []
200.times { r << MM2.new.frob }
p r.uniq

GC.start
GC.compact if GC.respond_to?(:compact)
p run_supers.size

# Last: a prepend onto Hash also breaks Hash#fetch's default under
# RPyYARV (pre-existing; {}.fetch(:b, 7) then answers nil).
# Prepend onto the C method's class after caching.
class Hs < Hash
  def key?(k) = super(k.to_s)
end
hs = Hs.new
hs["k"] = 1
r = []
300.times { r << hs.key?(:k) }
module KeyP
  def key?(k) = [:pre, super]
end
Hash.prepend(KeyP)
300.times { r << hs.key?(:k) }
p r.uniq

