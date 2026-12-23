Pair = Struct.new(:cell, :other)

GUEST = {
  none: ["g0", ""], one: ["g1", "1"], four: ["g4", "1, 2, 3, 4"], keywords: ["gk", "1, k: 2"],
  splat: ["g4", "1, *THREE"], block: ["gb", "1", "{ |x| x + 1 }"], operator: ["+", "1"],
  index: ["[]", "1"], order: ["<", "1"], same: ["==", "1"], unary: ["-@", ""],
  store: ["g=", "1"], change: ["g=", "1"], keysplat: ["gk", "1, **KEYS"], blockarg: ["gb", "1, &ADD"]
}
NATIVE = {
  none: ["size", ""], one: ["at", "1"], four: ["insert", "1, 2, 3, 4"], keywords: ["pack", "'C*', buffer: +''"],
  splat: ["insert", "1, *THREE"], block: ["map", "", "{ |x| x + 1 }"], operator: ["+", "[1]"],
  index: ["[]", "1"], order: ["<=>", "[1]"], same: ["==", "[7, 8]"], bang: ["empty?", ""],
  native: ["first", ""], frozen: ["frozen?", ""], blockarg: ["each_slice", "1, &ADD"]
}
FIELD = { none: ["cell", ""], store: ["cell=", "1"], change: ["cell=", "1"], splat: ["cell", "*[]"], one: ["cell", "1"] }
THREE = [2, 3, 4]
KEYS = { k: 5 }
ADD = proc { |x| x }

BODIES = <<~RUBY
  def g = 10
  def g0 = [:g0]
  def g1(a) = [:g1, a]
  def g4(a, b, c, d) = [:g4, a, b, c, d]
  def gk(a, k: 0) = [:gk, a, k]
  def gb(a) = [:gb, yield(a)]
  def +(o) = [:plus, o]
  def [](o) = [:at, o]
  def <(o) = [:less, o]
  def ==(o) = [:same, o]
  def -@ = [:minus]
  def g=(v)
    @g = v
  end
RUBY
BLOCKS = BODIES.scan(/def (\S+?)(?:\(([^)]*)\))? = (.*)$/).filter_map do |name, params, body|
  "define_method(:#{name}) { |#{params}| #{body} }" unless name == "gb"
end.join("\n") + "\ndefine_method(:g=) { |v| @g = v }"
MISSING = "def method_missing(name, *args, **kw, &b) = [:missing, name, args, kw, b&.call(3)]\n" \
          "def respond_to_missing?(name, all) = all"
FALLING = "def method_missing(name, ...) = super"

KINDS = {
  guest: [GUEST, -> { Class.new { class_eval(BODIES) } }],
  block: [GUEST.except(:block, :blockarg), -> { Class.new { class_eval(BLOCKS) } }],
  native: [NATIVE, -> { Class.new(Array) { def initialize = super([7, 8]) } }],
  field: [FIELD, -> { Class.new { attr_accessor :cell; def initialize = @cell = 9 } }],
  struct: [FIELD, -> { Class.new(Pair) { def initialize = super(9, 8) } }],
  missing: [GUEST, -> { Class.new { class_eval(BODIES + MISSING) } }],
  falling: [GUEST, -> { Class.new { class_eval(BODIES + FALLING) } }],
  native_missing: [NATIVE, -> { Class.new(Array) { class_eval(MISSING); def initialize = super([7, 8]) } }],
  kernel: [{ one: ["puts", ":never"], none: ["Array", "nil"], four: ["format", "'%d', 1"], splat: ["Integer", "*['4']"],
             same: ["block_given?", ""], order: ["initialize", ""],
             index: ["respond_to_missing?", ":a, true"] }, -> { Class.new }]
}

def aliased(shapes) = shapes.transform_values { |mid, *rest| [mid =~ /\A\w+\z/ ? "al_#{mid}" : mid, *rest] }

def give(klass, visibility, shapes, how)
  mids = shapes.values.map(&:first).uniq
  mids -= ["initialize", "respond_to_missing?"] if visibility == :public
  case how
  when :own
    klass.send(visibility, *mids)
  when :alias
    mids.each { |m| klass.alias_method(m, m.delete_prefix("al_")) if m.start_with?("al_") }
    klass.send(visibility, *mids)
  when :below
    klass = Class.new(klass)
    klass.send(visibility, *mids)
  end
  klass
end

def call_text(recv, mid, args, block)
  dot = recv ? "#{recv}." : ""
  case mid
  when "[]" then recv ? "#{recv}[#{args}]" : "send(:[], #{args})"
  when "+", "<", "==", "<=>" then recv ? "#{recv} #{mid} #{args}" : "send(:#{mid}, #{args})"
  when "-@" then "-#{recv || "self"}"
  when /=\z/ then "#{recv || "self"}.#{mid} #{args}"
  else "#{dot}#{mid}(#{args}) #{block}"
  end
end

def texts(shape, mid, args, block)
  sent = args.empty? ? "" : ", #{args}"
  change = ->(r) { "#{r}.#{mid} #{r}.#{mid.delete_suffix("=")} + 1".sub("= ", " = ") }
  plain = shape == :change ? change : ->(r) { call_text(r, mid, args, block) }
  safe = mid =~ /\A[a-z]\w*[?=]?\z/i ? (mid.end_with?("=") ? "o&.#{mid} #{args}" : "o&.#{mid}(#{args}) #{block}") : "o&.#{mid}(#{args})"
  {
    explicit: ["other", plain.("o")],
    kin: ["kin", plain.("o")],
    itself: ["self", plain.("self")],
    implicit: ["self", mid.end_with?("=") && !%w[==].include?(mid) ? plain.("self") : call_text(nil, mid, args, block)],
    safe: ["other", safe],
    send: ["other", "o.send(:#{mid}#{sent}) #{block}"],
    raw_send: ["other", "o.__send__(\"#{mid}\"#{sent}) #{block}"],
    public_send: ["other", "o.public_send(:#{mid}#{sent}) #{block}"],
    kin_public_send: ["kin", "o.public_send(:#{mid}#{sent}) #{block}"],
    own_public_send: ["self", "public_send(:#{mid}#{sent}) #{block}"],
    responds: ["other", "[o.respond_to?(:#{mid}), o.respond_to?(:#{mid}, true)]"]
  }
end

def shown(v, o)
  case v
  when Proc, Binding then v.class
  when String, Symbol, Integer, true, false, nil then v
  when Array then v.equal?(o) ? [:itself, v.to_a.size] : v.map { |x| shown(x, o) }
  when Hash then v
  else v.equal?(o) ? :itself : v.class.name.to_s
  end
end

def attempt(o)
  shown(yield, o)
rescue NoMethodError, NameError, ArgumentError => e
  told = e.message.gsub(/0x\h+/, "0x")
  return [e.class, told] unless e.is_a?(NameError)
  [e.class, told, e.name, (e.receiver.equal?(o) rescue :none), (e.args.size if e.is_a?(NoMethodError))]
end

class Other; end

def cell(klass, shape, from, text)
  name = :"try_#{shape}_#{from}_#{text.hash.abs}"
  home = text.first == "other" ? Other : klass
  home.class_eval("def #{name}(o) = (#{text.last})")
  ->(o) { attempt(o) { (home == Other ? OTHER : text.first == "self" ? o : o.class.allocate).__send__(name, o) } }
end

OTHER = Other.new
HEAT = (ENV["HEAT"] || 3).to_i
only = ENV["ONLY"]&.split(",")

KINDS.each do |kind, (shapes, make)|
  next if only && !only.include?(kind.to_s)
  %i[own alias below].each do |how|
    next if how == :alias && kind == :kernel
    next if how != :own && !%i[guest native].include?(kind)
    %i[private protected public].each do |visibility|
      wanted = how == :alias ? aliased(shapes) : shapes
      klass = give(make.call, visibility, wanted, how)
      wanted.each do |shape, (mid, args, block)|
        texts(shape, mid, args, block).each do |from, text|
          run = cell(klass, shape, from, text)
          seen = []
          HEAT.times { seen |= [run.call(klass.new)] }
          puts "#{kind} #{how} #{visibility} #{shape} #{from}: #{seen.map(&:inspect).join(" THEN ")}"
        end
      end
    end
  end
end
