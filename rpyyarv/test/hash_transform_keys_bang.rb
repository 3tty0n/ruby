def try
  yield
rescue => e
  [e.class, e.message]
end

class Key
  attr_reader :k
  def initialize(k) = @k = k
  def hash = ($calls << [:hash, @k]; @k % 4)
  def eql?(o) = ($calls << [:eql?, @k, o.k]; o.is_a?(Key) && @k == o.k)
  def inspect = "K#{@k}"
end

def big(n = 20)
  h = {}
  n.times { |i| h[i] = i * 10 }
  h
end

def cases
  r = []
  [{a: 1, b: 2}, {}, big].each do |h|
    h2 = h.dup
    r << h2.transform_keys! { |k| k.to_s }.equal?(h2) << h2
    h2 = h.dup
    r << h2.transform_keys! { |k| k.is_a?(Integer) ? k + 1 : k } << h2.keys
    h2 = h.dup
    r << h2.transform_keys! { |k| :same } << h2
  end
  h = {a: 1, b: 2, c: 3}
  r << h.transform_keys! { |k| {a: :b, b: :c, c: :a}[k] }
  h = {1 => :x, 2 => :y, 3 => :z}
  r << h.transform_keys! { |k| k * 2 }
  h = {a: 1}
  r << h.transform_keys!.size << h.transform_keys!.inspect
  r << h.transform_keys!.each { |k| k.to_s } << h
  r << {a: 1, b: 2}.transform_keys!({a: :x}) << {a: 1, b: 2}.transform_keys!({a: :x}) { |k| k.to_s }
  r << try { {a: 1}.freeze.transform_keys! { |k| k } }
  r << try { {}.freeze.transform_keys! { |k| k } }
  h = {a: 1, b: 2, c: 3}
  r << try { h.transform_keys! { |k| raise "at #{k}" if k == :b; k.to_s } } << h
  h = {a: 1, b: 2, c: 3}
  r << h.transform_keys! { |k| break k if k == :b; k.to_s } << h
  h = {a: 1, b: 2, c: 3}
  r << h.transform_keys! { |k| next k.to_s * 2 } << h
  h = {a: 1, b: 2}
  r << h.transform_keys! { |k| h[:z] = 9 if k == :a; k.to_s } << h
  h = {a: 1, b: 2, c: 3}
  r << h.transform_keys! { |k| h.delete(:c) if k == :a; k.to_s } << h
  s = "str"
  h = {a: 1}
  h.transform_keys! { |k| s }
  r << h.keys[0].frozen? << h.keys[0].equal?(s) << s.frozen?
  h = {}.compare_by_identity
  h[:a] = 1
  h.transform_keys! { |k| s }
  r << h.keys[0].equal?(s) << h.compare_by_identity?
  h = Hash.new { |hh, k| :dflt }
  h[:a] = 1
  r << h.transform_keys! { |k| k.to_s } << h[:zz]
  sub = Class.new(Hash) do
    def []=(k, v)
      raise "not called"
    end
  end
  h = sub.new
  h.store(:a, 1)
  r << h.transform_keys! { |k| k.to_s } << h.class.superclass
  $calls = []
  h = {Key.new(1) => :a, Key.new(5) => :b, Key.new(2) => :c}
  h.transform_keys! { |k| Key.new(k.k + 4) }
  r << h << $calls
  $calls = []
  h = {}
  20.times { |i| h[Key.new(i)] = i }
  h.transform_keys! { |k| Key.new(k.k % 7) }
  r << h.size << $calls.size << $calls.first(12)
  h = {a: 1, b: 2}
  r << h.transform_keys!(&:to_s) << h.transform_keys!(&->(k) { k + "!" })
  r << try { {a: 1}.transform_keys!(&->(k, x) { k }) }
  h = {[1, 2] => 3}
  r << h.transform_keys! { |a, b| [b, a] }
  h = big(200)
  h.transform_keys! { |k| k.odd? ? k : k + 1000 }
  r << h.size << h.keys.first(5) << h.keys.last(5)
  r
end

p cases
GC.start
p cases == cases
