class S < String
  def upcase
    "S:" + super
  end

  def center(*args, **kw, &b)
    "[" + super + "]"
  end
end

def run(s, n)
  r = nil
  n.times { r = s.upcase }
  r
end

s = S.new("ab")
puts run(s, 3000)
GC.start
GC.compact if GC.respond_to?(:compact)
puts run(s, 3000)

class String
  alias_method :orig_upcase, :upcase
  def upcase
    "redef"
  end
end
puts run(s, 3000)

class String
  alias_method :upcase, :orig_upcase
end
puts run(s, 3000)

module P
  def upcase
    "P:" + super
  end
end
String.prepend(P)
puts run(s, 3000)

module Q
  def upcase
    "Q:" + super
  end
end
S.include(Q)
puts run(s, 3000)

t = S.new("x")
puts t.center(5, "*")
3000.times { t.center(5) }
puts t.center(5)
