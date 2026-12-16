# Array#sum with a block (the prelude's): Kahan-Babuska over Floats, and
# infinities and NaN as CRuby's C sum treats them.
inf = Float::INFINITY
nan = Float::NAN
cases = [
  [1.0, 2.0, 3.0],
  [0.1] * 10,
  [1, 2.5, 3r, 4],
  [1e100, 1.0, -1e100],
  [inf, 1.0],
  [1.0, inf],
  [-inf, 1.0],
  [inf, -inf],
  [-inf, inf, 1.0],
  [inf, inf],
  [-inf, -inf],
  [nan, 1.0],
  [1.0, nan, inf],
  [inf, nan],
  [-0.0, -0.0],
  [-0.0, 0.0],
  [0.0, -0.0],
  [1e-310, 1e-310],
  [1.7976931348623157e308, 1.7976931348623157e308],
  [3, 0.5, "x"],
]
cases.each do |c|
  begin
    r = c.sum { |e| e }
    p [r, r.class, r.equal?(-0.0) ? :negzero : (r.is_a?(Float) && r.zero? ? 1.0 / r : nil)]
  rescue => e
    p [e.class]
  end
end
# The block runs once per element, in order.
seen = []
p([1.5, 2, 3.25].sum { |e| seen << e; e * 2 })
p seen
# Many sums, so a trace forms.
t = 0.0
20000.times { |i| t += [i * 0.5, 1.0, 0.25].sum { |e| e } }
p t
m = 0
5000.times { |i| m += [i * 1.0, -inf, 2.0].sum { |e| e } == -inf ? 1 : 0 }
p m
