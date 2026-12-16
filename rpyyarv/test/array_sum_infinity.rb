def show(label, v)
  s = v.is_a?(Float) && v.nan? ? "NaN" : v.inspect
  puts "#{label}: #{s} #{v.class}"
end
a = [1, 2.5, 3, 0.1, 0.2, 0.3]
show "int init block", a.sum { |x| x }
show "float init block", a.sum(0.0) { |x| x * 2 }
show "float init sym", [1.5, 2, 3r].sum(0.0, &:to_f)
show "int init sym", [1.5, 2, 3].sum(&:to_f)
l = ->(x) { x + 1 }
show "float init lambda", [1, 2, 3.5].sum(0.0, &l)
show "int init lambda", [1, 2, 3.5].sum(&l)
seen = []
show "double yield", [1, 2, 3.5, 4].sum(0.0) { |x| seen << x; x }
p seen
seen = []
show "int phase then float", [1, 2, 3.5, 4].sum { |x| seen << x; x }
p seen
show "break float init", ([1, 2, 3].sum(0.0) { |x| break :out if x == 2; x })
show "break int init", ([1, 2.0, 3].sum { |x| break :out2 if x == 3; x })
inf = Float::INFINITY
show "inf", [1.0, inf, 2.0].sum { |x| x }
show "-inf", [1.0, -inf, 2.0].sum { |x| x }
show "inf-inf", [1.0, inf, -inf].sum { |x| x }
show "nan", [1.0, Float::NAN, 2.0].sum { |x| x }
show "-inf then inf float init", [-inf, inf].sum(0.0) { |x| x }
show "kahan", ([0.1] * 10).sum { |x| x }
show "kahan2", [1e100, 1.0, -1e100].sum { |x| x }
show "tiny", [1e-300, 1e-300, 3.0].sum { |x| x / 1e10 }
show "rational", [1r, 2.5, 3].sum { |x| x }
show "neg zero", [-0.0, -0.0].sum(0.0) { |x| x }
show "neg zero int", [-0.0, -0.0].sum { |x| x }
show "string", ["a", "b"].sum("") { |x| x }
show "no block", [1, 2.5].sum
show "no block float", [1, 2.5].sum(0.0)
show "ninf compare", [1.0, -Float::INFINITY].sum { |x| x }.equal?(-Float::INFINITY) ? 1 : 0
begin
  [1, 2].sum(0.0) { |x| raise "boom#{x}" }
rescue => e
  puts e.message
end
def gen
  [3.0, 4.0].sum(1.0) { |x| yield x }
end
show "yield through", gen { |x| x * 10 }
