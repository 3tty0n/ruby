# Single calls after packing keywords or expanding a splat, plus plain controls.
require_relative '../test/host_calls_def'
host = HostCalls.new
def probe(h, n, kind)
  args = [1, 2, 3]
  i = 0
  total = 0
  while i < n
    if kind == 0
      total += h.split(1, 2, x: 3)[1][:x]
    elsif kind == 1
      total += h.split(*args)[0][2]
    elsif kind == 2
      total += h.split(1, 2, 3)[0][2]
    else
      total += h.split(1, 2, 3, 4)[0][2]
    end
    i += 1
  end
  raise unless total == n * 3
end
4.times do |k|
  probe(host, 20_000, k)
  t = Process.clock_gettime(Process::CLOCK_MONOTONIC)
  probe(host, 200_000, k)
  p (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t) * 1000
end
