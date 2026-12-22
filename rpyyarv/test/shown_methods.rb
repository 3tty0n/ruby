def try
  yield
rescue NameError
  :hidden
end

class Base
  def tail = [:object]
end

class Origin < Base
  def tail = [:origin, *super]
  private def quiet = [:quiet]
  def loud = :loud
  def loud2 = :unmarked
  attr_reader :at
  attr_accessor :rw
  def initialize = @at = @rw = 1
  define_method(:bm) { |x = 1| [:bm, x] }
end

class Shown < Origin
  public :tail, :quiet
  private :loud, :at, :bm
  def call_loud = loud
  def call_at = at
  def call_bm = bm(4)
end

s = Shown.new
warm = nil
3000.times { warm = [s.tail, s.quiet, s.call_loud, s.call_at, s.call_bm] }
p warm
p try { s.loud }, try { s.at }, try { s.bm }

class Origin
  def tail = [:origin2, *super]
  private def quiet = [:quiet2]
  def loud = :loud2
end
p s.tail, s.quiet, s.call_loud, try { s.loud }

class Below < Shown; def tail = [:below, *super]; end
p Below.new.tail

class Origin; undef loud; end
p try { s.call_loud }

module Between; def tail = [:between, *super]; end
class Shown; include Between; end
p s.tail
module Front; def tail = [:front, *super]; end
class Origin; prepend Front; end
p s.tail

class Guarded < Origin
  protected :quiet, :loud2, :rw
  def ask(o) = [o.quiet, o.loud2, o.rw]
end
class Origin; def ask_guarded(o) = o.quiet; end
guarded = Guarded.new
p try { guarded.quiet }, try { guarded.loud2 }, try { guarded.rw }
3000.times { guarded.ask(guarded) }
p guarded.ask(Guarded.new), try { Origin.new.ask_guarded(guarded) }

class Maker; def self.make = :make; end
class Quiet < Maker
  private_class_method :make
  def self.call_make = make
end
p try { Quiet.make }, Quiet.call_make
class Maker; def self.make = :make2; end
p Quiet.call_make

class Aliased < Origin
  alias other bm
  private :other
  def call_other = other(5)
end
p try { Aliased.new.other }, Aliased.new.call_other

class Twice < Quiet; class << self; public :make; end; end
p Twice.make
