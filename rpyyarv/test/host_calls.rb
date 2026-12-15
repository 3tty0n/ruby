require_relative 'host_calls_def'

host = HostCalls.new
raise unless host.split == [[], {}]
raise unless host.split(1, 2, 3) == [[1, 2, 3], {}]
raise unless host.split(1, 2, 3, 4) == [[1, 2, 3, 4], {}]
raise unless host.split(x: 1) == [[], {x: 1}]
raise unless host.split(1, 2, x: 3) == [[1, 2], {x: 3}]
raise unless host.split(1, 2, 3, x: 4) == [[1, 2, 3], {x: 4}]
# Pack several live keywords into one stack slot. Include the first
# vector arity and the empty double-splat (a positional call).
item = Object.new
opts = {x: item, y: false, z: nil}
raise unless host.split(x: item, y: false, z: nil) == [[], opts]
raise unless host.split(1, 2, x: item, y: false, z: nil) == [[1, 2], opts]
raise unless host.split(1, 2, 3, x: item, y: false, z: nil) == [[1, 2, 3], opts]
raise unless host.split(1, 2, **opts) == [[1, 2], opts]
raise unless host.split(1, 2, **{}) == [[1, 2], {}]
relayed = host.relay(1, 2, x: item, y: false, z: nil) do |args, kw|
  GC.start
  host.split(*args, **kw)
end
raise unless relayed == [[1, 2], opts]

(0..5).each do |n|
  args = Array.new(n, 'word')
  raise unless host.split(*args) == [args, {}]
  begin
    host.fail_with(*args)
    raise 'missing exception'
  rescue ArgumentError => e
    raise unless e.message == n.to_s
    raise unless host.split(*args, x: n) == [args, {x: n}]
  end
end

# Cross the status and argument pool depth, then unwind and reuse both.
def descend(host, n, fail_at_bottom)
  host.fail_with(1, 2, 3, 4) if n == 0 && fail_at_bottom
  return host.split(1, 2, 3, 4) if n == 0
  host.nested(n, 2, 3, 4) do |i, b, c, d|
    raise unless b + c + d == 9
    descend(host, i - 1, fail_at_bottom)
  end
end
begin
  descend(host, 70, true)
  raise 'missing nested exception'
rescue ArgumentError => e
  raise unless e.message == '4'
end
raise unless descend(host, 70, false) == [[1, 2, 3, 4], {}]
raise unless host.nested(1, 2, 3, 4) { break :done } == :done
raise unless host.split(:ok) == [[:ok], {}]
puts :ok
