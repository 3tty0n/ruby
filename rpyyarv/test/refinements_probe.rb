# Refinement-aware implicit sends (defined?, when, &obj) and toplevel using.
require_relative 'refinements_crubydef'
module RefA; refine(Integer) { def y_min = 0; def ===(o) = o == :magic }; end
class Matcher; end
module RefB; refine(Matcher) { def ===(o) = o == :hit; def to_proc = proc { |v| v + 1 } }; end
module U
  using SRef
  using RefA
  using RefB
  def self.run
    b = SBase.new
    r = [b.greet, b.greet(7, k: 9), b.each_two { 0 }, b.blk { |v| v + 1 }]
    r << defined?(3.y_min) << defined?(3.zz_min)
    m = Matcher.new
    r << (case :hit when m then :matched else :no end)
    r << (case :magic when 4 then :int_magic else :no end)
    r << [1, 2].map(&m)
    r << [1, 2].map(&3)

    r
  end
end
p U.run
using RefA
X = 3.y_min
private def priv = 3.y_min
class AfterTop; def v = 4.y_min; end
p X, priv, AfterTop.new.v, binding.local_variable_defined?(:x), Module.used_modules
p((begin; raise "x"; rescue RefA.class => e; :bad; rescue => e; e.message; end))
