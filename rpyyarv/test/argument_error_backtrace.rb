def one(x) = x
def two(a,
        b)
  [a, b]
end
def key(a:) = a
def bare = yield
def left = proc { return 1 }

module Tools
  def self.cut(x) = x
  def mixed(x) = x
end

class Box
  include Tools
  def initialize(x) = @x = x
  define_method(:dyn) { |x| x }
  class << self
    def open(x) = x
  end
end

def seen
  yield
rescue ArgumentError, LocalJumpError => e
  [e.class, e.message, e.backtrace.map { |l| l.sub(/\A.*\//, "") }]
end

def scenes
  box = Box.new(1)
  [
    seen { one },
    seen { one(1, 2) },
    seen { two(1) },
    seen { key },
    seen { key(a: 1, b: 2) },
    seen { key(**{ a: 1, "c": 3 }) },
    seen { Tools.cut },
    seen { Box.open },
    seen { box.mixed },
    seen { box.dyn },
    seen { ->(x) { x }.call },
    seen { [->(x) { x }].each { |l| l.call } },
    seen { [1].each { one } },
    seen { 1.times { one } },
    seen { [3].each { |x| one(x, x) } },
    seen { bare },
    seen { left.call },
  ]
end

scenes.each { |s| p s }
300.times { scenes }
p scenes.map { |s| s.last.size }
begin
  one
rescue ArgumentError => e
  p e.backtrace.size
  begin
    raise e
  rescue ArgumentError => again
    p again.backtrace == e.backtrace
  end
end
