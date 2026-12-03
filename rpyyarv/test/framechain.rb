# Host GC from the innermost of deeply inlined frames: outer frames' locals,
# held by nothing but the frame chain, must survive marking and compaction.

N = 3000
$bt_size = {}
$mode = nil

def gc_now(i)
  return if i % 25 != 0
  i % 100 == 0 ? GC.compact : GC.start
end

# caller forces the frame chain from the innermost inlined frame.
def check_caller(i)
  return if i % 50 != 7
  bt = caller
  n = ($bt_size[$mode] ||= bt.size)
  raise "caller #{bt.size} != #{n}" unless bt.size == n
  raise "no mid1 in caller" unless bt.any? { |l| l.include?("mid1") }
end

def leaf(i, s)
  gc_now(i)
  check_caller(i)
  s.size
end

def mid3(i, a)
  t = "m3-#{i}"
  n = leaf(i, a)
  raise "mid3 lost #{i}" unless t == "m3-#{i}"
  n + t.size
end

def mid2(i, a)
  u = ["m2-#{i}", a]
  n = 0
  [1, 2].each { |x| n += mid3(i, u[0]) + x }
  raise "mid2 lost #{i}" unless u[0] == "m2-#{i}" && u[1] == a
  n
end

def mid1(i)
  s = "m1-#{i}" * 2
  h = { s => i }
  n = mid2(i, s)
  raise "mid1 lost #{i}" unless s == "m1-#{i}" * 2 && h[s] == i
  n
end

# Recursion deep enough that the JIT calls itself rather than inline.
def rec(d, i)
  return mid1(i) if d == 0
  k = "r#{d}-#{i}"
  v = rec(d - 1, i)
  raise "rec lost #{d} #{i}" unless k == "r#{d}-#{i}"
  v + 1
end

def run(m)
  $mode = m
  total = 0
  outer = "outer-#{m}"
  N.times do |i|
    total += m == :rec ? rec(12, i) : mid1(i)
    raise "outer lost" unless outer == "outer-#{m}"
  end
  total
end

puts run(:flat)
puts run(:rec)

# Suspended fibers: their frames are marked only through their own chains.
$mode = :fiber
fibers = (0...8).map do |j|
  Fiber.new do
    loc = "fiber-#{j}"
    k = 0
    loop do
      w = "w#{j}-#{k}"
      Fiber.yield(mid1(k) + loc.size)
      raise "fiber lost #{j}" unless loc == "fiber-#{j}" && w == "w#{j}-#{k}"
      k += 1
    end
  end
end
sum = 0
400.times do |r|
  fibers.each { |f| sum += f.resume }
  r % 20 == 0 ? GC.compact : GC.start if r % 10 == 0
end
puts sum
