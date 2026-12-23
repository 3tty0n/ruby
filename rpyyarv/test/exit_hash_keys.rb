class Fault < StandardError; end

class Key
  def initialize(key) = @key = key
  def hash = $hash ? raise(Fault, "hash") : @key.hash
  def eql?(other) = false
end

def attempt
  yield
rescue Fault => e
  e.message
end

def full(like) = (1..8).to_h { |i| [Key.new(like.is_a?(String) ? i.to_s : i), i] }

def grow(like)
  small = full(like)
  $hash = true
  attempt { small[like] = 1; small.size }
ensure
  $hash = false
end

def uses(key)
  h = { Key.new(key) => 1 }
  s = Set[Key.new(key)]
  [attempt { h[key] }, attempt { h.key?(key) }, attempt { h.delete(key) },
   attempt { s.include?(key) }, attempt { h[key] = 2; h.size }]
end

p 300.times.map { [grow("zz"), grow(99)] }.uniq
KEYS = ["a key", 5, :sym, 1.5]
p 300.times.map { KEYS.map { |k| uses(k) } }.uniq

class Integer; def eql?(other) = raise(Fault, "Integer#eql?"); end
class String; def eql?(other) = raise(Fault, "String#eql?"); end
class Symbol; def eql?(other) = raise(Fault, "Symbol#eql?"); end
class Float; def eql?(other) = raise(Fault, "Float#eql?"); end
p 300.times.map { KEYS.map { |k| uses(k) } }.uniq
