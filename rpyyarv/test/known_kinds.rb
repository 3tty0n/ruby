class List < Array; end
class Table < Hash; end
Point = Struct.new(:x, :y)
class Moved < Point
  def y = super + 100
end
class Plain
  def x = :plain_x
  def y = :plain_y
  def x=(v)
    @seen = v
  end
end
Wide = Struct.new(*(:a..:p).to_a)

def sum_of(list) = list.sum { |v| v + 1 }
def pairs_of(table)
  out = []
  table.each { |k, v| out << k << v }
  out
end
def xy(o) = [o.x, o.y]
def set_x(o, v)
  o.x = v
rescue => e
  e.class
end
def first_two(v)
  a, b = v
  [a, b]
end
def last(o) = o.p

list = List.new([1, 2, 3])
table = Table.new
table[:a] = 1
table[:b] = 2

500.times { sum_of([1, 2, 3]); pairs_of({ a: 1 }) }
p sum_of([1, 2, 3]), sum_of(list), pairs_of({ a: 1 }), pairs_of(table)
500.times { sum_of(list); pairs_of(table) }
p sum_of(list), pairs_of(table)

500.times { xy(Plain.new); set_x(Plain.new, 1) }
p xy(Plain.new), xy(Point.new(1, 2)), xy(Moved.new(1, 2))
500.times { xy(Point.new(1, 2)); xy(Moved.new(1, 2)) }
p xy(Plain.new), xy(Point.new(1, 2)), xy(Moved.new(1, 2))

single = Point.new(5, 6)
500.times { xy(single) }
def single.x = :single
p xy(single)

point = Point.new(1, 2)
500.times { |i| set_x(point, i) }
p point, set_x(point.freeze, 9), point
p last(Wide.new(*1..16)), 300.times.sum { |i| last(Wide.new(*Array.new(16, i))) }

class Point
  def x = :redefined
end
p xy(Point.new(1, 2)), xy(Moved.new(1, 2))

shapes = 40.times.map { |i| Class.new { define_method(:x) { i }; define_method(:y) { -i } }.new }
shapes << Point.new(3, 4) << Moved.new(3, 4)
30.times { shapes.each { |s| xy(s) } }
p shapes.map { |s| xy(s) }

ones = [[1, 2], list, [], [7], nil, 8, Table[1, 2]]
300.times { ones.each { |v| first_two(v) } }
p ones.map { |v| first_two(v) }

class List
  def sum = :mine
end
p sum_of(list), sum_of([1])
