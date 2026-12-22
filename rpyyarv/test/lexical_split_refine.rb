module Loud
  refine String do
    def shout(n) = upcase + "!" * n
    def +(o) = "<#{self}|#{o}>"
  end
end
module Plain
  def self.run(s) = s.respond_to?(:shout)
end
using Loud
def nested(k)
  a = "a#{k}"; keep = "keep#{k}" * 3
  out = []
  [1, 2].each do |x|
    b = "b#{x}"
    [3].each do |y|
      c = a.shout(y) + b
      a = "a#{k}#{x}"
      out << c << keep
    end
  end
  a << "z"
  [out, a, keep]
end
def once_in(k)
  loc = "r#{k}" * 5
  r = [1, 2].map { |x| t = "t#{x}#{loc}"; /#{t.shout(1)}-#{loc}/o }
  [r[0].equal?(r[1]), r[0].source, loc]
end
def retried(k)
  tries = 0; acc = "s"; priv = "p#{k}" * 4
  begin
    tries += 1
    [1].each { acc = acc.shout(1) + "#{tries}" ; raise ArgumentError, acc if tries < 3 }
  rescue ArgumentError => e
    acc = e.message
    retry
  ensure
    priv = priv.shout(1)
  end
  [tries, acc, priv, e&.message]
end
def maker(k)
  hidden = "h#{k}" * 4; seen = 0
  Class.new { define_method(:go) { |z| seen += 1; [hidden.shout(z), seen] } }
end
h = 0
first = once_in(0)
400.times do |k|
  n = nested(k); r = retried(k); m = maker(k).new
  g = [m.go(1), m.go(2)]
  raise "once" unless once_in(k)[1] == first[1]
  s = [n, r, g].inspect
  h = (h * 31 + s.sum + s.size) % 1_000_000_007
  puts s if k % 133 == 0
  GC.compact if k % 100 == 50
end
p first, Plain.run("x"), h
