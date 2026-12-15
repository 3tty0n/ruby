# Method and Symbol#to_proc enter through the host. Bound and aliased
# methods must keep their old definition after the name is replaced.
class CallbackTarget
  attr_accessor :number
  def read
    @number
  end
  alias original read
end

x = CallbackTarget.new
writer = x.method(:number=)
reader = x.method(:number)
raise unless writer.call(41) == 41
old = x.method(:read)
100.times { raise unless old.call == 41 && reader.call == 41 }

class CallbackTarget
  def read
    @number + 1
  end
end

GC.start
100.times do
  raise unless [x].map(&:read) == [42]
  raise unless x.method(:original).call == 41 && old.call == 41
end
begin
  reader.call(1)
  raise
rescue ArgumentError
end
begin
  writer.call
  raise
rescue ArgumentError
end
puts :ok
