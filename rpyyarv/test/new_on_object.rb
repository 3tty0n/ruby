RubyVM::InstructionSequence.compile(<<~RUBY).eval
  class Box
    def new(*a) = (binding if $never; [:mine, a, block_given?])
  end
RUBY
Pair = Struct.new(:a, :b)
def make(o, i) = o.new(i)
def make_with(o, i) = o.new(i) { }
o = Box.new
GC.stress = true
r = 3.times.map { |i| [make(o, "a#{i}"), make_with(o, i), make(Pair, i), make(Array, i)] }
GC.stress = false
p r, 200.times.map { |i| make(i.odd? ? o : Pair, i) }.last(2)
p((make(5, 1) rescue $!.message))
class Named
  alias new respond_to?
end
puts 5000.times.count { |i| make(Named.new, :dup) }
GC.start
puts ObjectSpace.each_object(Named).count < 100
