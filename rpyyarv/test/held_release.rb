def rest_and_key(*rest, key: 0) = rest.size + key

def key_after(a, *rest, key:) = key

ruby2_keywords def flagged(a, *rest) = rest.size

def refused
  yield
  nil
rescue ArgumentError => e
  e.message
end

def fill(map, count)
  seen = []
  count.times do
    probe = Object.new
    map[probe] = true
    seen |= [refused { rest_and_key(probe, wrong: 1) }]
    seen |= [refused { key_after(1, probe) }]
    seen |= [refused { flagged(**{ probe: probe }) }]
  end
  seen
end

def scrub(n) = n == 0 ? 0 : scrub(n - 1) + 1

map = ObjectSpace::WeakMap.new
puts fill(map, 300)
scrub(200)
3.times { GC.start }
p map.size < 30
