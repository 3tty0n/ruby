# Keep the default chilled string mode. Inspect the optimized loop with
# PYPYLOG=jit-log-opt:/tmp/reads.log and compare the two translation modes.
i = 0
total = 0
while i < 300000
  total += "猫é".size + "abc".length
  total += {a: 1, b: 2}.length + {a: 1}.size
  total += [i, 2].last + [3, 4].first
  total += 1 if "".empty? && {}.empty?
  i += 1
end
raise unless total == 4200000
puts total
