NAMES = %i[m n h]
$depth = 0

def deeper
  $depth += 1
  raise ArgumentError, "deep" if $depth > 12
  yield
ensure
  $depth -= 1
end

module Root
  def m(s) = "[m#{s}]"
  def n(s) = "[n#{s}]"
end

class Fuzz
  def initialize(seed, steps, keep)
    @rng = Random.new(seed)
    @steps = steps
    @keep = keep
    @mods = Array.new(6) { Module.new }
    ground = Class.new { include Root }
    middle = Array.new(2) { Class.new(ground) }
    @classes = [ground, *middle, *Array.new(4) { |i| Class.new(middle[i % 2]) }]
    @classes.each { |k| k.class_eval(CALLS) }
    @objs = @classes.map(&:new)
    @single = {}.compare_by_identity
    @log = []
  end

  CALLS = NAMES.map { |x| "def call_#{x}(s) = #{x}(s)\ndef ask_#{x}(o, s) = o.#{x}(s)\n" }.join

  def pick(list) = list[@rng.rand(list.size)]

  def body(kind, name, tag, other)
    case kind
    when 0 then "def #{name}(s) = \"#{tag}\" + s.to_s"
    when 1, 2 then "def #{name}(s) = deeper { \"#{tag}\" + super }"
    when 3 then "def #{name}(s) = deeper { \"#{tag}\" + super(s) }"
    else "def #{name}(s) = deeper { \"#{tag}\" + #{other}(s) }"
    end
  end

  def step(t)
    op = @rng.rand(20)
    mod = pick(@mods)
    klass = pick(@classes)
    place = @rng.rand(3) == 0 ? klass : mod
    obj = pick(@objs)
    name = pick(NAMES)
    other = pick(NAMES)
    kind = @rng.rand(5)
    return if @keep && !@keep.include?(t)
    @log << [t, op]
    text = body(kind, name, "#{t}.", other)
    @single[obj] = true if op == 16 || op == 17
    warn describe(t, op, place, klass, mod, obj, name, other, text) if ENV["TRACE"]
    case op
    when 0..3 then place.class_eval(text)
    when 4 then place.define_method(name) { |s| deeper { "#{t}b" + super(s) } }
    when 5 then place.define_method(name) { |s| "#{t}c#{s}" }
    when 6, 7 then place.send(:private, name)
    when 8 then place.send(:protected, name)
    when 9, 10 then place.send(:public, name)
    when 11, 12 then place.send(:alias_method, name, other)
    when 13 then klass.include(mod)
    when 14 then klass.prepend(mod)
    when 15 then (at = @mods.index(mod)) > 0 && mod.include(pick_below(at, kind))
    when 16 then obj.singleton_class.prepend(mod)
    when 17 then obj.singleton_class.class_eval(text)
    when 18 then place.send(:remove_method, name)
    when 19 then place.send(:undef_method, name)
    end
  rescue NameError, ArgumentError => e
    @log << e.class
  end

  WHAT = %w[def def def def bmethod_super bmethod private private protected public public alias alias
            include prepend mod_include singleton_prepend singleton_def remove undef].freeze

  def describe(t, op, place, klass, mod, obj, name, other, text)
    at = @mods.include?(place) ? "M#{@mods.index(place)}" : "C#{@classes.index(place)}"
    "#{t} #{WHAT[op]} at=#{at} class=C#{@classes.index(klass)} mod=M#{@mods.index(mod)} " \
      "obj=#{@objs.index(obj)} #{name} #{other} #{text}"
  end

  def pick_below(at, kind) = @mods[kind % at]

  def ask
    yield
  rescue NameError, ArgumentError => e
    [e.class, e.message[/\A(private|protected|undefined|super)/]]
  end

  def observe(o)
    return if (@single[o] ? o.singleton_class : o.class).ancestors.tally.any? { |_, n| n > 1 }
    NAMES.map do |x|
      kind = [o.respond_to?(x), o.respond_to?(x, true)]
      row = [kind, ask { o.send(:"call_#{x}", 1) }, ask { o.send(x, 2) }, ask { o.method(x).call(3) },
             ask { [4].map(&o.method(x)) }, ask { o.class.instance_method(x).bind_call(o, 5) },
             ask { o.singleton_methods.sort }, ask { o.public_send(x, 6) }, ask { direct(o, x) },
             ask { x.to_proc.call(o, 8) }, ask { [o].map(&x) }]
      row << @objs.values_at(0, 1, -1).map { |peer| ask { peer.send(:"ask_#{x}", o, 9) } }
    end
  end

  def direct(o, x)
    case x
    when :m then o.m(7)
    when :n then o.n(7)
    else o.h(7)
    end
  end

  def run
    @steps.times do |t|
      step(t)
      seen = @objs.map { |o| 2.times { observe(o) }; observe(o) }
      next if @keep && !@keep.include?(t)
      puts "#{t} #{@log.last(2).inspect} #{ENV["VERBOSE"] ? seen.inspect : seen.inspect.sum}"
    end
  end
end

seeds = ARGV.empty? ? (1..6) : [ARGV[0].to_i]
keep = ENV["KEEP"]&.split(",")&.map(&:to_i)
seeds.each do |seed|
  puts "seed #{seed}"
  Fuzz.new(seed, (ENV["STEPS"] || 60).to_i, keep).run
end
