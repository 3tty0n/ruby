class Plain
  def inspect = "#<plain>"
  def to_s = "plain!"
end

NUMBER = 7
NOTHING = nil
OBJECT = Plain.new
TEXT = "text"
SYMBOL = :sym

def refusal
  yield
  :accepted
rescue TypeError => e
  e.message.lines.first.chomp
end

p(refusal { eval("class NUMBER::Nope; end") })
begin
  class NUMBER::Nope; end
rescue TypeError => e
  p e
end
begin
  class NOTHING::Nope; end
rescue TypeError => e
  p e
end
begin
  class OBJECT::Nope; end
rescue TypeError => e
  p e
end
begin
  class TEXT::Nope < String; end
rescue TypeError => e
  p e
end
begin
  class TEXT::Nope < NUMBER; end
rescue TypeError => e
  p e
end
begin
  module NUMBER::Nope; end
rescue TypeError => e
  p e
end
begin
  module NOTHING::Nope; end
rescue TypeError => e
  p e
end
begin
  module OBJECT::Nope; end
rescue TypeError => e
  p e
end
begin
  module TEXT::Nope; end
rescue TypeError => e
  p e
end

[NUMBER, NOTHING, OBJECT, TEXT, SYMBOL, 1.5].each do |scope|
  p(refusal { eval("class scope::Nope; end") })
  p(refusal { eval("class scope::Nope < String; end") })
  p(refusal { eval("module scope::Nope; end") })
  p(refusal { eval("scope::NOPE = 1") })
  p(refusal { eval("scope::NOPE ||= 1") })
  p(refusal { scope::Nope })
  p(refusal { scope::NOPE = 1 })
  p(refusal { scope::NOPE ||= 1 })
  p defined?(scope::Nope)
  p defined?(scope::Nope::Deeper)
  p eval("defined?(scope::Nope)")
end

module Holder
  class Kept; end
  class Hidden; end
  private_constant :Hidden
  module Part; end
  VALUE = 3
end

[
  "class Holder::Kept < String; end",
  "class Holder::Kept < Object; end",
  "class Holder::Part; end",
  "class Holder::VALUE; end",
  "class Holder::Fresh < 7; end",
  "module Holder::Kept; end",
  "module Holder::VALUE; end",
  "class String < Array; end",
  "class String < Object; end",
  "module Holder::Part; end",
].each do |source|
  p [source, refusal { eval(source) }]
  p [source, refusal { eval(source + ";source") }]
end

begin
  class Holder::Hidden; end
rescue NameError => e
  p e.class, e.message
end

module Holder
  class Hidden
    def seen = :reopened
  end
  p Hidden.new.seen
end

autoload :LateScope, File.join(__dir__, "late_scope.rb")
class LateScope
  def two = one + 1
end
p LateScope.new.two
