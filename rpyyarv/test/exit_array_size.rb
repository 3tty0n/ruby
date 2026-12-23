def sized(n)
  Array.new(n).size
rescue ArgumentError => e
  e.message
end

p 300.times.map { sized(3) }.uniq
p 300.times.map { [sized(2**61), sized(2**62 - 1), sized(-1), sized(300)] }.uniq
