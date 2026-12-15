# Two live receivers. Read the first through three independent bytecodes.
def probe(a, b, count)
  i = 0
  total = 0
  while i < count
    total += a.length + a.size + a[0] + b[0]
    i += 1
  end
  raise unless total == count * 12
end

a = [3]
b = [7, 8]
probe(a, b, 20_000)
t = Process.clock_gettime(Process::CLOCK_MONOTONIC)
probe(a, b, 5_000_000)
p (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t) * 1000
