def minor(n = 1)
  n.times { GC.start(full_mark: false) }
end

def churn(n = 2000)
  n.times { |i| "churn #{i}" * 2 }
end

class Host
  def self.make(name, seed)
    held = "held #{seed}"
    log = []
    define_method(name) do |x|
      log << "#{held}:#{x}"
      held = "next #{x} #{seed}" if x.odd?
      log.size > 3 ? log.shift : log.last
    end
    lambda { held }
  end
end

peeks = 30.times.map { |i| Host.make(:"m#{i}", i) }
minor 4
churn
host = Host.new
out = []
8.times do |round|
  30.times { |i| out << host.send(:"m#{i}", round + i) if i % 7 == round % 7 }
  churn 500
  minor
  GC.start if round == 4
end
puts out
puts peeks.map(&:call).inspect

def deep(level, tag, acc)
  mine = "#{tag}#{level}"
  acc << lambda { |v| v ? (mine = "#{mine}/#{v}") : mine }
  [0].each { |z| level > 0 ? deep(level - 1, mine, acc) : nil }
  acc
end

chain = deep(12, "d", [])
minor 5
churn
chain.each_with_index { |l, i| l.call(i) if i.even? }
minor 2
churn
chain.each_with_index { |l, i| l.call(i * 2) if i % 3 == 0 }
GC.start
minor 4
churn
puts chain.map { |l| l.call(nil) }.join(",")

singles = 12.times.map do |i|
  o = Object.new
  o.instance_eval { @v = "single #{i}" }
  o.define_singleton_method(:read) { "#{@v} #{i}" }
  o.singleton_class.class_eval { def twice; read * 2; end }
  o
end
minor 4
churn
singles[3, 5] = []
GC.start
minor 4
churn
fresh = 6.times.map do |i|
  o = Object.new
  o.define_singleton_method(:read) { "fresh #{i}" }
  o
end
minor
churn
puts singles.map(&:twice)
puts fresh.map(&:read)

20.times do |i|
  Host.const_set("LOCK#{i}", i.even? ? Mutex.new : "const #{i}")
end
reads = 20.times.map { |i| eval("lambda { Host::LOCK#{i} }") }
reads.each(&:call)
minor 4
20.times { |i| Host.send(:remove_const, "LOCK#{i}") if i % 5 == 0 }
20.times { |i| Host.const_set("LOCK#{i}", ["again #{i}"]) if i % 5 == 0 }
churn
minor 2
churn
puts reads.map { |r| v = r.call; v.is_a?(Mutex) ? v.synchronize { "locked" } : v.inspect }

def shapes(x)
  begin
    [x].each { |a| begin; raise "a" if a == 1; [a].map { |b| b + 1 }; rescue => e; [e.message].map { |b| b * 2 }; end }
    return [x].map { |a| a + 10 } if x == 2
    [x].map { |a| a + 20 }
  ensure
    [x].each { |a| $seen = [a].map { |b| [b, a].map { |c| c * 3 } } }
  end
end

3.times { |i| p shapes(i), $seen }
code = RubyVM::InstructionSequence.of(method(:shapes))
puts code.label, code.equal?(RubyVM::InstructionSequence.of(method(:shapes)))
puts RubyVM::InstructionSequence.compile("[1, 2].map { |a| a * 3 }").eval.inspect
