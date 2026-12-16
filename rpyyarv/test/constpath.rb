TOPLEVEL_ONLY = 1

class Q; end
module R; end

begin
  Q::TOPLEVEL_ONLY
rescue NameError => e
  puts e.class
end
begin
  R::TOPLEVEL_ONLY
rescue NameError => e
  puts e.class
end

puts ::TOPLEVEL_ONLY
puts Object::TOPLEVEL_ONLY

class S
  INSIDE = 2
  def self.read = INSIDE
end
puts S::INSIDE
puts S.read

class T < S; end
puts T::INSIDE

module U
  IN_U = 3
end
class V; include U; end
puts V::IN_U

class W
  HIDDEN = 4
  def self.read = HIDDEN
end
puts W.read

begin
  eval("1::Foo")
rescue TypeError => e
  puts e.class
end

module X
  module Y
    Z = 5
  end
end
puts X::Y::Z
puts ::X::Y::Z

class N
  def self.const_missing(name) = "missing #{name}"
end
puts N::NOPE

p defined?(Q::TOPLEVEL_ONLY)
p defined?(R::TOPLEVEL_ONLY)
p defined?(::TOPLEVEL_ONLY)
p defined?(Object::TOPLEVEL_ONLY)
p defined?(S::INSIDE)
p defined?(T::INSIDE)
p defined?(V::IN_U)
p defined?(X::Y::Z)
p defined?(X::Y::NOPE)
