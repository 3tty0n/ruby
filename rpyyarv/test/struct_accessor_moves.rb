def read(s) = s.d

def write(s, v) = s.d = v

def warm(s)
  200.times { read(s); write(s, 5) }
end

def report(name, s)
  write(s, 7)
  p [name, read(s), s[:d], s.instance_variable_get(:@d)]
end

def host_accessor
  m = Module.new
  m.attr_accessor :d
  m
end

DIRECT, INHERITED, INCLUDED, EXTENDED = Array.new(4) { host_accessor }

def fresh(parent)
  s = parent.new(5)
  s.instance_variable_set(:@d, 9)
  s
end

direct = Struct.new(:d)
s = fresh(direct)
warm(s)
direct.prepend(DIRECT)
p read(s)
report(:direct, s)

parent = Struct.new(:d)
s = fresh(Class.new(parent))
warm(s)
parent.prepend(INHERITED)
p read(s)
report(:inherited, s)

between = Struct.new(:d)
child = Class.new(between)
s = fresh(child)
warm(s)
child.include(INCLUDED)
p read(s)
report(:included, s)

single = Struct.new(:d)
s = fresh(single)
other = fresh(single)
warm(s)
s.extend(EXTENDED)
p read(s)
report(:extended, s)
report(:untouched, other)

def build(k) = k.new(1)

counted = Struct.new(:a, :b)
seen = Module.new { def initialize(a) = super(a, a + 1) }
200.times { build(counted) }
counted.prepend(seen)
p build(counted)
