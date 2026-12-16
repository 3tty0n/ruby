require 'timeout'

a = [3, 1, 2]
ensured = 0
caught = 0
3000.times do |i|
  begin
    a.fetch(i % 5)
  rescue IndexError
    caught += 1
  ensure
    ensured += 1
  end
end
p [:raise, caught, ensured]

thrown = 0
2000.times do |i|
  thrown += catch(:t) { [i].first; throw :t, 1; 0 }
end
p [:throw, thrown]

s = 0
2000.times { s += a.max }
class Array
  alias_method :orig_max, :max
  def max = 100
end
2000.times { s += a.max }
module Neg
  def max = -orig_max
end
Array.prepend(Neg)
2000.times { s += a.max }
p [:redefine, s]

class Bad
  def ==(o) = raise(ArgumentError, "no")
end
bad = 0
2000.times do
  begin
    [Bad.new] == [Bad.new]
  rescue ArgumentError
    bad += 1
  end
end
p [:reentry, bad]

e = Enumerator.new { |y| n = 0; loop { y << (n += 1) } }
t = 0
3000.times { t += e.next }
f = Fiber.new { |x| loop { x = Fiber.yield(x * 2) } }
3000.times { |i| t += f.resume(i) }
g = Fiber.new { raise "in fiber" }
begin
  g.resume
rescue => err
  p [:fiber_raise, err.message]
end
p [:fiber, t]

objs = Array.new(200) { |i| "s#{i}" * 3 }
c = 0
30.times do
  GC.compact
  GC.start
  c += objs.map(&:size).sum
end
p [:compact, c]

timeouts = 0
3.times do
  begin
    Timeout.timeout(0.02) { sleep 1 }
  rescue Timeout::Error
    timeouts += 1
  end
end
p [:timeout, timeouts]

th = eval('Thread.new { begin; sleep; rescue => err; err.message; end }')
sleep 0.05
th.raise("interrupted")
p [:thread_raise, th.value]
$main = Thread.current
eval('Thread.new { sleep 0.05; $main.raise("to main") }')
begin
  loop { a.max; a.min }
rescue => err
  p [:main_raise, err.message]
end

got = 0
old = trap(:USR1) { raise Interrupt }
begin
  Process.kill(:USR1, Process.pid)
  sleep 1
rescue Interrupt
  got += 1
ensure
  trap(:USR1, old)
end
p [:signal, got]

h = {a: 1}
k = 0
2000.times do
  begin
    h.fetch(:zz)
  rescue KeyError => err
    k += 1 if err.key == :zz
  end
end
p [:keyerror, k]
r = []
2000.times { |i| r << i.to_s(2).size }
p [:kw, r.sum, "abc".unpack1("a*"), [1, 2].sum(10)]
class MyA < Array; end
ma = MyA.new([4, 9, 2])
inc = 0
2000.times { inc += ma.min }
module Lowest
  def min = -1
end
MyA.include(Lowest)
2000.times { inc += ma.min }
p [:include, inc]
