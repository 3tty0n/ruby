def word(i) = "word-#{i}-" + "w" * 40
def deep(n) = n == 0 ? 0 : deep(n - 1) + 1

class Picker
  def get0(a, b, c, z) = @é0 ? 0 : b
  def get1(a, b, c, z) = @é1 ? 0 : c
  def has0(a, b, c, z) = defined?(@ü0) ? 0 : b
  def has1(a, b, c, z) = defined?(@ü1) ? 0 : c
  def has2(a, b, c, z) = defined?(@ü2) ? 0 : a
end

PICKS = [:get0, :get1, :has0, :has1, :has2]

def pick(pk, i, q)
  case i
  when 0 then pk.get0(q.pop, q.pop, q.pop, deep(100))
  when 1 then pk.get1(q.pop, q.pop, q.pop, deep(100))
  when 2 then pk.has0(q.pop, q.pop, q.pop, deep(100))
  when 3 then pk.has1(q.pop, q.pop, q.pop, deep(100))
  else pk.has2(q.pop, q.pop, q.pop, deep(100))
  end
end

pk = Picker.new
words = PICKS.map { |m| Array.new(3) { |i| word("#{m}-#{i}") } }
deep(200)
GC.stress = true
kept = Array.new(PICKS.size) { |i| pick(pk, i, words[i]) }
GC.stress = false
Array.new(2000) { "x" * 48 }
p kept

class Named
  attr_accessor :café
  def initialize = @é = 5
  def é = @é
  def kw(ñ:) = ñ
end
n = Named.new
n.café = 3
p n.instance_variables, n.instance_variable_get(:@é), n.instance_variable_get(:@café)
p n.é, n.café, n.kw(ñ: 7), :é, %i[é ü], Named.instance_methods(false).sort
n.instance_variable_set(:@é, 6)
p n.é, n.method(:kw).parameters
p :"", :"a\0b", :a, [self].map(&:"") rescue p $!.class
self.class.send(:define_method, :"a\0b") { 2 }
def a = 1
def keywords(**k) = k
p a, send(:"a\0b"), keywords("": 1, "a\0b": 2)
