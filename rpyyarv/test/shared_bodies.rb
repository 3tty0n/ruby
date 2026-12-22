HOST_ALIAS = Module.instance_method(:alias_method)

class Base
  def foo = :base_foo
  def bar = :base_bar
end
class Middle < Base; end
HOST_ALIAS.bind_call(Middle, :foo, :bar)
p Middle.new.foo
class Middle; def bar = :middle_bar; end
p Middle.new.foo, Middle.new.bar, Base.new.bar
class Base; def bar = :base_bar2; end
p Middle.new.foo, Base.new.bar

class Root; def up = [:root]; end
class Upper < Root; def up = [:upper, *super]; end
class Lower < Upper; end
HOST_ALIAS.bind_call(Lower, :kept, :up)
class Lower; def up = [:lower]; end
p Lower.new.kept, Lower.new.up

module Source; def copied = [:copied, __method__]; end
class Parent; def copied = [:parent]; end
class Target < Parent; define_method(:copied, Source.instance_method(:copied)); end
class Below < Target; include Module.new { def copied = 1 }; end
p Target.new.copied, Below.new.copied, [Target.new, Below.new].map(&:copied)

class Renamed < Parent
  alias_method :other, :copied
  def copied = :renamed
end
class Shadow < Renamed
  include Module.new { def other = [2]; def copied = [2] }
end
p Renamed.new.other, Shadow.new.other, [Renamed.new].map(&:other)
p Renamed.new.copied, [Renamed.new].map(&:copied)

First = Class.new { def foo = 0; def bar = 1 }
Extra = Module.new { def foo(*) = 9 }
Second = Class.new(First)
Second.send(:alias_method, :foo, :bar)
Left = Class.new(Second)
Right = Class.new(Second)
def read(o) = o.foo
right = Right.new
3000.times { read(right) }
p read(right)
Left.include(Extra)
p Left.new.foo, read(right), Second.new.foo, right.method(:foo).call
3000.times { read(right) }
p read(right)

class Over
  def kept = :kept
  def lost = :lost
  def twin = :kept
end
class Over; alias_method :lost, :kept; end
p Over.new.lost
p Over.instance_method(:twin) == Over.instance_method(:kept)
p Over.instance_method(:kept) == Over.instance_method(:kept)
class Carrier < Over; def lost = :carrier; end
class Beside < Over; include Module.new { def kept = 111 }; end
carrier = Carrier.new
p carrier.lost
Carrier.send(:alias_method, :lost, :kept)
p carrier.lost, carrier.method(:lost).call, [carrier].map(&:lost)
HOST_ALIAS.bind_call(Over, :twin, :lost)
class Over; def kept = :kept2; end
p Over.new.twin, Over.new.lost, Over.new.kept

[Class.new, Class.new(Class.new)].each do |klass|
  front = Module.new { define_method(:who) { :front }; def ==(other) = :front }
  behind = klass.superclass == Object ? klass : klass.superclass
  one = klass.new
  behind.prepend(front)
  behind.send(:define_method, :who) { [:behind] }
  behind.send(:define_method, :==) { |other| :behind }
  p one.who, one == 1, one.send(:who), [one].map(&:who)
  front.send(:define_method, :who) { [:later, super()] }
  p one.who
  front.send(:remove_method, :who)
  p one.who
end
