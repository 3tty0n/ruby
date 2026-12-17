class Pair
  def initialize(a, b)
    @a = a
    @b = b
  end

  def sum3
    @a + @b + @a
  end

  def grow_through(other, v)
    s = @a
    other.add_c(v)
    s + @c + @a
  end

  def add_c(v)
    @c = v
  end

  def grow_via(holder, v)
    s = @a
    holder[0].add_d(v)
    s + @d + @a
  end

  def add_d(v)
    @d = v
  end

  def set_then_read(v)
    x = @a
    @a = v
    x + @a + @b
  end

  def defined_then_read
    d = defined?(@c) ? 1 : 0
    @c = 3
    d + @c
  end
end

class Wide
  def initialize(i)
    @v0 = i
    @v1 = i + 1
    @v2 = i + 2
    @v3 = i + 3
    @v4 = i + 4
    @v5 = i + 5
    @v6 = i + 6
    @v7 = i + 7
    @v8 = i + 8
    @v9 = i + 9
  end

  def sum
    @v0 + @v9 + @v0 + @v5 + @v9
  end

  def bump
    t = @v0
    @v10 = t
    @v0 + @v10 + @v9
  end
end

class Messy
  def initialize(i)
    @x = i
    @y = i * 2
  end

  def reads
    @x + @y + @x
  end

  def drop_y
    remove_instance_variable(:@y)
  end
end

class Frosty
  attr_reader :a

  def initialize(a)
    @a = a
  end

  def read_freeze_write
    s = @a
    freeze if s.odd?
    begin
      @a = s + 1
      [s, @a, :wrote]
    rescue FrozenError
      [s, @a, :frozen]
    end
  end
end

class Mover
  def initialize(i)
    @p = "s#{i}"
    @q = [i]
  end

  def compact_between
    a = @p
    GC.compact
    a.size + @p.size + @q.size
  end
end

class Kls
  @k = 1
  @m = 2

  class << self
    attr_reader :k

    def both
      @k + @m + @k
    end

    def churn(i)
      t = @k
      instance_variable_set(:"@z#{i % 3}", i)
      @k = t + 0
      @k + @m
    end
  end
end

total = 0
2000.times do |i|
  pr = Pair.new(i, 1)
  total += pr.sum3
  total += pr.grow_via([pr], i % 3)
  total += pr.grow_through(pr, i % 5)
  total += pr.set_then_read(i % 7)
  total += pr.defined_then_read
end
puts total

total = 0
2000.times do |i|
  w = Wide.new(i)
  total += w.sum
  total += w.bump
  total += w.sum
end
puts total

total = 0
objs = []
2000.times do |i|
  m = Messy.new(i)
  m.instance_variable_set(:"@e#{i % 40}", i)
  m.drop_y if i % 3 == 0
  m.instance_variable_set(:@y, i) unless m.instance_variable_defined?(:@y)
  total += m.reads
  objs << m if i % 100 == 0
end
puts total
puts objs.map(&:reads).sum

out = []
1000.times do |i|
  out << Frosty.new(i).read_freeze_write
end
puts out.count { |x| x[2] == :frozen }
puts out.map { |x| x[0] + x[1] }.sum

total = 0
movers = Array.new(50) { |i| Mover.new(i) }
1500.times do |i|
  total += movers[i % 50].compact_between
end
puts total

total = 0
1500.times do |i|
  total += Kls.both
  total += Kls.churn(i)
end
puts total
puts Kls.k
