require "erb"

def try
  yield
rescue NameError, ArgumentError => e
  e.class
end

module Ground; def m(s) = "[#{s}]"; end
module Outer
  def m(s) = "<" + super + ">"
  def two(s) = "2" + super(s)
end
module Hidden; include Outer; private :m; end
module Guarded; include Outer; protected :m; end
module Opened; include Hidden; public :m; end
module Again; include Hidden; private :m; end

def variant(*mods, &body)
  klass = Class.new { include Ground }
  mods.each { |mod| klass.include(mod) }
  klass.class_eval(&body) if body
  klass.class_eval do
    def call_m(s) = m(s)
    def ask_m(o, s) = o.m(s)
  end
  klass
end

def survey(klass)
  o = klass.new
  p [o.call_m(1), o.send(:m, 2), o.method(:m).call(3), klass.instance_method(:m).bind_call(o, 4),
     [5].map(&o.method(:m)), o.instance_eval { m(6) }, o.respond_to?(:m), o.respond_to?(:m, true),
     klass.instance_method(:m).super_method&.bind_call(o, 7)]
  p [klass.new.ask_m(o, 8), o.public_send(:m, 9)] if o.respond_to?(:m)
end

survey(variant(Outer))
survey(variant(Hidden))
survey(variant(Guarded))
survey(variant(Opened))
survey(variant(Again))
survey(variant(Hidden) { public :m })
survey(variant(Outer) { private :m })
survey(Class.new(variant(Outer) { private :m }) { public :m })
survey(Class.new(variant(Hidden)) { def m(s) = "sub" + super })
survey(Class.new(Class.new(variant(Hidden)) { public :m }) { def m(s) = "sub" + super })

guarded = variant(Guarded)
p guarded.new.ask_m(guarded.new, 1), try { guarded.new.m(1) }

module Unwrapping
  def m(s) = "u" + super(s)
  alias unwrapped m
  def m(s) = "<" + unwrapped(s) + ">"
  alias h m
end
module Sealed; include Unwrapping; private :unwrapped, :m, :h; end
module Holder; include Ground; prepend Sealed; end
sealed = Class.new { include Holder; def call_m(s) = m(s); def call_h(s) = h(s); def call_u(s) = unwrapped(s) }
o = sealed.new
3000.times { o.call_m(1); o.call_h(1); o.call_u(1) }
p o.call_m(1), o.call_h(1), o.call_u(1), o.respond_to?(:m), o.method(:h).call(2)

module Blocky; define_method(:m) { |s| "b" + super(s) }; end
module SealedBlocky; include Blocky; private :m; end
survey(variant(SealedBlocky))

class Holding
  attr_accessor :field
  def initialize = @field = 5
end
class Closing < Holding
  private :field
  protected :field=
  def read = field
  def write(o, v) = o.field = v
end
class Reopening < Closing
  public :field, :field=
  def field = [super]
  def field=(v)
    super(v * 2)
  end
end
closing = Closing.new
closing.write(Closing.new, 3)
p closing.read, closing.send(:field), closing.respond_to?(:field)
reopening = Reopening.new
reopening.field = 21
p reopening.field, reopening.read

module EscapeOuter
  def html_escape(s) = "<" + super(s.to_s) + ">"
  alias h html_escape
end
module EscapeHidden; include EscapeOuter; private :html_escape, :h; end
module Escaping; include ERB::Util; prepend EscapeHidden; singleton_class.prepend EscapeOuter; end
module Escaping; def self.html_escape(s) = ERB::Util.html_escape(s); end
class View; include Escaping; def a(x) = html_escape(x); def b(x) = h(x); def c(x) = Escaping.html_escape(x); end
view = View.new
3000.times { view.a("<"); view.b("<") }
p view.a("a<b"), view.b("a<b"), view.c("a<b"), ["a<b"].map(&view.method(:html_escape))

class Text < String
  private :size
  protected :upcase
  def count_it = size
  def loud(o) = o.upcase
end
class Longer < Text
  public :size
  def size = [super]
end
p Text.new("abc").count_it, Text.new("abc").loud(Text.new("de")), Longer.new("abc").size

require_relative "reexports_refined"
plain = Class.new { include Ground }
p Uses.direct(plain.new), Uses.field(Holding.new), plain.new.m(1), Holding.new.field
survey(variant(Outer))
survey(variant(Hidden))
p closing.read, reopening.field

single = variant(Hidden).new
single.singleton_class.prepend(Module.new { def m(s) = "p" + super })
p single.call_m(1), single.m(2)
single.singleton_class.send(:private, :m)
p single.call_m(1), single.respond_to?(:m)
def single.m(s) = "s" + super
p single.call_m(1)

class Comparing
  include Comparable
  attr_reader :v
  def initialize(v) = @v = v
  def <=>(o) = v <=> o.v
end
class Quiet < Comparing; private :<=>; end
module Reverse; def <=>(o) = -super; end
module QuietReverse; include Reverse; private :<=>; end
class Backward < Comparing; include QuietReverse; def <=>(o) = super; end
p [Quiet.new(2), Quiet.new(1)].min.v, [Backward.new(2), Backward.new(1)].min.v, Quiet.new(1) < Quiet.new(2)

moving = variant(Hidden)
walker = moving.new
3000.times { walker.call_m(1) }
p walker.call_m(1)
module Outer; def m(s) = "{" + super + "}"; end
p walker.call_m(1)
module Hidden; def m(s) = "own" + super; end
p walker.call_m(1), walker.respond_to?(:m)
module Hidden; remove_method :m; end
p walker.call_m(1), walker.respond_to?(:m)
module Ground; undef m; end
p try { walker.call_m(1) }

class Nowhere; def gone(x) = super; end
class NowhereHidden < Nowhere; private :gone; def call_gone = gone(1); end
begin
  NowhereHidden.new.call_gone
rescue NoMethodError => e
  puts e.message.sub(/0x\h+/, "")
end

class Naming
  def m = [:naming_m]
  def h = [:naming_h]
end
class Renaming < Naming
  define_method(:h) { [:block, *super()] }
  alias m h
  alias_method :k, :h
  private :k
  def call_k = k
end
class Renamed < Renaming; public :k; end
p Renaming.new.m, Renaming.new.h, Renaming.new.call_k, Renamed.new.k

class Innermost < Naming; protected :h; end
class Outermost < Innermost
  public :h
  alias taken h
  alias_method :copied, :h
end
p Outermost.new.respond_to?(:h), Outermost.new.respond_to?(:taken), Outermost.new.respond_to?(:copied)

class Counting < Naming
  define_method(:h) { [:counted, *super()] }
end
class Recounting < Counting; alias n h; end
p Recounting.new.n, Recounting.new.method(:n).call, Recounting.instance_method(:n).bind_call(Recounting.new)

class Relaid
  2.times do |i|
    define_method(:h) { i }
    alias m h if i == 0
  end
end
p Relaid.new.m, Relaid.new.h, Relaid.new.method(:m).call, Relaid.new.method(:h).call
