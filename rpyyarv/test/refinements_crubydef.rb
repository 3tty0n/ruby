# Required by test/refinements_probe.rb. The super beside refine keeps this
# file in CRuby, so CRuby compiles these refined bodies; the probe uses them
# from a file RPyYARV runs.
class SBase
  def greet(x = 1, k: 2) = "base#{x}#{k}"
  def each_two = [yield(1), yield(2)]
end
module SRef
  refine SBase do
    def greet(x = 1, k: 2) = "refined(" + super + ")"
    def each_two = super { |v| v * 10 }
    def blk(&b) = b.call(5)
  end
  refine Integer do
    def to_proc = proc { |v| v * self }
  end
end
