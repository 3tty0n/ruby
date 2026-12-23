RubyVM::InstructionSequence.compile(<<~RUBY).eval
  module Host
    def self.hide(k, m) = k.send(:private, m)
    def self.show(k, m) = k.send(:public, m)
  end
RUBY

def outcome
  yield
rescue NoMethodError => e
  e.message
end

def add(a, b) = a + b
def less(a, b) = a < b
def scale(a, b) = a * b
def size_of(a) = a.size
def first_of(a) = a.first

CASES = [
  [Integer, :+, -> { add(1, 2) }],
  [Integer, :<, -> { less(1, 2) }],
  [Float, :*, -> { scale(2.0, 3.0) }],
  [String, :size, -> { size_of("abc") }],
  [Array, :first, -> { first_of([7, 8]) }],
]
CASES.each do |k, m, call|
  p 300.times.map { outcome(&call) }.uniq
  Host.hide(k, m)
  p [k, m, outcome(&call)]
  Host.show(k, m)
  p 300.times.map { outcome(&call) }.uniq
end
