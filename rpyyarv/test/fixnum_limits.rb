MAX = (1 << 62) - 1
MIN = -(1 << 62)
EDGES = [MIN, MIN + 1, MIN + 2, -2, -1, 0, 1, 2, MAX - 2, MAX - 1, MAX].freeze

def add(a, b) = a + b
def sub(a, b) = a - b
def lt(a, b) = a < b
def le(a, b) = a <= b
def gt(a, b) = a > b
def ge(a, b) = a >= b
def cmp(a, b) = a <=> b
def eq(a, b) = a == b
def at(list, i) = list[i]
def sign(a) = [a.zero?, a.negative?, a.positive?]

def climb(from, step, count)
  at = from
  seen = 0
  while seen < count
    at += step
    seen += 1
  end
  at
end

def fall(from, step, count)
  at = from
  count.times { at -= step }
  at
end

2000.times { |i| add(i, 1); sub(i, 1); lt(i, 5); le(i, 5); gt(i, 5); ge(i, 5); cmp(i, 5); sign(i) }

OPS = %i[add sub lt le gt ge cmp eq].freeze
OPS.each do |op|
  rows = nil
  300.times { rows = EDGES.map { |a| EDGES.map { |b| send(op, a, b) } } }
  p op, rows
end

300.times { EDGES.each { |a| sign(a) } }
p EDGES.map { |a| sign(a) }

p climb(MAX - 1500, 1, 1500), climb(MAX - 1500, 1, 1501), climb(MAX - 1500, 1, 3000)
p climb(MIN + 1500, -1, 1500), climb(MIN + 1500, -1, 1501), climb(MIN + 1500, -1, 3000)
p fall(MIN + 1500, 1, 1500), fall(MIN + 1500, 1, 1501), fall(MIN + 1500, 1, 3000)
p fall(MAX - 1500, -1, 1500), fall(MAX - 1500, -1, 1501)
p climb(0, MAX, 1), climb(0, MAX, 2), climb(0, MIN, 1), climb(0, MIN, 2)
p fall(-1, MIN, 1), fall(0, MIN, 1), fall(-1, MAX, 1), fall(-2, MAX, 1)
p climb(MAX, 1, 1).class, climb(climb(MAX, 1, 1), -1, 1) == MAX

def mixed(a, b)
  [a + b, a - b, a < b, a >= b, a <=> b]
end
500.times { mixed(1, 2) }
p mixed(1, 2.5), mixed(1.5, 2), mixed(MAX + 1, 1), mixed(1, MAX + 1), mixed(MIN - 1, -1)

list = (0...7).to_a.freeze
short = [1, 2].freeze
empty = [].freeze
long = (0...50).to_a.freeze
2000.times { |i| at(list, i % 7); at(long, i % 50) }
[list, short, empty, long].each do |l|
  p [-51, -50, -8, -7, -3, -2, -1, 0, 1, 2, 6, 7, 49, 50, MAX, MIN].map { |i| at(l, i) }
end
p 400.times.sum { |i| (-8..8).sum { |k| at(list, k) || 1000 } }

class Integer
  alias plain_plus +
  def +(other) = plain_plus(other).plain_plus(1000)
end
p add(1, 2), climb(0, 1, 3)
