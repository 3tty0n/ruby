require 'delegate'

class Widget
  def label; 'widget-label'; end
  def double(n); n * 2; end
end

class WidgetD < DelegateClass(Widget); end

d = WidgetD.new(Widget.new)
puts d.label
puts d.double(21)
puts d.__getobj__.class
puts [d].map(&:label).first
puts d.method(:label).call

puts WidgetD.instance_methods.include?(:label)
puts WidgetD.public_instance_methods.include?(:double)

s = SimpleDelegator.new('hello')
puts s.upcase
puts s.length

class Base
  def greet; 'base'; end
end
class Derived < Base
  define_method(:greet) { 'derived+' + super() }
end
puts Derived.new.greet
