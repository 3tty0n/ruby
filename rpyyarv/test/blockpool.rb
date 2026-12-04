# Blocks handed to C methods: $~/$_ set by C calls inside them, nesting,
# escape, Enumerator/Fiber interleaving and early exits, as CRuby does them.
require 'stringio'

def m(x) = x.is_a?(MatchData) ? x[0] : x.inspect

def inside_c
  out = []
  %w[ab cd].each_with_object(out) { |s, o| s =~ /[a-c]/; o << m($~) }
  out << m($~)
  %w[xy zz].sort_by { |s| s.match(/z/); m($~) }
  out << m($~)
  out << "a1b2".gsub(/\d/) { |d| "#{d}#{m($~)}" }
  out << m($~)
  out << [3, 1].min_by { |x| "q#{x}" =~ /\d/; x }
  out << m($~)
  out << [1, 2].sum { |x| "k#{x}".sub(/k/, 'K') =~ /K(\d)/ ? $1.to_i : 0 }
  out << m($~)
  out
end

def nested
  out = []
  %w[a1 b2].each_with_object(out) do |s, o|
    s =~ /\d/
    o << [1, 2].group_by { |x| "n#{x}" =~ /n/; m($~) }.keys
    o << m($~)
    o << %w[p q].flat_map { |t| t.sub(/./) { |c| c.upcase + m($~) } }
    o << m($~)
  end
  out << m($~)
  out
end

def lastline
  io = StringIO.new("l1\nl2\n")
  r = [1, 2].each_with_object([]) { |_, o| io.gets; o << $_ }
  [r, $_]
end

$kept = []
def keep(&blk) = ($kept << blk; blk)
def escape_then_reuse
  r = []
  [1, 2].each_with_object(r) { |x, o| o << x }
  pr = [10].map.with_index { |x, i| x }.then { |_| nil }
  e = [5, 6].each_with_object([]).with_index
  r << e.map { |(x, o), i| x + i }
  stored = []
  [7, 8].each_slice(1).with_object(stored) { |s, o| o << s }
  r << stored
  sorter = proc { |a| -a }
  r << [3, 1, 2].sort_by(&sorter)
  held = [1].each_with_object([]).each(&keep { |x, o| o << x * 100 })
  [1, 2].each_with_object([]) { |x, o| o << x }
  r << $kept.last.call(4, [])
  r << held
  r
end

def via_enum
  e = [1, 2, 3].each_with_object([]).each
  outs = []
  outs << e.next
  [9, 8].sort_by { |x| x }
  outs << e.next
  f = Fiber.new do
    [4, 5].each_with_object([]) do |x, o|
      "f#{x}" =~ /f(\d)/
      Fiber.yield [x, $1]
      o << m($~)
    end
  end
  outs << f.resume
  outs << [1, 2].min_by { |x| "g#{x}" =~ /g/; -x }
  outs << f.resume
  outs << [6, 7].group_by { |x| x.odd? }.keys
  outs << f.resume
  outs
end

def exits
  r = []
  r << [1, 2, 3].each_with_object([]) { |x, o| break x * 10 if x == 2; o << x }
  r << [1, 2, 3].sort_by { |x| next -x }
  r << begin
    [1, 2].min_by { |x| raise ArgumentError, "boom#{x}" }
  rescue ArgumentError => e
    e.message
  end
  r << [1, 2].find_index { |x| x == 2 }
  r << catch(:out) { [1, 2].each_with_object([]) { |x, o| throw :out, x + 50 } }
  r << [4, 5].each_with_object([]) { |x, o| o << [6].sum { |y| break y + x } }
  r << ret_from_block
  r
end

def ret_from_block
  [1, 2].each_with_object([]) { |x, o| "z#{x}" =~ /z/; return x + 100 }
end

class Keeper
  def keep(&b) = (@b = b; self)
  def run(x) = @b.call(x)
end

def forwarded
  ks = []
  ks << Keeper.new.send(:keep) { |x| x * 2 }
  ks << Keeper.new.public_send(:keep) { |x| x * 3 }
  ks << Keeper.new.method(:keep).call { |x| x * 4 }
  ks << [Keeper.new].map { |k| k.send(:keep) { |x| x * 5 } }.first
  ks << Keeper.new.then { |k| k.send(:keep) { |x| x * 6 } }
  h = Hash.new { |hh, k| hh[k] = k * 7 }
  10.times { [3, 1].sort_by { |x| x }; [1].each_with_object([]) { |x, o| o } }
  ks.map { |k| k.run(1) } + [h[1]]
end

def stress
  GC.stress = true
  r = %w[a1 b2].each_with_object([]) do |s, o|
    s =~ /\d/
    o << [1, 2].sort_by { |x| "s#{x}" =~ /s(\d)/; -$1.to_i }
    o << m($~)
  end
  GC.stress = false
  r
end

def churn(n)
  acc = 0
  n.times do |i|
    acc += [i, 1].sort_by { |x| x }.first
    acc += [1, 2].each_with_object([]) { |x, o| o << x }.size
    acc += "ab".gsub(/a/) { "xy" }.size
  end
  acc
end

3.times do
  p inside_c, nested, lastline, escape_then_reuse, via_enum, exits, forwarded
  p churn(2000)
end
p stress
GC.start
p $kept.map { |b| b.call(1, []) }
