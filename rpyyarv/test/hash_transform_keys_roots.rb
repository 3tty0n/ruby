N = 3000

def churn = (a = []; 20.times { a << "x" * 200 }; a.size)

def run(name)
  bad = 0
  N.times { |i| bad += 1 unless yield(i) }
  puts "#{name} #{bad}"
end

run("fresh keys") do |i|
  h = {"a#{i}" => "v#{i}", "b#{i}" => [i]}
  h.transform_keys! { |k| churn; k + "!" }
  h == {"a#{i}!" => "v#{i}", "b#{i}!" => [i]}
end

run("rotated keys") do |i|
  h = {1 => "one#{i}", 2 => "two#{i}", 3 => "three#{i}"}
  h.transform_keys! { |k| churn; k % 3 + 1 }
  h == {2 => "one#{i}", 3 => "two#{i}", 1 => "three#{i}"}
end

run("dropped keys") do |i|
  h = {x: "x#{i}", y: "y#{i}"}
  h.transform_keys! { |k| churn; GC.start if i % 500 == 0; :z }
  h == {z: "y#{i}"}
end
