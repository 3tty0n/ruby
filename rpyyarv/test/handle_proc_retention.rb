class Big
  def initialize = @rows = Array.new(100) { |i| "row#{i}" }

  def visit(make) = enum_for(:walk, make).each { |x| @rows.size + x }

  def walk(make)
    KEPT << make.make(@rows.size)
    yield 1
  end
end

class Maker
  def make(n) = keep { [n].each { |v| return v } }
  def keep(&b) = b
  def pair(n) = [n].each_with_object([]) { |v, a| a << keep { v } }.first
end

class Pairs < Maker
  def make(n) = pair(n)
end

KEPT = []

def fill(n)
  n.times { |i| Big.new.visit(i.even? ? Maker.new : Pairs.new) }
end

def clear(depth) = depth.zero? ? 0 : clear(depth - 1) + 1

fill(20)
clear(200)
2.times { GC.start }
alive = ObjectSpace.each_object(Big).count
puts alive <= 2 ? "ok" : "kept #{alive} of 20"
puts KEPT.size, KEPT.count { |b| (b.call rescue 0) == 100 }
