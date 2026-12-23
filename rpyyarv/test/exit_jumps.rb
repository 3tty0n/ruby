class Leaver
  def initialize(&leave) = @leave = leave
  def to_s = leave("s")
  def to_str = leave("s")
  def to_a = leave([1])
  def to_ary = leave([1])
  def to_hash = leave({ a: 1 })
  def to_int = leave(1)
  def to_sym = leave(:a)
  def hash = leave(1)
  def ==(other) = leave(false)
  def eql?(other) = leave(false)
  def <=>(other) = leave(0)
  def coerce(other) = leave([other, 1])

  def leave(value)
    @leave.call if $armed
    value
  end
end

def keywords(**all) = all.size

USES = {
  interpolation: ->(o) { "a#{o}" }, format: ->(o) { format("%s", o) },
  splat: ->(o) { [*o].size }, concat: ->(o) { [0, *o].size },
  multiple: ->(o) { a, = o; a }, keywords: ->(o) { keywords(**o) },
  lookup: ->(o) { { 1 => 2 }[o] }, store: ->(o) { h = {}; h[o] = 1; h.size },
  literal: ->(o) { { o => 1 }.size }, delete: ->(o) { { 1 => 2 }.delete(o) },
  equal_hash: ->(o) { { a: o } == { a: 1 } }, equal: ->(o) { [o] == [1] },
  range: ->(o) { (o..o).nil? }, add: ->(o) { 1 + o }, times: ->(o) { 1.5 * o },
  index: ->(o) { [1, 2][o] }, append: ->(o) { +"a" + o },
  match: ->(o) { /s/ =~ o }, sort: ->(o) { [o, o].sort.size },
  substitute: ->(o) { "abc".gsub(/b/) { o.to_s } },
}

def by_throw(use) = catch(:out) { use.call(Leaver.new { throw :out, :thrown }) }
def by_return(use) = use.call(Leaver.new { return :returned })

def ensured(use)
  steps = []
  got = catch(:out) do
    use.call(Leaver.new { throw :out, :thrown })
  ensure
    steps << catch(:inner) { throw :inner, :nested }
    steps << (Integer("z") rescue :rescued)
    steps << "#{steps.size}"
  end
  [got, steps]
end

[false, true].each do |armed|
  $armed = armed
  USES.each do |name, use|
    p [name, 200.times.map { [by_throw(use), by_return(use), ensured(use)] }.uniq]
  end
end
