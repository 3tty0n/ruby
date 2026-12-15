require_relative 'host_leaf_def'

class ChildLeaf < HostLeaf
  def tag
    super
  end
end

def tag_of(obj)
  obj.tag
end

obj = HostLeaf.new
raise unless obj.read.nil? && obj.memo == 14
i = 0
while i < 4000
  raise unless tag_of(obj) == :original
  raise unless obj.read == 14 && obj.memo == 14
  i += 1
end
obj.clear
raise unless obj.read == false && obj.memo == 14
raise unless obj.optional == 18 && obj.optional(3) == 3
2.times { obj.side_effect }
raise unless obj.count == 2
raise unless tag_of(ChildLeaf.new) == :original
begin
  obj.tag(1)
  raise 'ignored argument'
rescue ArgumentError
end
begin
  HostLeaf.explicit_secret(obj)
  raise "lost visibility"
rescue NoMethodError
end

# A cached descriptor must stop bypassing the host when tracing starts.
HostLeaf.watch
tag_of(obj)
p HostLeaf.observed
GC.compact
class HostLeaf
  def tag
    :replacement
  end
end
p tag_of(obj), obj.old_tag
