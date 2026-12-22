def boom(x)
  Integer(x)
rescue ArgumentError => e
  e.message.size
end

def gen(n)
  Enumerator.new { |y| n.times { |i| boom("x#{i}"); y << i; boom("y") } }
end

sum = 0
50.times do
  e = gen(20)
  begin
    loop { sum += e.next; boom("z"); [3, 1, 2].sort_by { |q| boom("w"); -q } }
  rescue StopIteration
  end
end
p sum

a = Fiber.new { |x| 30.times { |i| boom("a"); x = Fiber.yield(x + 1) }; :done_a }
b = Fiber.new { |x| 30.times { |i| boom("b"); x = a.alive? ? a.resume(x) : 0; x = Fiber.yield(x) }; :done_b }
v = 0
25.times { v = b.resume(v); boom("m") }
p v

t1 = Fiber.new { |x| boom("t"); r = $t2.transfer(x + 1); boom("t"); $main.transfer(r) }
$t2 = Fiber.new { |x| boom("t"); t1.transfer(x * 2) }
$main = Fiber.current
p t1.transfer(5)

f = Fiber.new { begin; Fiber.yield 1; rescue => e; boom("r"); Fiber.yield e.message; end; raise "out" }
p f.resume
p f.raise("in")
begin; f.resume; rescue => e; p e.message; boom("q"); end

f = Fiber.new { begin; Fiber.yield 1; ensure; boom("k"); [1].each { boom("k") }; end }
f.resume
f.alive?
boom("j")
p f.alive?

def lazy_sum(n) = (1..Float::INFINITY).lazy.map { |x| boom("l"); x * 2 }.select { |x| x % 3 == 0 }.first(n).sum
p lazy_sum(10)

e1 = [1, 2, 3].each
e2 = [4, 5, 6].each_with_index
p e1.zip(e2).map { |x, (y, z)| boom("z"); x + y + z }
p [e1.next, e2.next, e1.next, e2.peek, e2.next, e1.next]
begin; e1.next; rescue StopIteration => e; p e.result; end

p (Enumerator::Product.new(1..3, [4, 5]).size)
g = Enumerator.produce(1) { |x| boom("p"); raise StopIteration if x > 50; x * 2 }
p g.to_a

h = Hash.new { |hh, k| boom("h"); hh[k] = Fiber.new { boom("hf"); k * 2 }.resume }
p (1..20).sum { |i| h[i] }

deep = Fiber.new { Fiber.new { Fiber.new { boom("d"); raise IOError, "deep" }.resume }.resume }
begin; deep.resume; rescue IOError => e; p e.message; end
p boom("after")
catch(:x) { Fiber.new { begin; throw :x; rescue UncaughtThrowError => e; p e.class; end }.resume }
GC.start
p ObjectSpace.each_object(Fiber).count { |x| x.alive? } > 0
