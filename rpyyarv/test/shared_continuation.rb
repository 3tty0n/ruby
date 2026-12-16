# Prelude iterators specialized per block (interp/iteration.py): every
# non-local exit, shared and host-owned blocks, redefinition, recursion,
# more blocks than the bound and compaction inside a specialized loop.
ROUNDS = 400

def exits(a)
  r = []
  r << a.each { |x| break x * 10 if x == 3 }
  r << a.map { |x| next 0 if x.odd?; x }.sum
  n = 0
  a.each { |x| n += 1; redo if n == 2; r << x }
  begin
    a.each { |x| raise ArgumentError, "at #{x}" if x == 4 }
  rescue ArgumentError => e
    r << e.message
  end
  r << catch(:found) { a.each { |x| throw :found, x * 7 if x == 2 }; :none }
  r << (1..3).each { |x| break -x if x == 2 }
  r << 5.times { |i| break i if i == 3 }
  r << a.find_index { |x| x == 4 }
  r << loop { break :looped }
  r
end

def via_amp_one(a, &blk) = a.map(&blk)
def via_amp_two(a, &blk) = a.each(&blk)

def shared_block(a)
  acc = []
  blk = proc { |x| acc << x * 2 }
  via_amp_one(a, &blk)
  via_amp_two(a, &blk)
  a.each(&blk)
  acc.sum
end

class Doubler
  def call(x) = x * 2
end

def host_blocks(a)
  m = Doubler.new.method(:call)
  [a.map(&:succ).sum, a.map(&m).sum, a.map(&m.to_proc).sum,
   a.select(&:even?).sum, a.each_index.map(&:to_s).length]
end

class Ring
  def initialize(n) = @a = (1..n).to_a
  def each
    i = 0
    while i < @a.length
      yield @a[i]
      i += 1
    end
    self
  end
  include Enumerable
end

class MyArr < Array; end

def redefine(round)
  r = []
  t = Ring.new(4)
  r << t.map { |x| x + 1 }.sum
  if round == ROUNDS / 2
    Ring.class_eval do
      def each
        yield 100
        self
      end
    end
  end
  r << t.map { |x| x + 2 }.sum
  r << t.inject(0) { |s, x| s + x }
  m = MyArr.new([1, 2, 3])
  m.each do |x|
    r << x
    # Redefined from inside its own specialized loop: this pass finishes
    # in the old body, the next call takes the new one.
    MyArr.class_eval { def each = (yield :redef; self) } if round == ROUNDS / 2 + 1 && x == 2
  end
  m.each { |x| r << x }
  r
end

def nest(a, depth)
  return a.sum if depth == 0
  s = 0
  a.each { |x| s += x + nest(a, depth - 1) }
  s
end

def many0(a) = a.map { |x| x * 0 + 1 }.sum + a.each { |x| x }.length
def many1(a) = a.map { |x| x * 1 + 1 }.sum + a.each { |x| x }.length
def many2(a) = a.map { |x| x * 2 + 1 }.sum + a.each { |x| x }.length
def many3(a) = a.map { |x| x * 3 + 1 }.sum + a.each { |x| x }.length
def many4(a) = a.map { |x| x * 4 + 1 }.sum + a.each { |x| x }.length
def many5(a) = a.map { |x| x * 5 + 1 }.sum + a.each { |x| x }.length
def many6(a) = a.map { |x| x * 6 + 1 }.sum + a.each { |x| x }.length
def many7(a) = a.map { |x| x * 7 + 1 }.sum + a.each { |x| x }.length
def many8(a) = a.map { |x| x * 8 + 1 }.sum + a.each { |x| x }.length
def many9(a) = a.map { |x| x * 9 + 1 }.sum + a.each { |x| x }.length
def many10(a) = a.map { |x| x * 10 + 1 }.sum + a.each { |x| x }.length
def many11(a) = a.map { |x| x * 11 + 1 }.sum + a.each { |x| x }.length
def many12(a) = a.map { |x| x * 12 + 1 }.sum + a.each { |x| x }.length
def many13(a) = a.map { |x| x * 13 + 1 }.sum + a.each { |x| x }.length
def many14(a) = a.map { |x| x * 14 + 1 }.sum + a.each { |x| x }.length
def many15(a) = a.map { |x| x * 15 + 1 }.sum + a.each { |x| x }.length
def many16(a) = a.map { |x| x * 16 + 1 }.sum + a.each { |x| x }.length
def many17(a) = a.map { |x| x * 17 + 1 }.sum + a.each { |x| x }.length
def many18(a) = a.map { |x| x * 18 + 1 }.sum + a.each { |x| x }.length
def many19(a) = a.map { |x| x * 19 + 1 }.sum + a.each { |x| x }.length
def many20(a) = a.map { |x| x * 20 + 1 }.sum + a.each { |x| x }.length
def many21(a) = a.map { |x| x * 21 + 1 }.sum + a.each { |x| x }.length
def many22(a) = a.map { |x| x * 22 + 1 }.sum + a.each { |x| x }.length
def many23(a) = a.map { |x| x * 23 + 1 }.sum + a.each { |x| x }.length
def many24(a) = a.map { |x| x * 24 + 1 }.sum + a.each { |x| x }.length
def many25(a) = a.map { |x| x * 25 + 1 }.sum + a.each { |x| x }.length
def many26(a) = a.map { |x| x * 26 + 1 }.sum + a.each { |x| x }.length
def many27(a) = a.map { |x| x * 27 + 1 }.sum + a.each { |x| x }.length
def many28(a) = a.map { |x| x * 28 + 1 }.sum + a.each { |x| x }.length
def many29(a) = a.map { |x| x * 29 + 1 }.sum + a.each { |x| x }.length
def many30(a) = a.map { |x| x * 30 + 1 }.sum + a.each { |x| x }.length
def many31(a) = a.map { |x| x * 31 + 1 }.sum + a.each { |x| x }.length
def many32(a) = a.map { |x| x * 32 + 1 }.sum + a.each { |x| x }.length
def many33(a) = a.map { |x| x * 33 + 1 }.sum + a.each { |x| x }.length
def many34(a) = a.map { |x| x * 34 + 1 }.sum + a.each { |x| x }.length
def many35(a) = a.map { |x| x * 35 + 1 }.sum + a.each { |x| x }.length
def many36(a) = a.map { |x| x * 36 + 1 }.sum + a.each { |x| x }.length
def many37(a) = a.map { |x| x * 37 + 1 }.sum + a.each { |x| x }.length
def many38(a) = a.map { |x| x * 38 + 1 }.sum + a.each { |x| x }.length
def many39(a) = a.map { |x| x * 39 + 1 }.sum + a.each { |x| x }.length
def bound(a)
    many0(a) +
    many1(a) +
    many2(a) +
    many3(a) +
    many4(a) +
    many5(a) +
    many6(a) +
    many7(a) +
    many8(a) +
    many9(a) +
    many10(a) +
    many11(a) +
    many12(a) +
    many13(a) +
    many14(a) +
    many15(a) +
    many16(a) +
    many17(a) +
    many18(a) +
    many19(a) +
    many20(a) +
    many21(a) +
    many22(a) +
    many23(a) +
    many24(a) +
    many25(a) +
    many26(a) +
    many27(a) +
    many28(a) +
    many29(a) +
    many30(a) +
    many31(a) +
    many32(a) +
    many33(a) +
    many34(a) +
    many35(a) +
    many36(a) +
    many37(a) +
    many38(a) +
    many39(a)
end

def compacting(a, round)
  s = 0
  a.each do |x|
    GC.compact if round % 97 == 0 && x == 2
    s += x.to_s.length + x
  end
  s
end

# Joins: an early guard (x + 1 on Integer, Float, Rational, Complex)
# fails several ways into one long tail that starts after a call. The
# tail raises and rescues in the same method, raises to the caller,
# returns non-locally from a block, throws, and recurses through itself.
class TailError < StandardError; end

TVALS = [1, 2.5, 3r, Complex(1, 2), 7, 1.5r]

def tailwork(x, i)
  y = x + 1
  s = y.real.to_i
  s = (s * 31 + i) & 0xffffff
  s += 1 if s.odd?
  s = (s * 33 + i) & 0xffffff
  s += 2 if s.odd?
  s = (s * 35 + i) & 0xffffff
  s += 3 if s.odd?
  s = (s * 37 + i) & 0xffffff
  s += 4 if s.odd?
  s = (s * 39 + i) & 0xffffff
  s += 5 if s.odd?
  s = (s * 41 + i) & 0xffffff
  s += 6 if s.odd?
  s = (s * 43 + i) & 0xffffff
  s += 7 if s.odd?
  s = (s * 45 + i) & 0xffffff
  s += 8 if s.odd?
  s = (s * 47 + i) & 0xffffff
  s += 9 if s.odd?
  s = (s * 49 + i) & 0xffffff
  s += 10 if s.odd?
  s = (s * 51 + i) & 0xffffff
  s += 11 if s.odd?
  s = (s * 53 + i) & 0xffffff
  s += 12 if s.odd?
  s = (s * 55 + i) & 0xffffff
  s += 13 if s.odd?
  s = (s * 57 + i) & 0xffffff
  s += 14 if s.odd?
  s = (s * 59 + i) & 0xffffff
  s += 15 if s.odd?
  s = (s * 61 + i) & 0xffffff
  s += 16 if s.odd?
  s = (s * 63 + i) & 0xffffff
  s += 17 if s.odd?
  s = (s * 65 + i) & 0xffffff
  s += 18 if s.odd?
  s = (s * 67 + i) & 0xffffff
  s += 19 if s.odd?
  s = (s * 69 + i) & 0xffffff
  s += 20 if s.odd?
  s = (s * 71 + i) & 0xffffff
  s += 21 if s.odd?
  s = (s * 73 + i) & 0xffffff
  s += 22 if s.odd?
  s = (s * 75 + i) & 0xffffff
  s += 23 if s.odd?
  s = (s * 77 + i) & 0xffffff
  s += 24 if s.odd?
  s = (s * 79 + i) & 0xffffff
  s += 25 if s.odd?
  s = (s * 81 + i) & 0xffffff
  s += 26 if s.odd?
  s = (s * 83 + i) & 0xffffff
  s += 27 if s.odd?
  s = (s * 85 + i) & 0xffffff
  s += 28 if s.odd?
  s = (s * 87 + i) & 0xffffff
  s += 29 if s.odd?
  s = (s * 89 + i) & 0xffffff
  s += 30 if s.odd?
  begin
    raise TailError, "here" if i % 7 == 3
    s += 1
  rescue TailError
    s += 100
  end
  raise TailError, "caller" if i % 11 == 5
  if i % 13 == 6
    [1, 2, 3].each { |z| return s + z if z == 2 }
  end
  r = catch(:tail) do
    [1, 2].each { |z| throw :tail, s + z if i % 17 == 8 }
    s
  end
  r += tailwork(x, i - 1) if i % 19 == 0 && i > 0
  r
end

def tails(n, round)
  acc = 0
  i = 0
  while i < n
    k = round * n + i
    begin
      acc += tailwork(TVALS[k % TVALS.length], k)
    rescue TailError
      acc -= 1
    end
    i += 1
  end
  acc
end

a = [1, 2, 3, 4, 5]
out = []
i = 0
while i < ROUNDS
  out = [exits(a), shared_block(a), host_blocks(a), redefine(i),
         nest([1, 2], 3), bound(a), compacting(a, i),
         tails(40, i)]
  puts out.inspect if i % 100 == 0 || i == ROUNDS / 2 || i == ROUNDS / 2 + 1
  i += 1
end
puts out.inspect
