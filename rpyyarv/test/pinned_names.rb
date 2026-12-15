require_relative 'host_calls_def'

# The host method and keyword names can be constant while their values
# change on every iteration. A string target at the same site can change.
host = HostCalls.new
names = ['split', 'relay']
i = 0
while i < 3000
  GC.compact if i == 1500
  item = [i]
  pair = host.split(first: item, second: i)
  raise unless pair[1][:first].equal?(item) && pair[1][:second] == i
  args = [i]
  name = names[i & 1]
  result = host.send(name, *args, first: item) do |pos, kw|
    [kw, pos]
  end
  pos, kw = i.even? ? result : result.reverse
  raise unless pos == args && kw[:first].equal?(item)
  i += 1
end
puts :ok
