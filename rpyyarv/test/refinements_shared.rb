class STBase
  def step(x) = x + 1
  def tag = :base
end
class STLeft < STBase; end
class STRight < STBase; end
class CA < Array; end
class CB < Array; end
class SharedCRubyMax < Array; end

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

module RefLater
  refine STRight do
    def step(x) = x + 10_000
  end
end
p LeftScope.step(OBJS, 20_000), LeftScope.splat(OBJS, 20_000)
p Outside.step(OBJS, 20_000)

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
