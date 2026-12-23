require_relative "visibility_refined_defs"
using Shown

def told
  yield
rescue NoMethodError => e
  [e.class, e.message.gsub(/0x\h+/, "0x"), e.name]
end

pl = Plate.new
4.times do
  p pl.show, told { pl.cover }, told { pl.guard }, told { pl.inner }, told { pl.fence }
  p pl.send(:inner), told { pl.public_send(:inner) }, told { pl.public_send(:fence) }, told { pl.public_send(:guard) }
  p told { [1, 2].second }, [1, 2, 3].third, told { [1, 2, 3].public_send(:third) }
  p told { pl&.inner }, told { pl.inner(*[]) }, told { pl.guard(*[]) }
end
