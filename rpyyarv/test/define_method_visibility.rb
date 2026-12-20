def try
  yield
rescue NoMethodError => e
  [e.class, e.name]
end

class Base; end
module Maker
  def self.plain(o, name, &b) = o.define_method(name, &b)
  def self.literal(o) = o.define_method(:lit2) { :lit2 }
  def self.priv(o, name, private: false, &b)
    o.define_method(name, &b)
    o.send(:private, name) if private
  end
end

Base.define_method(:top) { :top }
Maker.plain(Base, :pl) { :pl }
Maker.literal(Base)
Maker.priv(Base, :pv, private: true) { :pv }
Maker.priv(Base.singleton_class, :cfg) { :cfg }
Maker.priv(Base.singleton_class, :__ns, private: true) { :ns }
class Base
  def self.reader = __ns
  def via_self = [pv, self.pv]
end
define_method(:on_main) { :main }

o = Base.new
3.times do
  p [o.top, o.pl, o.lit2, try { o.pv }, o.via_self, Base.cfg, try { Base.__ns }, Base.reader]
  p [1.on_main, on_main, Object.public_method_defined?(:on_main)]
end

class Base
  private
  define_method(:after_pragma) { :ap }
  public
  def call_ap = after_pragma
end
p try { o.after_pragma }, o.call_ap

class Other
  private
  Base.define_method(:from_other_body) { :fob }
end
p try { o.from_other_body }

class Sub < Base; end
s = Sub.new
p [s.top, s.pl, try { s.pv }, Sub.cfg, try { Sub.__ns }, Sub.reader]
Base.send(:private, :pl)
p try { o.pl }, try { s.pl }
Base.send(:public, :pl)
p o.pl
Base.send(:protected, :top)
p try { o.top }
class Base
  def peer(x) = x.top
end
p o.peer(s)
Base.define_method(:pl) { :pl2 }
p o.pl
Maker.plain(Base, :args) { |a, b = 2, *r, k: 3, &blk| [a, b, r, k, blk&.call] }
p o.args(1), o.args(1, 5, 6, k: 7)
rescue_arity = begin; o.args; rescue ArgumentError => e; e.message; end
p rescue_arity
Maker.plain(Base, :ret) { |x| return x * 2; :unreached }
p o.ret(4)
Maker.plain(Base, :slf) { self.class }
p o.slf, s.slf
1000.times { o.top rescue nil; o.pl; s.pl; Base.cfg; Base.reader }
p :done
