def refusal
  yield
rescue TypeError, NoMethodError => e
  [e.class, e.message]
end

def rescued_by(pattern)
  raise ArgumentError, "inner"
rescue pattern
  :matched
end

def rescued_by_each(patterns)
  raise ArgumentError, "inner"
rescue *patterns
  :matched
end

[7, nil, "text", :sym].each do |pattern|
  p(refusal { rescued_by(pattern) })
  p(refusal { rescued_by_each([TypeError, pattern]) })
  p(refusal { rescued_by_each([ArgumentError, pattern]) })
  p(refusal { eval("begin; raise 'a'; rescue pattern; end") })
end

local = 1
p(refusal { eval("super; local") })
p(refusal { eval("super(local)") })
p(refusal { eval("super(local, &nil)") })

class Below
  def go(value) = eval("super(value)")
end
class Ground
  def go(value) = [:ground, value]
end
class Floor < Ground
  def go(value) = eval("super(value)")
end
p Floor.new.go(3)
p(refusal { Below.new.go(3) }.first)

def yields = yield
p((yields rescue [$!.class, $!.message, $!.reason]))
p((eval("yields; local") rescue [$!.class, $!.message, $!.reason]))
p yields { :given }
