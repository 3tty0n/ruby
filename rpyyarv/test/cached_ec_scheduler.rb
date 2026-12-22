class Sched
  def initialize; @ready = []; @wait = {}; @blocked = {}; @n = 0; end
  def now = Process.clock_gettime(Process::CLOCK_MONOTONIC)
  def fiber(&b) = (f = Fiber.new(blocking: false, &b); f.resume; f)
  def kernel_sleep(d = nil) = (block(:sleep, d); true)
  def block(b, t = nil)
    @wait[Fiber.current] = now + t if t
    @blocked[Fiber.current] = true unless t
    Fiber.yield
    @wait.delete(Fiber.current) ? false : true
  end
  def unblock(b, f) = (@blocked.delete(f); @ready << f; nil)
  def io_wait(io, ev, t) = (Fiber.yield if false; ev)
  def fiber_interrupt(f, e) = f.raise(e)
  def run
    until @ready.empty? && @wait.empty? && @blocked.empty?
      r, @ready = @ready, []
      r.each { |f| f.resume if f.alive? }
      t = now
      due = @wait.select { |_, at| at <= t }.keys
      due.each { |f| @wait.delete(f); f.resume if f.alive? }
    end
  end
  def close = run
end
def boom(x); Integer(x); rescue ArgumentError => e; e.message.size; end
s = Sched.new
Fiber.set_scheduler(s)
out = []
10.times do |i|
  Fiber.schedule do
    5.times { |j| boom("a"); sleep(0.001 * (i % 3)); out << boom("b" * (i + 1)); [2, 1].sort_by { |q| boom("k"); q } }
  end
end
q = Queue.new
Fiber.schedule { 3.times { out << q.pop.to_s.size; boom("q") } }
Fiber.schedule { 3.times { |i| q << i; boom("w"); sleep 0 } }
Fiber.schedule { begin; sleep 0.001; raise "in"; rescue => e; out << e.message.size; boom("r"); end }
e = Fiber.schedule { en = [1, 2, 3].each; 3.times { out << en.next; sleep 0.0005; boom("en") } }
s.run
Fiber.set_scheduler(nil)
p out.size, out.sum, boom("end")
