# super under refinements: CRuby keeps this file (rpyyarv delegates it).
class SupBase; def greet; "base"; end; end
module SupRef
  refine SupBase do
    def greet; "refined(" + super + ")"; end
  end
end
class SupKid < SupBase
  def greet; "kid<" + super + ">"; end
end
module SupUser
  using SupRef
  class SupKid2 < SupBase
    def greet; "kid2<" + super + ">"; end
  end
  def self.run
    [SupBase.new.greet, SupKid.new.greet, SupKid2.new.greet]
  end
end
p SupUser.run
p SupBase.new.greet
