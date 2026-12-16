class Box
  def initialize(n)
    @n = n
  end
  def secret = "box#{@n}"
  SCOPED = "in-box"
end

b = Box.new(1)
puts b.instance_eval { self.class }
puts b.instance_eval { secret }
puts b.instance_eval { @n }
puts b.instance_eval { |o| o.equal?(b) }
begin
  b.instance_eval { SCOPED }
rescue NameError
  puts "NameError SCOPED"
end
puts b.instance_exec(2, 3) { |x, y| secret + (x + y).to_s }
puts b.instance_exec { @n }

class Builder
  def initialize = @parts = []
  def use(x) = @parts << x
  def run(&blk)
    instance_eval(&blk)
    @parts.join(",")
  end
end
puts Builder.new.run { use "a"; use "b" }

o = Box.new(9)
o.instance_eval do
  def only_here = "singleton"
end
puts o.only_here
puts Box.new(9).respond_to?(:only_here)

outer = "captured"
puts b.instance_eval { outer }

puts self.to_s
puts b.instance_eval { 1 }
puts self.to_s

puts Box.instance_eval { name }
puts b.instance_eval { Box.new(5).instance_eval { @n } }

def wrapper(b)
  b.instance_eval { return "early" }
  "late"
end
puts wrapper(b)
begin
  b.instance_eval { raise "boom" }
rescue RuntimeError => e
  puts e.message
end

puts 7.instance_eval { self + 1 }
puts nil.instance_eval { inspect }
puts :s.instance_exec(1) { |x| to_s + x.to_s }

puts b.instance_exec(*[4, 5]) { |*a| a.sum }

GC.disable
before = ObjectSpace.count_objects[:T_CLASS]
20.times { Box.new(0).instance_exec { @n } }
puts ObjectSpace.count_objects[:T_CLASS] - before
GC.enable
a = Box.new(4)
c = Box.new(5)
a.instance_exec { c.instance_exec { def nested_def = "nested" } }
puts c.nested_def, a.respond_to?(:nested_def)
d = Box.new(6)
d.instance_eval { alias aka secret }
puts d.aka
k = Box.new(7).instance_exec { Class.new { def hi = "hi" } }
puts k.new.hi
puts b.instance_eval { defined?(SCOPED).inspect }
pr = Box.new(8).instance_exec { proc { @n } }
GC.start
puts pr.call
e = Box.new(9)
e.instance_exec { eval("def via_eval = 'ev'") }
puts e.via_eval

class BasicObject
  def instance_eval(*_args) = "redefined-instance_eval"
end
puts b.instance_eval { secret }
