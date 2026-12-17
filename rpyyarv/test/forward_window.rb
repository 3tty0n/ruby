class Sink
  attr_accessor :v

  def take(*a, **kw, &blk)
    [a, kw, blk ? blk.call : :noblock]
  end

  def pos(a, b = 2, *r)
    [a, b, r]
  end

  def one(a)
    a
  end

  def mut(*a)
    a << :added
    a
  end

  def r2k_last(*a, **kw)
    [a, kw]
  end

  def yields(*a)
    block_given? ? yield(*a) : :none
  end

  def method_missing(name, *args, **kw, &blk)
    if name.to_s.start_with?('ghost')
      [name, args, kw, blk ? blk.call : nil]
    else
      super
    end
  end

  def respond_to_missing?(name, priv = false)
    name.to_s.start_with?('ghost') || super
  end
end

class Fwd
  def initialize
    @s = Sink.new
    @arr = []
  end

  attr_reader :arr

  def take(...) = @s.take(...)
  def pos(...) = @s.pos(...)
  def one(...) = @s.one(...)
  def mut(...) = @s.mut(...)
  def r2k_last(...) = @s.r2k_last(...)
  def yields(...) = @s.yields(...)
  def ghost_call(...) = @s.ghost_x(...)
  def lead(a, ...) = @s.take(a, ...)
  def lead_c(...) = @s.take(:c, ...)
  def push(...) = @arr.push(...)
  def fmt(...) = format(...)
  def set_v(...) = @s.send(:v=, ...)
  def pset_v(...) = @s.public_send(:v=, ...)
  def sym_send(...) = @s.send(...)
  def twice(...)
    a = @s.take(...)
    b = @s.take(...)
    [a, b]
  end
  def in_block(...)
    [1, 2].map { |i| @s.take(i, ...) }
  end
  def lam(...)
    -> { @s.take(...) }
  end
  def rescued(...)
    raise 'boom'
  rescue
    @s.take(...)
  end
  def delegate(...)
    _ = @s
    _.take(...)
  rescue NoMethodError => e
    if _.nil? && e.name == :take
      raise 'nil target'
    else
      raise
    end
  end
  def nil_delegate(...)
    _ = nil
    _.take(...)
  rescue NoMethodError => e
    if _.nil? && e.name == :take
      [:nil_target]
    else
      raise
    end
  end
  def chain_a(...) = chain_b(...)
  def chain_b(...) = chain_c(...)
  def chain_c(...) = @s.take(...)
  def build(...) = Pair.new(...)
  def ignore(...) = :ignored
  def unused(...)
    x = 1
    @s.take(x, ...)
  end
end

Pair = Struct.new(:a, :b, keyword_init: false)

class Base
  def take(*a, **kw, &blk)
    [:base, a, kw, blk ? blk.call : :noblock]
  end

  def zs(*a, **kw, &blk)
    [:base_zs, a, kw, blk ? blk.call : :noblock]
  end

  def strict(a, b)
    [a, b]
  end
end

class Sub < Base
  def take(...)
    super(...)
  end

  def zs(...)
    super
  end

  def strict(...)
    super(...)
  end
end

class Defined
  define_method(:dm) { |*a, **kw, &b| Fwd.new.take(*a, **kw, &b) }
end

class FwdSub < Fwd
  define_method(:dm_take, Fwd.instance_method(:take))
end

class Flagged
  def initialize
    @f = Fwd.new
  end

  ruby2_keywords def via(*args)
    @f.take(*args)
  end

  ruby2_keywords def last(*args)
    @f.r2k_last(*args)
  end
end

def show(label)
  r = yield
  puts "#{label}: #{r.inspect}"
rescue => e
  puts "#{label}: #{e.class}: #{e.message}"
end

f = Fwd.new
show('zero') { f.take }
show('one') { f.take(1) }
show('two') { f.take(1, 2) }
show('four') { f.take(1, 2, 3, 4) }
show('five') { f.take(1, 2, 3, 4, 5) }
show('eight') { f.take(*(1..8).to_a) }
show('kw') { f.take(k: 1) }
show('pos kw') { f.take(1, 2, k: 3, j: 4) }
show('wide kw') { f.take(1, 2, 3, 4, 5, k: 6) }
show('kwsplat') { h = { a: 1 }; f.take(**h) }
show('empty kwsplat') { h = {}; f.take(1, **h) }
show('hash positional') { f.take({ a: 1 }) }
show('block') { f.take(1) { :blk } }
show('block only') { f.take { :only } }
show('proc block') { pr = proc { :pr }; f.take(2, &pr) }
show('yields') { f.yields(1, 2) { |a, b| a + b } }
show('yields none') { f.yields(1) }
show('pos default') { f.pos(1) }
show('pos rest') { f.pos(1, 2, 3, 4, 5) }
show('pos few') { f.pos }
show('one many') { f.one(1, 2) }
show('one kw') { f.one(k: 1) }
show('ghost') { f.ghost_call(1, k: 2) { :g } }
show('lead') { f.lead(1, 2, k: 3) { :l } }
show('lead none') { f.lead }
show('lead_c') { f.lead_c(1, 2) }
show('push') { f.push(1, 2); f.push; f.push(3); f.arr }
show('fmt') { f.fmt('%d-%s', 1, 'x') }
show('fmt few') { f.fmt('%d-%s', 1) }
show('set_v') { f.set_v(5) }
show('set_v many') { f.set_v(5, 6) }
show('pset_v') { f.pset_v(7) }
show('sym send') { f.sym_send(:take, 1, k: 2) }
show('twice') { f.twice(1, k: 2) { :t } }
show('in block') { f.in_block(9, k: 1) }
show('lambda') { l = f.lam(3, z: 4); l.call }
show('rescued') { f.rescued(1, 2) }
show('delegate') { f.delegate(1, k: 2) { :d } }
show('nil delegate') { f.nil_delegate(1) }
show('chain') { f.chain_a(1, 2, k: 3) { :c } }
show('chain zero') { f.chain_a }
show('build') { f.build(1, 2).to_a }
show('build few') { f.build(1).to_a }
show('build many') { f.build(1, 2, 3).to_a }
show('ignore') { f.ignore(1, 2, 3) }
show('unused') { f.unused(5) }
arr = [1, 2]
show('mut') { f.mut(*arr) }
show('mut caller') { arr }
show('mut zero') { f.mut }
s = Sub.new
show('super') { s.take(1, k: 2) { :s } }
show('super zero') { s.take }
show('zsuper') { s.zs(3, j: 4) { :z } }
show('zsuper zero') { s.zs }
show('super strict') { s.strict(1, 2) }
show('super strict err') { s.strict(1) }
d = Defined.new
show('define_method') { d.dm(1, k: 2) { :dm } }
show('define_method fwd') { FwdSub.new.dm_take(4, k: 5) { :dt } }
show('method object') { f.method(:take).call(6) { :mo } }
show('to_proc') { [[7], [8]].map(&f.method(:take)) }
g = Flagged.new
show('r2k via') { g.via(1, k: 2) }
show('r2k last') { g.last(1, k: 2) }
show('r2k last plain') { g.last(1, { k: 2 }) }
show('r2k last wide') { g.last(1, 2, 3, 4, k: 5) }
begin
  f.one
rescue ArgumentError => e
  puts "arity: #{e.message}"
end
begin
  f.pos(1, k: 2, j: 3)
  puts 'pos kw ok'
rescue ArgumentError => e
  puts "pos kw: #{e.message}"
end

class Collect
  def initialize
    @s = Sink.new
  end

  def keep(...) = @s.take(...)
end

c = Collect.new
total = 0
2000.times do |i|
  a = "a#{i}"
  b = [i, "b#{i}"]
  r = c.keep(a, b, k: "k#{i}") { "blk#{i}" }
  GC.start if i % 500 == 0
  GC.compact if i % 997 == 0 && GC.respond_to?(:compact)
  raise "bad #{i} #{r.inspect}" unless r[0][0] == a && r[0][1][1] == "b#{i}" && r[1][:k] == "k#{i}" && r[2] == "blk#{i}"
  total += r[0].size
end
puts "loop #{total}"
