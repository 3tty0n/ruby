class Foo; end
class Maker
  def self.inherited(k)
    super
    $pr = proc { |c| c.class_exec { self } }
  end
end
class Holder; end
Class.new(Maker)
GC.verify_compaction_references(expand_heap: true, toward: :empty)
Holder.define_method(:viaexec, $pr)
$pr = nil
h = Holder.new
r = 5.times.map do
  GC.verify_compaction_references(expand_heap: true, toward: :empty)
  h.viaexec(Foo)
end
p r
