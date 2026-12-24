# frozen_string_literal: true

# The host's collector runs its hooks deeper on the stack than guest code gets.

class Text
  def initialize(n) = @n = n
  def to_s = "t#{$walk.call(@n)}"
end

class Missing
  def method_missing(_name, n) = $walk.call(n)
  def respond_to_missing?(*) = true
end

PATHS = {
  sort_by: ->(n) { [2, 1].sort_by { |_| $walk.call(n) } },
  gsub: ->(n) { 'ab'.gsub(/a/) { $walk.call(n).to_s } },
  to_s: ->(n) { ['x', Text.new(n)].join },
  hash_default: ->(n) { Hash.new { |_, k| $walk.call(k) }.values_at(n) },
  inject: ->(n) { [1, 2].each_slice(1).inject { |_, _| $walk.call(n) } },
  method_missing: ->(n) { [n].map(&Missing.new.method(:anything)) }
}

def descend(path, collect_from)
  $depth = 0
  $kept = []
  $walk = lambda do |n|
    $depth = n
    GC.start if n >= collect_from
    kept = "kept #{n}"
    $kept << kept
    path.call(n + 1)
    kept
  end
  $walk.call(1)
  :returned
rescue SystemStackError => e
  e.class
end

PATHS.each do |name, path|
  first = descend(path, 1 << 30)
  deepest = $depth
  second = descend(path, deepest - 4)
  GC.start
  whole = $kept.each_with_index.all? { |s, i| s == "kept #{i + 1}" }
  STDERR.puts "#{name}: #{deepest}" if ENV['DEPTHS']
  puts "#{name}: #{first} #{second} #{deepest > 200} #{$depth > deepest - 4} #{whole}"
end
