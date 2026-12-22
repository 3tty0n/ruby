require 'fiber'

class Key
  attr_reader :v
  def initialize(v) = @v = v
  def ==(o) = @v == o.v
  def hash = @v.hash
  def eql?(o)
    raise ArgumentError, "eql #{@v}" if @v == 77 && $boom
    @v == o.v
  end
  def <=>(o)
    throw :stop, @v if @v == $throw_at
    @v <=> o.v
  end
  def to_str = "k#{@v}"
  def coerce(n) = [n, @v]
  def respond_to_missing?(m, p = false) = m.to_s.start_with?('dyn')
  def method_missing(m, *a, k: 1, **o, &b)
    return super unless m.to_s.start_with?('dyn')
    r = [m, a, k, o]
    b ? b.call(r) : r
  end
  def each
    yield @v
    yield @v + 1, @v + 2
    yield [@v, @v]
  end
  include Enumerable
end

class Opt
  def to_proc_like(a, b = a, *r, c) = [a, b, r, c]
  def initialize(a = 1, *r, k: a, &b)
    @x = [a, r, k, b && b.call(a)]
  end
  attr_reader :x
end

KS = (0...300).map { |i| Key.new(i) }
LAST = Key.new(299)

def shapes(n)
  r = []
  n.times do
    r << KS.rindex(Key.new(3)) if r.size < 3
    KS.each_entry { |x| x }
    [[1, 2], [3, 4]].each_entry { |a, b| r[3] = [a, b] }
    [[1, [2, 3]]].each_entry { |a, (b, c), d| r[4] = [a, b, c, d] }
    [[1, 2]].each_entry { |a| r[5] = a }
    [[1, 2, 3, 4]].each_entry { |a, *b, c| r[6] = [a, b, c] }
    [5].each_entry { |a, b = (a + 1)| r[7] = [a, b] }
    r[8] = [3, 1, 2].sort_by { |x| -x }
    r[9] = [3, 1, 2].sum { |x| next 10 if x == 1; x }
    r[10] = [4, 5, 6].find_index { |x| break :broke if x == 5; false }
    r[11] = [1, 2].cycle(2) { |x| r[12] = x }
    r[13] = Key.new(4).each_slice(2).to_a
    r[14] = Key.new(5).public_send(:dynamo, 1, 2, k: 3, z: 4) { |q| q.size }
    r[15] = Opt.new(2, 3, 4, k: 5) { |a| a * 2 }.x
    r[16] = [9, 8].each_entry(&->(x) { return x }) rescue r[16] = $!.class
  end
  r
end
p shapes(400)

def nonlocal(n)
  c = 0
  n.times do |i|
    v = [1, 2, 3].sort_by { |x| return [:ret, i, x, c] if i == 390 && x == 2; x }
    c += v.size
  end
  c
end
p nonlocal(400)

def throws
  out = []
  400.times do |i|
    $throw_at = i % 50 == 7 ? 2 : nil
    out << catch(:stop) { KS[0, 4].sort { |a, b| a <=> b }.size }
    out << catch(:stop) { KS[0, 4].max.v }
  end
  $throw_at = nil
  out.tally.sort_by { |k, v| k }
end
p throws

def raising
  seen = Hash.new(0)
  h = {}
  KS.each { |k| h[k] = 1 }
  400.times do |i|
    $boom = i % 3 == 0
    begin
      h.fetch(Key.new(77))
      seen[:ok] += 1
    rescue ArgumentError => e
      seen[e.message] += 1
    end
    begin
      [1, 2].each_entry { |x| raise IndexError, "x#{x}" if x == 2 && i % 5 == 0 }
      seen[:fine] += 1
    rescue IndexError => e
      seen[e.message] += 1
    ensure
      seen[:ensured] += 1
    end
  end
  $boom = false
  seen
end
p raising

class Tracer
  attr_reader :trace
  def initialize(d) = @d = d
  def ==(o)
    @trace = caller_locations(0, 2).map(&:label) if @d
    @trace = nil if o.nil?
    false
  end
end
def backtraces
  t = Tracer.new(false)
  300.times { [t].rindex(1) }
  t = Tracer.new(true)
  [t].rindex(1)
  t.trace.first[/[^#.]*\z/]
end
p backtraces

def arity
  c = 0
  o = Object.new
  def o.==(a, b) = true
  300.times do
    begin
      [o].rindex(1)
    rescue ArgumentError => e
      c += 1
      $m = e.message
    end
  end
  [c, $m]
end
p arity

def fibers
  s = 0
  200.times do |i|
    e = [1, 2, 3].each_entry
    s += e.next + e.next
    f = Fiber.new { [1, 2].sort_by { |x| Fiber.yield(x * i); x }.size }
    s += f.resume
    s += f.resume if i % 2 == 0
    s += f.resume if i % 4 == 0
  end
  s
end
p fibers

class Deep
  def initialize(n) = @n = n
  attr_reader :n
  def ==(o)
    return true if @n == 0
    keep = [@n, 'k' * @n]
    r = [Deep.new(@n - 1)].rindex(o)
    keep[1].size == @n && keep[0] == @n && r == 0
  end
end
p (1..300).count { [Deep.new(12)].rindex(1) == 0 }

class Redef
  def ==(o) = :a
end
def redef
  x = Redef.new
  a = (1..300).map { [x].rindex(0) }.tally
  Redef.class_eval { def ==(o) = false }
  b = (1..300).map { [x].rindex(0) }.tally
  Redef.class_eval { def ==(o, *r) = r.empty? }
  [a, b, (1..300).map { [x].rindex(0) }.tally]
end
p redef

class Loops
  def initialize(n) = @n = n
  def ==(o)
    i = 0
    s = 0
    while i < @n
      s += i
      i += 1
    end
    s == o
  end
end
p (1..400).sum { |i| [Loops.new(i % 40)].rindex(45) || 5 }

def kept
  ps = []
  300.times { |i| [i].each_entry { |x| y = [x]; ps << -> { y << x; y } } }
  GC.start
  ps.sum { |q| q.call.sum }
end
p kept

class Module
  def tagged(n) = define_method(n) { |x = 3| [self.class, x, n] }
end
class Tagged
  tagged :to_str2
  tagged :to_ary
end
p (1..300).map { [1].each_entry { Tagged.new.public_send(:to_str2, 4) } }.size
begin
  (1..300).each { [[1], Tagged.new].flatten }
rescue TypeError => e
  puts e.class
end
p [[1], Tagged.new].flatten.size
