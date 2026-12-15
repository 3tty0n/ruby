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
  when "stored" then stored(n)
  else raise "expected direct, local or stored"
  end
end

run(100_000)
before = GC.stat(:total_allocated_objects)
start = Process.clock_gettime(Process::CLOCK_MONOTONIC)
sum = run(1_000_000)
elapsed = Process.clock_gettime(Process::CLOCK_MONOTONIC) - start
after = GC.stat(:total_allocated_objects)
raise unless sum == 500_000_500_000
p after - before, elapsed * 1000
