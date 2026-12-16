module Doubler
  refine Integer do
    def doubled
      self * 2
    end
  end
end
