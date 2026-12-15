# Force the mutation through CRuby even with require interception.
# RPyYARV runs `using` itself now; the super beside it keeps this whole
# file in CRuby (loader.py, check_refinement_call).
require_relative 'refinements_def'
using Doubler

class ReceiverMutation
  def initialize
    super
  end

  def change(receiver, i)
    if i == 3000
      receiver.define_singleton_method(:length) { 17 }
      receiver.define_singleton_method(:[]) { |index| 19 }
    end
    receiver << i if i == 2000
  end
end
