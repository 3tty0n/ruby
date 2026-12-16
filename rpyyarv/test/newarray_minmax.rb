# opt_newarray_send max/min over more than two operands: no Array while
# Array#max/min are the core ones, the same answer and identity as CRuby.
def mx3(a, b, c) = [a, b, c].max
def mn3(a, b, c) = [a, b, c].min
def mx5(a, b, c, d, e) = [a, b, c, d, e].max
def mn5(a, b, c, d, e) = [a, b, c, d, e].min
def mx1(a) = [a].max
def mx0 = [].max
def mn0 = [].min

acc = 0
3000.times do |i|
  acc += mx3(i, -1, i / 2) + mn3(i, -1, i / 2)
  acc += mx5(1, i, 3, -i, 2) - mn5(1, i, 3, -i, 2)
end
p acc
f = 0.0
3000.times { |i| f += mx3(i * 0.5, 1.25, -2.0) + mn3(i * 0.5, 1.25, i) }
p f
p mx1(:x), mx0, mn0

# Ties keep the first operand: type and sign of zero show it.
r = mx3(0, 0.0, -0.0)
p [r, r.class]
r = mn3(0.0, -0.0, 0)
p [r, r.class, 1.0 / r]
r = mx3(-0.0, 0.0, 0)
p [r, r.class, 1.0 / r]
p mx3((1 << 53) + 1, (1 << 53).to_f, 3), mn3(1.5, 1 << 80, 2)
big = 2.0 ** 300
neg = -(2.0 ** 300)
p [mx3(neg, big, 1.0).equal?(big), mn3(neg, big, 1.0).equal?(neg)]
s1 = "a"; s2 = "b"; s3 = "c"
p [mx3(s1, s3, s2).equal?(s3), mn3(s2, s1, s3).equal?(s1)]
# A pair the fold cannot order is sent item <=> best, as CRuby's
# OPTIMIZED_CMP does, so the failing pair and the message match.
begin
  mx3(1, Float::NAN, 2)
  puts "no error"
rescue => e
  p [e.class, e.message]
end
begin
  mn3(1, "x", 2)
rescue => e
  p [e.class, e.message]
end
begin
  mx5(1, 2, 3, Object.new, 4)
rescue => e
  p e.class
end

# A <=> sees its operands in CRuby's order (item <=> best), and a GC there.
class Ranked
  attr_reader :n
  def initialize(n) = @n = n
  def <=>(other)
    GC.start if @n == 2
    $log << [@n, other.n]
    @n <=> other.n
  end
end
$log = []
p mx3(Ranked.new(1), Ranked.new(3), Ranked.new(2)).n
p mn3(Ranked.new(1), Ranked.new(3), Ranked.new(2)).n
p $log
$log = []
p mx5(Ranked.new(5), Ranked.new(1), Ranked.new(5), Ranked.new(2), Ranked.new(9)).n
p $log
# A tie keeps the first: the same n, different objects.
a = Ranked.new(4); b = Ranked.new(4)
p [mx3(a, b, Ranked.new(1)).equal?(a), mn3(Ranked.new(7), a, b).equal?(a)]
# Integers and Ranked mixed: the fold misses at the first Ranked pair.
class Integer
  alias_method :n, :itself
end
$log = []
p mx3(3, Ranked.new(4), Ranked.new(2)).n
p $log

# A <=> that moves objects, leaves by throw or break, or switches fibers
# in the middle of the walk; the operands stay where the walk reads them.
class Mover
  attr_reader :n
  def initialize(n, how) = (@n = n; @how = how)
  def <=>(other)
    case @how
    when :compact then GC.compact if GC.respond_to?(:compact)
    when :throw then throw :out, [@n, other.n]
    when :fiber then Fiber.yield [@n, other.n]
    end
    @n <=> other.n
  end
end
def walk(how) = mx5(Mover.new(1, :none), Mover.new(4, how), Mover.new(2, :none),
                    Mover.new(7, how), Mover.new(3, :none))
p walk(:compact).n
p catch(:out) { walk(:throw); :not_thrown }
p [1, 2].each { |i| break mn3(Mover.new(9, :none), Mover.new(i, :none), Mover.new(5, :none)).n }
f = Fiber.new { walk(:fiber).n }
p f.resume, f.resume, f.resume
200.times do |i|
  r = mx3(Mover.new(i, :compact), "s#{i}".length, Mover.new(i + 1, :none)) rescue r = :err
  raise "bad #{r.inspect}" unless r == :err
end
p :mixed_ok

# A redefined <=> is sent, item <=> best.
class Float
  def <=>(other) = -1
end
p [mx3(1.0, 2.0, 3.0), mn3(1.0, 2.0, 3.0)]
class Float
  remove_method :<=>
end
class Integer
  alias_method :__orig_cmp, :<=>
  def <=>(other) = __orig_cmp(other)
end
p mx5(1, 2, 3, 4, 5), mn5(5, 4, 3, 2, 1)
class Array
  def max = :new_max
  def min = :new_min
end
p mx3(1, 2, 3), mn3(1, 2, 3), mx1(5), mx0
