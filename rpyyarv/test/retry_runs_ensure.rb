$log = []

def nested_ensures
  n = 0
  begin
    n += 1
    raise "a" if n < 3
    $log << n
  rescue
    begin
      begin
        $log << :rescue
        retry
      ensure
        $log << :inner
      end
    ensure
      $log << :outer
    end
  ensure
    $log << :last
  end
  n
end

def ensure_raises
  n = 0
  begin
    begin
      n += 1
      raise "a"
    rescue
      begin
        retry if n < 3
        raise TypeError, "b"
      ensure
        raise IndexError, "c" if n == 2
      end
    end
  rescue IndexError, TypeError => e
    [n, e.class, e.message, e.cause.class]
  end
end

def ensure_that_rescues
  n = 0
  begin
    n += 1
    raise "a" if n < 3
  rescue
    begin
      retry
    ensure
      begin
        raise "inside"
      rescue => e
        $log << e.message
      end
    end
  end
  n
end

def ensure_returns
  n = 0
  begin
    n += 1
    raise "a"
  rescue
    begin
      retry
    ensure
      return n if n == 2
    end
  end
end

def in_block
  out = []
  [1, 2].each do |x|
    n = 0
    begin
      n += 1
      raise "a" if n <= x
      out << n
    rescue
      begin
        retry
      ensure
        [x].each { |y| out << -y }
      end
    end
  end
  out
end

def in_loop
  i = 0
  out = []
  while i < 3
    n = 0
    begin
      n += 1
      raise "a" if n <= i
    rescue
      begin
        retry
      ensure
        out << [i, n]
      end
    ensure
      i += 1
    end
  end
  out
end

def from_else
  n = 0
  m = 0
  begin
    n += 1
    raise "a" if n < 3
  rescue
    begin
      m += 1
    rescue
      $log << :never
    else
      begin
        retry
      ensure
        $log << :else
      end
    end
  end
  [n, m]
end

def retry_past_a_begin
  n = 0
  begin
    n += 1
    raise "a" if n < 3
  rescue
    m = 0
    begin
      m += 1
      raise "b" if m < 3
    rescue
      begin
        retry
      ensure
        $log << m
      end
    end
    begin
      retry
    ensure
      $log << n
    end
  end
  n
end

def error_info
  n = 0
  begin
    n += 1
    raise n.to_s if n < 3
  rescue
    begin
      retry
    ensure
      $log << $!.message
    end
  end
  $!
end

def all
  [nested_ensures, ensure_raises, ensure_that_rescues, ensure_returns,
   in_block, in_loop, from_else, retry_past_a_begin, error_info]
end

first = all
seen = $log
p first
p seen
300.times do
  $log = []
  raise "changed" unless all == first && $log == seen
end
puts "ok"
