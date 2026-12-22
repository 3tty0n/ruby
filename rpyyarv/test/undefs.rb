def bar_of(o)
  o.bar
rescue NoMethodError
  :undef
end

def hidden_bar_of(o)
  o.__send__(:bar)
rescue NoMethodError
  :undef
end

class Base
  def bar = 1
  def baz = 2
end

class Inherited < Base; undef bar; end
puts "inherited #{bar_of(Inherited.new)} #{hidden_bar_of(Inherited.new)} #{bar_of(Base.new)}"

class Own < Base
  def bar = 2
  undef bar
end
puts "own #{bar_of(Own.new)}"

class Several < Base; undef bar, baz; end
puts "several #{bar_of(Several.new)} #{Several.new.respond_to?(:baz)}"

class Hidden < Base
  private def bar = 3
end
class HiddenChild < Hidden; undef bar; end
puts "private #{bar_of(HiddenChild.new)} #{hidden_bar_of(HiddenChild.new)} #{hidden_bar_of(Hidden.new)}"

module Provider; def bar = 5; end
class Mixed; include Provider; undef bar; end
puts "module #{bar_of(Mixed.new)}"
class MixedAgain < Mixed; include Provider; end
puts "module again #{bar_of(MixedAgain.new)}"
module Second; def bar = 6; end
class MixedBack < Mixed; include Second; end
puts "module back #{bar_of(MixedBack.new)}"
class ModuleUndef; end
module Undefining; def bar = 1; undef bar; end
class UsesUndefining < Base; include Undefining; end
puts "undefined in a module #{bar_of(UsesUndefining.new)}"

class NoSize < Array; undef size; end
def size_of(o)
  o.size
rescue NoMethodError
  :undef
end
puts "host c #{size_of(NoSize.new)} #{size_of([1])}"

class Again < Base
  undef bar
  def bar = 6
end
puts "redefined #{bar_of(Again.new)}"
class Again; undef_method :bar; end
puts "undefined again #{bar_of(Again.new)}"
class Again; define_method(:bar) { 7 }; end
puts "define_method #{bar_of(Again.new)}"
class Again; remove_method :bar; end
puts "removed #{bar_of(Again.new)}"

class Supering < Inherited; def bar = super; end
puts "super #{bar_of(Supering.new)}"
class SuperMissing < Inherited
  def bar(*a) = super
  def method_missing(m, *a) = [:missing, m, a]
end
p SuperMissing.new.bar(4)

o = Base.new
class << o; undef bar; end
puts "singleton #{bar_of(o)} #{bar_of(Base.new)}"

puts "respond_to #{Inherited.new.respond_to?(:bar)} #{Inherited.method_defined?(:bar)}"
begin
  Inherited.instance_method(:bar)
rescue NameError => e
  puts "instance_method #{e.class}"
end

class Missing < Base
  undef bar
  def method_missing(m, *a) = [:missing, m]
  def respond_to_missing?(m, priv = false) = m == :bar
end
p Missing.new.bar, Missing.new.respond_to?(:bar), Missing.new.respond_to?(:zork)

class Overrides < Base
  def self.undef_method(*) = :nothing
  p undef_method(:bar)
end
puts "overridden undef_method #{bar_of(Overrides.new)}"

class ByAttr < Base
  attr_accessor :bar
  def initialize = @bar = 9
end
puts "attr #{bar_of(ByAttr.new)}"
class ByAttr; undef bar; end
puts "attr undef #{bar_of(ByAttr.new)}"

class Warm < Base; end
class WarmChild < Warm; end
w = WarmChild.new
seen = 4000.times.map do |i|
  Warm.class_eval { undef bar } if i == 3000
  bar_of(w)
end
p seen.tally

class Poly1 < Base; end
class Poly2 < Base; end
class Poly3 < Base; end
objs = [Poly1.new, Poly2.new, Poly3.new]
tally = Hash.new(0)
4000.times do |i|
  Poly2.class_eval { undef_method :bar } if i == 3000
  objs.each { |x| tally[[x.class, bar_of(x)]] += 1 }
end
p tally

class Object; def everywhere = 1; end
def everywhere_of(o)
  o.everywhere
rescue NoMethodError
  :undef
end
puts "basic object #{everywhere_of(Class.new(BasicObject).new)} #{everywhere_of(1)}"
