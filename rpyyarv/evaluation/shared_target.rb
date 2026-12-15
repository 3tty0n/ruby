# A single call site, two classes, one inherited method.
class BaseTarget
  def step(x)
    x + 1
  end
end
class LeftTarget < BaseTarget; end
class RightTarget < BaseTarget; end

def steps(objects, n)
  i = 0
  while i < n
    i = objects[i & 1].step(i)
  end
  raise unless i == n
end

objects = [LeftTarget.new, RightTarget.new]
steps(objects, 20_000)
t = Process.clock_gettime(Process::CLOCK_MONOTONIC)
steps(objects, 5_000_000)
p (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t) * 1000
