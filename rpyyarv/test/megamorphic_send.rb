# Send sites that see far more receiver classes than a trace should chain
# guards for (specialization.org): one shared method, a few overrides,
# send/public_send with a symbol, Class#new, private, protected, keywords,
# a block, a splat, method_missing, respond_to?, the natives that read the
# receiver's class (class, frozen?, equal?, is_a?, kind_of?, instance_of?),
# redefinitions after the sites have climbed, and a chain move under a
# climbed site in a hot loop. Output must match
# ../build/ruby --disable-gems. (==, != and nil? are opt_* instructions:
# no ladder site; they ride along.)

class Base
  attr_reader :tag

  def initialize(tag)
    @tag = tag
  end

  def name
    "base#{@tag % 3}"
  end

  def on_event(x)
    x + 1
  end

  def kw(a, b: 2)
    a * b
  end

  def with_block
    yield @tag
  end

  def splat(*xs)
    xs.sum
  end

  def kin?(other)
    other.secret == secret
  end

  def call_private
    hidden + 1
  end

  protected

  def secret
    @tag & 1
  end

  private

  def hidden
    @tag * 2
  end
end

CLASSES = (0...120).map do |i|
  Class.new(Base) do
    if i % 10 == 0
      define_method(:name) { "own#{i}" }
      define_method(:on_event) { |x| x * 2 }
    end
    if i % 40 == 7
      define_method(:==) { |other| tag == other.tag }
      define_method(:frozen?) { true }
    end
    if i % 15 == 0
      def method_missing(m, *args)
        m == :ghost ? args.length + 100 : super
      end

      def respond_to_missing?(m, priv = false)
        m == :ghost || super
      end
    end
  end
end

def round(objs, callback)
  acc = 0
  objs.each do |o|
    acc += o.name.length
    acc += o.send(callback, 3)
    acc += o.public_send(:on_event, 4)
    acc += o.kw(2, b: 3)
    acc += o.with_block { |t| t + 1 }
    acc += o.splat(*[1, 2, 3])
    acc += o.kin?(objs[0]) ? 1 : 0
    acc += o.call_private
    acc += o.respond_to?(:ghost) ? o.ghost(1, 2) : 0
    acc += o.tag
    acc += natives(o, objs[0])
  end
  acc
end

# Natives that read the receiver's class themselves: a climbed site must
# answer them as CRuby does.
def natives(o, other)
  acc = o.class.name.nil? ? 1 : 2
  acc += o.frozen? ? 4 : 8
  acc += o == other ? 16 : 32
  acc += o != other ? 64 : 128
  acc += o.equal?(o) ? 1 : 0
  acc += o.is_a?(Base) ? 1 : 0
  acc += o.kind_of?(Comparable) ? 1 : 0
  acc += o.instance_of?(other.class) ? 1 : 0
  acc += o.nil? ? 1 : 0
  acc
end

def protected_from_outside(o)
  o.secret
  :leaked
rescue NoMethodError
  :refused
end

def private_from_outside(o)
  o.hidden
  :leaked
rescue NoMethodError
  :refused
end

total = 0
300.times do |r|
  objs = CLASSES.map { |k| k.new(r) }
  total += round(objs, :on_event)
end
puts total

# Redefine after the sites have had time to climb: every level must see it.
CLASSES[7].class_eval do
  def name
    "redefined"
  end

  def is_a?(_mod)
    false
  end

  def on_event(x)
    -x
  end
end
Base.class_eval do
  def splat(*xs)
    xs.length
  end
end

total = 0
50.times do |r|
  objs = CLASSES.map { |k| k.new(r) }
  total += round(objs, :on_event)
end
puts total
puts CLASSES.map { |k| k.new(5).name }.uniq.sort.inspect
puts protected_from_outside(CLASSES[3].new(1))
puts private_from_outside(CLASSES[4].new(1))
begin
  CLASSES[1].new(1).ghost
rescue NoMethodError => e
  puts e.class
end

# A climbed site whose receiver class stays the same through a hot loop:
# an include or extend of an existing module, made from a block CRuby
# calls, must reach the next call (the class cell alone changes).
def site_name(o)
  o.name
end

def site_new(k)
  k.new(1)
end

3.times { CLASSES.each { |k| site_name(k.new(1)); site_new(k) } }
module LateName
  def name
    "late"
  end
end
module LateNew
  def new(*)
    :late_new
  end
end
k = CLASSES[3]
o = k.new(1)
seen = Hash.new(0)
i = 0
while i < 20000
  seen[site_name(o)] += 1
  seen[site_new(k).is_a?(Base) ? :instance : :other] += 1 if i % 100 == 0
  1.tap { k.include(LateName); k.extend(LateNew) } if i == 10000
  i += 1
end
puts seen.map { |key, n| "#{key.inspect}=#{n}" }.sort.inspect
