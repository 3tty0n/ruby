def fib(n)
  a, b = 0, 1
  while n > 0
    a, b = b, a + b
    n -= 1
  end
  a
end

puts "EXECUTED:#{fib(30)}"
