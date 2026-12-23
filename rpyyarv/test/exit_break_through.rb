class Walk
  include Enumerable
  attr_reader :log

  def initialize
    @log = []
  end

  def each(&block)
    [1, 2, 3].each(&block)
    @log << :finished
  ensure
    @log << :left
  end

  def each_plain
    [1, 2, 3].each { |x| yield x }
    @log << :finished
  ensure
    @log << :left
  end
end

class WalkPlain < Walk
  def each(&block)
    each_plain(&block)
  end
end

def leave(walk)
  walk.each_entry { |x| return x * 100 if x == 2 }
  :missed
end

def search(walk)
  [
    walk.each_entry { |x| break x * 10 if x == 2 },
    walk.each_with_index { |x, i| break [x, i] if x == 2 },
    walk.map { |x| break x if x == 2 },
    walk.first,
    walk.find { |x| x == 2 },
    walk.include?(2),
    leave(walk)
  ]
end

[Walk, WalkPlain].each do |kind|
  results = Array.new(300) do
    walk = kind.new
    [search(walk), walk.log]
  end
  p results.uniq.size
  p results.first
end
