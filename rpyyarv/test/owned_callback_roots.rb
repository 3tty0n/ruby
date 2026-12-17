N = 3000
R = -2**40

def churn = (a = []; 20.times { a << "x" * 200 }; a.size)

def run(name)
  bad = 0
  N.times { bad += 1 unless yield == R }
  puts "#{name} #{bad}"
end

class Fresh
  include Enumerable
  def initialize(n, arity) = (@n = n; @arity = arity)
  def each
    i = 0
    while i < @n
      case @arity
      when 1 then yield(R - i..-R)
      when 2 then yield(R - i..-R, R..-R)
      else yield(R - i..-R, R..-R, [R..-R])
      end
      i += 1
    end
    self
  end
end

class Lent
  include Enumerable
  def initialize(n) = @a = Array.new(n) { |i| R - i..-R }
  def each(&b) = (@a.each_with_index(&b); self)
end

run("max_by one") { Fresh.new(4, 1).max_by { |r| churn; r.begin }.begin }
run("max_by two") { Fresh.new(4, 2).max_by { |r, s| churn; r.begin - s.begin }[0].begin }
run("max_by three") { Fresh.new(4, 3).max_by { |r, s, t| churn; r.begin + t[0].end }[1].begin }
run("all? one") { x = nil; Fresh.new(3, 1).all? { |r| churn; x = r.begin; true }; x + 2 }
run("all? two") { x = nil; Fresh.new(3, 2).all? { |r, s| churn; x = s.begin; true }; x }
run("each_cons one") { x = []; Fresh.new(4, 1).each_cons(2) { |p, q| churn; x << q.begin }; x.last + 3 }
run("each_cons two") { x = []; Fresh.new(4, 2).each_cons(3) { |w| churn; x << w[2][1].begin }; x.last }
run("each_cons pair") { x = []; Fresh.new(4, 3).each_cons(2) { |p, q| churn; x << q[2][0].begin }; x.last }
run("lent max_by") { Lent.new(5).max_by { |r, i| churn; i }[0].begin + 4 }
run("lent all?") { x = nil; Lent.new(3).all? { |r, i| churn; x = r.begin + i; true }; x }
