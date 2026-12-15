# The first two array elements are live operands across the loop.
# An exit must restore those slots even with many dead slots above sp.
def live_operands(n)
  return [n, n, n, n, n, n, n, n, n, n, n, n, n, n, n, n] if n < 0
  local = "local".dup
  i = 0
  seen = 0
  result = ["receiver".dup, "argument".dup, (while i < n
    i += 1
    seen += 1 if (i & 63) == 0
    if i == n - 1
      GC.compact
      break local
    end
  end)]
  raise unless result[2].equal?(local)
  raise unless result == ["receiver", "argument", "local"]
  raise unless seen == (n - 1) / 64
  result
end

def unwind_after_exit(n)
  token = "kept".dup
  i = 0
  while i < n
    i += 1
    raise ArgumentError if i == n - 1
  end
  raise "missed raise"
rescue ArgumentError
  raise unless token == "kept" && i == n - 1
  i
end

p live_operands(5000), unwind_after_exit(5000)
