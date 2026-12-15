# Required by test/refinements_shared.rb. The super beside refine keeps this
# file in CRuby: CRuby defines the refinement of a C method that the
# requiring file has already sent hot through the resolved host callee.
module SharedCRubyRef
  refine SharedCRubyMax do
    def max = [:crubydef, super]
  end
end
