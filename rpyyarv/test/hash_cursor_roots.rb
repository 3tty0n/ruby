N = 6000

def churn = (a = []; 20.times { a << "x" * 200 }; a.size)

def fresh(n)
  h = {}
  n.times { |i| h["key-#{i}-" + "k" * 40] = "val-#{i}-" + "v" * 40 }
  h
end

def run(name)
  bad = 0
  N.times { bad += 1 unless yield }
  puts "#{name} #{bad}"
end

def check(k, v)
  k.start_with?("key-") && v.start_with?("val-") && k[4, 3].to_i == v[4, 3].to_i
end

[2, 12].each do |n|
  run("each delete current #{n}") do
    h = fresh(n)
    ok = true
    h.each { |k, v| h.delete(k); churn; ok &&= check(k, v) }
    ok && h.empty?
  end

  run("each delete all #{n}") do
    h = fresh(n)
    ok = true
    h.each { |k, v| h.clear; churn; ok &&= check(k, v) }
    ok
  end

  run("each_pair pair #{n}") do
    h = fresh(n)
    ok = true
    h.each_pair { |pair| h.delete(pair[0]); churn; ok &&= check(*pair) }
    ok
  end

  run("each nested #{n}") do
    h = fresh(n)
    ok = true
    h.each { |k, v| h.each { |k2, v2| churn }; h.delete(k); churn; ok &&= check(k, v) }
    ok
  end
end
