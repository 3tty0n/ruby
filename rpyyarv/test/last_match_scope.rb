def quiet = "abc" =~ /b/
def reads = [$~, $1]
def sets = ("xyz" =~ /(y)/; $1)
def yields = ("inner" =~ /(n+)/; yield)
def yields_and_reads
  "inner" =~ /(n+)/
  r = yield
  [r, $1]
end
def hands(&b) = b
def fails = ("abc" =~ /b/; raise "x")
def nested(n) = n == 0 ? $~ : ("n#{n}" =~ /(\d)/; [nested(n - 1), $1])
define_method(:dyn) { "dyn" =~ /(y)/ }

class Named
  def <=>(o) = ("cmp" =~ /(m)/; 0)
  include Comparable
  def ==(o) = ("eq" =~ /(q)/; true)
  def to_s = ("to_s" =~ /(_)/; "s")
  def coerce(o) = ("co" =~ /(o)/; [1, 2])
  def method_missing(n, *a) = ("mm" =~ /(m)/; n)
  def respond_to_missing?(*) = true
  def each = ("each" =~ /(ea)/; yield 1; yield 2)
  include Enumerable
  attr_accessor :v
end

class Tail < Named
  def to_s = ("tail" =~ /(t)/; super + $1)
end

def scenes
  out = []
  look = ->(name) { out << [name, $~ && $~[0], $1] }
  "zz" =~ /(z)/
  look[:own]
  quiet
  look[:method]
  sets
  look[:reader]
  out << [:fresh, reads]
  yields { look[:block_before]; "block" =~ /(l)/ }
  look[:block_after]
  out << [:both, yields_and_reads { "q" =~ /(q)/; $1 }]
  look[:both_after]
  begin
    fails
  rescue
    look[:raised]
  end
  dyn
  look[:bmethod]
  o = Named.new
  o == 1
  look[:operator]
  "#{o}"
  look[:to_s]
  Tail.new.to_s
  look[:super]
  o.whatever
  look[:missing]
  [o, o].sort
  look[:host_calls]
  [o, o].min
  o.map { |x| look[:"each#{x}"]; "m#{x}" =~ /(\d)/ }
  look[:map]
  %w[a b].map(&:to_s)
  [o].map(&:to_s)
  look[:symbol]
  o.v = 3
  o.v
  look[:attr]
  o.send(:to_s)
  o.public_send(:to_s)
  o.method(:to_s).call
  look[:sent]
  "a_b" .gsub(/_(.)/) { look[:gsub]; quiet; look[:gsub_call]; $1 }
  look[:gsub_after]
  [1].each { "in" =~ /(i)/ }
  look[:own_block]
  k = hands { "kept" =~ /(k)/ }
  k.call
  look[:kept]
  "zz" =~ /nope/
  look[:cleared]
  out
end

def escaped
  "esc" =~ /(s)/
  [proc { $1 }, proc { "later" =~ /(l)/ }]
end

def lasting = ("last" =~ /(as)/; quiet; [Regexp.last_match(0), Regexp.last_match[1]])
def swapped = ("ab" =~ /(a)/; $~ = nil; quiet; $~)

def looped
  n = 0
  i = 0
  while i < 3000
    "a#{i}" =~ /(\d+)/
    quiet
    n += $1.to_i
    i += 1
  end
  n
end

def garbage = (GC.start; "g" * 100 =~ /(g+)/; GC.start)

def across_gc
  "held#{1}" =~ /(d\d)/
  garbage
  $1
end

"top" =~ /(o)/
quiet
p $~[0], $1
scenes.each { |s| p s }
p nested(3)
read, write = escaped
p read.call
write.call
p read.call
p lasting, swapped, looped, across_gc
p Fiber.new { reads }.resume, $1
400.times { scenes }
p scenes.map(&:last)
