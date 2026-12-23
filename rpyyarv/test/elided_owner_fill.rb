class Picker
  def same(s, t, u) = s == t ? 0 : u
  def differ(s, t, u) = s != t ? u : 0
  def absent(s, u) = s.nil? ? 0 : u
  def wrapped(s, u) = !s ? 0 : u
  def below(a, b, u) = a < b ? u : 0
end

def word(i) = "word-#{i}-" + "w" * 40

def deep(n, &b) = n == 0 ? b.call : deep(n - 1, &b)

def check(got, i)
  raise "#{i}: #{got.inspect}" unless got == word(i)
end

pk = Picker.new
50.times do |i|
  o = Object.new
  pk.same(o, 1, word(i)); pk.differ(o, 1, word(i)); pk.absent(o, word(i)); pk.wrapped(o, word(i)); pk.below(1, 2, word(i))
end

GC.auto_compact = true
GC.stress = true
kept = Array.new(24) do |i|
  a = Class.new.new
  b = Class.new.new
  c = Class.new.new
  Integer.include(Module.new)
  [pk.same(a, 1, word(i)), pk.differ(b, 1, word(i)), pk.absent(c, word(i)), pk.wrapped(a, word(i)), pk.below(1, 2, word(i))]
end
GC.stress = false
kept.each_with_index { |row, i| row.each { |got| check(got, i) } }
p kept.size
