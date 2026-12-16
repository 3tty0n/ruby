class Adder
  X = 10
  define_method(:add) { |a, b| a + b }
  define_method(:zero) { 0 }
  define_method(:const) { X }
end

a = Adder.new
puts a.add(1, 2)
puts a.zero
puts a.const

begin
  a.add(1)
rescue ArgumentError => e
  puts "few: #{e.class}"
end
begin
  a.add(1, 2, 3)
rescue ArgumentError => e
  puts "many: #{e.class}"
end

class Ret
  define_method(:early) do |n|
    return "early" if n < 0
    [n].each { |x| return "each #{x}" if x == n }
    "late"
  end
end
puts Ret.new.early(-1)
puts Ret.new.early(5)

class Brk
  define_method(:b) { break 42; 0 }
end
puts Brk.new.b

module Greet
  define_method(:hi) { "hi" }
end
class Greeter
  include Greet
end
puts Greeter.new.hi

define_method(:toplevel_bm) { "toplevel" }
puts toplevel_bm

class Redef
  define_method(:v) { 1 }
end
r = Redef.new
puts r.v
class Redef
  define_method(:v) { 2 }
end
puts r.v

puts a.add(3, 4) { |x| x }

class TwoArg
  def helper(x)
    x * 3
  end
  define_method(:via_method, instance_method(:helper))
end
puts TwoArg.new.via_method(4)

class ProcArg
  add_one = proc { |x| x + 1 }
  define_method(:add_one, &add_one)
end
puts ProcArg.new.add_one(9)

module ModFuncBm
  module_function

  define_method(:mf) { 1 }
end
puts ModFuncBm.mf
begin
  Object.new.extend(ModFuncBm).mf
rescue NoMethodError => e
  puts "modfunc_bm_private: #{e.class}"
end
