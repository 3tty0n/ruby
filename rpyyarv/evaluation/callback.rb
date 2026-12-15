# Keep the loop in the host to measure callbacks into translated Ruby defs.
# Both engines run without host YJIT.
class CallbackProbe
  attr_accessor :x
  def value
    @x
  end
end

$probe = CallbackProbe.new
$probe.x = 7
RubyVM::InstructionSequence.compile(<<~'RUBY').eval
  def probe(m, n)
    i = total = 0
    while i < n
      total += m.call
      i += 1
    end
    raise unless total == n * 7
  end
  [:value, :x].each do |name|
    m = $probe.method(name)
    probe(m, 100_000)
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    probe(m, 1_000_000)
    p (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0) * 1000
  end
RUBY
