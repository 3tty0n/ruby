def failure
  yield
rescue NoMatchingPatternKeyError => e
  [e.class, e.message, e.key, e.matchee, e.cause.class]
rescue NoMatchingPatternError, TypeError => e
  [e.class, e.message, e.cause.class]
end

class Point
  attr_reader :x, :y
  def initialize(x, y)
    @x = x
    @y = y
  end
  def deconstruct = [x, y]
  def deconstruct_keys(keys) = { x: x, y: y, keys: keys }
  def inspect = "#<Point #{x} #{y}>"
end

class Crooked
  def deconstruct = :not_an_array
  def deconstruct_keys(keys) = :not_a_hash
  def inspect = "#<Crooked>"
end

class Picky
  def ===(other) = false
  def inspect = "#<Picky>"
end

class Rows < Array; end
class Names < Hash; end

def integer(x)
  x => Integer
  :matched
end

def integer_case(x)
  case x
  in Integer then :matched
  end
end

def several(x)
  case x
  in Integer then :integer
  in String | Symbol => name then name
  in [] then :empty
  in [Integer => a] then a
  in [first, *, last] if first == last then [:same, first]
  in [_, [_, inner]] then [:nested, inner]
  in { kind: :circle, radius: } then radius
  in { kind: Symbol => kind, **rest } unless rest.empty? then [kind, rest]
  in { only:, **nil } then only
  in Point(x:, y: 0) then [:axis, x]
  in Point[a, b] then [a, b]
  in nil then :nil
  end
end

def pair(x)
  x => [a, b]
  [a, b]
end

def at_least(x)
  x => [a, b, *rest]
  [a, b, rest]
end

def find(x)
  x => [*, Symbol => found, *after]
  [found, after]
end

def keyed(x)
  x => { name:, size: Integer => size }
  [name, size]
end

def exact(x)
  x => { name:, **nil }
  name
end

def nested(x)
  x => { user: { tags: [String => tag, *] } }
  tag
end

def pinned(x, want)
  x => ^want
  :pinned
end

def guarded(x)
  case x
  in Integer => n if n > 3
    n
  end
end

def unless_guarded(x)
  case x
  in Integer => n unless n > 3
    n
  end
end

def point(x)
  x => Point(x: Integer => a)
  a
end

def either(x)
  x => 1 | "one"
  :either
end

VALUES = [nil, 1, 9, "one", :one, 2.5, [], [1], ["s"], [1, 2], [1, 2, 1], [1, [2, 3]], [1, :s, 3],
          {}, { name: "n" }, { name: "n", size: 2 }, { name: "n", size: "big" },
          { kind: :circle, radius: 4 }, { kind: :box, width: 1 }, { kind: :dot }, { only: 5 }, { only: 5, more: 6 },
          { user: 1 }, { user: { tags: [] } }, { user: { tags: ["t", 1] } }, { user: { tags: [1] } },
          { "name" => 1 }, Rows[1, 2], Names[:name, 1],
          Point.new(3, 0), Point.new(3, 4), Point.new("a", 4), Crooked.new, Picky, 1..3].freeze

MATCHERS = %i[integer integer_case several pair at_least find keyed exact nested guarded unless_guarded point either].freeze

def all
  MATCHERS.map { |name| VALUES.map { |v| failure { send(name, v) } } }
end

first = all
MATCHERS.each_with_index do |name, i|
  puts name
  VALUES.each_with_index { |v, j| puts "  #{v.inspect}: #{first[i][j].inspect}" }
end

p failure { pinned(1, 2) }, failure { pinned(2, 2) }
p failure { 5 => Picky }, failure { 5 => ^(Picky.new) }
p failure { { a: 1 } => { b: } }
p failure { { a: { b: 1 } } => { a: { c: } } }
p failure { "%p %s" => Integer }

p((1 in Integer), (nil in Integer), ([1, 2] in [_, 3]), ({ a: 1 } in { a: String }), ({ a: 1 } in { a: }))

def with_cause
  raise ArgumentError, "outer"
rescue ArgumentError
  failure { nil => Integer }
end
p with_cause

begin
  { size: 1 } => { name: }
rescue NoMatchingPatternKeyError => e
  p e.key, e.matchee, e.full_message(highlight: false).lines.first.include?("key not found: :name")
end

def ensured(log, x)
  x => Integer
ensure
  log << x
end
log = []
p failure { ensured(log, :a) }, ensured(log, 2), log

3000.times do |i|
  v = VALUES[i % VALUES.size]
  same = failure { several(v) } == first[2][i % VALUES.size] && failure { integer(v) } == first[0][i % VALUES.size] &&
    failure { keyed(v) } == first[6][i % VALUES.size]
  puts "changed at #{i}" unless same
end
hits = 0
20000.times do |i|
  hits += 1 if (i & 1).zero? ? several([i, [i, 1]]) == [:nested, 1] : several({ kind: :circle, radius: i }) == i
end
p hits
misses = 0
2000.times do |i|
  keyed({ name: i })
rescue NoMatchingPatternKeyError => e
  misses += 1 if e.key == :size && e.matchee == { name: i }
end
p misses
30.times { puts "changed" unless all.inspect == first.inspect }
