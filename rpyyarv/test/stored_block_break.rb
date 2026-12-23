class Bodies
  STORED = proc { break 5 }
  define_method(:stored, &STORED)
  define_method(:inner) { |x| [1, 2].each { |y| break x * y } }
  define_method(:rescued) do
    raise "x"
  rescue
    break :rescued
  end
end
RubyVM::InstructionSequence.compile(<<~RUBY).eval
  module Host
    def self.define(k, name, &b) = k.define_method(name, &b)
    def self.call(o, name) = o.public_send(name)
  end
RUBY
def define_here(name, &b) = Bodies.define_method(name, &b)

Host.define(Bodies, :by_host) { break 77 }
define_here(:here) { |x = 1| break x }
late = proc { break 78 }
define_here(:late, &late)
o = Bodies.new
%i[stored rescued by_host here late].each do |name|
  p [name, o.public_send(name), Host.call(o, name), [o].map(&name)]
end
p o.stored, o.inner(3), o.by_host, o.here(2), o.late
begin
  late.call
rescue LocalJumpError => e
  p e.message
end
