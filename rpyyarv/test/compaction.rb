def compact!
  GC.verify_compaction_references(expand_heap: true, toward: :empty)
  GC.compact
end

S = String.new("hello world")
A = [1, 2, 3]
H = { a: 1 }
class K
  def initialize; @v = 7; end
  def v; @v; end
end
O = K.new
def consts; S.length + A.length + H.size + O.v; end
n = 0
200_000.times { n += consts }
puts n
compact!
n = 0
200_000.times { n += consts }
puts n
puts S, A.inspect, H.inspect, O.v

def located; :here; end
m = method(:located)
puts m.source_location.inspect
compact!
puts m.source_location.inspect, located, m.call

module Late
  X = "x" * 3
  def self.ping; X.size; end
end
puts Late.ping
compact!
puts Late.ping, Late::X

module M; def who; "M>" + super; end; end
class Base; def who; "Base"; end; end
class Derived < Base; include M; def who; "D>" + super; end; end
d = Derived.new
puts d.who, d.respond_to?(:who), d.kind_of?(M)
compact!
puts d.who, d.respond_to?(:who), d.kind_of?(M)

r = [1, 2, 3].map { |x| compact!; x * 2 }
puts r.inspect

pr = proc { |x| S + x.to_s }
h = { k: pr }
compact!
puts h[:k].call(1)

e = Encoding.find("UTF-8")
compact!
puts e == Encoding.find("UTF-8")

P = Struct.new(:x, :y)
p1 = P.new(1, 2)
puts p1.x + p1.y
compact!
puts p1.x + p1.y

f = Fiber.new { compact!; Fiber.yield 1; compact!; 2 }
puts f.resume
compact!
puts f.resume

begin
  [1].each { compact!; raise "boom" }
rescue => err
  compact!
  puts err.message
end
puts GC.stat[:compact_count] > 5
