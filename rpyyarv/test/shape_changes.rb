class Cell
  attr_accessor :b
  attr_reader :a, :c

  def initialize(n)
    @a = n
    @b = n + 1
    @c = n + 2
  end

  def sum = @a + @b + (@c || 100)
  def write(v) = @b = v
  def add_late(v) = @late = v
  def late = @late
  def late? = defined?(@late) ? 1 : 0
  def drop(name) = remove_instance_variable(name)
  def spread(n) = n.times { |i| instance_variable_set("@s#{i}", i) }
  def spread_sum(n) = n.times.sum { |i| instance_variable_get("@s#{i}") || 0 }
end

def total(cells, rounds)
  sum = 0
  rounds.times do |r|
    cells.each do |cell|
      cell.write(r)
      sum += cell.sum + cell.late?
      sum += cell.late if cell.late
    end
  end
  sum
end

def attempt
  yield
rescue => error
  "#{error.class}: #{error.message[/\A[^:]*/]}"
end

cells = Array.new(20) { |i| Cell.new(i) }
p total(cells, 200)

p(:add)
cells.each_with_index { |cell, i| cell.add_late(i) if i.odd? }
p total(cells, 200)

p(:remove)
cells.each_with_index { |cell, i| cell.drop(:@c) if i % 3 == 0 }
p total(cells, 200)
cells.each { |cell| cell.drop(:@late) if cell.late }
p total(cells, 200)

p(:embedded_to_heap)
cells.first(10).each { |cell| cell.spread(30) }
p total(cells, 200)
p cells.map { |cell| cell.spread_sum(30) }

p(:heap_to_embedded)
cells.first(5).each { |cell| 30.times { |i| cell.drop("@s#{i}") } }
p total(cells, 200)
p cells.map { |cell| cell.instance_variables.size }

p(:grown_in_a_hot_loop)
grown = Array.new(300) { |i| Cell.new(i) }
grown.each { |cell| cell.spread(12) }
p grown.sum { |cell| cell.sum + cell.spread_sum(12) }
p total(grown.first(20), 100)

p(:singleton)
special = cells[3]
def special.sum = 7
p total(cells, 200)
special.singleton_class.class_eval { def late = 5 }
p total(cells, 200)

p(:too_complex)
class Loose
  def set(name, v) = instance_variable_set(name, v)
  def x = @x
  def x=(v)
    @x = v
  end
end
loose = Array.new(40) do |i|
  o = Loose.new
  o.set("@only#{i}", i)
  o.x = i
  o
end
p 300.times.sum { |r| loose.each { |o| o.x = r + o.x % 7 }; loose.sum(&:x) }
p loose.map { |o| o.instance_variables.size }.uniq

p(:frozen)
ice = Array.new(20) { |i| Cell.new(i) }
p total(ice, 200)
ice[4].freeze
ice[7] = ice[7].clone(freeze: true)
ice[9] = ice[9].clone
p ice.map(&:frozen?)
p ice.map(&:sum)
p(ice.map { |cell| attempt { cell.write(1) } })
p(ice.map { |cell| attempt { cell.add_late(2) } })
p(ice.map { |cell| attempt { cell.b = 3 } })
copy = ice[4].dup
p attempt { copy.write(11) }, copy.b, copy.frozen?

p(:object_id)
cells.each(&:object_id)
p total(cells, 200)
cells.each { |cell| cell.add_late(1) }
p total(cells, 200)

p(:copies)
copies = cells.map(&:dup) + cells.map(&:clone)
p total(copies, 100)

p(:reallocated)
class Wide
  def fill(n) = n.times { |i| instance_variable_set("@w#{i}", i) }
  def w0 = @w0
  def w3 = @w3
  def w7 = @w7
  def put(v) = @w3 = v
end
narrow = Array.new(50) { Wide.new.tap { |w| w.fill(4) } }
wide = Array.new(50) { Wide.new.tap { |w| w.fill(9) } }
later = Array.new(50) { Wide.new.tap { |w| w.fill(4) } }
all = narrow + wide + later
read = lambda do
  100.times.sum { |r| all.sum { |w| w.put(r); w.w0 + w.w3 + (w.w7 || 1) } }
end
p read.call
if GC.respond_to?(:compact)
  4.times do |i|
    GC.verify_compaction_references(expand_heap: i.zero?, toward: :empty)
    p read.call
    all.each_with_index { |w, k| w.instance_variable_set("@late#{i}", k) if k % 3 == i % 3 }
    p read.call
  end
end
p all.map { |w| w.instance_variables.size }.tally

p(:not_objects)
Pair = Struct.new(:l, :r) do
  def note = @note
  def note=(v)
    @note = v
  end
end
class Text < String
  def note = @note
  def note=(v)
    @note = v
  end
end
class Module
  def note = @note
  def note=(v)
    @note = v
  end
end
class Cell
  def note = @note
  def note=(v)
    @note = v
  end
end
mixed = [Pair.new(1, 2), Text.new("t"), Class.new, Module.new, Cell.new(1), Cell.new(2)]
p 400.times.sum { |r| mixed.each { |o| o.note = r }; mixed.sum(&:note) }
mixed.each(&:freeze)
p(mixed.map { |o| attempt { o.note = 1 } })
p mixed.map(&:note)
