def try
  [:ok, yield]
rescue Exception => e
  [e.class, e.message]
end

class Yields
  include Enumerable
  def initialize(*shapes) = @shapes = shapes
  def each
    @shapes.each do |s|
      case s
      when :none then yield
      when :one then yield 1
      when :ary then yield [2, 3]
      when :two then yield 4, 5
      when :three then yield 6, [7], 8
      when :nil then yield nil
      when :kw then yield(k: 9)
      when :poskw then yield(10, k: 11)
      when :emptykw then yield(**{})
      when :splat0 then yield(*[])
      when :splat2 then yield(*[12, 13])
      when :splat1 then yield(*[[14, 15]])
      end
    end
    self
  end
end

class ByIndex
  include Enumerable
  def initialize(*a) = @a = a
  def each
    return to_enum(:each) unless block_given?
    @a.each_index { |i| yield(@a[i]) }
    self
  end
end

class Chars
  include Enumerable
  def initialize(s) = @s = s
  def each(&b) = (@s.each_char(&b); self)
end

class Indexed
  include Enumerable
  def initialize(*a) = @a = a
  def each(&b) = (@a.each_with_index(&b); self)
end

class Called
  include Enumerable
  def each(&b)
    b.call(1)
    b.call(2, 3)
    b.(4)
    b.yield([5, 6])
    b[]
    b.call(k: 7)
    b.call(*[8, 9])
    instance_exec(10, 11, &b)
    self
  end
end

class Arity
  include Enumerable
  def each(&b)
    yield b.arity
    yield b.lambda?
    self
  end
end

class Ensured
  include Enumerable
  attr_reader :log
  def initialize = @log = []
  def each
    yield 1
    yield 2, 3
    yield 4
    self
  ensure
    @log << :ensure
  end
end

class Failing
  include Enumerable
  def each
    yield 1
    raise ArgumentError, "each failed"
  end
end

class Sub < Array; end
class SubEach < Array
  def each
    super { |x| yield x, x * 2 }
  end
end

all = %i[none one ary two three nil kw poskw emptykw splat0 splat1 splat2]
y = Yields.new(*all)

r = []
r << y.max_by { |*a| a.size }
r << y.max_by { |a| a.inspect.size }
r << y.max_by { |a, b| b.to_s.size }
r << y.max_by { |a, (b, c)| a.to_s }
log = []
y.max_by { |*a| log << a; 0 }
r << log
log = []
y.max_by { |a| log << a; 0 }
r << log
log = []
y.all? { |*a| log << a; true }
r << log
log = []
y.all? { |a| log << a; true }
r << log
log = []
y.all? { |a, b| log << [a, b]; true }
r << log
log = []
y.each_cons(1) { |a| log << a }
r << log
log = []
y.each_cons(2) { |a, b| log << [a, b] }
r << log
log = []
y.each_cons(3) { |a| log << a }
r << log
r << y.all? { |x| x }
r << y.all? { |*x| x }
r << y.max_by { |a| a.to_s }

b = ByIndex.new(3, [1, 2], nil, "x", 5)
r << b.max_by { |x| x.to_s }
r << b.all? { |x| !x.equal?(false) }
r << b.all? { |a, c| a }
log = []
b.each_cons(2) { |p, q| log << [p, q] }
r << log
log = []
b.each_cons(2) { |p| log << p }
r << log
r << b.each_cons(4).to_a
r << try { b.max_by }.first

c = Chars.new("hello")
r << c.max_by { |ch| ch.ord }
r << c.all? { |ch| ch =~ /[a-z]/ }
log = []
c.each_cons(2) { |p, q| log << p + q }
r << log

i = Indexed.new(:a, :b, :c)
r << i.max_by { |x, n| n }
r << i.max_by { |x| x.inspect }
r << i.all? { |x, n| n < 3 }
r << i.all? { |x| x.is_a?(Symbol) }
log = []
i.each_cons(2) { |p, q| log << [p, q] }
r << log

k = Called.new
log = []
k.max_by { |*a| log << a; 0 }
r << log
log = []
k.all? { |*a| log << a; true }
r << log
log = []
k.each_cons(2) { |p| log << p }
r << log

r << Arity.new.max_by { |x| x.to_s }
r << Arity.new.all? { |x| log << x; true }

e = Ensured.new
r << e.all? { |a| break :broke }
r << e.max_by { |a| next a.to_s }
r << try { e.each_cons(1) { |a| raise "boom #{a.inspect}" } }
r << catch(:t) { e.max_by { |a| throw :t, [:thrown, a] } }
r << e.log

def ret_from_block(y)
  y.max_by { |a| return [:returned, a] }
  :not_returned
end
r << ret_from_block(Ensured.new)

r << try { Failing.new.max_by { |a| a } }
r << try { Failing.new.all? { |a| true } }
r << try { Failing.new.each_cons(2) { |a| a } }

a = [5, 1, 4]
r << a.max_by { |x| a << x + 10 if a.size < 6; x }
r << a
a = [1, 2, 3, 4, 5]
log = []
a.each_cons(2) { |p, q| a.pop if p == 1; log << [p, q] }
r << log
a = [[1, 2], [3, 4], [5, 6]]
r << a.max_by { |x, y| y }
r << a.max_by { |x| x.sum }
log = []
a.each_cons(2) { |p, q| log << [p, q] }
r << log
log = []
a.each_cons(2) { |p| log << p }
r << log
fr = [3, 9, 1].freeze
r << fr.max_by { |x| -x }
r << fr.each_cons(2).map { |p, q| p + q }
r << Sub.new([1, 2, 3]).max_by { |x| -x }
r << SubEach.new([1, 2, 3]).max_by { |x, d| d }
r << SubEach.new([1, 2, 3]).all? { |x, d| d == x * 2 }
log = []
SubEach.new([1, 2, 3]).each_cons(2) { |p, q| log << [p, q] }
r << log
r << [].max_by { |x| x }
r << [].each_cons(2) { |x| raise "never" }
r << Yields.new.all? { false }

200.times do |n|
  m = [n, n + 3, n - 1, [n], "s#{n}"]
  t = ByIndex.new(*m)
  raise "max_by #{n}" unless t.max_by { |x| x.to_s.size } == m.max_by { |x| x.to_s.size }
  raise "all #{n}" unless t.all? { |x| x } == true
  q = []
  t.each_cons(2) { |p, s| q << s }
  raise "cons #{n}" unless q == m.drop(1)
  w = Yields.new(:one, :two, :ary, :none)
  raise "multi #{n}" unless w.max_by { |*a| a.size } == 1 && w.max_by { |a, c| c.to_s } == [4, 5]
end

user = []
[1, [2, 3]].each { |*e; argc| user << [e, argc] }
Yields.new(:none, :one, :two).each { |*e; argc| user << [e, argc] }
r << user

r.each { |x| p x }
