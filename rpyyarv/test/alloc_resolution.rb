class Pt
  def initialize(x) = @x = x
  attr_reader :x
end
class Sub < Pt; end
S = Struct.new(:a, :b)
D = Data.define(:v)
class MyStr < String; end
class MyArr < Array; end
class MyHash < Hash; end
class MyErr < StandardError; end
dyn = Class.new(Pt)

t = 0
3000.times do |i|
  t += Pt.new(i).x + Sub.new(1).x + S.new(i, 2).a + D.new(v: i).v
  t += MyStr.new("ab").size + MyArr.new(2, 0).size + MyHash.new(0)[:z]
  t += MyErr.new("m").message.size + dyn.new(3).x
  t += 1 if Object.new.frozen? == false
end
p [:alloc, t]

p [:classes, Pt.new(1).class, Sub.new(1).class, S.new(1, 2).class, MyStr.new("x").class,
   MyArr.new.class, MyHash.new.class, MyErr.new.class, dyn.new(1).class == dyn]

objs = []
200.times { |i| objs << Pt.new(i) << S.new(i, i) }
GC.compact
GC.start
3000.times { |i| t += Pt.new(i).x }
p [:compact, t, objs.sum { |o| o.is_a?(Pt) ? o.x : o.a }]

class Pt
  def self.new(*) = :custom
end
r = []
3.times { r << Pt.new(1) }
p [:self_new, r]
class << Pt
  remove_method :new
end
p [:restored, Pt.new(5).x]

begin
  Pt.singleton_class.new
rescue TypeError => e
  p [:singleton, e.message]
end
begin
  Class.allocate.new
rescue TypeError => e
  p [:uninitialized, e.message]
end
c = 0
3000.times { c += Class.new(Pt).new(1).x }
p [:fresh_classes, c]
class Base2; end
class Kid2 < Base2; end
k = []
3000.times { k << Kid2.new.class }
q = Kid2.dup
3000.times { k << q.new.class }
p [:dup, k.uniq.size, q.new.class == q]
