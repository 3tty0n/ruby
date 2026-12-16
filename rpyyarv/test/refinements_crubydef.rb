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
