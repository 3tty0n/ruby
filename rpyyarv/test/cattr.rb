# bind_call defines them in CRuby, not as RPyYARV attr entries.
AR = Module.instance_method(:attr_reader)
AA = Module.instance_method(:attr_accessor)

class C
  AR.bind_call(self, :a)
  AA.bind_call(self, :b)
  AR.bind_call(self, :_c)
  alias_method :c, :_c
  remove_method :_c
  AR.bind_call(self, :hidden)
  private :hidden

  def initialize
    @a = 1
    @b = 2
    @_c = 3
    @hidden = 4
  end

  def peek
    hidden
  end
end

def run(o, n)
  r = nil
  n.times do
    o.b = o.b + 1
    r = [o.a, o.b, o.c, o.peek]
  end
  r
end

o = C.new
p run(o, 3000)
begin
  o.a(1)
rescue ArgumentError => e
  puts e.message
end

class C
  alias_method :a, :to_s
end
p run(o, 3000)[0] == o.to_s

class C
  remove_method :a
end
begin
  run(o, 1)
rescue NoMethodError => e
  puts e.message[0, 20]
end
AR.bind_call(C, :a)

module P
  def b
    super && 7
  end
end
C.prepend(P)
p run(o, 3000)

def o.c
  :single
end
p run(o, 3000)

o.freeze
begin
  o.b = 1
rescue FrozenError => e
  puts e.class
end

AA.bind_call(Thread, :state_x)
t = Thread.current
r = nil
3000.times { |i| t.state_x = i; r = t.state_x }
p r
