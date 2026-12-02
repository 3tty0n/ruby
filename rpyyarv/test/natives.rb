# boot.native entries: subclasses, aliases, super, and redefinitions.
class Headers < Hash
  def [](k) = super(k.to_s.downcase)
  def []=(k, v)
    super(k.to_s.downcase, v)
  end
  alias_method :_get, :[]
end

class Opts < Hash
  alias_method :_get, :[]
end

class Loud < Hash
  def [](k) = "loud #{k}"
end

class Safe < String
  def initialize(s = "")
    super(s)
    @safe = true
  end
  attr_reader :safe
end

class Req
  def initialize(env)
    super()
    @env = env
  end
  attr_reader :env
end

class Blank < BasicObject
  def ==(o) = super
end

def run(n)
  out = nil
  n.times do |i|
    h = Headers.new
    h["Content-Type"] = i
    o = Opts.new
    o[:a] = i
    d = {a: 1, "b" => 2, 3 => 4}
    d.delete(:a)
    d.delete("zz")
    s = Safe.new("x#{i % 3}")
    t = String.new("y")
    e = Blank.new
    out = [h["CONTENT-TYPE"], h._get("content-type"), o._get(:a), o[:b],
           Loud.new[:q], d, d.key?("b"), d.empty?, {}.empty?,
           s, s.safe, s.class, t, t.class, Req.new(i).env,
           e == e, e == 1, nil.to_s, 1 == :a, 2 == 2, 2 == 3, 1 == nil,
           [1, [2]].dup, d.dup, "é".b.encoding, (+"lit").frozen?,
           "ok".valid_encoding?, Thread.current[:nope],
           Thread.current.equal?(Thread.main), Fiber.current.alive?]
  end
  out
end

p run(3000)

# A frozen Hash raises as CRuby does.
fz = {a: 1}.freeze
3000.times { begin; fz.delete(:a); rescue => ex; end }
p [fz, (fz.delete(:a) rescue $!.class)]

# A dup keeps ivars, so the native dup steps aside for them.
a = [1]
a.instance_variable_set(:@x, 7)
p 3000.times.map { a.dup.instance_variable_get(:@x) }.uniq

# Redefinitions win over the native, on the class and through super.
class Hash
  def delete(k) = "deleted #{k}"
end
class Integer
  def ==(o) = :redefined
end
class Symbol
  def ==(o) = :sym
end
p [{a: 1}.delete(:a), 1 == :a, Headers.new.delete(:x)]
