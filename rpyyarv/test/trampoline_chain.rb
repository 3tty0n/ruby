require_relative "trampoline_delegate"

class DelegatedSub < DelegatedBase
  def label
    "sub"
  end
end
