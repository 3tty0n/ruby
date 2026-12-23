class Names
  def plain = :plain
  define_method("caf\u00e9") { :accent }
  define_method("odd name") { :odd }
  def on_1 = :one
  def on_2 = :two
  def x=(v)
    @x = v
  end

  def method_missing(name, *args)
    name.to_s.start_with?("lost") ? [name, args] : super
  end

  def respond_to_missing?(*) = true
end

def call(o, name, *args)
  o.send(name, *args)
end

def run
  o = Names.new
  out = ["plain", "caf\u00e9", "odd name", "on_#{1}", "on_#{2}", :"on_#{2}",
         "lost#{rand(1)}", :"lost_#{1}"].map { |n| call(o, n) }
  out << call(o, "x=", 4) << call(o, "plain".b) << o.public_send("on_" + "1")
  out << (call(o, "\xff".dup.force_encoding("UTF-8")) rescue $!.class)
  out << (call(o, 5) rescue $!.class) << (call(o, nil) rescue $!.class)
end

first = run
300.times { raise "changed" unless run == first }
p first
300.times do |i|
  Names.define_method("made_#{i}") { i }
  raise "made" unless call(Names.new, "made_#{i}") == i
  raise "made sym" unless call(Names.new, :"made_#{i}") == i
end
