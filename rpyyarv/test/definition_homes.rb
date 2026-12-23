def told
  yield
rescue NoMethodError, NameError => e
  [e.class, e.message.gsub(/0x\h+/, "0x"), e.name, (e.receiver.class.to_s[/\A\w+/] rescue nil)]
end

class Evals
  Inner = 5
  def make = eval("def made = 1")
  def nested = eval("[Inner, Module.nesting, self.class]")
end
e = Evals.new
p e.make, e.made, e.nested, Object.private_method_defined?(:made)
o = Object.new
o.instance_exec { eval("def by_exec = 2") }
o.instance_eval { eval("def by_eval = 3") }
p o.by_exec, o.by_eval, o.singleton_methods.sort, Object.private_method_defined?(:by_exec)
Evals.class_exec { eval("def by_class = 4") }
p e.by_class

class Nests
  def outer
    def inner = 5
    self
  end
  define_method(:made) { def deep = 6; self }
  private def hides
    def shown = 7
    self
  end
  def reveal = hides
end
n = Nests.new.outer.made.reveal
p n.inner, n.deep, n.shown, Nests.public_instance_methods(false).sort, Object.private_method_defined?(:inner)
def top_outer = (def top_inner = 8)
top_outer
p told { 1.top_outer }, 1.top_inner

class Opened; end
def opened(name) = [Opened.public_method_defined?(name), Object.private_method_defined?(name)]
def exec_in(k, *a, &blk) = k.class_exec(*a, &blk)
Opened.class_exec { def by_exec_a = 1 }
Opened.module_exec(2) { |v| def by_exec_b = 1; define_method(:given) { v } }
exec_in(Opened, 3) { |v| def by_exec_c = 1 }
Opened.class_exec(&proc { def by_exec_d = 1 })
Opened.send(:class_exec) { private def by_exec_e = 1 }
Opened.define_method(:maker) { def by_maker = 1 }
Opened.new.maker
p %i[by_exec_a by_exec_b by_exec_c by_exec_d by_exec_e by_maker].map { |m| opened(m) }, Opened.new.given
p told { Opened.new.by_exec_e }, (Opened.class_exec { break :left })
exec_in(Opened, *[4, 5]) { |v, w| define_method(:both) { v + w } }
p Opened.new.both, exec_in(Opened) { break :through }, Opened.class_eval { break :evaled }
p "s".instance_eval { break size }, "s".instance_exec(4) { |v| break v }, "s".instance_exec(*[5]) { |v| v }
p Class.new { break :made }, Struct.new(:a) { break :struct }, Module.new { break :mod }
