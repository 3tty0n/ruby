# frozen_string_literal: true

def endless(n)
  $depth = n
  endless(n + 1) + 1
end

def once = yield

def blocks(n)
  $depth = n
  once { blocks(n + 1) { yield } }
end

class Endless
  def to_str
    endless(0)
  end
end

def through_host(n)
  $depth = n
  [2, 1].sort_by { |_| through_host(n + 1) }
end

def overflow(name)
  $depth = 0
  yield
  puts "#{name}: no error"
rescue SystemStackError => e
  puts "#{name}: #{e.message} #{$depth > 200}"
end

2.times do
  overflow('block') { [2, 1].sort_by { |_| endless(0) } }
  overflow('blocks') { [2, 1].sort_by { |_| blocks(0) { 1 } } }
  overflow('method') { 'a' + Endless.new }
  overflow('fiber') { Fiber.new { endless(0) }.resume }
  overflow('through the host') { through_host(0) }
end
p [3, 1, 2].sort_by { |x| -x }
