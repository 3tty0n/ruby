# Inspect guard fail arguments with PYPYLOG=jit-log-opt:/tmp/guard.log.
# The cold path sets the frame's stack capacity. Hot iterations need only
# a fraction of it. Infrequent branches exercise both exits and bridges.
def guard_resume(n)
  if n < 0
    return [n, n, n, n, n, n, n, n, n, n, n, n, n, n, n, n]
  end
  i = 0
  total = 0
  while i < n
    if (i & 1023) == 1023
      total += 7
    else
      total += 1
    end
    i += 1
  end
  total
end

n = 10_000_000
raise unless guard_resume(100_000) == 100_582
t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
result = guard_resume(n)
ms = (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0) * 1000
raise unless result == n + 6 * (n / 1024)
p result, ms
