a = [3, 1, 2]
s = 0
2000.times { s += a.max + a.sum }
module Ref
  refine Array do
    def max = 7
  end
end
using Ref
2000.times { s += a.max }
p [:refine, s]

module Unused
  refine Array do
    def sum = 9
  end
end
2000.times { s += a.sum }
p [:unused, s]
