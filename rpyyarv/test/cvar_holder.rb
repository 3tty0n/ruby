class CA
  @@x = 1
  @@obj = Object.new.freeze
  def self.x = @@x
  def x = @@x
  def self.set(v) = (@@x = v)
  def self.obj = @@obj
  class << self
    def sx = @@x
  end
end

class CB < CA
  def bx = @@x
end

def read_many(o, n)
  s = 0
  n.times { s += o.x }
  s
end

r = []
r << read_many(CA.new, 1000)
r << CB.new.bx
CA.set(5)
r << read_many(CA.new, 1000)
r << CB.new.bx
r << CA.sx
r << CA.obj.frozen?
p r

module CM
  @@y = :mod
end
class CC
  @@y = :cls
  def y = @@y
end
r = []
200.times { r << CC.new.y }
begin
  CC.include(CM)
  200.times { r << CC.new.y }
rescue RuntimeError => e
  r << e.class
end
p r.uniq

class OA; end
class OB < OA
  @@z = 1
  def z = @@z
end
r = []
200.times { r << OB.new.z }
class OA
  @@z = 2
end
begin
  r << OB.new.z
rescue RuntimeError => e
  r << e.message
end
p r.uniq


class UA
  @@h = {a: 1}
  def h = @@h
end
r = []
200.times { r << UA.new.h[:a] }
p r.uniq

class IE
  @@v = :ie
  def go = Object.new.instance_eval { @@v }
end
p IE.new.go

GC.start
GC.compact if GC.respond_to?(:compact)
p read_many(CA.new, 10)
