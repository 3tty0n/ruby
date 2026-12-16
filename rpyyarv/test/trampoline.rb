class Tramp
  def initialize(n)
    @n = n
  end

  def n
    @n
  end

  def to_s
    "Tramp(#{@n})"
  end

  def inspect
    "#<Tramp n=#{@n}>"
  end

  def <=>(other)
    n <=> other.n
  end

  def ==(other)
    other.is_a?(Tramp) && n == other.n
  end

  def eql?(other)
    self == other
  end

  def hash
    @n * 31
  end

  def plain(x)
    x + @n
  end

  def boom
    raise ArgumentError, "boom #{@n}"
  end
end

class Tramp
  include Comparable
end

t = Tramp.new(3)
puts "interp: #{t}"
puts t
puts t.to_s

p t
p [t, Tramp.new(4)]

puts(Tramp.new(1) < Tramp.new(2))
puts(Tramp.new(5).between?(Tramp.new(1), Tramp.new(9)))
puts [Tramp.new(3), Tramp.new(1), Tramp.new(2)].sort.map { |x| x.n }.inspect
unsorted = [Tramp.new(3), Tramp.new(1), Tramp.new(2)]
puts unsorted.max.n

h = {}
h[Tramp.new(2)] = "two"
puts h[Tramp.new(2)].inspect
puts h[Tramp.new(9)].inspect
puts [Tramp.new(1), Tramp.new(2)].include?(Tramp.new(2))

class Bag
  include Enumerable

  def initialize(items)
    @items = items
  end

  def each
    i = 0
    while i < @items.length
      yield @items[i]
      i = i + 1
    end
    self
  end
end

bag = Bag.new([1, 2, 3])
puts bag.map { |x| x * 10 }.inspect
puts bag.select { |x| x > 1 }.inspect
puts bag.to_a.inspect
puts bag.sort_by { |x| -x }.inspect

require_relative "trampoline_chain"
puts delegated_report(t)
puts DelegatedSub.new.describe

begin
  t.boom
rescue ArgumentError => e
  puts "rescued: #{e.message}"
end

begin
  [Tramp.new(8)].each { |x| x.boom }
rescue ArgumentError => e
  puts "rescued via each: #{e.message}"
end

puts "before: #{t}"

class Tramp
  def to_s
    "REDEFINED(#{@n})"
  end
end

puts "after: #{t}"
puts "after via send: #{t.to_s}"

class SubTramp < Tramp
  def to_s
    "Sub(#{@n})"
  end
end

s = SubTramp.new(6)
puts "sub: #{s}"
puts "sub inspect: #{s.inspect}"
puts [SubTramp.new(2), SubTramp.new(1)].sort.map { |x| x.n }.inspect

total = 0
i = 0
while i < 1000
  total = total + t.plain(i)
  i = i + 1
end
puts total
