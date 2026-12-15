# Refinements against two send-path optimizations: a traced path two
# receiver classes share when they resolve to one method
# (evaluation/shared_target.org), and the resolved host callee a send to a
# C method enters directly (host_callee.org). Every loop runs long enough
# to be traced; the output must be what CRuby prints.

class STBase
  def step(x) = x + 1
  def tag = :base
end
class STLeft < STBase; end
class STRight < STBase; end
class CA < Array; end
class CB < Array; end
class SharedCRubyMax < Array; end

# Sends outside any using scope.
module Outside
  def self.step(objs, n)
    i = 0
    acc = 0
    while i < n
      acc += objs[i & 1].step(1)
      i += 1
    end
    acc
  end

  def self.max(objs, n)
    i = 0
    acc = 0
    while i < n
      acc += objs[i & 1].max
      i += 1
    end
    acc
  end

  def self.last_max(a, n)
    i = 0
    r = nil
    while i < n
      r = a.max
      i += 1
    end
    r
  end

  def self.sum(a, n)
    i = 0
    acc = 0
    while i < n
      acc += a.sum
      i += 1
    end
    acc
  end
end

OBJS = [STLeft.new, STRight.new]
CO = [CA[1, 2], CB[3, 4]]
A = [3, 1, 2]
SA = SharedCRubyMax[7, 8]
# Hot first: STLeft/STRight share STBase#step; CA/CB and A reach the C
# Array#max through the host callee, as does a blockless Array#sum.
p Outside.step(OBJS, 20_000), Outside.max(CO, 20_000)
p Outside.max([A, A], 50_000), Outside.last_max(SA, 50_000), Outside.sum(A, 30_000)

module RefLeft
  refine STLeft do
    def step(x) = x + 100
  end
end
module RefLater
  refine STRight do
    def tag = :later
  end
end

# Only STLeft is refined here: the pair must not share a path in the scope.
module LeftScope
  using RefLeft
  using RefLater

  def self.step(objs, n)
    i = 0
    acc = 0
    while i < n
      acc += objs[i & 1].step(1)
      i += 1
    end
    acc
  end

  def self.splat(objs, n)
    i = 0
    acc = 0
    args = [1]
    while i < n
      acc += objs[i & 1].step(*args)
      i += 1
    end
    acc
  end

  def self.tag(o) = o.tag
end
p LeftScope.step(OBJS, 20_000), LeftScope.splat(OBJS, 20_000)
p Outside.step(OBJS, 20_000), LeftScope.tag(OBJS[1])

# The already active RefLater gains step for STRight after both sites are hot.
module RefLater
  refine STRight do
    def step(x) = x + 10_000
  end
end
p LeftScope.step(OBJS, 20_000), LeftScope.splat(OBJS, 20_000)
p Outside.step(OBJS, 20_000)

# CA and CB both reach the C Array#max; only CA is refined in the scope.
module RefCA
  refine CA do
    def max = 1000
  end
end
module CAScope
  using RefCA
  def self.max(objs, n)
    i = 0
    acc = 0
    while i < n
      acc += objs[i & 1].max
      i += 1
    end
    acc
  end
end
p CAScope.max(CO, 20_000), Outside.max(CO, 20_000)

# Array#max, hot through the host callee, refined by a refine block run
# here: outside the scope the callee still answers, inside the refinement.
module RefMax
  refine Array do
    def max = 42
  end
end
module MaxScope
  using RefMax
  def self.max(objs, n)
    i = 0
    acc = 0
    while i < n
      acc += objs[i & 1].max
      i += 1
    end
    acc
  end
end
p MaxScope.max([A, A], 50_000), Outside.max([A, A], 50_000), A.max

# The same with the refinement defined by a file CRuby runs.
require_relative 'refinements_shared_crubydef'
p Outside.last_max(SA, 50_000)
module CMaxScope
  using SharedCRubyRef
  def self.last_max(a, n)
    i = 0
    r = nil
    while i < n
      r = a.max
      i += 1
    end
    r
  end
end
p CMaxScope.last_max(SA, 50_000), Outside.last_max(SA, 50_000)

# A blockless send of a prelude block-only name (Array#sum) is a host send;
# refining it in the scope must win over the callee.
module RefSum
  refine Array do
    def sum = -1
  end
end
module SumScope
  using RefSum
  def self.sum(a, n)
    i = 0
    acc = 0
    while i < n
      acc += a.sum
      i += 1
    end
    acc
  end
end
p SumScope.sum(A, 30_000), Outside.sum(A, 30_000), A.sum { |x| x * 2 }
puts :ok
