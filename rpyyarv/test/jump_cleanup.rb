require 'tempfile'

$log = []

class Kept < File
  def closed?
    $log << :closed_p
    super
  end

  def close
    $log << [3, 4].map { |v| v + 1 }.sum << $!.class
    $log << found << catch(:inner) { [1].each { throw :inner, 8 } }
    f = Fiber.new { Fiber.yield(1); 2 }
    $log << f.resume << f.resume
    begin
      Integer("zz")
    rescue => e
      $log << e.class
    end
    leave_cleanup
    super
  end

  def found
    [5, 6].each { |v| return v if v == 6 }
  end

  def leave_cleanup
    case $cleanup
    when :raise then raise ArgumentError, "from close"
    when :throw then throw :out, :from_close
    end
  end
end

def by_return
  Kept.open(__FILE__) { |f| $io = f; return 8 }
end

def by_nested_return
  Kept.open(__FILE__) { |f| $io = f; [1].each { return 9 } }
end

def by_break
  Kept.open(__FILE__) { |f| $io = f; break 10 }
end

def by_next
  Kept.open(__FILE__) { |f| $io = f; next 11 }
end

def by_throw
  Kept.open(__FILE__) { |f| $io = f; throw :out, 12 }
end

def by_raise
  Kept.open(__FILE__) { |f| $io = f; raise IOError, "body" }
end

def by_tempfile
  Tempfile.create("x") { |f| $io = f; return 13 }
end

def in_fiber
  Fiber.new { by_nested_return }.resume
end

def each_with_cleanup
  yield 1
ensure
  $log << by_return
end

def two_jumps
  each_with_cleanup { |x| break [x, :outer] }
end

NAMES = %i[by_return by_nested_return by_break by_next by_throw by_raise
           by_tempfile in_fiber two_jumps]

[nil, :raise, :throw].each do |cleanup|
  $cleanup = cleanup
  NAMES.each do |name|
    seen = Array.new(60) do
      $log = []
      got = catch(:out) do
        send(name)
      rescue => e
        [e.class, e.message]
      end
      [got, $io.closed?, $log, $!]
    end
    puts "#{cleanup.inspect} #{name}: #{seen.uniq.size} #{seen.first.inspect}"
  end
end

$finals = 0
def arm
  ObjectSpace.define_finalizer(Object.new, proc { $finals += 1; [1].each { |x| x } })
end

def collect_inside
  [3, 1, 2].each { |x| GC.start; return x if x == 1 }
end

p Array.new(20) { 20.times { arm }; collect_inside }.uniq, $finals > 100
