class String
  def camel = gsub(/_([a-z]*)/) { $1.capitalize }
  def camel!
    gsub!(/_([a-z]*)/) { $~[1].capitalize }
    self
  end
  def scanned
    out = []
    scan(/[a-z]+/) { out << $~[0] << $` }
    out
  end
  def lazily = proc { |x| x =~ /b(.)/; [$1, $~ && $~.begin(0)] }
  def nested = gsub(/_([a-z]*)/) { [$1].map { |x| $1 + x }.first }
end

RubyVM::InstructionSequence.compile(<<~RUBY).eval
  class Caller
    def camel(s) = s.camel
    def camel!(s) = s.camel!
    def scanned(s) = s.scanned
    def lazily(s) = s.lazily.call(s)
    def nested(s) = s.nested
    def through_c(s) = [s].map(&:camel).first
    def through_block(s) = [s].map { |x| x.camel }.first
    def through_send(s) = s.public_send(:camel)
  end
RUBY

CASES = %i[camel camel! scanned lazily nested through_c through_block through_send]
CASES.each { |how| p [how, Caller.new.public_send(how, +"ab_cde_fg")] }
200.times { CASES.each { |how| Caller.new.public_send(how, +"ab_cde_fg") } }
CASES.each { |how| p [how, Caller.new.public_send(how, +"ab_cde_fg")] }
p Fiber.new { Caller.new.camel(+"x_y") }.resume
