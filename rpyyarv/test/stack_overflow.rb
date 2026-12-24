$log = Hash.new(0)

def plain(x) = plain(x + 1) + 1

def guarded(x)
  guarded(x + 1)
ensure
  $log[:ensure] += 1
end

def rescuing(x)
  rescuing(x + 1)
rescue ArgumentError
  $log[:wrong] += 1
end

def nested_rescue(x)
  begin
    raise "a"
  rescue
    nested_rescue(x + 1)
  end
end

class Missing
  def method_missing(name, *rest) = public_send(:other, name)
  def respond_to_missing?(*) = true
end

DEFAULTS = Hash.new { |h, k| h[k + 1] }

def injecting(x) = (1..3).inject { |a, b| injecting(x) }
def sorting(x) = [3, 1].sort_by { |e| sorting(x + 1) }
def mapping(x) = [x].map { |e| mapping(e + 1) }
def substituting(s) = s.gsub(/a/) { substituting(s) }
def by_proc(p) = p.call(p)
def splatted(*a, k: 1, &b) = splatted(*a, k: k + 1, &b)

class Built
  def initialize(n) = @inner = Built.new(n + 1)
end

WAYS = {
  plain: -> { plain(0) },
  guarded: -> { guarded(0) },
  rescuing: -> { rescuing(0) },
  nested_rescue: -> { nested_rescue(0) },
  missing: -> { Missing.new.start },
  hash_default: -> { DEFAULTS[0] },
  inject: -> { injecting(1) },
  sort_by: -> { sorting(0) },
  map: -> { mapping(0) },
  gsub: -> { substituting("a") },
  proc: -> { by_proc(proc { |p| p.call(p) }) },
  splat: -> { splatted(1, 2) { 3 } },
  new: -> { Built.new(0) },
}

def attempt
  yield
  :returned
rescue SystemStackError => e
  [e.class, e.message]
end

def works
  [[1, 2, 3].map { |x| x + 1 }.sort_by { |x| -x }, "abc".gsub(/b/) { |m| m * 2 },
   (1..50).inject { |a, b| a + b }, [1, [2]].flatten]
end

def round(name, way)
  p [name, attempt(&way), attempt(&way), works]
end

names = WAYS.keys
while (name = names.shift)
  round(name, WAYS[name])
end
p $log[:ensure] > 100, $log[:wrong]

def spin(n)
  s = 0
  n.times { |i| s += plainly(i) }
  s
end

def plainly(i) = i > 3990 ? (attempt { plain(0) }.is_a?(Array) ? 1 : 0) : 2

p spin(4000)

def at_depth(n, &b) = n == 0 ? b.call : at_depth(n - 1, &b)

depths = []
while depths.size < 40
  n = depths.size
  depths << at_depth(n) { attempt { guarded(n) } }.first
end
p depths.uniq

def from_ensure
  begin
    begin
      plain(0)
    ensure
      $log[:inner] += 1
    end
  rescue SystemStackError
    $log[:rescued] += 1
    begin
      raise "again"
    rescue => e
      return [e.message, e.cause.class]
    end
  end
end

p from_ensure, $log[:inner], $log[:rescued]

p attempt { [1].each { |x| [2].each { |y| plain(y) } } }.first, works

puts "ok"
