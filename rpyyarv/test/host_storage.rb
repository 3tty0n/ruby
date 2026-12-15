# One ivar site sees missing, embedded, and out-of-line slots. A stored nil
# must not be confused with a missing slot when querying the same shape.
class StorageProbe
  attr_accessor :payload

  def state
    [defined?(@payload), @payload]
  end

  def grow
    @a = @b = @c = @d = @e = @f = @g = @h = 0
    @i = @j = @k = @l = @m = @n = @o = @p = 0
  end

  def self.state
    [defined?(@payload), @payload]
  end
end

2000.times do |i|
  probe = StorageProbe.new
  probe.grow if i.odd?
  raise unless probe.state == [nil, nil]
  probe.payload = nil
  raise unless probe.state == ["instance-variable", nil]
  probe.payload = false
  raise unless probe.state == ["instance-variable", false]
  probe.remove_instance_variable(:@payload)
  raise unless probe.state == [nil, nil]
end

p StorageProbe.state
StorageProbe.instance_variable_set(:@payload, nil)
p StorageProbe.state

probe = StorageProbe.new
probe.grow
items = Array.new(32)
copy = items.dup
GC.start
probe.payload = ["kept"]
items[-1] = probe.payload
items[0, 2] = [probe, "new"]
items << "tail"
GC.compact
p items.first.state, items[1], items[-2], items.last, copy.last

begin
  probe.freeze.payload = :lost
  raise "wrote a frozen object"
rescue FrozenError
  p probe.state
end
begin
  items.freeze[-1] = :lost
  raise "wrote a frozen array"
rescue FrozenError
  p items.last
end
