# frozen_string_literal: true

Warning[:experimental] = false

def words(n)
  Array.new(n) { |i| "w#{i}" * 2 }
end

eval(<<~'RUBY')
  def collecting(rounds = 3)
    Thread.new { rounds.times { GC.start; GC.start(full_mark: false) }; :collected }
  end

  def pushing(queue, value)
    Thread.new { GC.start; queue << value }
  end

  def closing(writer)
    Thread.new { GC.start; writer << 'four'; writer.close }
  end

  def signalling(mutex, signal, done)
    Thread.new { mutex.synchronize { GC.start; done << 3; signal.signal } }
  end

  def resuming_fibers
    Thread.new do
      e = Enumerator.new { |y| 30.times { |i| sleep 0.0005; y << i } }
      Array.new(30) { e.next }.sum
    end
  end
RUBY

def waits(name)
  kept = words(50)
  answer = yield
  raise "#{name} lost words" unless kept == words(50)
  puts "#{name}: #{answer.inspect}"
  $stdout.flush
end

def all_waits
  waits('join') { collecting.join.value }
  waits('sleep') { t = collecting; sleep 0.01; t.value }
  waits('queue') do
    queue = Thread::Queue.new
    pushing(queue, 1)
    queue.pop
  end
  waits('queue with a limit') do
    queue = Thread::Queue.new
    pushing(queue, 2)
    queue.pop(timeout: 10)
  end
  waits('mutex and condition') do
    mutex = Thread::Mutex.new
    signal = Thread::ConditionVariable.new
    done = []
    t = signalling(mutex, signal, done)
    mutex.synchronize { signal.wait(mutex) while done.empty? }
    t.join
    done
  end
  waits('pipe') do
    reader, writer = IO.pipe
    closing(writer)
    reader.read
  end
  waits('select') do
    reader, writer = IO.pipe
    pushing(writer, 'x')
    IO.select([reader], nil, nil, 10).first.size
  end
  waits('pass') do
    t = collecting
    Thread.pass while t.alive?
    t.value
  end
  waits('child') do
    pid = fork { GC.start; exit!(words(5).size) }
    Process.wait2(pid).last.exitstatus
  end
end

all_waits
Ractor.new { 1 }.value
all_waits

waits('ractor value') { Ractor.new { GC.start; 5 }.value }
waits('ractor value beside a thread') do
  t = collecting(20)
  [Ractor.new { GC.start; 6 }.value, t.value]
end
waits('port') do
  port = Ractor::Port.new
  Ractor.new(port) { |to| GC.start; to << 7 }
  port.receive
end
waits('barriers') do
  rs = Array.new(3) { Ractor.new { 5.times { GC.start; Array.new(200) { +'r' } }; 8 } }
  sum = 0
  300.times { |i| sum += words(20).size + i }
  [sum, rs.map(&:value)]
end
waits('definitions elsewhere') do
  answers = Array.new(2) do
    Ractor.new do
      Array.new(20) { Class.new { def n = 9 }.new.n }.sum
    end
  end
  calls = Array.new(200) { |i| Class.new { attr_accessor :v }.new.tap { |o| o.v = i }.v }.sum
  [calls, answers.map(&:value)]
end
waits('fibers of a thread') do
  t = resuming_fibers
  sum = 0
  2000.times { |i| sum += words(3).size + i; Thread.pass if i % 50 == 0 }
  [sum, t.value]
end
waits('fibers beside a thread') do
  t = collecting(10)
  f = Fiber.new { |a| loop { a = Fiber.yield(words(a).size) } }
  [Array.new(50) { |i| f.resume(i) }.sum, t.value]
end
waits('a loop without a call to the host') do
  done = false
  old = trap(:USR1) { done = true }
  r = Ractor.new { GC.start; Process.kill(:USR1, Process.pid); 10 }
  nil until done
  trap(:USR1, old)
  r.value
end
