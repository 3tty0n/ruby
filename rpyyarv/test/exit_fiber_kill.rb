class Parked
  def to_s = (Fiber.yield(:parked); "s")
  def to_a = (Fiber.yield(:parked); [1])
  def hash = (Fiber.yield(:parked); 1)
end

USES = [->(o) { "a#{o}" }, ->(o) { [*o] }, ->(o) { { 1 => 2 }[o] },
        ->(o) { o.to_s }, ->(o) { [o].each(&:to_s) }]

def killed(use)
  log = []
  fiber = Fiber.new do
    use.call(Parked.new)
    log << :finished
  rescue Exception
    log << :rescued
  ensure
    log << catch(:inner) { throw :inner, :ensured }
  end
  log << fiber.resume
  fiber.kill
  log << fiber.alive?
end

USES.each { |use| p 50.times.map { killed(use) }.uniq }
