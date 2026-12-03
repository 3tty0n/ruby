class Base
  def initialize(v) = @v = v
  def val = @v
  def tag = "base"
  def twice = val * 2
  def run(b) = yield(b)
  def hidden = "hidden"
  private :hidden
  def method_missing(name, *) = name == :ghost ? "mm:#{self.class}" : super
  def respond_to_missing?(name, priv = false) = name == :ghost || super
end

KLASSES = (1..16).map { |i| Class.new(Base) { define_method(:id) { i } } }
OBJS = KLASSES.each_with_index.map { |k, i| k.new(i) }

def tags(objs)
  objs.map { |o| o.tag rescue "priv" }.join(",")
end

def sum(objs)
  s = 0
  objs.each { |o| s += o.twice + o.val }
  s
end

def ghosts(objs)
  objs.map { |o| o.ghost }.uniq.size
end

def hiddens(objs)
  objs.count do |o|
    o.hidden
  rescue NoMethodError
    true
  end
end

def breaks(objs)
  objs.map { |o| o.run(o.val) { |x| break x + 100 if x.odd?; x } }.sum
end

def round
  [tags(OBJS), sum(OBJS), ghosts(OBJS), hiddens(OBJS), breaks(OBJS)]
end

r = nil
2000.times { r = round }
p r
puts tags(OBJS)

KLASSES[5].class_eval { def tag = "five" }
2000.times { r = round }
p r
puts tags(OBJS)

def (OBJS[3]).tag = "single"
2000.times { r = round }
p r
puts tags(OBJS)

class Base
  def tag = "rebased"
  def val = @v + 1
end
2000.times { r = round }
p r
puts tags(OBJS)

KLASSES[7].send(:private, :tag)
p(OBJS.map { |o| (o.tag rescue "priv") }.uniq)
2000.times { r = round }
p r

module Inc; def tag = "inc"; end
KLASSES[2].include(Inc)
2000.times { r = round }
p r
module Pre; def tag = "pre:" + super; end
Base.prepend(Pre)
2000.times { r = round }
p r
OBJS[9].extend(Module.new { def tag = "ext" })
2000.times { r = round }
p r
KLASSES[5].send(:remove_method, :tag)
2000.times { r = round }
p r

class Base
  attr_accessor :acc
  define_method(:dm) { @v * 3 }
end
def accs(objs)
  objs.each { |o| o.acc = o.val }
  objs.sum { |o| o.acc + o.dm }
end
s = nil
2000.times { s = accs(OBJS) }
p s
KLASSES[4].class_eval { def acc = 1000 }
2000.times { s = accs(OBJS) }
p s
