# Force the mutation through CRuby even with require interception.
require_relative 'refinements_def'
using Doubler

class BridgeMutation
  # Changes header words the JIT reads: the array's length (kept in its
  # flags while embedded), then its class (a singleton class), then the
  # class of the string.
  def change(a, s, i)
    a << i if i == 8000
    a.define_singleton_method(:length) { 99 } if i == 12000
    s.define_singleton_method(:size) { 77 } if i == 16000
  end
end
