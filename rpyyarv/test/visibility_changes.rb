def told
  yield
rescue NoMethodError, NameError => e
  [e.class, e.message.gsub(/0x\h+/, "0x"), e.name, (e.receiver.class.to_s[/\A\w+/] rescue nil)]
end

class Shape
  def initialize(n) = @n = n
  def area = @n
  def ==(o) = o.is_a?(Shape) && area == o.area
  def larger?(o) = area > o.area
  def ask(o) = o.area
  def ask_public(o) = o.public_send(:area)
end
class Round < Shape
  def area = @n * 3
end
class Flat < Shape; end

def area_of(o) = told { o.area }
def rounds(tag, o, n = 1500)
  seen = []
  n.times { r = area_of(o); seen << r if seen.last != r }
  puts "#{tag}: #{seen.inspect}"
end

s, r, f = Shape.new(2), Round.new(2), Flat.new(5)
rounds :start, s
class Shape; private :area; end
rounds :private, s
rounds :sub_own, r
rounds :sub_inherits, f
class Shape; protected :area; end
rounds :protected, s
class Shape; def twin(o) = told { o.area }; def twin_public(o) = told { o.public_send(:area) }; end
p s.twin(f), s.twin(r), r.twin(s), s.twin_public(f), s == Shape.new(2), s.larger?(f)
class Round; protected :area; end
p s.twin(r), r.twin(s), r.twin(r), f.twin(r)
class Shape; public :area; end
rounds :public, s
rounds :still_protected, r
class Flat; private :area; end
rounds :only_flat, f
rounds :shape_open, s
class Flat; public :area; end
rounds :flat_open, f
def s.area = 40
rounds :singleton, s
s.singleton_class.send(:private, :area)
rounds :singleton_private, s
s.singleton_class.send(:remove_method, :area)
rounds :singleton_gone, s

body = proc { 77 }
class Twice; end
Twice.define_method(:same, &body)
def same_of(o) = told { o.same }
t = Twice.new
3.times { p same_of(t) }
Twice.class_eval { private; define_method(:same, &body) }
3.times { p same_of(t) }
Twice.class_eval { private; def same = 78 }
3.times { p same_of(t) }
Twice.class_eval { public; def same = 78 }
3.times { p same_of(t) }
make = -> (how) { Twice.class_eval { send(how); def again = 9; send(how, :again) } }
def again_of(o) = told { o.again }
%i[public private protected private public].each { |how| make.(how); 2.times { p [how, again_of(t)] } }

module Tools
  def helper = 1
  module_function :helper
  module_function
  def other = helper + 1
  public
  def open = 5
end
class UsesTools; include Tools; def go = [helper, other, open]; end
u = UsesTools.new
p Tools.helper, Tools.other, u.go, told { u.helper }, told { u.other }, u.open, told { Tools.open }

class Pragmas
  private
  attr_accessor :hidden
  define_method(:block_hidden) { 1 }
  protected
  attr_accessor :shared
  define_method(:block_shared) { 2 }
  def shared_too = 3
  public
  attr_accessor :open
  def initialize = (@hidden, @shared, @open = 1, 2, 3)
  def peek(o) = %i[hidden block_hidden shared block_shared shared_too open].map { |m| told { o.public_send(m) } }
  def look(o) = [told { o.hidden }, told { o.block_hidden }, o.shared, o.block_shared, o.shared_too, o.open]
  def set(o) = [told { o.hidden = 4 }, (o.shared = 5), (o.open = 6), (self.hidden = 7), (self.hidden += 1), (self.shared ||= 9)]
end
a, b = Pragmas.new, Pragmas.new
3.times { p a.look(b), a.peek(b), a.set(b) }
p told { a.hidden }, told { a.shared }, told { a.block_shared }, told { a.shared = 1 }
p Pragmas.private_instance_methods(false).sort, Pragmas.protected_instance_methods(false).sort

class OnlyMade
  private_class_method :new
  def self.made = new
  def self.made_by_name = self.new
end
3.times { p told { OnlyMade.new }.first(2), OnlyMade.made.class, OnlyMade.made_by_name.class, OnlyMade.send(:new).class }

class SelfOps
  def go = [self + 1, self[2], self == 3, -self, self < 4, self << 5, self.size, self.length, self.empty?, self.succ, self =~ 6, self != 3, "#{self}"]
  def out(o) = [told { o + 1 }, told { o[2] }, told { o == 3 }, told { -o }, told { o < 4 }, told { o << 5 }, told { o.size }, told { o.length }, told { o.empty? }, told { o.succ }, told { o =~ 6 }]
  def store = (self[1] = 2)
  private
  def +(o) = [:+, o]
  def [](o) = [:[], o]
  def []=(a, b); @set = [a, b]; end
  def ==(o) = [:==, o]
  def -@ = :-@
  def <(o) = [:<, o]
  def <<(o) = [:<<, o]
  def size = :size
  def length = :length
  def empty? = :empty
  def succ = :succ
  def =~(o) = [:=~, o]
  def to_s = "private text"
end
3.times { p SelfOps.new.go, SelfOps.new.out(SelfOps.new), SelfOps.new.store }

class Many
  def initialize(k) = @k = k
  40.times { |i| const_set(:"C#{i}", Class.new(self) { def job = @k; private(:job) if i % 7 == 3; protected(:job) if i % 7 == 5 }) }
end
many = (0...40).map { |i| Many.const_get(:"C#{i}").new(i) }
def job_of(o) = o.job
hosts = many.map { |m| c = Class.new(Array); c.send(:private, :size) if m.class.private_method_defined?(:job); c.new(3) }
def size_of(o) = o.size
3.times do
  p many.map { |m| told { job_of(m) }.then { |x| x.is_a?(Array) ? x[1][/\w+/] : x } }
  p hosts.map { |h| told { size_of(h) }.then { |x| x.is_a?(Array) ? x[1][/\w+/] : x } }
end

class Proxy
  def method_missing(name, *args, **kw, &blk) = [name, args, kw, blk&.call]
  def respond_to_missing?(*) = true
end
def ask_proxy(o) = [o.format("a", 1), o.print, o.select { 3 }, o.open("x", mode: 1), o.test(*[1, 2]), o.puts(*[1], k: 2), o.p, o.system, o.initialize]
4.times { p ask_proxy(Proxy.new) }

class Falls
  def method_missing(name, *args) = name == :known ? :known : super
  def respond_to_missing?(*) = false
  def outer = told { hidden_not }
  private def hidden = 1
  protected def shielded = 2
end
fl = Falls.new
3.times { p told { fl.hidden }, told { fl.unknown_one }, told { fl.shielded }, told { fl.unknown_two(1) }, fl.known, told { fl.puts(1) } }

class Quiet < BasicObject
  def method_missing(name, *) = [:quiet, name]
end
p Quiet.new.puts(1), Quiet.new.initialize, Quiet.new.inspect

hid = [Shape.new(1), Flat.new(2)]
p hid.map(&:area)
class Shape; private :area; end
p told { hid.map(&:area) }, told { hid.each(&:area) }
class Shape; protected :area; def sum(l) = l.map(&:area); end
p told { hid.map(&:area) }, told { Shape.new(1).sum(hid) }
class Shape; public :area; end
p hid.map(&:area)

class Breaks
  def go(o) = o.hidden(1) { break :out }
  def go_missing(o) = o.hidden(1) { break :out }
  private def hidden(_) = yield
end
class Takes
  def method_missing(_, *) = yield
  def respond_to_missing?(*) = true
  private def hidden(_) = 1
end
p told { Breaks.new.go(Breaks.new) }, Breaks.new.go_missing(Takes.new)

class Equal
  attr_reader :v
  def initialize(v) = @v = v
  private def ==(o) = o.is_a?(Equal) && v == o.v
  private def ===(o) = o == v
end
class EqualText < String
  private :==, :[], :length, :empty?, :<<
end
three = Equal.new(3)
list = [Equal.new(1), three]
seen = Equal.new(3)
60.times { list.include?(seen); [1, 3].any?(three) }
p list.include?(seen), list.count(seen), list.index(seen), [1, 3].any?(three), [3].all?(three), [1].none?(three)
p told { seen == three }, told { three === 3 }, seen != three
text = EqualText.new("ab")
p told { text == "ab" }, told { text[0] }, told { text.length }, told { text.empty? }, told { text << "c" }, [text].include?("ab"), "ab" == text

def core_ops(i, s, a) = [told { i + 1 }, told { i.succ }, told { i < 3 }, told { s.length }, told { a[0] }, told { a.empty? }, told { nil.nil? }]
40.times { core_ops(1, "ab", [7]) }
Integer.send(:private, :+, :succ, :<)
String.send(:private, :length)
Array.send(:private, :[], :empty?)
class NilClass; private :nil?; end
hidden = [core_ops(1, "ab", [7]), core_ops(1, "ab", [7])]
Integer.send(:public, :+, :succ, :<)
String.send(:public, :length)
Array.send(:public, :[], :empty?)
class NilClass; public :nil?; end
p hidden, core_ops(1, "ab", [7])
