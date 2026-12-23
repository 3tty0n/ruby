def keep(&b) = b
def lend(x) = [x].each { |v| yield v }

class Probe
  attr_accessor :v
  def initialize(v) = @v = v
end

def svar
  out = []
  "abc" =~ /b/
  %w[xay xby].each { |s| s =~ /[ab]/; out << $~[0] }
  out << $~[0]
  "k1 k2".gsub(/k(\d)/) { out << $1; "z" =~ /z/; $~[0] }
  out << $~[0]
  "q-r".sub(/-/) { [1].each { out << $~.pre_match }; "+" }
  out << $~.post_match
  out
end
p svar

def svar_kept
  kept = keep { |s| s =~ /(\w)$/; $1 }
  "zz" =~ /z/
  [kept.call("ab"), kept.call("cd"), $~ && $~[0]]
end
p svar_kept.first(2)

pr = keep { |a, b = 2, *c, k: 4| [a, b, c, k] }
p pr.lambda?, pr.arity, pr.parameters.size
p pr.call(1), pr.call([1, 5, 6], k: 3), pr.curry.arity
p pr == pr, pr.dup.hash == pr.hash, pr == keep { 1 }
p pr.dup.call(7), pr.clone.call(8), pr.frozen?
p keep { |x, y| [x, y] }.curry(2)[1][2]
p lambda { |x| x * 2 }.lambda?, method(:keep).to_proc.lambda?


o = Probe.new(3)
body = keep { |n| [self.class, @v, n] }
p o.instance_exec(4, &body), o.instance_eval(&body).first(2), Probe.class_exec(1, &body)
p [1, 2].map { |n| o.instance_exec(n) { |m| [m].map { |q| q + @v } } }
Probe.class_exec { define_method(:made) { [@v, :made] } }
Probe.define_method(:lent, &body)
Probe.define_method(:lent2) { |n, &blk| blk.call(n + @v) }
p o.made, o.lent(9), o.lent2(1) { |r| r * 10 }
Probe.send(:define_singleton_method, :single) { |k: 1| k }
p Probe.single(k: 6)
p Class.new(Probe) { define_method(:lent) { |n| super(n) << :sub } }.new(1).lent(2)[1..]

m = Module.new { module_function; def self.w = [1].map { |x| yield x } }
p m.w { |x| x + 1 }
class Base; def go(*a) = [a, block_given? ? yield : nil]; end
class Derived < Base; def go(*) = super { [1].map { |x| x + 1 } }; end
p Derived.new.go(1), Derived.new.go(1) { 2 }

ks = keep { |*a, **k| [a, k] }
p ks.call(1, a: 2), ks.call({ a: 2 }), [[1, { a: 2 }]].map(&ks)
p keep { |*a| a }.ruby2_keywords.class

kept = 200.times.map { |i| lend(i) { |v| keep { |w| [v, w, i] } } && keep { |w| [i, w] } }
GC.start
GC.compact
junk = Array.new(5000) { |i| "s#{i}" }
p kept.each_with_index.all? { |k, i| k.call(1) == [i, 1] }, junk.size

nested = 50.times.map do |i|
  [i].each_with_object([]) { |v, acc| acc << [v].lazy.map { |x| x + 1 } << enum_for(:lend, v) }
end
GC.start
GC.compact
p nested.map { |l, e| l.to_a[0] + e.to_a[0] }.sum

def jump = [1, 2, 3].each { |x| return x * 10 if x == 2 }
p jump, [1, 2, 3].each { |x| break x if x == 2 }, [3, 4].map { |x| next 0 if x == 3; x }
begin
  { a: 1 }.transform_values { |v| [v].each { |w| raise ArgumentError, "deep#{w}" } }
rescue ArgumentError => e
  p e.message, e.backtrace.class
end

p catch(:t) { [1].each { throw :t, 7 } }
p Hash.new { |h, k| h[k] = k * 2 }.then { |h| [h[2], h.default_proc.call(h, 4), h] }
f = Fiber.new { |x| [x].each { |v| Fiber.yield v + 1 }; :done }
p f.resume(1), f.resume
$rounds = 200
p eval('Thread.new { $rounds.times.sum { |i| [i].map { |x| x + 1 }.first } }').value
p [3, 1, 2].sort_by { |x| -x }, [1, 2, 3, 4].each_slice(2).map { |a, c| a * c }

def deep(n) = { n => n }.transform_values { |x| [x].each_slice(1) { |a| a[0].to_s.gsub(/\d/) { "z" } }; x }
chained = []
150.times do |i|
  outer = keep { |n| deep(i); chained << [i].lazy.map { |x| x }.select { |x| x }; n }
  { i => i }.transform_values(&outer)
  [i].each_slice(1, &outer)
  Object.new.instance_exec(i, &outer)
  "k#{i}".sub(/k/, &outer) rescue 0
  GC.start if i % 25 == 0
end
GC.start
p chained.size, chained.sum(&:first)
