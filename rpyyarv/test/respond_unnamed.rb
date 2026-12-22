base = Class.new { def one = 1 }
k = Class.new(base).new
def x?(k) = k.respond_to?(:foox)
def y?(k) = k.respond_to?(:fooy)
def z?(k) = k.respond_to?(:fooz)
3000.times { x?(k); z?(k) }
p x?(k), y?(k), z?(k)
prefix = "foo"
base.send(:define_method, (prefix + "x").to_sym, base.instance_method(:one))
base.send(:define_method, (prefix + "y").to_sym, base.instance_method(:one))
p x?(k), y?(k)
base.include(Module.new { def fooz = 1 })
p z?(k)
base.send(:undef_method, (prefix + "x").to_sym)
p x?(k), y?(k)
