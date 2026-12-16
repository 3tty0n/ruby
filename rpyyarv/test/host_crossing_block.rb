h = {a: 1, b: 2, c: 3}
a = [5, 6, 7]

brk = 0
2000.times { brk += h.each_value { |v| break v * 10 if v == 2 } }
p [:break, brk]

nxt = 0
2000.times { h.each_value { |v| next if v == 2; nxt += v } }
p [:next, nxt]

thr = 0
2000.times { thr += catch(:out) { h.each_value { |v| throw :out, v if v == 3 }; 0 } }
p [:throw, thr]

rs = 0
ens = 0
2000.times do
  begin
    h.each_value { |v| raise IndexError, "x" if v == 2 }
  rescue IndexError
    rs += 1
  ensure
    ens += 1
  end
end
p [:raise, rs, ens]

def ret_from(h)
  h.each_value { |v| return v if v == 2 }
  0
end
r = 0
2000.times { r += ret_from(h) }
p [:return, r]

kw = 0
2000.times { kw += a.sum(0) { |x| x } }
p [:sum, kw]
z = 0
2000.times { z += a.each_slice(2).sum { |s| s.size } }
p [:slice, z]
inner = 0
2000.times { h.each_value { |v| a.each_with_index { |x, i| inner += x if i == v } } }
p [:nested, inner]
kept = []
3.times { |i| h.each_value { |v| kept << proc { v + i } if v == 1 } }
GC.start
GC.compact
p [:kept, kept.map(&:call)]
e = [1, 2, 3].each_slice(1)
fib = 0
2000.times { fib += e.next.first; e.rewind if fib % 3 == 0 }
p [:fiber, fib]
def bt(a) = a.map { |x| raise "boom" if x == 6; x }
cnt = 0
2000.times { begin; bt(a); rescue => err; cnt += 1 if err.message == "boom"; end }
p [:bt, cnt]
sym = 0
2000.times { sym += a.map(&:succ).first }
p [:sym, sym]
