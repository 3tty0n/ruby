def reads(h, keys) = keys.map { |k| h[k] }

class Table < Hash
end

class Answering < Hash
  def default(k = nil) = "answer #{k.inspect}"
end

class Through < Hash
  def [](k) = super(k)
end

KEYS = [:a, :zz, "s", "none", 1, 2.5, nil]

def fill(h)
  h[:a] = 1
  h["s"] = 2
  h[1] = nil
  h
end

plain = fill(Hash.new(:d))
table = fill(Table.new(:t))
answering = fill(Answering.new(:unused))
through = fill(Through.new(:h))
procs = fill(Hash.new { |h, k| [:proc, k] })
symbols = {a: 1, b: nil, c: false}

round = lambda do
  [plain, table, answering, through, procs].map { |h| reads(h, KEYS) }
end

300.times { round.call }
p round.call
p reads(symbols, [:a, :b, :c, :d, "d"]), symbols.key?(:b), symbols.key?(:d)

one = fill(Table.new(:one))
200.times { one[:zz] }
def one.default(k = nil) = [:singleton, k]
p one[:zz], one["none"], table[:zz]

class Table
  def default(k = nil) = [:table, k]
end
p round.call[1], one[:zz]

class Table
  remove_method :default
end
p round.call[1]

module Loud
  def default(k = nil) = [:loud, k, super]
end
Table.prepend(Loud)
p round.call[1]

plain.default = 9
p reads(plain, KEYS)
plain.default_proc = ->(h, k) { [:late, k] }
p reads(plain, KEYS)

def copies(v) = [v.dup, v.dup.equal?(v), v.dup.frozen?]

list = [1, [2]].freeze
hash = Hash.new(5).merge!(a: 1)
marked = [3]
marked.instance_variable_set(:@mark, 7)
300.times { copies(list); copies(hash); copies(marked) }
p copies(list), copies(hash), copies(marked)
p hash.dup[:none], marked.dup.instance_variable_get(:@mark)

class Array
  def initialize_copy(o)
    $copied = o.size
    super
  end
end
p copies(list), $copied

class Hash
  def initialize_dup(o)
    $dupped = o.size
    super
  end
end
p copies(hash), $dupped

class Hash
  def default(k = nil) = [:everywhere, k]
end
p reads(symbols, [:a, :d, "d"]), round.call[3], {}[1]
