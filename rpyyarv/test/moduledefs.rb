module Greet
  GREETING = "hello"

  def greet
    GREETING + " from " + label
  end

  def label
    "Greet"
  end
end

module Loud
  def shout
    greet.upcase
  end
end

class Speaker
  include Greet
  include Loud

  def label
    "Speaker"
  end
end

s = Speaker.new
puts s.greet
puts s.shout
puts s.label
puts Speaker.include?(Greet)
puts Speaker.ancestors.include?(Loud)

puts Greet::GREETING

module Greet
  FAREWELL = "bye"

  def part
    FAREWELL + " from " + label
  end
end
puts s.part
puts Greet::FAREWELL

module Outer
  OUTER_CONST = 1

  module Inner
    INNER_CONST = 2

    def self.who
      "Outer::Inner"
    end

    def helper
      "inner helper"
    end
  end

  def self.who
    "Outer"
  end
end

puts Outer.who
puts Outer::Inner.who
puts Outer::OUTER_CONST
puts Outer::Inner::INNER_CONST

class UsesInner
  include Outer::Inner
end
puts UsesInner.new.helper

module Calc
  def self.double(n)
    n * 2
  end

  def self.quad(n)
    double(n) * 2
  end
end
puts Calc.double(21)
puts Calc.quad(3)

module Util
  def self.twice(n)
    n + n
  end
end
puts Util.twice(7)

module Late
end
class LateUser
  include Late
end
module Late
  def late_answer
    42
  end
end
puts LateUser.new.late_answer

module First
  def pick
    "first"
  end
end
module Second
  def pick
    "second"
  end
end
class Picker
  include First
  include Second
end
puts Picker.new.pick

class Base
  def chain
    "base"
  end
end
module Middle
  def chain
    "middle+" + super
  end
end
class Derived < Base
  include Middle
  def chain
    "derived+" + super
  end
end
puts Derived.new.chain

total = 0
i = 0
while i < 200
  total = total + Util.twice(i)
  i = i + 1
end
puts total
