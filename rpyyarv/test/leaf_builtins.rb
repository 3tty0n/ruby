s = 0.0
z = 0
n = 0
3000.times do |i|
  f = (i - 1500) * 0.25
  s += f.abs
  z += 1 if (i % 7).zero?
  z += 1 if (f * 0.0).zero?
  n += nil.to_i
end
p [s, z, n]
p [-0.0.abs, (-0.0).abs.equal?(0.0), Float::NAN.abs.nan?, -Float::INFINITY.abs, -1.5.abs, 2.5.abs]
p [0.zero?, -0.0.zero?, 1e-300.zero?, (2**70).zero?, Float::NAN.zero?]
p [nil.to_i, -3.abs, (-2**70).abs]
class Float
  def abs = :redef_abs
end
p 1.5.abs
class Integer
  def zero? = :redef_zero
end
p 0.zero?
module NilPatch
  def to_i = :prepended
end
NilClass.prepend(NilPatch)
p nil.to_i
class Float
  remove_method :abs
end
p(-2.0.abs)
GC.compact
p((-3.25).abs)
