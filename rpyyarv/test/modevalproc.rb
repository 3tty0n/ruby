class Target; end

Target.module_eval { def in_block = :block }
gen = proc { def in_proc = :proc }
Target.module_eval(&gen)
p Target.instance_method(:in_block).owner
p Target.instance_method(:in_proc).owner
p Object.private_method_defined?(:in_proc)
p Target.new.in_proc

Target.class_eval(&proc { def via_class_eval = :ce })
p Target.instance_method(:via_class_eval).owner

class Maker
  def make
    proc { def from_maker = :maker }
  end
end
Target.module_eval(&Maker.new.make)
p Target.instance_method(:from_maker).owner
p Maker.private_method_defined?(:from_maker)

obj = Object.new
obj.instance_eval(&proc { def only_mine = :mine })
p obj.only_mine
p Object.new.respond_to?(:only_mine)

Target.module_eval(&lambda { |m| p m })
begin
  Target.module_eval(&lambda { :no_args })
rescue ArgumentError
  puts 'ArgumentError'
end

require 'forwardable'

class Metrics
  def font_name = 'Times'
end

class Font
  extend Forwardable
  def_delegators :@metrics, :font_name

  def initialize
    @metrics = Metrics.new
  end
end

class Reader
  def read(font)
    font.font_name
  end
end

p Reader.new.read(Font.new)
p Font.instance_method(:font_name).owner

printer = Object.new
printer.extend SingleForwardable
printer.def_delegator :@out, :upcase
printer.instance_variable_set(:@out, 'ok')
p printer.upcase
p Object.new.respond_to?(:upcase)
