def run(wm)
  big = Object.new
  wm[big] = true
  [2, 1].sort_by { |x| big; x }
  nil
end

def shadow(wm)
  other = Object.new
  wm[other] = true
  nil
end

def scrub(n) = n == 0 ? 0 : scrub(n - 1) + 1

wm = ObjectSpace::WeakMap.new
run(wm)
shadow(ObjectSpace::WeakMap.new)
scrub(30)
GC.start
GC.start
GC.start
puts wm.keys.size
