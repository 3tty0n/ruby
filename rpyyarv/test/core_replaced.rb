def try
  yield
rescue NoMethodError
  :undef
end

p 1.5.respond_to?(:succ), try { 1.5.succ }
class Integer; def succ = 77; end
p try { 1.succ }
class Integer; undef succ; end
p try { 1.succ }
class Integer; def succ = self + 1; end

def mod(a, b) = a % b
r = nil
3000.times { r = mod(7, 4) }
p r
Integer.send(:undef_method, :%)
p try { mod(7, 4) }
Integer.send(:alias_method, :*, :/)
p try { 6 * 3 }
Integer.class_eval { undef_method :> }
p try { 3 > 2 }

String.send(:undef_method, :[])
p try { "abc"[1] }
String.send(:alias_method, :size, :hash)
p "abc".size == "abc".hash
Array.send(:define_method, :length, Array.instance_method(:hash))
p [1].length == [1].hash
NilClass.send(:undef_method, :nil?)
p try { nil.nil? }

class NoEq < String; undef ==; end
p try { NoEq.new("a") == "a" }

Pair = Struct.new(:a, :b)
pair = Pair.new(1, 2)
def first_of(x) = x.a
def set_first(x, v) = x.a = v
3000.times { first_of(pair); set_first(pair, 3) }
p first_of(pair)
Pair.send(:undef_method, :a)
Pair.send(:undef_method, :a=)
p try { first_of(pair) }, try { set_first(pair, 4) }, pair[0], pair.b
Pair.send(:define_method, :a, Object.instance_method(:class))
p first_of(pair)
