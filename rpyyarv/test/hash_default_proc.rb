def try
  yield
rescue => e
  [e.class, e.message]
end

h = Hash.new { |hh, k| hh[k] = k.to_s * 2 }
p h[:a], h, h.size, h["s"], h[1], h[nil], h[2.5]
p try { Hash.new { break 5 }[:x] }
p try { Hash.new { next 6 }[:x] }
def m1
  h = Hash.new { return 7 }
  h[:x]
  8
end
p m1
$h2 = nil
def mk = ($h2 = Hash.new { |_, k| return k })
mk
p try { $h2[:z] }
p try { Hash.new { raise ArgumentError, "boom" }[1] }
l = Hash.new(&->(hh, k) { k * 3 })
p l[4]
l2 = Hash.new(&->(hh, k) { break k * 5 })
p l2[4]

class Sub < Hash
  def [](k) = super(k.to_s)
end
s = Sub.new { |hh, k| "d#{k}" }
p s[:q], s["q"]

class Sub2 < Hash
  def default(k) = "sd#{k}"
end
s2 = Sub2.new { |hh, k| "proc" }
p s2[:w], s2["w"]

class OO < Hash
  alias_method :_get, :[]
  protected :_get
  def [](key) = super(key.to_sym)
  def method_missing(name, *args) = self[name]
  def respond_to_missing?(*) = true
end

class IO2 < OO
  def initialize(parent = nil)
    if parent.kind_of?(OO)
      super() { |h, k| parent._get(k) }
    elsif parent
      super() { |h, k| parent[k] }
    else
      super()
    end
  end
end

root = OO.new
root[:a] = 1
mid = IO2.new(root)
mid[:b] = 2
leaf = IO2.new(mid)
leaf[:c] = 3
other = IO2.new({d: 4})
p [leaf[:a], leaf[:b], leaf[:c], leaf[:x], leaf.a, leaf.b, other[:d], other[:e]]

def self_in = Hash.new { |_, k| [self.class, k] }
p self_in[:t]
h3 = Hash.new(0)
p h3[:x], h3["y"], h3
h4 = Hash.new { |hh, k| hh.default_proc = nil; :reset }
p h4[1], h4[2]
p try { Hash.new { |hh, k| hh.fetch(k) }[:nope] }
cnt = 0
h6 = Hash.new { |hh, k| cnt += 1; k }
100.times { |i| h6[i] }
p cnt
dflt = Hash.new { |hh, k| caller_locations(0, 1)[0].label }
p dflt[:loc]
p Hash.new { |*a| a.size }[1]
p Hash.new { |a| a.class }[1]
p Hash.new { |a, b, c| [a.class, b, c] }[1]
h7 = {}.compare_by_identity
h7.default_proc = proc { |hh, k| :ident }
p h7["x"]
fr = Hash.new { |hh, k| hh[k] = 1 }.freeze
p try { fr[:a] }
p Hash.new { |hh, k| k }[:ok]
hm = Hash.new(&:to_s.to_proc) rescue p($!.class)
def two(h, k) = [:method, k]
hmeth = Hash.new(&method(:two))
p hmeth[:m]
hd = {}
hd.default = 9
p hd[:z]
hd.default_proc = proc { |_, k| [:late, k] }
p hd[:z]
class Hash
  alias_method :__orig_default, :default
end
p Hash.new { |_, k| k }[:after_alias]
obj = Object.new
p Hash.new { |_, k| k.equal?(obj) }[obj]
sym = "dyn#{rand(1)}".to_sym
p Hash.new { |_, k| k }[sym]
nested = Hash.new { |a, k| a[k] = Hash.new { |b, j| b[j] = [k, j] } }
p nested[:x][:y], nested
fib = Hash.new { |f, n| f[n] = n < 2 ? n : f[n - 1] + f[n - 2] }
p fib[80]
ex = Hash.new { |_, k| raise KeyError, "nope #{k}" }
begin
  ex[:q]
rescue KeyError => e
  p e.message
end
p(catch(:t) { Hash.new { throw :t, :thrown }[1] })
counted = Hash.new { |hh, k| hh.size }
p [counted[:a], counted["b"], counted[3]]
class Hash
  def default(k = nil) = :redefined
end
p Hash.new { :proc }[:q]
