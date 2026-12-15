# A send to a C method from a hot site enters the cached method entry
# (dispatch.send_target -> rb_rpyyarv_call_entry) without a lookup. Every
# change below lands after the site is warm; each call must see the method
# that is live at that moment, with CRuby's visibility, keywords, non-local
# exits and frames.
N = 3000

def hot(n = N)
  r = nil
  n.times { |i| r = yield(i) }
  r
end

def show(label, v)
  puts "#{label}: #{v.inspect}"
end

def try
  yield
rescue NoMethodError => e
  "#{e.class}: #{e.message}"
end

# Redefinition of the C method, by RPyYARV's def and by the host itself.
class Leaf < String; end
s = Leaf.new("aBc")
show :warm, hot { s.swapcase }
class Leaf
  def swapcase = "redef-rpy"
end
show :redef_rpy, hot { s.swapcase }
class Leaf
  remove_method :swapcase
end
show :removed, hot { s.swapcase }
# alias_method run by CRuby itself (bind_call is a C method), not RPyYARV.
Module.instance_method(:alias_method).bind_call(Leaf, :swapcase, :upcase)
show :redef_host, hot { s.swapcase }
show :leaf_center, hot { |i| s.center(5 + (i & 1), "*") }

a = [1, 2, 3]
show :rotate, hot { a.rotate }
class Array
  alias_method :rotate_orig, :rotate
  def rotate(n = 1) = [:mine, n]
end
show :rotate_redef, hot { a.rotate }
class Array
  alias_method :rotate, :rotate_orig
end
show :rotate_back, hot { a.rotate }

# CRuby's own ISeq methods (<internal:numeric>) take the same path.
show :iseq_warm, hot { |i| (i & 1).zero? }
class Integer
  alias_method :zero_orig?, :zero?
  def zero? = :redef
end
show :iseq_redef, hot { |i| (i & 1).zero? }
class Integer
  alias_method :zero?, :zero_orig?
end
show :iseq_back, hot { |i| (i & 1).zero? }

# Singleton methods on the receiver, after warm-up.
t = "xyz"
show :plain, hot { t.swapcase }
def t.swapcase = "singleton-rpy"
show :singleton, hot { t.swapcase }
u = "uvw"
show :plain2, hot { u.succ }
Module.instance_method(:alias_method).bind_call(u.singleton_class, :succ, :upcase)
show :singleton_host, hot { u.succ }

# prepend and include after warm-up.
class MyArr < Array; end
m = MyArr[3, 1, 2]
show :sort_warm, hot { m.sort }
module Pre
  def sort = [:pre] + super
end
MyArr.prepend(Pre)
show :sort_prepended, hot { m.sort }
module Inc
  def reverse = [:inc]
end
show :reverse_warm, hot { m.reverse }
MyArr.include(Inc)
show :reverse_included, hot { m.reverse }
module Inc2
  def compact = [:inc2]
end
class Sub2 < MyArr; end
s2 = Sub2[1, nil]
show :compact_warm, hot { s2.compact }
Sub2.include(Inc2)
show :compact_included, hot { s2.compact }

# A module extended into one object: its C methods reach the object only.
e1 = Object.new
def e1.<=>(other) = 0
show :before_extend, hot { try { e1.between?(1, 2) }[/undefined method '[^']+'/] }
e1.extend(Comparable)
show :extended_cfunc, hot { e1.between?(1, 2) }

# Visibility. An explicit receiver calling a private C method, directly or
# by public_send with a literal name, is not checked here: RPyYARV's generic
# send allows it where CRuby raises, and the direct entry keeps that
# (host_callee.org, Visibility).
o = Object.new
show :fcall_ok, hot { o.send(:frozen?) }
show :private_send, hot { o.send(:format, "%d", 7) }
v = "vis"
show :vis_warm, hot { try { v.swapcase } }
String.send(:private, :swapcase)
show :vis_fcall, hot { v.instance_eval { swapcase } }
String.send(:public, :swapcase)
show :vis_public, hot { try { v.swapcase } }

# method_missing, before and after the C method goes away.
class Ghost < Array
  def method_missing(name, *args) = [:mm, name, args.size]
  def respond_to_missing?(*) = true
end
g = Ghost[1, 2]
show :ghost_cfunc, hot { g.rotate }
show :ghost_missing, hot { g.nosuch(1, 2) }
class Ghost
  undef_method :rotate
end
show :ghost_undef, hot { g.rotate }

# Exceptions from the C method, rescued by the caller.
def rescued
  [1].fetch(5)
rescue IndexError => e
  e.class.name
end
show :rescue_fetch, hot { rescued }
show :rescue_integer, hot { begin; Integer("z#{_1 & 3}"); rescue ArgumentError => e; e.message; end }
show :rescue_coerce, hot { begin; 1.fdiv(:x); rescue TypeError => e; e.class; end }
show :rescue_frozen, hot { begin; "a".freeze.concat("b"); rescue FrozenError => e; e.class; end }

# throw through a C method: Kernel#throw itself, and a C method whose
# callback throws.
show :throw_direct, hot { |i| catch(:t) { throw :t, i & 7; :not } }
class Thrower
  def ==(other) = throw(:found, other)
end
th = [Thrower.new]
show :throw_through, hot { |i| catch(:found) { th.include?(i); :not } }

# C methods that call back into Ruby without a block.
class Cmp
  include Comparable
  attr_reader :v
  def initialize(v) = @v = v
  def <=>(other) = v <=> other.v
  def inspect = "Cmp(#{v})"
end
cs = [Cmp.new(3), Cmp.new(1), Cmp.new(2)]
show :callback_sort, hot { cs.sort }
show :callback_max, hot { cs.max }
show :callback_clamp, hot { Cmp.new(9).clamp(cs[1], cs[0]) }
class HashKey
  def initialize(k) = @k = k
  def hash = @k.hash
  def eql?(o) = o.is_a?(HashKey) && true
end
hk = [HashKey.new(1), HashKey.new(1)]
show :callback_uniq, hot { hk.uniq.size }
class Raiser
  def to_s = raise(ArgumentError, "from to_s")
end
show :callback_raise, hot { begin; [Raiser.new].join(","); rescue ArgumentError => e; e.message; end }

# Keyword arguments to C methods.
show :kw_integer, hot { |i| Integer("z#{i & 1}", exception: false) }
show :kw_round, hot { 2.5.round(half: :even) }
show :kw_round_up, hot { 2.5.round(half: :up) }
show :kw_empty, hot { [3, 1].max(**{}) }
h = { half: :down }
show :kw_splat, hot { 2.5.round(**h) }
show :kw_bad, hot { begin; 2.5.round(nope: 1); rescue ArgumentError => e; e.message; end }
show :kw_to_hash_arg, hot { [[1, 2]].to_h }
show :kw_many, hot { "a-b".encode("UTF-8", invalid: :replace, undef: :replace, replace: "?") }

# Arity errors raised by the host for a fixed-arity C method.
show :arity, hot { begin; 1.gcd; rescue ArgumentError => e; e.message; end }
show :many_args, hot { [0].values_at(0, 0, 0, 0, 0) }
show :insert, hot { [1, 2].insert(1, :a, :b, :c, :d) }

# Backtraces and the frame the C method runs in.
def bt
  Integer("bad")
rescue ArgumentError => e
  [e.message, e.backtrace_locations.first.label]
end
show :backtrace, hot { bt }
def where_c = caller_locations(0, 1).first.label
show :method_name, hot { __method__ }

# TracePoint :c_call sees the direct call as a C call.
calls = []
tp = TracePoint.new(:c_call) { |x| calls << x.method_id if x.method_id == :swapcase }
str = "TrAcE"
tp.enable { 10.times { str.swapcase } }
show :tracepoint, calls.size
show :after_trace, hot { str.swapcase }

# GC and compaction while entries are cached, with classes coming and going.
def churn(round)
  k = Class.new(Array)
  x = k[round, 2, 1]
  y = "s#{round}".dup
  y.extend(Comparable)
  z = Object.new
  def z.<=>(other) = 0
  z.extend(Comparable)
  hot(200) do
    x.sort.first + x.rotate.size + y.size + y.swapcase.size +
      (z.between?(1, 2) ? 1 : 0)
  end
end
total = 0
40.times do |r|
  total += churn(r)
  GC.start if r % 10 == 0
  GC.compact if r % 10 == 5 && GC.respond_to?(:compact)
end
show :churn, total
show :post_gc, hot { s.swapcase + a.rotate.size.to_s + m.sort.size.to_s }
