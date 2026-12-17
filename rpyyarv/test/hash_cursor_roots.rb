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

  run("reject dup #{n}") do
    h = fresh(n)
    ok = true
    r = h.reject { |k, v| h.delete(k); churn; ok &&= check(k, v); k.end_with?("0-" + "k" * 40) }
    ok && r.all? { |k, v| check(k, v) }
  end

  run("select dup #{n}") do
    h = fresh(n)
    ok = true
    r = h.select { |k, v| churn; ok &&= check(k, v); true }
    ok && r.size == n
  end

  run("delete_if #{n}") do
    h = fresh(n)
    ok = true
    h.delete_if { |k, v| churn; ok &&= check(k, v); true }
    churn
    ok && h.empty?
  end

  run("keep_if delete other #{n}") do
    h = fresh(n)
    ok = true
    h.keep_if { |k, v| h.delete(h.keys.last); churn; ok &&= check(k, v); false }
    ok && h.empty?
  end
end
