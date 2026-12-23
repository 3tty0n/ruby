def with_x
  x = 10
  [eval("x"), eval("x + 1"), (eval("x = 5"); x), eval("defined?(x)")]
end

p with_x
y = 3
p eval("y")
p eval("y = 4; y"), y
[1].each { |i| z = 2; p eval("i + z + y") }

class K
  LIMIT = 3
  def go(n)
    s = +""
    5.times { |i| eval("s << (i + n + LIMIT + @o.to_i).to_s; n += 1") }
    [s, n]
  end
  def line(a) = eval("[a, __FILE__, __LINE__]", nil, "f.rb", 40)
  def deff(a) = eval("a; def made; :made; end")
  def blk(a) = eval("[1,2].map { |q| q + a }")
  def me(a) = eval("[a, self.class, __method__]")
end
k = K.new
p k.go(1), k.line(2)
p k.deff(1), k.made, k.blk(10), k.me(5)
200.times { k.go(2); k.blk(1) }
p k.go(2)

word = "\u00e9"
["'\u00e9' + word", "'\u00e9word'", "word.length", "'plain word'"].each do |text|
  result = eval(text)
  p result, result.encoding if result.respond_to?(:encoding)
  latin = eval(text.encode("ISO-8859-1")) rescue $!.class
  p(latin.respond_to?(:encoding) ? latin.encoding : latin)
end
Lettered = Class.new
Lettered.class_eval("def letter = '\u00e9'")
p Lettered.new.letter, Lettered.new.letter.length, Lettered.new.letter.encoding
