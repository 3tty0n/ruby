class V
  def cast(x) = x + 1
  def tag = [__method__, __callee__]
  def kw(a, b = 2, *r, k: 3, **o, &blk) = [a, b, r, k, o, blk ? blk.call(a) : nil]
  def each_twice
    yield 1
    yield 2
    :done
  end
  def hidden = :hidden
  private :hidden
  def via_hidden = hidden
end
module M
  def cast(x) = x + 2
  def tag = :m
  def kw(*a, **o) = :m
  def each_twice = :m
end
class A < V; end
class B < V
  include M
end
class C < V
  def cast(x) = super(x) * 10
end

s = 0
3000.times { |i| s += A.new.cast(i) + B.new.cast(i) + C.new.cast(i) }
p [:dropped, s]
p A.new.tag
r = []
2000.times { |i| r = A.new.kw(i, 5, 6, k: 7, z: 8) { |x| x * 2 } }
p r
t = 0
2000.times do |i|
  v = A.new.each_twice { |x| break x * 100 if i.odd? && x == 2; t += x }
  t += v if v.is_a?(Integer)
end
p [:blocks, t]
h = 0
2000.times do
  begin
    A.new.hidden
  rescue NoMethodError => e
    h += 1
  end
  h += 1 if A.new.via_hidden == :hidden
end
p [:private, h]

module NS
  def title = @title
  def body = "#{@title}!"
end
module Gen; end
class Post
  include Gen
  def initialize(t) = @title = t
end
Gen.define_method(:title, NS.instance_method(:title))
Gen.define_method(:headline, NS.instance_method(:body))
q = 0
3000.times { |i| q += Post.new(i).title }
p [:copied, q, Post.new(4).headline]

u = 0
3000.times do |i|
  u += A.new.cast(i)
  if i == 1500
    class V
      def cast(x) = x - 1
    end
  end
end
p [:redefined, u]

w = 0
3000.times do |i|
  w += A.new.cast(i)
  if i == 1500
    V.define_method(:cast) { |x| x * 3 }
  end
end
p [:host_redefined, w]

module P
  def cast(x) = super(x) + 1000
end
y = 0
3000.times do |i|
  y += A.new.cast(i)
  V.prepend(P) if i == 1500
end
p [:prepended, y]

z = 0
3000.times do |i|
  z += C.new.cast(i)
  GC.compact if i % 1000 == 0
end
p [:compact, z]

class V
  def gone = 1
end
class D < V
  include Module.new { def gone = 2 }
end
g = 0
2000.times do |i|
  g += A.new.gone
  V.send(:remove_method, :gone) if i == 1000
rescue NoMethodError
  g += 7
end
p [:removed, g]
