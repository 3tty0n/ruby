def in_block(a)
  eval("[1, 2].each { |q| return q + a }")
  :after
end

def direct(a)
  eval("return a + 1")
  :after
end

def no_locals
  eval("[1, 2].each { |q| return q }")
  :after
end

def from_block
  [5].each { |z| eval("return z") }
  :after
end

def conditional(a)
  got = eval("return :early if a > 1\na += 1\na * 10")
  [got, a]
end

def ensured(log, a)
  eval("begin; a += 1; [1].each { return a }; ensure; log << :inner; end")
ensure
  log << a
end

def own_lambda(a)
  eval("l = -> { return a }; l.call + 1")
end

def late(a) = eval("proc { return a }")

def trailing(a)
  eval("return a # the end")
end

def heredoc(a)
  eval("return <<~T\n  \#{a} text\nT\n")
end

def placed(a)
  eval("a\nreturn [__FILE__, __LINE__]", nil, "placed.rb", 70)
end

def refused(source, a)
  eval(source)
  :after
rescue SyntaxError, LocalJumpError => e
  e.class
end

def nested(a)
  eval("eval('return a + 1'); :inner")
  :after
end

def raised(a)
  eval("raise ArgumentError, 'bad' if a; return 1")
rescue ArgumentError => e
  e.message
end

def defines(a)
  eval("def self.made(n) = [n].each { |q| return q + 1 }; a")
end

class Holder
  LIMIT = 7
  def self.by_class_eval
    class_eval("[1].each { return LIMIT }")
    :after
  end
  def self.direct_class_eval
    class_eval("return LIMIT")
    :after
  end
  def limit(a) = eval("return [a, LIMIT, self.class]")
  define_method(:body) { |a| eval("return a + LIMIT"); :after }
  p((eval("return 1") rescue $!.class))
end

p in_block(10), direct(10), no_locals, from_block
p conditional(1), conditional(2)
log = []
p ensured(log, 1), log
p own_lambda(3)
begin
  late(4).call
rescue LocalJumpError => e
  p e.message, e.reason, e.exit_value
end
p trailing(5), heredoc(6), placed(7)
p refused("a; return 1; next", 1), refused("a; break; return 1", 1), refused("return 1 }; -> { a", 1)
p refused("return a", 2)
p nested(8), raised(true), raised(false)
p defines(2), made(3)
p Holder.by_class_eval, Holder.direct_class_eval, Holder.new.limit(1), Holder.new.body(1)
lam = lambda { |a| eval("[a].each { |q| return q * 2 }"); :after }
p lam.call(4), lam.(5)

300.times do |i|
  puts "changed at #{i}" unless in_block(i) == i + 1 && direct(i) == i + 1 && from_block == 5 && lam.call(i) == i * 2
end

last = 4
eval("p last; [1].each { return }; p :unreached")
p :unreached
