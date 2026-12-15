require_relative 'receiver_guards_def'

def read_header(a, b)
  i = 0
  total = 0
  while i < 5000
    total += a.length + a.size + a[0] + b[0]
    i += 1
  end
  raise unless total == 5000 * 12
end
read_header([3], [7, 8])

# A host call can change both the layout and the singleton class.
a = [1]
host = ReceiverMutation.new
i = 0
while i < 5000
  before = a.length
  host.change(a, i)
  raise unless before == (i > 3000 ? 17 : (i > 2000 ? 2 : 1))
  raise unless a.length == (i >= 3000 ? 17 : (i >= 2000 ? 2 : 1))
  raise unless a[0] == (i >= 3000 ? 19 : 1)
  i += 1
end
puts :ok
