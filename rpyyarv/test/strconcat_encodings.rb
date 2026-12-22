ENCODINGS = [Encoding::UTF_8, Encoding::US_ASCII, Encoding::BINARY,
             Encoding::EUC_JP, Encoding::Windows_1252, Encoding::UTF_16LE]
BODIES = ["", "abc", "\xE3\x81\x82", "\xFF", "\xE3", "\x81\x82", "a\x80", "z" * 40]
SOURCES = ENCODINGS.flat_map do |e|
  BODIES.flat_map do |b|
    [false, true].map do |scanned|
      s = b.dup.force_encoding(e)
      s.valid_encoding? if scanned
      s
    end
  end
end

def two(a, b) = "#{a}#{b}"
def three(a, b, c) = "#{a}#{b}#{c}"
def around(a, b) = "#{a}-lit-#{b}"
def after(a, b) = "あ#{a}#{b}"

def describe(s)
  [s.encoding, s.b, s.valid_encoding?, s.ascii_only?, s.frozen?, s == s.b.force_encoding(s.encoding)]
end

def note(sum)
  r = begin
    describe(yield).inspect
  rescue EncodingError => e
    e.message
  end
  (sum * 31 + r.sum + r.size) % 1_000_000_007
end

p describe(two("\xE3\x81\x82".dup.force_encoding("US-ASCII").tap(&:valid_encoding?), ""))
p describe(three("\xE3\x81\x82".dup.force_encoding("US-ASCII").tap(&:valid_encoding?), "x", "y"))

SOURCES.each_with_index do |a, i|
  sum = 0
  SOURCES.each do |b|
    sum = note(sum) { two(a.dup, b.dup) }
    sum = note(sum) { around(a.dup, b.dup) }
    sum = note(sum) { after(a.dup, b.dup) }
    sum = note(sum) { a.dup << b.dup }
  end
  puts "#{i} #{sum}"
end

random = Random.new(42)
sum = 0
6000.times do
  a, b, c = Array.new(3) { SOURCES[random.rand(SOURCES.size)].dup }
  sum = note(sum) { three(a, b, c) }
end
p sum

require 'cgi/escape'

class Markup < String
end

PIECES = ["a", "&", "<", ">", "'", "\"", "\xE3\x81\x82", "\xFF", "z" * 20, "\0", "\x8E<"]
sum = 0
3000.times do |i|
  n = [0, 1, 3, 10, 169, 170, 171, 200][random.rand(8)]
  raw = "".b
  raw << PIECES[random.rand(i % 3 == 0 ? 1 : PIECES.size)].b while raw.bytesize < n
  s = raw.force_encoding(ENCODINGS[random.rand(5)])
  s = Markup.new(s) if i % 5 == 0
  s.valid_encoding? if i.even?
  s.freeze if i % 7 == 0
  got = CGI.escapeHTML(s)
  raise "aliased" if got.equal?(s)
  sum = note(sum) { got }
  sum += got.class == Markup ? 1 : 0
end
p sum
