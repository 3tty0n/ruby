module Between
  refine Ground do
    def m(s) = "r#{s}"
  end
  refine Holding do
    def field = :refined
  end
end

module Uses
  using Between
  def self.direct(o) = o.m(1)
  def self.field(o) = o.field
end
