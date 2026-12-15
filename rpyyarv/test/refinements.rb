# Refinements run by RPyYARV itself: lexical scope, precedence, reflection.
# A file with super next to refine or using stays CRuby's
# (refinements_super.rb); the rest run here and must print what CRuby does.
require_relative 'refinements_def'

# Doubler is active only in the file that says `using Doubler`.
p 3.respond_to?(:doubled)
begin
  p 3.doubled
rescue NoMethodError
  puts 'NoMethodError'
end
require_relative 'refinements_use'
p use_doubled(3), 5.respond_to?(:doubled), Doubler.class

require_relative 'refinements_lib'

def try
  yield
rescue NoMethodError => e
  "NoMethodError #{e.name}"
rescue TypeError, ArgumentError, RuntimeError => e
  "#{e.class}: #{e.message}"
end

# A method defined before any using keeps seeing no refinement.
def early_y_min(v) = try { v.y_min }

class Layout
  def before(v) = try { v.y_min }
  using NumRef
  def after(v) = [v.x_min, v.y_min, v.y_max]
  def mixed(items) = items.map { |i| i.y_min }
  def sym(items) = [items.map(&:y_min), items.min_by(&:y_max).y_max]
  def via_send(v) = [v.send(:y_max), v.__send__(:x_min), v.public_send(:y_min)]
  def via_send_str(v) = v.send("y_max")
  def reflect(v) = [v.respond_to?(:y_min), v.method(:y_max).call,
                    Integer.instance_method(:x_min).bind_call(v)]
  def hot(n)
    s = 0
    i = 0
    while i < n
      s += i.y_max + Box.new(i).y_min
      i += 1
    end
    s
  end
  class Inner
    def inner(v) = v.y_max
  end
  BLOCKED = [1, 2].map { |i| i.x_min }
end

l = Layout.new
p l.before(3), l.after(3), l.after(2.5), l.mixed([1, Box.new(10), 2.0])
p l.sym([Box.new(5), 3, Box.new(1)])
p l.via_send(4), l.via_send_str(4), l.reflect(7)
p l.hot(300), l.hot(300)
p Layout::Inner.new.inner(6), Layout::BLOCKED
p early_y_min(3), unrefined_y_min(3), try { 3.y_min }
p 3.respond_to?(:y_min)

# Refining a core operator and an existing method: only inside the scope.
module OpRef
  refine Integer do
    def +(o) = "plus(#{self},#{o})"
    def to_s = "int!"
    def size = :sz
  end
  refine String do
    def +(o) = "#{self}&#{o}"
    def [](i) = "idx#{i}"
  end
end
module OpUser
  using OpRef
  def self.run(a, b)
    [a + b, a.to_s, "#{a}", "x" + "y", "abc"[1], a.size, [1, 2].sum,
     [a, b].map(&:to_s), a.send(:+, b)]
  end
end
p OpUser.run(1, 2), 1 + 2, 1.to_s, "x" + "y", "abc"[1], 1.size

# Refining a module: it sits at the module's place in the ancestors.
module Greet; def hi = "greet"; end
class WithGreet; include Greet; end
class OwnHi; include Greet; def hi = "own"; end
module GreetRef
  refine Greet do
    def hi = "refined-" + "greet"
    def extra = :extra
  end
  refine Enumerable do
    def total = sum + 1000
  end
end
module GreetUser
  using GreetRef
  def self.run = [WithGreet.new.hi, OwnHi.new.hi, WithGreet.new.extra,
                  [1, 2].total, (1..3).total]
end
p GreetUser.run, WithGreet.new.hi

# Later using wins; two refinements of one class stack.
module FirstRef; refine(String) { def who = :first; def only1 = 1 }; end
module SecondRef; refine(String) { def who = :second; def only2 = 2 }; end
module Stack
  using FirstRef
  using SecondRef
  def self.run = ["s".who, "s".only1, "s".only2]
end
p Stack.run

# A refinement gaining a method after the using still applies.
module Grow; refine(Symbol) { def a1 = :a1 }; end
module GrowUser
  using Grow
  def self.run = [:x.a1, (try { :x.a2 })]
end
p GrowUser.run
module Grow; refine(Symbol) { def a2 = :a2 }; end
p GrowUser.run

# Inside refine blocks: the module's refinements are active, private
# helpers, attr_reader, define_method, aliases, blocks and keywords.
class Point
  def initialize(x, y); @x = x; @y = y; end
end
module PointRef
  refine Point do
    attr_reader :x
    def y = @y
    def norm1 = x.abs + y.abs + helper
    def scaled(k = 2, by: 1) = [x * k * by, y * k * by]
    def each_coord = [yield(x), yield(y)]
    def splatted(*a, **kw) = [a, kw]
    define_method(:dm) { |z| x + z }
    alias_method :norm, :norm1
    private
    def helper = 100
  end
  refine Integer do
    def pt = Point.new(self, -self)
    def doubled_norm = pt.norm1 * 2
  end
end
module PointUser
  using PointRef
  def self.run
    pt = Point.new(3, -4)
    args = [1, 2]
    [pt.x, pt.y, pt.norm1, pt.norm, pt.scaled, pt.scaled(3, by: 10),
     pt.each_coord { |c| c * 10 }, pt.splatted(*args, k: 1), pt.dm(5),
     5.doubled_norm, try { pt.helper }, pt.respond_to?(:helper),
     pt.respond_to?(:norm1)]
  end
end
p PointUser.run, try { Point.new(1, 2).x }

# Refining a class RPyYARV defined itself, method and all.
class Mine; def val = :orig; def other = val; end
module MineRef; refine(Mine) { def val = :refined }; end
module MineUser
  using MineRef
  def self.run = [Mine.new.val, Mine.new.other]
end
p MineUser.run, Mine.new.val

# Operators with an opt_* instruction: the fast path steps aside.
class Plain; def initialize(x) = (@x = x); attr_reader :x; end
module MoreOps
  refine Integer do
    def ===(o) = true
    def ==(o) = :eq
    def <<(o) = :shl
    def !() = :bang
    def nil? = :nilp
  end
  refine Array do
    def max = :mymax
    def include?(x) = :inc
    def empty? = :emp
    def length = :len
  end
  refine String do
    def freeze = :frz
    def -@ = :uminus
  end
  refine Plain do
    def initialize(x) = (@x = x * 100)
  end
  refine Plain.singleton_class do
    def make = :made
  end
end
module MoreUser
  using MoreOps
  def self.run(a, b)
    c = case 5 when 1 then :one else :other end
    [c, a == b, a << b, !a, a.nil?, [a, b].max, [1, 2].include?(a),
     [].empty?, [a].length, "lit".freeze, -"lit", Plain.new(a).x, Plain.make]
  end
end
p MoreUser.run(1, 2)
p [1 == 2, [1, 2].max, Plain.new(1).x]

# Errors and return values.
module ErrUser
  p((using NumRef).equal?(self))
  begin; using 3; rescue TypeError => e; p e.message; end
  p((using Comparable).equal?(self))
  p Module.used_modules.include?(NumRef), 5.y_max
end
module BadRefine
  begin; refine(3) { }; rescue TypeError => e; p e.message; end
  begin; refine(String); rescue ArgumentError => e; p e.message; end
  r = refine(String) { def bad_ref = :ok }
  p r.class, r.target
end

# Toplevel using: the rest of this file, methods defined after it included.
using NumRef
def late_y_max(v) = v.y_max
p late_y_max(21), 4.y_min, [1, 2].map { _1.x_min }, early_y_min(3)
p unrefined_y_min(3)
require_relative 'refinements_super'
