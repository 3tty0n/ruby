def try
  yield
rescue => e
  [e.class, e.message]
end

def big(n = 20)
  h = {}
  n.times { |i| h[i] = i * 10 }
  h
end

def shapes
  r = []
  [{a: 1, b: 2}, big].each do |h|
    r << h.each { |k, v| }.equal?(h)
    out = []
    h.each { |k, v| out << [k, v] }
    r << out
    out = []
    h.each_pair { |pair| out << pair }
    r << out
    out = []
    h.each { |k| out << k }
    r << out
    out = []
    h.each { |*a| out << a }
    r << out
    out = []
    h.each { |k, (x, y)| out << [k, x, y] }
    r << out
    out = []
    r << try { h.each(&->(k, v) { out << [v, k] }) }
    r << out
    out = []
    r << try { h.each(&->(pair) { out << pair }) }
    r << out
    r << try { h.each(&->(a, b, c) { }) }
    out = []
    pr = proc { |k, v| out << [k, v] }
    h.each(&pr)
    r << out
    r << h.each(&:frozen?).size
    m = []
    def m.add(k, v) = (self << [k, v])
    r << try { h.each(&m.method(:add)) }
    r << m
    m2 = []
    def m2.add1(pair) = (self << pair)
    h.each(&m2.method(:add1))
    r << m2
  end
  r
end

def enumerators
  h = {a: 1, b: 2}
  r = []
  r << h.each.size << h.each_pair.size << h.each.inspect << h.each_pair.inspect
  r << h.each.to_a << h.each_pair.with_index.to_a
  e = h.each
  r << e.next
  r << try { h[:new] = 1 }
  r << e.next << try { e.next }
  r << (h[:later] = 3)
  r << h.each.lazy.map { |k, v| v * 2 }.first(2)
  r
end

def mutations
  r = []
  [{a: 1, b: 2, c: 3, d: 4}, big].each do |h|
    seen = []
    r << try { h.each { |k, v| seen << k; h[:zz] = 1 } }
    r << seen
    h[:zz] = 26
    r << h.size
    k0 = h.keys.first
    k1 = h.keys[1]
    k2 = h.keys[2]
    seen = []
    h.each { |k, v| seen << [k, v]; h.delete(k1) if k == k0; h.delete(k) if k == k2 }
    r << seen << h.size
    seen = []
    first = h.keys.first
    last = h.keys.last
    h.each { |k, v| seen << [k, v]; h[last] = :updated if k == first; h[k] = :mine }
    r << seen << h.values.uniq.sort_by(&:to_s)
    r << try { h.each { h.rehash } }
    r << try { h.each { h.compare_by_identity } }
    r << try { h.each { h.replace({}) } }
    r << try { h.each { h.clear; :cleared } } << h.size
    h[:after] = 1
    r << h
  end
  r
end

def exits
  r = []
  h = {a: 1, b: 2, c: 3}
  r << h.each { |k, v| break [:broke, k] if v == 2 }
  r << h.each { |k, v| next if v == 2 }.size
  r << try { h.each { |k, v| raise "boom #{k}" } }
  r << (h[:x] = 1)
  r << catch(:t) { h.each { |k, v| throw :t, [:thrown, k] } }
  r << (h[:y] = 2)
  r << lambda { h.each { |k, v| return [:returned, k] } }.call
  r << (h[:z] = 3)
  def ret_from(h) = h.each { |k, v| return [:method_return, k] }
  r << ret_from(h)
  r << (h[:w] = 4)
  f = Fiber.new { h.each { |k, v| Fiber.yield k } }
  r << f.resume << try { h[:in_fiber] = 1 }
  f.kill
  r << (h[:after_kill] = 5)
  r << h.size
  r
end

def nesting
  r = []
  h = {a: 1, b: 2}
  out = []
  h.each { |k, v| h.each { |k2, v2| out << [k, k2]; h[k2] = v2 + 1 } }
  r << out << h
  r << try { h.each { h.each { h[:n] = 1 } } }
  r << (h[:n] = 2)
  deep = lambda { |n| n == 0 ? try { h[:deep] = 1 } : h.each { |k, v| break deep.(n - 1) } }
  r << deep.(200)
  r << (h[:deep2] = 3)
  r << h.size
  r
end

class SubEach < Hash
  def each
    super { |k, v| yield k.to_s, v }
  end
end

class SubPlain < Hash; end

class EqlCounter
  attr_reader :n
  @@calls = 0
  def self.calls = @@calls
  def initialize(n) = @n = n
  def hash = 7
  def eql?(o)
    @@calls += 1
    o.is_a?(EqlCounter) && o.n == n
  end
end

def receivers
  r = []
  s = SubEach[a: 1]
  out = []
  s.each { |k, v| out << [k, v] }
  r << out
  p2 = SubPlain[a: 1, b: 2]
  out = []
  p2.each { |k, v| out << [k, v] }
  r << out << p2.each_pair.to_a
  d = Hash.new { |hh, k| hh[k] = :defaulted }
  d[:a] = 1
  out = []
  d.each { |k, v| out << [k, v, d[:a]] }
  r << out << d.size
  i = {}.compare_by_identity
  i["x".dup] = 1
  i["x".dup] = 2
  out = []
  i.each { |k, v| out << [k, v] }
  r << out
  fz = {q: 1, w: 2}.freeze
  out = []
  fz.each { |k, v| out << k }
  r << out << try { fz.each { fz[:e] = 1 } }
  e = {}
  r << e.each { raise "never" }.size
  keys = [EqlCounter.new(1), EqlCounter.new(2), EqlCounter.new(3)]
  ec = {}
  keys.each { |k| ec[k] = k.n }
  before = EqlCounter.calls
  out = []
  ec.each { |k, v| out << v }
  r << out << (EqlCounter.calls - before)
  env = []
  ENV.each_pair { |k, v| env << k if k == "HOME" }
  r << env
  r
end

def keys_values
  r = []
  [{a: 1, b: 2, c: 3}, big].each do |h|
    [:each_key, :each_value].each do |m|
      g = h.dup
      out = []
      r << g.send(m) { |x| out << x }.equal?(g) << out
      out = []
      r << try { g.send(m) { |x| out << x; g[:new] = 1 } } << out
      out = []
      ks = g.keys
      g.send(m) { |x| out << x; g.delete(ks[1]); g[ks.last] = :late }
      r << out << g.size
      out = []
      g.send(m) { |x| out << x; g.delete(g.keys.first) }
      r << out << g
      g[:refill] = 1
      r << g.send(m).size << g.send(m).inspect.size << g.send(m).to_a
      r << g.send(m) { |x| break [:broke, x] }
      r << try { g.send(m) { raise "inner" } } << (g[:again] = 2)
      r << try { g.send(m) { |a, b| } }.class
      r << try { g.send(m, &->(a, b) { }) }
      out = []
      g.send(m) { |*a| out << a }
      r << out
      r << g.freeze.send(m) { }.frozen?
      r << try { g.send(m) { g[:x] = 1 } }
    end
  end
  r
end

def filters
  r = []
  [{a: 1, b: 2, c: 3, d: 4}, big].each do |src|
    %i[select filter reject].each do |m|
      h = src.dup
      out = []
      res = h.send(m) { |k, v| out << k; v.is_a?(Integer) && v.even? }
      r << m << res << res.class << out
      r << h.send(m) { |k, v| h[k] = :seen; true }.size << h.values.uniq
      h = src.dup
      r << h.send(m) { |k, v| h[:added] = 1; false }.size << h.size
      h = src.dup
      seen = []
      r << h.send(m) { |k, v| seen << k; h.delete(h.keys.last); true }.size << seen << h.size
      i = {}.compare_by_identity
      i["x".dup] = 1
      i["x".dup] = 2
      res = i.send(m) { |k, v| v == 1 }
      r << res.compare_by_identity? << res.size
      d = Hash.new(5)
      d[:a] = 1
      res = d.send(m) { true }
      r << res.default << res[:zz]
      r << SubPlain[a: 1].send(m) { true }.class
      r << src.dup.freeze.send(m) { |k, v| true }.frozen?
      r << src.send(m) { |k| k }.size
      r << try { src.send(m, &->(k) { true }) }
      r << src.send(m, &->(k, v) { true }).size
      r << src.send(m).size << src.send(m).inspect.size
      r << src.send(m) { |k, v| break [:broke, k] }
    end
    %i[delete_if reject! select! filter! keep_if].each do |m|
      h = src.dup
      out = []
      res = h.send(m) { |k, v| out << k; v.is_a?(Integer) && v.even? }
      r << m << res.equal?(h) << res.nil? << h << out
      h = src.dup
      r << h.send(m) { false }.nil? << h.send(m) { true }.nil? << h
      r << {}.send(m) { true }.inspect
      h = src.dup
      r << try { h.send(m) { h[:added] = 1 } } << h.size
      h = src.dup
      ks = h.keys
      out = []
      h.send(m) { |k, v| out << k; h.delete(ks[2]) if k == ks[0]; h.delete(k) if k == ks[1]; k == ks[3] }
      r << out << h
      h = src.dup
      r << try { h.send(m) { |k, v| h.freeze; true } } << h.frozen? << h.size
      h = src.dup
      r << try { h.send(m) { |k, v| h.freeze; false } } << h.size
      r << try { src.dup.freeze.send(m) { true } }
      r << try { {}.freeze.send(m) { true } }
      h = src.dup
      r << h.send(m) { |k, v| break [:broke, k] } << h.size
      h = src.dup
      r << try { h.send(m) { |k, v| raise "x" if v == 2; true } } << h.size << (h[:after] = 1)
      r << src.dup.send(m).size
      out = []
      h = src.dup
      h.send(m) { |k, v| h[k] = :updated; out << h[k]; false }
      r << out << h.values.uniq
    end
    h = src.dup
    out = []
    h.delete_if { |k, v| h.each { |k2, v2| out << k2 }; true }
    r << out.size << h
  end
  keys = [EqlCounter.new(1), EqlCounter.new(2), EqlCounter.new(3)]
  ec = {}
  keys.each { |k| ec[k] = k.n }
  before = EqlCounter.calls
  r << ec.select { |k, v| v.odd? }.size << ec.reject { |k, v| v.odd? }.size
  r << ec.dup.delete_if { |k, v| v == 2 }.size << (EqlCounter.calls - before)
  r
end

class HashLike
  def to_hash = {z: 26}
end

def merges
  r = []
  %i[merge! update].each do |m|
    h = {a: 1, b: 2}
    r << h.send(m, {b: 3, c: 4}).equal?(h) << h
    r << h.send(m, {a: 0}, {d: 5}) << h.send(m)
    out = []
    r << h.send(m, {a: 10, e: 6}) { |k, o, n| out << [k, o, n]; o + n } << out
    r << try { h.send(m, {a: 1}) { |k, o, n| h[:brand_new] = 1 } } << h.key?(:brand_new)
    o = {a: 1, q: 2}
    r << try { h.send(m, o) { |k, x, y| o[:other_new] = 1 } }
    r << h.send(m, HashLike.new)
    r << try { h.send(m, 1) } << try { h.send(m, nil) }
    r << try { {}.freeze.send(m, {}) } << try { {}.freeze.send(m) }
    i = {}.compare_by_identity
    i.send(m, {"s" => 1})
    i.send(m, {"s" => 2})
    r << i.size
    k = "key".dup
    s = {}
    s.send(m, {k => 1})
    r << s.keys[0].frozen? << k.frozen?
    r << h.send(m, {a: 1}) { |*args| break args }
    r << h.send(m, {a: 2}, &->(k, x, y) { [k, x, y] })[:a]
  end
  r
end

def others
  r = []
  [{a: 1, b: 2, c: 3}, big, {}].each do |h|
    h = h.dup
    out = []
    r << h.any? { |k, v| out << k; v == 2 } << out
    r << h.any? { |pair| pair.is_a?(Array) } << h.any? { |*a| a.size == 2 }
    r << h.any? << h.any?([:a, 1]) << h.any?(Array)
    r << h.any?([:a, 1]) { |k| raise "never" }
    r << try { h.any? { h[:new_any] = 1 } } << h.key?(:new_any)
    r << try { h.any?(&->(k, v) { v == 1 }) } << try { h.any?(&->(pair) { true }) }
    out = []
    r << h.any? { |k, v| h.delete(h.keys.last); out << k; false } << out << h.size
    r << try { h.any?(1, 2) }
    h = {a: 1, b: 2, "s" => 3}
    out = []
    t = h.transform_keys { |k| out << k; k.to_s }
    r << t << t.class << out
    r << h.transform_keys(&:to_s).keys.map(&:frozen?)
    r << h.transform_keys({a: :x}) << h.transform_keys({a: :x}) { |k| [k] } << h.transform_keys({a: :x}, &:to_s)
    r << try { h.transform_keys { h[:tk_new] = 1 } }
    r << h.transform_keys { |k| h[:b] = :changed; k }[:b] << (h[:b] = 2)
    r << h.transform_keys { |k| :same } << h.transform_keys { |k, x| [k, x] }
    r << try { h.transform_keys(&->(k, v) { k }) }
    r << SubPlain[a: 1].transform_keys { |k| k }.class
    i = {}.compare_by_identity
    i["a".dup] = 1
    r << i.transform_keys { |k| k }.compare_by_identity?
    r << h.freeze.transform_keys { |k| k }.frozen? << h.transform_keys(&:to_s).size
    r << {}.transform_keys { raise "never" }
    r << h.transform_keys { |k| break [:broke, k] }
  end
  r
end

class HashEach < Hash
  def each
    yield :own, 1
    yield :two, 2
    self
  end
end

def enum_each
  r = []
  [{a: 1, b: 2, c: 3}, big].each do |src|
    h = src.dup
    out = []
    r << h.all? { |k, v| out << k; h.delete(h.keys.last); true } << out << h.size
    h = src.dup
    r << try { h.all? { h[:enum_new] = 1 } } << (h[:after] = 1)
    r << h.all? { |kv| kv.is_a?(Array) } << h.all? { |k, v| v }
    r << try { h.all?(&->(k, v) { v }) } << h.all?(&->(kv) { kv })
    h = src.dup
    r << h.max_by { |k, v| h[k] = v.to_s.size; v } << h.max_by(2) { |k, v| -v.to_s.size }
    r << try { h.max_by { h[:enum_new] = 1 } }
    r << h.max_by { |kv| kv.size }
    h = src.dup
    out = []
    h.each_cons(2) { |a| out << a; h.delete(h.keys.last) }
    r << out << h.size
    r << try { h.each_cons(2) { h[:enum_new] = 1 } }
    r << src.dup.each_cons(2).to_a.size
    r << src.count { |k, v| v.is_a?(Integer) && v.odd? } << src.find { |k, v| v == 2 }
    r << src.map { |k, v| [v, k] }.size << src.each_with_object([]) { |(k, v), a| a << k }.size
    r << try { src.dup.then { |g| g.count { g[:x] = 1 } } }
  end
  e = HashEach[q: 9]
  r << e.all? { |k, v| v > 0 } << e.max_by { |k, v| v } << e.each_cons(2).to_a << e.count << e.map { |k, v| k }
  r
end

def shareable
  h = Ractor.make_shareable({a: 1, b: [2]})
  out = []
  h.each { |k, v| out << k }
  [out, h.frozen?]
end

SECTIONS = %i[shapes enumerators mutations exits nesting receivers keys_values filters merges others enum_each shareable]

SECTIONS.each do |name|
  first = send(name)
  first.each_with_index { |v, i| puts "#{name} #{i}: #{v.inspect}" }
  stable = true
  200.times { stable &&= (send(name) == first) }
  puts "#{name} stable: #{stable}"
end

[3, 8, 12, 20].each do |n|
  keys = (1..n).map { |i| EqlCounter.new(i) }
  %i[each delete_if select reject keep_if any? transform_keys].each do |m|
    h = {}
    keys.each { |k| h[k] = k.n }
    before = EqlCounter.calls
    out = []
    res = h.send(m) { |k, v| out << k.n; k.n.odd? }
    res = res.size if res.is_a?(Hash)
    puts "eql #{n} #{m}: #{EqlCounter.calls - before} #{out.size} #{res.inspect.size} #{h.size}"
  end
end

hot = 0
3000.times do |i|
  h = {a: 1, b: 2}
  ["k#{i}", :"s#{i % 7}", i, "lit", 1.5].each do |key|
    begin
      h.each { h[key] = 1 }
    rescue RuntimeError
      hot += 1
    end
    begin
      h.each_value { h[key] = 2 }
    rescue RuntimeError
      hot += 1
    end
  end
  h[:after] = i
  hot += 1 if h.size == 3
end
puts "hot inserts #{hot}"
