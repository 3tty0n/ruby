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

def multiple(n)
  sum = 0
  i = 0
  while i < n
    pair = [i, i + 1]
    other = pair
    a = pair.first
    b = other.last
    sum += a + b
    i += 1
  end
  sum
end

def arithmetic(n)
  sum = 0
  i = 0
  while i < n
    pair = [i, i + 1]
    weighted = pair.first * 2
    sum += weighted + pair.last
    i += 1
  end
  sum
end

def measures(n)
  sum = 0
  i = 0
  while i < n
    text = "é猫"
    a = text.size
    b = text.length
    hash = {a: 1}
    c = hash.size
    d = hash.length
    sum += a + b + c + d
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
  when "multiple" then multiple(n)
  when "arithmetic" then arithmetic(n)
  when "measures" then measures(n)
  when "stored" then stored(n)
  else raise "expected direct, local, mixed, multiple, arithmetic, measures or stored"
  end
end

run(100_000)
before = GC.stat(:total_allocated_objects)
start = Process.clock_gettime(Process::CLOCK_MONOTONIC)
sum = run(1_000_000)
elapsed = Process.clock_gettime(Process::CLOCK_MONOTONIC) - start
after = GC.stat(:total_allocated_objects)
expected = case ARGV[0]
           when "mixed" then 5_000_000
           when "multiple" then 1_000_000_000_000
           when "arithmetic" then 1_499_999_500_000
           when "measures" then 6_000_000
           else 500_000_500_000
           end
raise unless sum == expected
p after - before, elapsed * 1000
