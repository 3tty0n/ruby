def bar_of(o)
  o.bar
rescue NoMethodError
  :undef
end

class Base; def bar = 1; end

def failing
  yield
  :fine
rescue NameError, FrozenError => e
  e.class
end

class Frozen < Base; def bar = 9; end
Frozen.freeze
p failing { class Frozen; undef bar; end }, bar_of(Frozen.new)
p failing { class Frozen; def bar = 10; end }, bar_of(Frozen.new)
p failing { class Frozen; def fresh = 10; end }, (Frozen.new.fresh rescue :undef)
p failing { class Frozen; alias bar inspect; end }, bar_of(Frozen.new)
p failing { Frozen.send(:alias_method, :bar, :hash) }, bar_of(Frozen.new)
p failing { Frozen.send(:remove_method, :bar) }, bar_of(Frozen.new)
p failing { Frozen.send(:define_method, :bar) { 11 } }, bar_of(Frozen.new)
p failing { class Frozen; attr_reader :bar; end }, bar_of(Frozen.new)

class Unknown < Base
  begin
    alias bar nowhere
  rescue NameError => e
    p e.class, e.name
  end
  begin
    undef nowhere
  rescue NameError => e
    p e.class, e.name
  end
end
p bar_of(Unknown.new)
class UnknownOwn < Base
  def bar = 12
  begin
    alias bar nowhere
  rescue NameError
  end
  begin
    alias_method :bar, :nowhere
  rescue NameError
  end
end
p bar_of(UnknownOwn.new)

class Partly < Base
  def bar = 13
  begin
    undef_method :bar, :nowhere
  rescue NameError => e
    p e.name
  end
end
p bar_of(Partly.new)

class Takes < Base
  def self.method_added(m)
    return if @busy
    @busy = true
    remove_method(m) if m == :bar
    undef_method(m) if m == :baz
    alias_method(:kept, m) if m == :qux
  ensure
    @busy = false
  end
  def bar = 14
  def baz = 15
  def qux = 16
end
p bar_of(Takes.new), (Takes.new.baz rescue :undef), Takes.new.kept

anonymous = Class.new(Base) do
  def self.method_added(m)
    return if @busy
    @busy = true
    send(:remove_method, m)
  ensure
    @busy = false
  end
end
anonymous.class_eval { def bar = 17 }
p bar_of(anonymous.new)

class Raises < Base
  def self.method_added(m) = raise("added #{m}")
end
begin
  class Raises; def bar = 18; end
rescue => e
  p e.message
end
p bar_of(Raises.new)
