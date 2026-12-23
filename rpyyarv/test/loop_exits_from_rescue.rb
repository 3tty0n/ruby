$log = []

def break_in_rescue
  n = 0
  r = while true
    begin
      n += 1
      raise "a"
    rescue
      break n if n > 2
    ensure
      $log << n
    end
  end
  [n, r]
end

def next_in_rescue
  n = 0
  out = []
  while n < 5
    begin
      n += 1
      raise "a" if n.odd?
    rescue
      next
    end
    out << n
  end
  out
end

def redo_in_rescue
  n = 0
  tries = 0
  while n < 3
    n += 1
    begin
      tries += 1
      raise "a" if tries.odd?
    rescue
      redo
    end
  end
  [n, tries]
end

def nested_bodies
  n = 0
  while true
    begin
      n += 1
      raise "a"
    rescue
      begin
        raise "b"
      rescue
        begin
          next if n < 3
          break if n < 9
        ensure
          $log << -n
        end
      ensure
        $log << $!.class
      end
    end
  end
  n
end

def break_in_ensure
  n = 0
  while true
    begin
      n += 1
      raise "a"
    ensure
      break
    end
  end
  [n, $!]
end

def retry_in_loop
  n = 0
  while true
    begin
      n += 1
      raise "a"
    rescue
      begin
        retry
      ensure
        break if n > 2
      end
    end
  end
  n
end

def until_and_post
  n = 0
  until n > 3
    begin
      n += 1
      raise "a"
    rescue
      next
    end
  end
  begin
    begin
      n += 1
      raise "a"
    rescue
      next
    end
  end while n < 8
  n
end

def block_next
  [1, 2, 3].map do |x|
    begin
      raise "a" if x == 2
      x
    rescue
      next x * 10
    ensure
      $log << x
    end
  end
end

def block_redo
  tries = 0
  [1, 2].map do |x|
    begin
      tries += 1
      raise "a" if tries < 3
      x + tries
    rescue
      redo
    end
  end
end

def block_break
  [1, 2, 3].each do |x|
    begin
      raise "a" if x == 2
    rescue
      break x * 100
    ensure
      $log << x
    end
  end
end

def loop_in_block
  [1, 2].map do |x|
    n = 0
    while true
      begin
        n += 1
        raise "a"
      rescue
        next if n < x
        break
      end
    end
    n
  end
end

def yields
  [yield(1), yield(2)]
end

def lambda_and_proc
  l = lambda do |x|
    begin
      raise "a"
    rescue
      next x + 1
    end
  end
  q = proc do |x|
    begin
      raise "a"
    rescue
      next x + 2
    end
  end
  [l.call(1), q.call(1), yields(&l), yields(&q), [5].map(&q)]
end

class Host
  define_method(:made) do |x|
    begin
      raise "a"
    rescue
      next x + 3
    end
  end

  def each
    yield 1
    yield 2
  end
  include Enumerable
end

def host_calls_block
  a = { a: 1, b: 2 }.each_with_object([]) do |(k, v), out|
    begin
      raise "a" if v == 1
      out << k
    rescue
      next
    end
  end
  b = [3, 1, 2].sort do |x, y|
    begin
      raise "a"
    rescue
      next x <=> y
    end
  end
  c = Host.new.inject(0) do |s, x|
    begin
      raise "a"
    rescue
      next s + x
    end
  end
  [a, b, c, Host.new.made(1)]
end

def in_argument(n)
  while true
    n += 1
    x = [begin
      raise "a" if n < 4
      n
    rescue
      next
    end, 1]
    return x
  end
end

def error_info_of_a_jump
  out = []
  begin
    raise "outer"
  rescue
    while true
      begin
        break
      ensure
        out << $!.message
      end
    end
    out << begin
      returning
    end
  end
  out << $!
end

def returning
  return 1
ensure
  $log << $!.message
end

def all
  [break_in_rescue, next_in_rescue, redo_in_rescue, nested_bodies,
   break_in_ensure, retry_in_loop, until_and_post, block_next, block_redo,
   block_break, loop_in_block, lambda_and_proc, host_calls_block,
   in_argument(0), error_info_of_a_jump]
end

first = all
seen = $log
first.each { |r| p r }
p seen
300.times do
  $log = []
  raise "changed" unless all == first && $log == seen
end
puts "ok"
