# A Proc's defining frame that ran compiled keeps no stale word alive: past
# the inlining depth each initialize is its own compiled call, which spills
# the previous generation across Object.new and returns with its fields in
# that jitframe. Marking the Proc must not root the dead spills, or every
# generation holds the one before it.

class Gen
  attr_accessor :prev
  attr_reader :holders

  def initialize
    @data = Array.new(32) { Object.new }
    @holders = []
  end
end

class Holder
  def initialize(owner, d)
    @a = [owner.prev, Object.new, owner.prev].size
    @b = [Object.new, owner.prev, Object.new].size
    @c = owner.prev.equal?(Object.new) ? 1 : 0
    @child = d > 0 ? Holder.new(owner, d - 1) : nil
    @source = proc { @a + @b + @c }
  end

  def total = @source.call
end

N = 2000
last = nil
N.times do
  g = Gen.new
  g.prev = last
  g.holders << Holder.new(g, 16)
  g.prev = nil
  last = g
end
$last = last
last = nil
GC.start
live = ObjectSpace.each_object(Gen).count
puts live <= 8 ? "generations alive: few" : "generations alive: #{live} of #{N}"
puts $last.holders.first.total
