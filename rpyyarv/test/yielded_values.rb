class Several
  include Enumerable
  def initialize(*groups) = @groups = groups
  def each
    @groups.each { |g| yield(*g) }
    self
  end
end

BLOCKS = {
  one: proc { |x| x },
  two: proc { |x, y| [x, y] },
  comma: proc { |x,| x },
  opt: proc { |x = 9| x },
  rest: proc { |*x| x },
  lead: proc { |x, *y| [x, y] },
}
SOURCES = {
  several: Several.new([1, 2], [3], [], [[4, 5]]),
  indexed: [5].each_with_index,
  indexed_pair: [[5, 6]].each_with_index,
  twice: [5].each_with_index.each_with_index,
  offset: [5].each.with_index(3),
  chars: "ab".each_char.with_index,
  object: [5].each_with_object(:o),
  yielder: Enumerator.new { |y| y.yield 1, 2; y << 3; y.yield; y.yield [4, 5] },
  hash: { a: 1 },
  pairs: { a: 1 }.each_pair,
}

def answers(source, blk)
  %i[map collect find detect flat_map select reject partition group_by
     find_index filter_map each_entry count all? any? none?].map do |how|
    v = source.public_send(how, &blk)
    v.equal?(source) ? :self : v
  end
end

def folded(source)
  [source.inject { |a, b| [a, b] }, source.inject(0) { |a, b| [a, b] },
   source.reduce { |a, b| b }]
end

SOURCES.each do |name, source|
  BLOCKS.each { |shape, blk| p [name, shape, answers(source, blk)] }
  p [name, folded(source)]
end
300.times { SOURCES.each_value { |s| BLOCKS.each_value { |b| answers(s, b) }; folded(s) } }
SOURCES.each { |name, source| p [name, BLOCKS.map { |_, b| answers(source, b).first }] }

p [5].each_with_index.map { |x| x }
p [5].each_with_index.map { it }
p [5].each_with_index.map { _1 }
p [5].each_with_index.map { [_1, _2] }
p [[5, 1]].each_with_index.map { |(a, b), i| [a, b, i] }
p Several.new([1, 2]).map(&->(a, b) { [a, b] })
