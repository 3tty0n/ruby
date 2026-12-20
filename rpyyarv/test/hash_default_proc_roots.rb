N = 3000

def churn = (a = []; 20.times { a << "x" * 200 }; a.size)

def run(name)
  bad = 0
  N.times { |i| bad += 1 unless yield(i) }
  puts "#{name} #{bad}"
end

run("proc default") do |i|
  h = Hash.new { |hh, k| churn; [hh.size, k, "d#{i}"] }
  h[:a] == [0, :a, "d#{i}"] && h["s#{i}"] == [0, "s#{i}", "d#{i}"]
end

run("storing default") do |i|
  h = Hash.new { |hh, k| churn; hh[k] = "v#{k}" }
  h[i] == "v#{i}" && h.size == 1
end

run("lambda default") do |i|
  h = Hash.new(&->(hh, k) { churn; "l#{k}" })
  h[i] == "l#{i}"
end

run("nested default") do |i|
  outer = Hash.new { |hh, k| churn; "o#{k}" }
  inner = Hash.new { |hh, k| churn; outer[k] + "i" }
  inner[i] == "o#{i}i"
end

h = Hash.new do |hh, k|
  junk = Array.new(50) { |i| "junk#{i}" * 3 }
  GC.start
  GC.compact if GC.respond_to?(:compact) && k.end_with?("0")
  hh[k] = [k, junk.size, k.upcase]
end
out = []
200.times do |i|
  out << h["key#{i % 37}"]
end
p out.size, out.last, h.size, h["key3"]
class OH < Hash
  alias_method :_get, :[]
  protected :_get
  def get(k) = _get(k)
end
parent = OH.new { |hh, k| GC.start; "p#{k}" * 2 }
child = OH.new { |hh, k| parent.get(k) }
p (1..50).map { |i| child.get("c#{i}") }.last
