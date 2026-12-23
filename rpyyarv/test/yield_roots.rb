def one(i) = yield("one #{i}")
def two(i) = yield("a #{i}", ["b", i])
def four(i) = yield("a #{i}", "b #{i}", i, "d #{i}")
def named(i) = yield("n #{i}", at: "at #{i}")
def rest(i) = yield(*Array.new(20) { |j| "r #{i + j}" })

def churn = Array.new(200) { |j| "x" * 40 + j.to_s }

RubyVM::InstructionSequence.compile(<<~RUBY).eval
  def collect
    r = []
    GC.start
    one(1) { |*a| churn; GC.start; churn; r << a }
    two(2) { |*a| churn; GC.start; churn; r << a }
    four(3) { |*a| churn; GC.start; churn; r << a }
    named(4) { |*a, **k| churn; GC.start; churn; r << a << k }
    rest(5) { |*a| churn; GC.start; churn; r << a.size << a.first << a.last }
    r
  end

  def stressed
    GC.stress = true
    collect
  ensure
    GC.stress = false
  end

  def spread(n)
    s = 0
    n.times do |i|
      one(i) { |x| s += x.size }
      two(i) { |x, (y, z)| s += x.size + y.size + z }
      four(i) { |a, b, c, d| s += a.size + b.size + c + d.size }
    end
    s
  end
RUBY

p collect
p stressed
p spread(20_000)
