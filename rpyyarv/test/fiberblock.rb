def collect(n)
  a = []
  n.times { |i| a << "garbage #{i}" }
  a.size
end

f = Fiber.new do |first|
  second = Fiber.yield(first * 2)
  third = Fiber.yield(second + 1)
  "done #{third}"
end
p f.resume(3)
p f.resume(10)
p f.resume(:last)
p f.alive?

def deep(n, &blk)
  return blk.call(n) if n.zero?
  deep(n - 1, &blk) + n
end

g = Fiber.new do
  deep(4) { |n| Fiber.yield("at #{n}"); 100 }
end
p g.resume
p g.resume

a = Fiber.new { 3.times { |i| Fiber.yield("a#{i}") }; 'a done' }
b = Fiber.new { 3.times { |i| Fiber.yield("b#{i * 2}") }; 'b done' }
8.times { |i| print(i.even? ? a.resume : b.resume, ' ') }
puts

h = Fiber.new do
  words = %w[one two three]
  Fiber.yield(words.join('-'))
  words.map { |w| w.upcase }.join(',')
end
p h.resume
p collect(200)
GC.start
p h.resume

2.times do
  lost = Fiber.new { Fiber.yield(:parked); :never }
  p lost.resume
end
p collect(200)
GC.start
p :survived

class FiberWithLength < Fiber
  attr_reader :length

  def initialize(length)
    @length = length
    super()
  end
end

fw = FiberWithLength.new(7) { |x| Fiber.yield(x + 1); :end }
p fw.length
p fw.resume(1)
p fw.resume
p Class.new(Fiber).new { :anon }.resume

bad = Fiber.new { raise ArgumentError, 'from inside' }
begin
  bad.resume
rescue ArgumentError => e
  p [e.class, e.message]
end
p bad.alive?

late = Fiber.new { Fiber.yield(:ok); raise 'later' }
p late.resume
begin
  late.resume
rescue RuntimeError => e
  p e.message
end

k = Fiber.new do
  begin
    Fiber.yield(:before)
    :unreached
  rescue Exception => e
    puts "rescued #{e.class}"
  ensure
    puts 'ensured'
  end
end
p k.resume
p k.kill.equal?(k)
p k.alive?
begin
  k.resume
rescue FiberError => e
  p e.class
end

counter = Fiber.new do
  total = 0
  1000.times do |i|
    total += i
    Fiber.yield(total) if (i % 250).zero?
  end
  total
end
p Array.new(5) { counter.resume }

outer = Fiber.new do
  inner = Fiber.new { Fiber.yield(:inner1); :inner2 }
  Fiber.yield(inner.resume)
  inner.resume
end
p outer.resume
p outer.resume

p collect(200)
GC.start
p :end
