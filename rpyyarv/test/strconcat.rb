# encoding: utf-8
# concatstrings: one String sized for every part, CRuby's encoding rule,
# and an incompatible encoding raises (rb_str_concat_literals).
a = "\xff".b
b = "é"
begin
  r = "#{a}#{b}"
  puts "no error #{r.size}"
rescue Encoding::CompatibilityError => e
  puts e.class
end
2.times do
  begin
    [1].each { |i| "#{a}#{i}#{b}" }
  rescue => e
    puts "in block: #{e.class}"
  end
end

x = "abc".encode("US-ASCII")
y = "dé"
[[x, y], [x, x], [y, x], [a, x], [x, a], [y, y]].each do |l, r|
  s = "#{l}#{r}"
  p [s.bytes.size, s.encoding, s.valid_encoding?, s.frozen?]
end
s = "#{y}"
p [s, s.encoding, s.frozen?, s.class, s.equal?(y)]

class MyS < String
  def to_s = self
end
m = MyS.new("q")
s = "#{m}"
p [s.class, s, s.equal?(m)]
s = "<#{m}>"
p [s.class, s]

# Fresh every time, even from frozen parts; the result is mutable.
f = "frozen".freeze
s1 = "#{f}#{f}"
s2 = "#{f}#{f}"
p [s1.equal?(s2), s1.frozen?, s1 << "!", s2]

p "a#{1}b#{nil}c#{:sym}d#{2.5}e#{[1, 2]}".then { |v| [v, v.encoding, v.frozen?] }
long = "x" * 300
s = "#{long}-#{long}"
p [s.size, s.encoding, s.start_with?("xxx-") || s[300] == "-"]
s << "tail"
p s.size

# Parts a to_s builds stay alive while the host joins them.
class Noisy
  def initialize(i) = @i = i
  def to_s
    GC.start if @i % 50 == 0
    "n#{@i}" * 3
  end
end
acc = 0
300.times do |i|
  v = "#{Noisy.new(i)}:#{Noisy.new(i + 1)}:#{i}:#{"z" * (i % 40)}"
  acc += v.size
end
p acc
