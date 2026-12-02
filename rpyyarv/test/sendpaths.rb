class Ghost
  def method_missing(name, *args, &blk)
    return super unless name.to_s.start_with?('g_')
    blk ? blk.call(name, *args) : [name, *args]
  end

  def respond_to_missing?(name, priv = false)
    name.to_s.start_with?('g_') || super
  end
end

class Named
  attr_reader :n
  def initialize(n) = @n = n
  def to_s = "N#{@n}"
  def twice = @n * 2
  private def hidden = 1
end

S = Struct.new(:a, :b)

g = Ghost.new
p g.g_one(1, 2)
p g.g_blk(3) { |n, x| [n, x + 1] }
p [1, 2].each { |x| break g.g_brk(x) { |_, y| break y * 10 } }
begin
  g.nope
rescue NoMethodError => e
  p e.name
end
3.times { |i| p g.g_loop(i) }

o = Named.new(5)
puts "#{o} #{:sym} #{1} #{nil} #{2.5}"
3.times { |i| puts "#{Named.new(i)}" }

p o.send(:twice), o.send('twice'), o.public_send(:n), o.__send__(:hidden)
begin
  o.public_send(:hidden)
rescue NoMethodError => e
  p e.name
end
names = %i[twice n]
4.times { |i| p o.send(names[i & 1]) }

p [Named.new(1), Named.new(2)].map(&:twice)
p [Named.new(3)].map(&:n), [1, 2].map(&:to_s), [[1], [2, 3]].map(&:size)
p [1, 2, 3].inject(&:+)
begin
  [Named.new(1)].map(&:hidden)
rescue NoMethodError => e
  p e.name
end

s = S.new(1, 2)
4.times { |i| s.a = s.b + i; s.b = s.a }
p s.a, s.b

lits = 3.times.map { |i| x = +"lit"; x << i.to_s; x }
p lits, "a".frozen?, String.new("b").equal?("b")
