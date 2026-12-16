require_relative 'refinements_def'
using Doubler

class BridgeMutation
  def change(a, s, i)
    a << i if i == 8000
    a.define_singleton_method(:length) { 99 } if i == 12000
    s.define_singleton_method(:size) { 77 } if i == 16000
  end
end
