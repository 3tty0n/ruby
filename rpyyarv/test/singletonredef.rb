# Singleton defs stay per object, and a hot redefinition takes effect.
class Enc
  def initialize(tag)
    instance_eval "def basic(c) = #{tag.inspect} + c"
  end
  def run(s) = s.chars.map { basic(_1) }.join
  def label = "plain"
end

a = Enc.new("a")
r1 = 3000.times.map { a.run("xy") }.uniq
b = Enc.new("b")
r2 = 3000.times.map { [a.run("x"), b.run("x")] }.uniq
def a.basic(c) = "A" + c
r3 = 3000.times.map { [a.run("x"), b.run("x")] }.uniq
a.singleton_class.send(:remove_method, :basic)
r4 = (a.run("x") rescue $!.class)
o = Enc.new("o")
r5 = 3000.times.map { o.label }.uniq
o.define_singleton_method(:label) { "single" }
r6 = 3000.times.map { [o.label, b.label] }.uniq
c = o.clone
r7 = [c.label, c.run("z")]
p r1, r2, r3, r4, r5, r6, r7
