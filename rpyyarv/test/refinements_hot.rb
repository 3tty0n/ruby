# Hot refined sends, then the refinement or the class changes under them.
module HotRef; refine(Integer) { def hv = 1 }; end
module HotUser
  using HotRef
  def self.run(n)
    s = 0
    i = 0
    while i < n
      s += i.hv
      i += 1
    end
    s
  end
end
r = [HotUser.run(30000), HotUser.run(30000)]
module HotRef; refine(Integer) { def hv = 2 }; end
r << HotUser.run(30000)
module HotRef; refine(Integer) { remove_method :hv }; end
r << (begin; HotUser.run(10); rescue NoMethodError; :nomethod; end)
class Integer; def hv = 3; end
r << HotUser.run(30000)
module HotRef; refine(Integer) { def hv = 4 }; end
r << HotUser.run(30000)
class Integer; remove_method :hv; end
r << HotUser.run(30000)
p r
class HB; def m = :hb; end
class HS < HB; end
module HRef; refine(HB) { def m = :refined }; end
module HU
  using HRef
  def self.run(o, n)
    x = nil
    n.times { x = o.m }
    x
  end
end
r = [HU.run(HS.new, 30000), HU.run(HB.new, 30000)]
class HS; def m = :hs_own; end
r << HU.run(HS.new, 30000) << HU.run(HB.new, 30000)
class HB; def m = :hb2; end
r << HU.run(HB.new, 30000)
p r
