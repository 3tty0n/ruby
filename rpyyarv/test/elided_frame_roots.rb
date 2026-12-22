class Picker
  def initialize; @seen = "seen" * 10; end
  def pick(s, t, u); s == t ? 0 : u; end
  def differ(s, t, u); s != t ? u : 0; end
  def absent(s, u); s.nil? ? 0 : u; end
  def negate(s, u); !s ? 0 : u; end
  def order(s, t, u); s < t ? u : 0; end
  def keyed(s, a: nil, b: a); s == b ? 0 : b; end
  def held(u); @seen ? u : @seen; end
  def named(u); defined?(@seen) ? u : 0; end
  def unset(u); defined?(@nothing) ? 0 : u; end
  def spin(s, u); s = nil while s; u; end
end

class Slow
  def initialize(v); @v = v; end
  def ==(o); churn; @v == o; end
  def nil?; churn; false; end
  def !; churn; false; end
  def <(o); churn; true; end
  def churn; 60.times { |i| "churn#{i}" * 3 }; GC.start if @v % 16 == 0; end
end

def word(i) = "word-#{i}-" + "w" * 40

def check(got, i)
  raise "#{i}: #{got.inspect}" unless got == "word-#{i}-" + "w" * 40
end

def plain(pk, i)
  k = Class.new
  check(pk.pick(k.new, 1, word(i)), i)
  check(pk.differ(k.new, k.new, word(i)), i)
  check(pk.absent(k.new, word(i)), i)
  check(pk.negate(k.new, word(i)), i)
  check(pk.keyed(k.new, a: word(i)), i)
  check(pk.held(word(i)), i)
  check(pk.named(word(i)), i)
  check(pk.unset(word(i)), i)
  check(pk.spin(k.new, word(i)), i)
  check(pk.pick(word(i), word(-1), word(i)), i)
end

def guest(pk, i)
  check(pk.pick(Slow.new(i), -1, word(i)), i)
  check(pk.differ(Slow.new(i), -1, word(i)), i)
  check(pk.absent(Slow.new(i), word(i)), i)
  check(pk.negate(Slow.new(i), word(i)), i)
  check(pk.order(Slow.new(i), 1, word(i)), i)
  check(pk.keyed(Slow.new(i), b: word(i)), i)
end

def failure
  yield
rescue NoMethodError, ArgumentError => e
  [e.class, e.message]
end

pk = Picker.new
600.times { |i| plain(pk, i); guest(pk, i) }
GC.stress = true
12.times { |i| plain(pk, i) }
GC.stress = false
p failure { pk.order(nil, 1, 2) }
p failure { pk.order(1, "a", 2) }
p failure { pk.order(Object.new.freeze.itself, "a", 2).size }[0]
p failure { pk.pick(1, 2) }

class Tracer
  def ==(o); @at = caller_locations(1, 2).map(&:lineno); true; end
  attr_reader :at
end
t = Tracer.new
pk.pick(t, 1, 2)
p t.at.size, t.at[0]

class Integer
  alias_method :plain_eq, :==
  def ==(o)
    Array.new(20) { "eq" * 20 }
    plain_eq(o)
  end
end
200.times { |i| check(pk.pick(i, -1, word(i)), i) }
p :done
