# frozen_string_literal: true

require 'timeout'

eval(<<~'RUBY')
  def raising(target, error, delay = 0.02)
    Thread.new { sleep delay; target.raise(error) }
  end

  def telling(told)
    Thread.new { sleep 0.02; told << 1 }
  end

  def raising_then_telling(target, error, told)
    Thread.new { target.raise(error); told << 1 }
  end

  def signalling(count)
    Thread.new { count.times { sleep 0.001; Process.kill(:USR1, Process.pid) } }
  end
RUBY

def fib(n) = n < 2 ? n : fib(n - 1) + fib(n - 2)

SPINS = {
  'while' => -> { i = 0; i += 1 while true },
  'until' => -> { i = 0; begin; i += 1; end until i < 0 },
  'next' => -> { i = 0; while true; i += 1; next if i > 3; end },
  'times' => -> { s = 0; (1 << 60).times { |i| s ^= i } },
  'upto' => -> { s = 0; 1.upto(1 << 60) { |i| s ^= i } },
  'each' => -> { a = [1, 2, 3]; s = 0; while true; a.each { |x| s ^= x }; end },
  'range' => -> { s = 0; (1..(1 << 60)).each { |i| s ^= i } },
  'float' => -> { x = 1.0; while true; x *= 1.0000001; x = 1.0 if x > 2.0; end },
  'ivar' => -> { @a = 0; while true; @a ^= 1; end },
  'recursion' => -> { fib(60) },
  'fiber' => -> { Fiber.new { i = 0; i += 1 while true }.resume },
  'beside a fiber' => -> { f = Fiber.new { Fiber.yield 1 }; f.resume; i = 0; i += 1 while true },
}

def stopped_by(error)
  yield
  :not_stopped
rescue error => e
  e.class
end

def interrupts(name, spin)
  answers = []
  answers << stopped_by(Timeout::Error) { Timeout.timeout(0.02) { spin.call } }
  answers << stopped_by(IOError) { raising(Thread.current, IOError); spin.call }
  old = trap(:USR1) { raise KeyError }
  answers << stopped_by(KeyError) { signalling(1); spin.call }
  trap(:USR1, old)
  puts "#{name}: #{answers.inspect}"
end

SPINS.each { |name, spin| interrupts(name, spin) }

told = []
telling(told)
nil while told.empty?
puts "a turn for another thread: #{told.inspect}"

told = []
masked = stopped_by(IOError) do
  Thread.handle_interrupt(IOError => :on_blocking) do
    raising_then_telling(Thread.current, IOError, told)
    nil while told.empty?
    told << 2
  end
end
puts "only when it blocks: #{masked} #{told.inspect}"

handled = 0
kept = []
old = trap(:USR1) { handled += 1; kept << Array.new(20) { |i| "k#{i}" }; GC.start if handled % 10 == 0 }
def summed(n)
  a = "a#{n}"
  s = 0
  i = 0
  while i < n
    s += i & 7
    i += 1
  end
  [a, s]
end

def recursed(n, text)
  return text if n == 0
  recursed(n - 1, text)
end
t = signalling(60)
right = true
while t.alive? || handled == 0
  right &&= summed(20_000) == ['a20000', 70_000]
  right &&= recursed(200, 'text') == 'text' && fib(12) == 144
end
t.join
trap(:USR1, old)
puts "handled in place: #{right} #{kept.all? { |k| k == Array.new(20) { |i| "k#{i}" } }}"

pid = fork do
  begin
    raising(Thread.current, Interrupt)
    SPINS['while'].call
  ensure
    exit!(7)
  end
end
puts "a child: #{Process.wait2(pid).last.exitstatus}"
