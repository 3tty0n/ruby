RubyVM::InstructionSequence.compile(<<~RUBY).eval
  class Base
    def take(*a, **k, &b) = [a, k, b && b.call]
    def method_missing(name, *a, **k, &b) = [name, a, k, b && b.call]
    def respond_to_missing?(*) = true
    def new(*a, **k, &b) = [a, k, b && b.call]
    private def hidden(*a) = a
  end
RUBY

class Derived < Base
  def take(i, &b) = super("s #{i}", "t #{i}", at: "u #{i}", &b)
  def new(i) = super("s #{i}", "t #{i}", at: "u #{i}") { "v #{i}" }
  def absent(i) = super("s #{i}", "t #{i}", at: "u #{i}") { "v #{i}" }
end

def refused(o, i) = o.hidden("s #{i}", "t #{i}", at: "u #{i}") { "v #{i}" }
def asked(i, &b) = b.instance_exec("s #{i}", "t #{i}", at: "u #{i}") { |x, y, at:| [x, y, at] }
def taken(o, i) = o.take(i) { "v #{i}" }

def rounds
  o = Derived.new
  3.times.map { |i| [taken(o, i), o.new(i), o.absent(i), refused(o, i), asked(i) { }] }
end

GC.stress = true
r = rounds
GC.stress = false
puts r.map(&:inspect)
