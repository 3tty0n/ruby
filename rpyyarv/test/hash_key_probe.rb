class Plain
end

class SameHash
  attr_reader :n

  def initialize(n)
    @n = n
  end

  def hash
    7
  end

  def eql?(other)
    other.is_a?(SameHash) && other.n == n
  end
end

class SubString < String
end

SubHash = Class.new(Hash)

def fetch(h, k)
  h[k]
end

def ask(h, k)
  h.key?(k)
end

def fill(size, ident)
  h = ident ? {}.compare_by_identity : {}
  size.times { |i| h["pad#{i}"] = i }
  h
end

BIG = 1 << 80
OBJ = Plain.new
KEYS = [:sym, "dyn#{1}".to_sym, 5, -5, 1.5, 0.0, -0.0, 1e300, Float::NAN,
        nil, true, false, "text", "text".b, "\u3042", "", OBJ, Plain,
        Comparable, SameHash.new(1), BIG, 1r, [1, 2], SubString.new("text")]
TWINS = [:sym, "dyn1".to_sym, 5, -5, 1.5, 0.0, -0.0, 1e300, Float::NAN,
         nil, true, false, "te" + "xt", ("te" + "xt").b, "\u3042".dup, +"",
         OBJ, Plain, Comparable, SameHash.new(1), 1 << 80, 1r, [1, 2],
         SubString.new("text")]
MISSING = [:none, 6, 2.5, "nope", Plain.new, Kernel, SameHash.new(2), [3]]

def survey(size, ident)
  h = fill(size, ident)
  KEYS.each_with_index { |k, i| h[k] = i }
  out = TWINS.map { |k| [fetch(h, k), ask(h, k)] }
  out.concat(MISSING.map { |k| [fetch(h, k), ask(h, k)] })
  KEYS.each_slice(2) { |a, _| h.delete(a) }
  out.concat(TWINS.map { |k| [fetch(h, k), ask(h, k)] })
end

def single(ident)
  KEYS.each_with_index.map do |k, i|
    h = ident ? {}.compare_by_identity : {}
    h[k] = i
    TWINS.map { |t| fetch(h, t) }
  end
end

[0, 20, 300].each do |size|
  [false, true].each do |ident|
    first = survey(size, ident)
    200.times { raise "changed" unless survey(size, ident) == first }
    p size, ident, first
  end
end

[false, true].each do |ident|
  first = single(ident)
  60.times { raise "changed" unless single(ident) == first }
  p first
end

loud = Hash.new { |h, k| "made #{k.class}" }
plain = Hash.new(:default)
sub = SubHash.new
40.times { |i| sub[i] = i; sub[i.to_s] = i }
300.times do |i|
  raise "loud" unless fetch(loud, Plain.new) == "made Plain"
  raise "plain" unless fetch(plain, Plain.new) == :default
  raise "sub" unless fetch(sub, "7") == 7 && fetch(sub, 7) == 7
  raise "sub miss" unless fetch(sub, "x").nil? && !ask(sub, "x")
end
p loud.size, plain.size

class Late
end

late = Late.new
other = Late.new
table = fill(20, false)
table[late] = :late
500.times { raise "late" unless fetch(table, late) == :late && fetch(table, other).nil? }
class Late
  def hash
    11
  end

  def eql?(_)
    true
  end
end
p fetch(table, late), fetch(table, other)
table[late] = :again
500.times { raise "other" unless fetch(table, other) == :again }
p fetch(table, other), table.size

broken = Object.new
def broken.hash
  raise ArgumentError, "no hash"
end
p((fetch(table, broken) rescue $!.message))

class String
  alias old_eql? eql?
  def eql?(other)
    $asked = true
    old_eql?(other)
  end
end
mixed = { SubString.new("abc") => 1 }
p fetch(mixed, "abc"), $asked

class Symbol
  def eql?(_)
    true
  end
end
p fetch({ sym: 1 }, :sym), fetch({ sym: 1 }, :other)
