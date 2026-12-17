def hot(n = 3000)
  r = nil
  n.times { |i| r = yield(i) }
  r
end

out = []

out << hot { |i| [i, 2, 3].first + [4, i].last }
out << hot { |i| i.itself }
out << hot { |i| -1.5.abs + (-i).negative?.to_s.size }
out << hot { |i| "ab".to_sym.to_s + :cd.to_sym.to_s + "z".ord.to_s }
out << hot { |i| [1, 2, 3, 4, 5].slice(1, 2).size + [1, 2].slice(-1, 1).first }
out << hot { |i| [i.to_i, 3.7.to_i, 9.to_int] }
out << hot { |i| [1, 2, 3].size + "abc".length + [i].empty?.to_s.size }
out << hot { |i| [i == 3, i.equal?(i), 1 <=> i, "x" === "x", Integer === i] }

class Array
  def first = :redefined_first
  def slice(a, b) = :redefined_slice
  def size = :redefined_size
end
out << hot { |i| [[i].first, [1, 2, 3].slice(0, 1), [1].size] }

class Integer
  def itself = :redefined_itself
  def negative? = :redefined_negative
  def ==(o) = :redefined_eq
end
out << hot { |i| [i.itself, i.negative?, i == 1] }

class Float
  def abs = :redefined_abs
end
out << hot { |i| 2.5.abs }

class String
  def ord = :redefined_ord
  def to_sym = :redefined_to_sym
  prepend(Module.new { def length = :prepended_length })
end
out << hot { |i| ["a".ord, "b".to_sym, "abc".length] }

module Sized
  def size = :included_size
end
class Hash
  include Sized
end
out << hot { |i| {a: 1}.size }

s = "single"
def s.length = :singleton_length
out << hot { |i| [s.length, "other".length] }

module Refined
  refine Symbol do
    def to_sym = :refined_to_sym
  end
end
using Refined
out << hot { |i| :a.to_sym }

class Point
  include Comparable
  attr_reader :v
  def initialize(v) = @v = v
  def <=>(o) = v <=> o.v
end
a, b = Point.new(1), Point.new(2)
out << hot { |i| [a < b, a > b, a <= b, b >= a] }
class Point
  def <(o) = :redefined_lt
end
out << hot { |i| [a < b, a > b] }

class Base0; end
klasses = (0...40).map { |k| Class.new(Base0) { define_method(:tag) { k } } }
objs = klasses.map(&:new)
out << hot(4000) { |i| objs[i % 40].respond_to?(:zap) }
class Base0
  def respond_to_missing?(m, priv = false) = m == :zap
end
out << hot(4000) { |i| objs[i % 40].respond_to?(:zap) }
out << hot(4000) { |i| objs[i % 3].respond_to?(:zap) }
klasses[1].class_eval { def respond_to_missing?(m, priv = false) = false }
out << hot(4000) { |i| [objs[i % 3].respond_to?(:zap), objs[1].respond_to?(:zap)] }
klasses[2].class_eval { def zap = 1; private :zap }
out << hot(4000) { |i| [objs[2].respond_to?(:zap), objs[2].respond_to?(:zap, true)] }

class Base0
  def respond_to?(m, priv = false) = :own_respond_to
end
out << hot(4000) { |i| objs[i % 40].respond_to?(:zap) }

class Dyn0; end
dyns = (0...3).map { |k| Class.new(Dyn0) }.map(&:new)
out << hot(4000) { |i| dyns[i % 3].respond_to?(:dz) }
Dyn0.define_method(:respond_to_missing?) { |m, priv = false| m == :dz }
out << hot(4000) { |i| [dyns[i % 3].respond_to?(:dz), dyns[0].respond_to?(:other)] }
Dyn0.class_eval { def never(m, priv = false) = m == :other; alias_method :respond_to_missing?, :never }
out << hot(4000) { |i| [dyns[i % 3].respond_to?(:dz), dyns[1].respond_to?(:other)] }
Dyn0.remove_method(:respond_to_missing?)
out << hot(4000) { |i| dyns[i % 3].respond_to?(:dz) }

GC.compact if GC.respond_to?(:compact)
out << hot { |i| [[i].last, "q".ord, :w.to_sym, objs[0].respond_to?(:zap)] }

p out
