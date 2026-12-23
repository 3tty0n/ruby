ROUNDS = 40

def churn
  GC.start
  GC.compact
  Array.new(2000) { |i| [i, i.to_s] }
end

class Holder
  def each_twice = [yield(1), yield(2)]
  def raising(n) = raise(ArgumentError, "n#{n}")
end

holder = Holder.new
kept = []
ROUNDS.times do |i|
  holder.instance_eval("def ev#{i}(x) = [x, #{i}].map { |v| v + #{i} }", "ev#{i}.rb", 1)
  Holder.class_eval("def ce#{i}(x); yield x + #{i}; rescue ZeroDivisionError => e; e.message.size + #{i}; end")
  Holder.define_method("dm#{i}") { |x = i| [x, i].sort_by { |v| -v } }
  kept << eval("proc { |x| [x].each_with_object([]) { |v, acc| acc << v * #{i} } }")
  eval("Object.new.instance_eval { [#{i}].map { |v| v } }; class Dropped#{i % 3}; def gone = #{i}; end")
  churn if i % 10 == 9
end
churn

sum = 0
ROUNDS.times do |i|
  sum += holder.send("ev#{i}", 1).sum
  sum += holder.send("ce#{i}", 1) { |v| v * 2 }
  sum += holder.send("ce#{i}", 1) { |v| v / 0 }
  sum += holder.send("dm#{i}").sum
  sum += kept[i].call(2).sum
end
p sum
p (0..2).map { |i| Object.const_get("Dropped#{i}").new.gone }

churn
methods = (0...ROUNDS).map { |i| holder.method("ev#{i}") }
churn
p methods.map(&:arity).uniq, methods.map(&:source_location).last
p methods.map(&:parameters).uniq
p (1..3).map(&methods[5]), [3, 1, 2].sort_by(&kept[3])
p kept.map(&:source_location).uniq.size

p Holder.instance_method(:dm7).bind_call(holder, 9)
p [4, 5].map(&holder.method(:dm3).to_proc)
begin
  [1].each { |v| churn; holder.raising(v) }
rescue ArgumentError => e
  churn
  p e.message
end

$holder = holder
$rounds = ROUNDS
worker = eval('Thread.new { (0...$rounds).sum { |i| GC.compact if i == 5; $holder.send("ev#{i}", 2).sum + $holder.send("ce#{i}", 3) { |v| v } } }')
p worker.value

ROUNDS.times { |i| Holder.send(:remove_method, "ce#{i}") }
churn
p holder.each_twice { |v| churn; v + 1 }
p holder.respond_to?(:ce3), holder.dm9
