$entered = $left = $noted = 0

eval("def room; #{(0...100).map { |i| "v#{i}" }.join(" = ")} = 1; end")

def note(calls = 4) = calls == 0 ? $noted += 1 : note(calls - 1)

def enter
  room
  $entered += 1
end

def down(depth)
  enter
  begin
    down(depth + 1)
  ensure
    $left += 1
    note
  end
  depth
end

def twice(depth)
  enter
  begin
    begin
      twice(depth + 1)
    ensure
      $left += 1
    end
  ensure
    note
  end
  depth
end

def in_block(depth)
  1.times do
    enter
    begin
      in_block(depth + 1)
    ensure
      $left += 1
      note
    end
  end
  depth
end

def rescued(depth)
  enter
  begin
    rescued(depth + 1)
  rescue SystemStackError
    $left += 1
    note
    raise
  end
  depth
end

def again(depth)
  enter
  begin
    again(depth + 1)
  rescue SystemStackError
    $left += 1
    note
    if $more > 0
      $more -= 1
      begin
        down(0)
      rescue SystemStackError
      end
    end
    raise
  end
  depth
end

def from(depth, name) = depth == 0 ? send(name, 0) : from(depth - 1, name)

%i[down twice in_block rescued again].each do |name|
  overflows = lost = 0
  8.times do |k|
    $entered = $left = $noted = 0
    $more = 3
    begin
      from(k % 23, name)
    rescue SystemStackError
      overflows += 1
    end
    lost += $entered - $left + $entered - $noted
  end
  p [name, overflows, lost]
end
