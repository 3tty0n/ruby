class Leaf
  attr_reader :w
  def initialize(x); @x = x; @m = nil; @f = false; end
  def c; 42; end
  def str; "lit"; end
  def sym; :leaf; end
  def n; end
  def s; self; end
  def a(v); v; end
  def a2(v, u); v; end
  def x; @x; end
  def x=(v); @x = v; end
  def m; @m ||= [@x]; end
  def f; @f ||= :filled; end
  def reset_f; @f = false; end
  def none; @none; end
  def self.cls; @cls; end
  def self.cls=(v); @cls = v; end
end

class Kid < Leaf
  def x; super; end
  def c; super + 1; end
end

module Pre
  def x; [:pre, super]; end
end

class Pref < Leaf
  prepend Pre
end

class Leaf
  alias_method :y, :x
  alias_method :y=, :x=
  define_method(:dm, instance_method(:c))
end

def hot(o, n)
  t = 0
  i = 0
  while i < n
    o.x = i
    t += o.x + o.c + (o.n ? 1 : 0) + (o.s.equal?(o) ? 1 : 0) + o.a(2) + o.a2(3, 4) + o.m.size
    t += 1 if o.f == :filled
    o.reset_f if i % 3 == 0
    t += 1 if o.none.nil?
    t += o.y + o.dm
    i += 1
  end
  t
end

l = Leaf.new(3)
p hot(l, 20000)
p l.str, l.str.frozen?, l.sym, l.m, l.f
p Kid.new(5).x, Kid.new(5).c, Pref.new(6).x
Leaf.cls = 9
p Leaf.cls

fz = Leaf.new(1).freeze
begin
  fz.x = 2
rescue => e
  p e.class, e.message.split(':').first
end
p fz.x, fz.c
begin
  fz.m
rescue => e
  p e.class
end

begin
  l.x(1)
rescue ArgumentError => e
  p e.message
end
begin
  l.a
rescue ArgumentError => e
  p e.message
end
begin
  l.c { :blk }
  p l.c { :blk }
end
p l.x(*[]), l.a(*[7]), l.send(:c), l.public_send(:a, 8), [1, 2].map(&:itself).size

um = Leaf.instance_method(:x)
p um.arity, Leaf.instance_method(:a).parameters, Leaf.instance_method(:x=).parameters
p um.source_location[1], Leaf.instance_method(:y).name

class Integer
  def leaf_iv; @leaf_iv; end
  def leaf_iv=(v); @leaf_iv = v; end
end
p 5.leaf_iv
begin
  5.leaf_iv = 1
rescue => e
  p e.class
end

class Leaf
  def c; 43; end
  def x; @x * 10; end
end
p hot(l, 2000)


class Plain
  def kw(a, b: 1); a; end
  def opt(a = 4); a; end
end
p Plain.new.kw(3), Plain.new.opt, Plain.new.opt(5)
GC.start
GC.compact if GC.respond_to?(:compact)
p hot(Leaf.new(2), 3000)
