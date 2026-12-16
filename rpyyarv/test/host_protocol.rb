class X; end
x = X.new
r = []
3.times { r << x.respond_to?(:foo) }
class X
  def respond_to_missing?(m, priv = false) = m == :foo || (priv && m == :secret)
end
3.times { r << x.respond_to?(:foo) << x.respond_to?(:bar) }
class X
  def foo = 1
  private :foo
  def secret = 2
  private :secret
  def pub = 3
end
3.times do
  r << x.respond_to?(:foo) << x.respond_to?(:secret) << x.respond_to?(:pub)
  r << x.respond_to?(:secret, true) << x.respond_to?("foo") << x.respond_to?("nope")
end
p r

class Y
  def respond_to_missing?(m, priv = false)
    raise ArgumentError, "rtm #{m}" if m == :boom
    m.to_s.start_with?("dyn_")
  end
end
y = Y.new
c = 0
2000.times do |i|
  c += 1 if y.respond_to?(:dyn_x)
  c += 1 if y.respond_to?(:other)
  begin
    y.respond_to?(:boom)
  rescue ArgumentError => e
    c += 100 if e.message == "rtm boom"
  end
end
p [:counts, c]

class Z
  def respond_to?(m, priv = false) = m == :anything
  def respond_to_missing?(m, priv = false) = true
end
p [Z.new.respond_to?(:anything), Z.new.respond_to?(:x)]

class W
  def respond_to_missing?(m, priv = false) = :yes
end
w = W.new
p [w.respond_to?(:q), w.respond_to?(:q, false)]
class W
  def respond_to_missing?(m, priv = false) = nil
end
p w.respond_to?(:q)
class W
  remove_method :respond_to_missing?
end
p w.respond_to?(:q)

class Opts
  def initialize = @h = {}
  def method_missing(name, *args, **kw, &blk)
    if name.end_with?("=")
      @h[name.to_s.chomp("=").to_sym] = args[0]
    elsif blk
      blk.call(@h[name], kw)
    else
      [@h[name], args, kw]
    end
  end
  def respond_to_missing?(name, priv = false) = true
end
o = Opts.new
args = [1, 2]
s = []
2000.times do |i|
  o.public_send(:level=, i)
  s = [o.public_send(:level, *args), o.send(:level, *args, k: 1), o.public_send(:level, *args) { |v, kw| [v, kw] }]
end
p s
v = 0
2000.times do |i|
  v += o.public_send(:level, *args) { |x, kw| break 5 if i.odd?; 1 }
end
p [:mm_block, v]
class Opts
  remove_method :method_missing
end
begin
  o.public_send(:level, *args)
rescue NoMethodError => e
  p [:gone, e.name]
end
GC.compact
p x.respond_to?(:foo)

class Pt
  attr_reader :x
  def initialize(x) = @x = x
  def ==(o) = o.is_a?(Pt) && o.x == x
end
a = Pt.new(1)
n = 0
3000.times { |i| n += 1 if a != Pt.new(i % 3) }
p [:neq, n]
class Ptq < Pt
  def ==(o)
    raise ArgumentError, "eq boom" if o.equal?(:boom)
    super ? :yes : nil
  end
end
q = Ptq.new(2)
p [q != Ptq.new(2), q != Ptq.new(3), q != 5]
begin
  q != :boom
rescue ArgumentError => e
  p [:neq_raise, e.message]
end
class Ptp < Pt
  private def ==(o) = true
end
p(Ptp.new(1) != Ptp.new(2))
class Ptn < Pt
  def !=(o) = :custom
end
p(Ptn.new(1) != Ptn.new(1))
p((Pt.new(1)).send(:!=, Pt.new(1)), Pt.new(1).public_send(:!=, Pt.new(2)))
class Pt
  def ==(o) = false
end
p(a != a)

class Opts2
  def method_missing(name, *args, **kw, &blk)
    return super unless name.start_with?("opt_")
    blk ? blk.call(args, kw) : [name, args, kw]
  end
  def respond_to_missing?(name, priv = false) = name.start_with?("opt_") || super
end
o2 = Opts2.new
sp = [1, 2]
r2 = nil
2000.times do
  r2 = [o2.opt_a(*sp), o2.opt_b(*sp, k: 2), o2.opt_c(*sp) { |a, k| [a.size, k] }, o2.opt_d(*sp, **{})]
end
p r2
def o2.call_self(*a) = opt_self(*a)
p o2.call_self(*sp)
begin
  o2.nope(*sp)
rescue NoMethodError => e
  p [:explicit, e.message.sub(/0x\h+/, ""), e.name, e.args]
end
class Opts2
  def fcall_nope(*a) = nope2(*a)
end
begin
  o2.fcall_nope(*sp)
rescue NameError => e
  p [:fcall, e.class, e.message.sub(/0x\h+/, ""), e.name]
end
p [o2.respond_to?(:opt_z), o2.respond_to?(:zz)]

class Late; end
late = Late.new
q = []
3.times { q << late.respond_to?(:lm) }
module LateRtm
  def respond_to_missing?(m, priv = false) = m == :lm
end
Late.include(LateRtm)
3.times { q << late.respond_to?(:lm) }
class Late2; end
l2 = Late2.new
3.times { q << l2.respond_to?(:dm) }
Late2.define_method(:respond_to_missing?) { |m, priv = false| m == :dm }
3.times { q << l2.respond_to?(:dm) }
l3 = Late2.new
3.times { q << l3.respond_to?(:sm) }
def l3.respond_to_missing?(m, priv = false) = m == :sm
3.times { q << l3.respond_to?(:sm) << Late2.new.respond_to?(:sm) }
p q
