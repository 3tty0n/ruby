# Blocks handed to CRuby: kept when CRuby keeps them, freed when it does not.
class Box
  define_method(:twice) { |x| x * 2 }
end
Box.send(:define_method, :thrice) { |x| x * 3 }

def make(n)
  h = Hash.new { |hh, k| hh[k] = k * n }
  e = Enumerator.new { |y| y << n; y << n + 1 }
  pr = proc { |x| x + n }
  la = lambda { |x| x - n }
  m = Mutex.new
  [h, e, pr, la, m.synchronize { n }]
end

def churn(n)
  acc = 0
  n.times do |i|
    [1, 2, 3].each { |x| acc += x }
    acc += [i, 1].map { |x| x + 1 }.sum
    acc += "ab".gsub(/a/) { "xy" }.size
    acc += catch(:t) { throw :t, 1 }
    acc += {a: i}.each_with_object([]) { |(k, v), o| o << v }.size
    acc += Object.new.instance_exec(i) { |j| j }
  end
  acc
end

keep = 300.times.map { |i| make(i) }
p churn(3000)
GC.start
p churn(3000)
GC.start
out = keep.last(3).map do |h, e, pr, la, r|
  [h[2], h.size, e.next, e.next, pr.(1), la.(1), r]
end
p out, keep.sum { |h, *| h[1] }
p Box.new.twice(4), Box.new.thrice(4)
lz = (1..Float::INFINITY).lazy.map { |x| x * 2 }.select { |x| x % 3 == 0 }
GC.start
p lz.first(3)
en = [1, 2, 3].each_slice(2)
p en.next, en.next
