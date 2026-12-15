require_relative 'host_calls_def'

# Warm the same host send on either side of the first parked exit.
def normal_returns(host)
  i = 0
  while i < 4000
    raise unless host.split(i)[0][0] == i
    i += 1
  end
end

def leave_method(host, token)
  host.relay { return token }
  raise 'lost return'
end

host = HostCalls.new
normal_returns(host)
token = Object.new
i = 0
while i < 4000
  result = host.relay(i) do |args, kw|
    break token if args[0] >= 3000
    args[0]
  end
  raise unless result.equal?(i < 3000 ? i : token)
  i += 1
end
normal_returns(host)
3.times do
  raise unless leave_method(host, token).equal?(token)
  begin
    host.relay { raise ArgumentError, 'callback' }
    raise 'lost exception'
  rescue ArgumentError => e
    raise unless e.message == 'callback'
  end
  GC.compact
  raise unless host.relay { host.relay { break token } }.equal?(token)
  raise unless host.split(token)[0][0].equal?(token)
end
puts :ok
