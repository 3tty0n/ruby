class Fault < StandardError; end

class Asked
  def respond_to_missing?(name, all) = $armed ? raise(Fault, name.to_s) : false
  def own = defined?(helper())
end

class Overridden
  def respond_to?(*) = $armed ? raise(Fault, "respond_to?") : true
end

class Entry
  def to_path = $armed ? raise(Fault, "to_path") : "/nonexistent"
end

def attempt
  yield
rescue Fault => e
  e.message
end

autoload :Bare, "exit_defined_bare"
module Scope; autoload :Named, "exit_defined_named"; end
$LOAD_PATH.unshift(Entry.new)

def all
  asked = Asked.new
  over = Overridden.new
  [attempt { defined?(asked.thing) }, attempt { asked.own },
   attempt { defined?(over.thing) }, attempt { defined?(Bare) },
   attempt { defined?(Scope::Named) }]
end

p 300.times.map { all }.uniq
$armed = true
p 300.times.map { all }.uniq
