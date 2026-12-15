# Run each variant in a fresh process. The final case stores the receiver
# in a real host array, but only the most recent receiver stays reachable.
def direct(n)
  sum = 0
  i = 0
  while i < n
    sum += [i, i + 1].last
    i += 1
  end
  sum
end

def local(n)
  sum = 0
  i = 0
  while i < n
    pair = [i, i + 1]
    sum += pair.last
    i += 1
  end
  sum
end

def mixed(n)
  i = 0
  sum = 0
  while i < n
    pair = [i, 2]
    sum += pair[1]
    str = "é猫"
    sum += str.size
    h = {a: 1}
    sum += h.length
    i += 1
  end
  sum
end

def stored(n)
  sink = [nil]
  sum = 0
  i = 0
  while i < n
    sink[0] = [i, i + 1]
    sum += sink[0].last
    i += 1
  end
  sum
end

def run(n)
  case ARGV[0]
  when "direct" then direct(n)
  when "local" then local(n)
  when "mixed" then mixed(n)
  when "stored" then stored(n)
  else raise "expected direct, local, mixed or stored"
  end
end

run(100_000)
before = GC.stat(:total_allocated_objects)
start = Process.clock_gettime(Process::CLOCK_MONOTONIC)
sum = run(1_000_000)
elapsed = Process.clock_gettime(Process::CLOCK_MONOTONIC) - start
after = GC.stat(:total_allocated_objects)
expected = ARGV[0] == "mixed" ? 5_000_000 : 500_000_500_000
raise unless sum == expected
p after - before, elapsed * 1000
