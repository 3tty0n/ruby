# Both literals compile to opt_newarray_send. Equal values keep the first
# operand, including its type and the sign of floating-point zero.
def bounds(a, b)
  [[a, b].min, [a, b].max]
end

2000.times do |i|
  raise unless bounds(i, -1) == [-1, i]
  raise unless bounds(i + 0.5, 0) == [0, i + 0.5]
end
p bounds(0.0, 0), bounds(0, 0.0), bounds(-0.0, 0.0)
p bounds((1 << 53) + 1, (1 << 53).to_f)
p bounds(1.5, 1 << 80), bounds("z", "a")
begin
  bounds(0, Float::NAN)
  raise "missing comparison error"
rescue ArgumentError => e
  puts e.message
end

# The second operand owns the comparison, even if the first has no <=>.
class Ranked
  def <=>(other)
    GC.start
    1
  end
end
first = Object.new
second = Ranked.new
lo, hi = bounds(first, second)
raise unless lo.equal?(first) && hi.equal?(second)

class Float
  def <=>(other) = -1
end
p bounds(1.0, 2.0)
class Array
  def min = :new_min
  def max = :new_max
end
p bounds(1, 2)
