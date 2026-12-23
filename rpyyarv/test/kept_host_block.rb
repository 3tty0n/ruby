def kept = -> { yield 4 }
def kept_open = proc { |z| yield z }
def in_fiber = Fiber.new { yield 6 }.resume
def in_enum = Enumerator.new { |y| y << yield(7) << yield(8) }
def from_depth(n) = n == 0 ? yield(n) : [n].map { |m| from_depth(m - 1) { |x| yield x + m } }.first

RubyVM::InstructionSequence.compile(<<~RUBY).eval
  module Host
    def self.kept(o) = o.send(:kept) { |x| x + 10 }
    def self.kept_open(o) = o.send(:kept_open) { |x| x + 20 }
    def self.call(f, *a) = f.call(*a)
    def self.call_with(f, *a, &b) = f.call(*a, &b)
    def self.other(o, f) = o.send(:run) { f.call }
    def self.in_fiber(o) = o.send(:in_fiber) { |x| x + 30 }
    def self.in_enum(o) = o.send(:in_enum) { |x| x + 40 }
    def self.from_depth(o, n) = o.send(:from_depth, n) { |x| x + 50 }
  end
RUBY
def run = [yield, yield]

f = Host.kept(self)
g = Host.kept_open(self)
100.times { f.call; Host.call(f) }
p f.call, Host.call(f), Host.call_with(f) { :wrong }
p g.call(1), Host.call(g, 1), Host.call_with(g, 1) { :wrong }
p [1, 2].map(&g), Host.other(self, f)
p Host.in_fiber(self), Host.in_enum(self).to_a, Host.in_enum(self).next
p Host.from_depth(self, 3), Fiber.new { Host.call(f) }.resume
