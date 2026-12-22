def bar_of(o)
  o.bar
rescue NoMethodError
  :undef
end

def other_bar_of(o)
  o.bar
rescue NoMethodError
  :undef
end

class Base; def bar = 1; end

def try(label, mid, leaf, how)
  o = leaf.new
  bar_of(o)
  if how == :send
    mid.send(:undef_method, :bar)
  else
    mid.class_eval { undef_method :bar }
  end
  before = bar_of(o)
  o.define_singleton_method(:zed) { 3 }
  puts "#{label}: #{before} #{bar_of(o)} #{bar_of(leaf.new)}"
end

class M1 < Base; end
class L1 < M1; end
try("named/named", M1, L1, :send)
class M2 < Base; end
try("named/anonymous", M2, Class.new(M2), :send)
m = Class.new(Base)
try("anonymous/anonymous", m, Class.new(m), :send)
m = Class.new(Base)
try("anonymous itself", m, m, :send)
m = Class.new(Base)
try("class_eval", m, Class.new(m), :eval)

mid = Class.new(Base)
leaf = Class.new(mid)
a = leaf.new
b = leaf.new
mid.send(:undef_method, :bar)
p bar_of(b)
a.define_singleton_method(:zed) { 3 }
p bar_of(b)
other = Class.new(Base)
other_bar_of(other.new)
other.include(Module.new)
p [bar_of(b), other_bar_of(b)]

many = 12.times.map { Class.new(mid) }.map(&:new)
other_objs = 12.times.map { Class.new(Base) }.map(&:new)
40.times do |i|
  many[i % 12].define_singleton_method(:zed) { i }
  other_objs[i % 12].singleton_class.include(Module.new)
  got = many.map { |o| bar_of(o) }.uniq + other_objs.map { |o| bar_of(o) }.uniq
  p got unless got == [:undef, 1]
end
puts "done"
