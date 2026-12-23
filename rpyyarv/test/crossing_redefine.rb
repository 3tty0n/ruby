class Pad < String; end
class Bag < Array
  def own(n, at, step)
    total = 0
    i = 0
    while i < n
      total += sum
      step.call if i == at
      total += sum
      i += 1
    end
    total
  end
end
class Low < Array; end

def width(i, at, step)
  step.call if i == at
  6
end

def pad_loop(text, n, at, step)
  out = nil
  before = 0
  i = 0
  while i < n
    out = text.center(width(i, at, step))
    before += 1 if out == "  ab  "
    i += 1
  end
  [before, out]
end

def between(bag, n, at, step)
  sum = 0
  i = 0
  while i < n
    sum += bag.sum
    step.call if i == at
    sum += bag.sum
    i += 1
  end
  sum
end

def report(label)
  puts "#{label}: #{yield.inspect}"
rescue NoMethodError, ArgumentError => e
  puts "#{label}: #{e.class} #{e.message[/\A[^\n]*/]}"
end

def restore(klass, name)
  klass.send(:remove_method, name)
end

text = Pad.new("ab")
report("warm") { pad_loop(text, 5000, -1, nil) }
report("def from argument") do
  pad_loop(text, 5000, 3000, -> { Pad.class_eval { def center(w) = "ruby #{w}" } })
end
report("remove from argument") do
  pad_loop(text, 5000, 3000, -> { restore(Pad, :center) })
end
report("alias from argument") do
  pad_loop(text, 5000, 3000, -> { Pad.alias_method(:center, :ljust) })
end
report("alias again") do
  pad_loop(text, 5000, 3000, -> { Pad.alias_method(:center, :rjust) })
end
report("remove alias") do
  pad_loop(text, 5000, 3000, -> { restore(Pad, :center) })
end
report("prepend from argument") do
  wrap = Module.new { def center(w) = "[" + super + "]" }
  pad_loop(text, 5000, 3000, -> { Pad.prepend(wrap) })
end

bag = Bag[1, 2, 3]
report("sum") { between(bag, 5000, -1, nil) }
report("def between") do
  between(bag, 5000, 3000, -> { Bag.class_eval { def sum = 100 } })
end
report("remove between") do
  between(bag, 5000, 3000, -> { restore(Bag, :sum) })
end
report("alias between") do
  between(bag, 5000, 3000, -> { Bag.alias_method(:sum, :max) })
end
report("alias back") do
  between(bag, 5000, 3000, -> { Bag.alias_method(:sum, :min) })
end
report("include between") do
  between(Low[4, 5], 5000, 3000, lambda {
    extra = Module.new { def sum = 7 }
    Low.include(extra)
    Low.prepend(extra)
  })
end
report("private between") do
  bag.own(5000, 3000, -> { Bag.send(:private, :sum) })
end
report("public again") do
  Bag.send(:public, :sum)
  between(bag, 5000, -1, nil)
end
report("undef between") do
  between(bag, 5000, 3000, -> { Bag.send(:undef_method, :sum) })
end

def turn(list, n, at)
  out = nil
  i = 0
  while i < n
    Array.class_eval { alias_method :rotate, :take } if i == at
    out = list.rotate(2)
    i += 1
  end
  out
end
report("rotate") { turn([1, 2, 3], 5000, -1) }
report("rotate taken") { turn([1, 2, 3], 5000, 3000) }

def arity(list, n)
  i = 0
  while i < n
    i == n - 1 ? list.push(1).transpose(i) : list.reverse
    i += 1
  end
end
report("arity") { arity([1], 5000) }
