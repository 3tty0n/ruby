# The file that creates a worker must retain the host's lexical environment.
class Worker
  OFFSET = 2

  def initialize(n)
    @n = n
  end

  def run(arg)
    total = 0
    t = Thread.new(arg) do |x|
      total += @n + OFFSET + x
      Thread.current[:total] = total
    end
    t.join
    [total, t[:total]]
  end
end
