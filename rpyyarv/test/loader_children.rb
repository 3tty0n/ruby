# frozen_string_literal: true

def m(x) = yield(x)

a = m(1) {|x| m(x) {|y| y + 1 } + m(x) {|y| y + 2 } }; b = [m(1) {|x| x }, m(1) {|x| x }, m(2) {|x| -x }]
p a, b
p [->(x) { x + 1 }, ->(x) { x + 2 }, ->(x) { x + 1 }].map {|f| f.(10) }

def self.define(n) = 3.times {|i| define_singleton_method("#{n}#{i}") { [n, i] } }
%w[q r].each {|n| define(n) }
p q0, q2, r1

4.times {|i| eval("define_singleton_method(:e#{i}) { [1].map { |v| v + #{i} } }; define_singleton_method(:f#{i}) { [2].map { |v| v * #{i} } }") }
p e0, e3, f1, f3
p eval('[proc { 1 }, proc { 2 }, proc { 1 }].map(&:call)')

def kw(a, b = [1].map { |v| v + a }, c: [2].map { |v| v * a }, d: proc { a }, **o)
  r = [b, c, d.call]
  r << [3].map { |v| v - a }
rescue TypeError then [:t, [a].map { |v| v.class }]
rescue ZeroDivisionError then [:z, [a].map { |v| v.class }]
else r << [4].map { |v| v + a }
ensure [5].each { |v| $ens = [v, a] }
end
p kw(1), $ens, kw(2, 0, d: -> { 7 }), $ens
p kw("s", 0, c: 0), $ens
p kw(1, d: proc { 1 / 0 }), $ens

class Deep
  [1, 2].each {|i| [3, 4].each {|j| define_method("d#{i}#{j}") { [i, j].map {|k| [k].map {|l| l * i } } } } }; def x = [1].map { _1 }; def y = [1].map { it + 1 }
  class << self; def s = [1].map {|v| v }; def t = [1].map {|v| -v }; end
end
d = Deep.new
p d.d13, d.d24, d.x, d.y, Deep.s, Deep.t

i = 0
while (i += 1) < 3 do begin; [i].each {|v| next if v == 1; break } ; p i; ensure p((begin; [i].map {|v| v / 0 }; rescue => e; e.class; end)); end; end
p((for z in [1, 2] do [z].each {|w| p w } end))
p ["YARVInstructionSequence/SimpleDataFormat", 4, 0, 1].size, [m(1) { 5 }], ["YARVInstructionSequence/SimpleDataFormat"].first.size
BEGIN { p [0].map {|v| v } }

require 'erb'
t = ERB.new("<% [1,2].each do |v| %><%= [v].map { |w| w + 1 }.first %><%= [v].map { |w| w + 2 }.first %>;<% end %>")
puts t.result(binding)
