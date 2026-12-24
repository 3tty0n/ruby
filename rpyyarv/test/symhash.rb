class Key
  attr_reader :n
  def initialize(n) = @n = n
  def hash = 1
  def eql?(o) = o.is_a?(Key) && (puts "eql? #{n} #{o.n}"; o.n == n)
end

def run(label)
  r = nil
  3000.times { r = yield }
  p [label, r]
end

plain = { a: 1, b: 2, c: 3 }
run(:hit) { plain[:b] }
run(:miss) { plain[:zz] }
run(:key_hit) { plain.key?(:c) }
run(:key_miss) { plain.key?(:zz) }

mixed = { "s" => 1, Key.new(1) => 2, m: 3 }
run(:mixed_hit) { mixed[:m] }
run(:mixed_miss) { mixed[:zz] }
run(:mixed_key) { mixed.key?(:zz) }
run(:mixed_str) { mixed["s"] }
p mixed[Key.new(1)], mixed[Key.new(2)]

holed = { x: 1, y: 2, z: 3 }
holed.delete(:x)
run(:holed) { holed[:z] }
run(:holed_gone) { holed[:x] }
run(:holed_key) { holed.key?(:x) }

big = {}
12.times { |i| big[:"k#{i}"] = i }
run(:big) { big[:k11] }
run(:big_key) { big.key?(:k3) }
big[:k5] = :five
p big[:k5]

ident = { q: 1 }.compare_by_identity
run(:ident) { ident[:q] }
ident[:q] = 2
p ident[:q]

dyn = "dyn_#{rand(1).to_s}_sym".to_sym
dh = { dyn => 7, s: 8 }
run(:dyn) { dh[dyn] }
run(:dyn_s) { dh[:s] }

dflt = Hash.new(:dflt)
dflt[:have] = 1
run(:dflt) { dflt[:nope] }
calls = 0
dp = Hash.new { |h, k| calls += 1; k }
dp[:have] = 1
run(:dproc) { dp[:nope] }
p calls

st = { a: 0, b: 0 }
3000.times { |i| st[:a] = i; st[:b] = "v#{i}" }
p st
n = 0
3000.times { |i| h = { a: 1 }; h[:new] = i; n += h.size }
p n
fz = { a: 1 }.freeze
begin
  fz[:a] = 2
rescue => e
  p e.class
end
it = { a: 1, b: 2 }
it.each { |k, _| it[:a] = 10 }
p it

old = { a: nil, b: nil, c: nil }
4.times { GC.start }
2000.times do |i|
  old[:a] = "s#{i}"
  old[:b] = [i, "t#{i}"]
  old[:c] = { i: i }
end
GC.start
p old
p plain.size, mixed.size, holed.size

class SubH < Hash
  def default(k = nil) = :sub_default
end
sub = SubH.new
sub[:a] = 1
run(:sub_hit) { sub[:a] }
run(:sub_miss) { sub[:zz] }
empty = {}
run(:empty_miss) { empty[:zz] }
fz2 = Hash.new(:fz).merge!(a: 1).freeze
run(:frozen_miss) { fz2[:zz] }
class Hash
  def default(k = nil) = :redefined_default
end
run(:redef_miss) { plain[:zz] }
run(:redef_hit) { plain[:a] }
