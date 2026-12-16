class Base
  def each_one
    yield 1
    yield 2
  end

  def counted
    block_given? ? yield(10) : :none
  end

  def with_args(a, b)
    yield(a + b)
  end
end

class Sub < Base
  def each_one
    super
  end

  def counted
    super
  end

  def with_args(a, b)
    super
  end
end

out = []
Sub.new.each_one { |x| out << x }
p out
p Sub.new.counted { |x| x * 2 }
p Sub.new.counted
p Sub.new.with_args(3, 4) { |v| v * 10 }

class Sub2 < Base
  def each_one(&blk)
    super
  end
end
out = []
Sub2.new.each_one { |x| out << x * 3 }
p out

class Deep
  def run
    [1, 2].map { |x| yield x }
  end
end
class Mid < Deep
  def run
    super
  end
end
class Top < Mid
  def run
    super
  end
end
p Top.new.run { |x| x + 100 }

double = lambda { |x| x * 2 }
p Sub.new.counted(&double)

class Chars < String
  def each_char
    super
  end
end
out = []
Chars.new('abc').each_char { |c| out << c }
p out

def breaker
  Sub.new.each_one { |x| break :stopped }
end
p breaker

def returner
  Sub.new.each_one { |x| return :returned }
  :not_reached
end
p returner

def through_cfunc(a)
  out = []
  a.reverse_each { |x| out << yield(x) }
  out
end
p through_cfunc([1, 2]) { |v| v * 10 }

class Breaks < Array
  def find
    super { |x| break x * 10 if x > 1; false }
  end
end
class Sub3 < Base
  def each_one
    r = super { |x| break x + 40 }
    [:after, r]
  end
end
p Breaks[1, 2, 3].find, Sub3.new.each_one
p Sub.new.each_one { |x| break x + 7 }
