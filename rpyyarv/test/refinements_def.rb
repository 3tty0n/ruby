# Required by test/refinements.rb: a refinement defined in one file and
# activated by `using` in another (refinements_use.rb).
module Doubler
  refine Integer do
    def doubled
      self * 2
    end
  end
end
