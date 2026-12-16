# A bridge sees what its parent checked about a, an Array: class and
# flags. Host code then changes a's length, a's class and s's class
# between iterations; the parent's guards and the bridges must notice.
require_relative 'bridge_facts_def'

def probe(a, s, x, i)
  n = a.length + a[0]
  if i % 3 == 0
    # bridge: a was checked above, x below is polymorphic
    n += a.length + a.size + a[0] + x.size
  else
    n += s.size
  end
  n + a.length
end

a = [1, 2]
s = "xyz"
host = BridgeMutation.new
total = 0
i = 0
while i < 20000
  x = i.odd? ? s : a
  total += probe(a, s, x, i)
  host.change(a, s, i)
  if i % 4000 == 3999
    puts total
    total = 0
  end
  i += 1
end
p a.length, a.size, s.size
