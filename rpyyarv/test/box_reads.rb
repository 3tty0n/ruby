def deep(n) = n == 0 ? 0 : deep(n - 1) + 1
def word(i) = "word-#{i}-" + "w" * 40

class Module
  def pick(a, b, c, z) = @unset ? 0 : b
  def has(a, b, c, z) = defined?(@unset) ? 0 : b
end

class Warm; end
words = Array.new(12) { |i| word(i) }
deep(200)
Warm.pick(1, 2, 3, 4)
Warm.has(1, 2, 3, 4)
GC.stress = true
a = Process::Status.pick(words.pop, words.pop, words.pop, deep(100))
b = Math::DomainError.has(words.pop, words.pop, words.pop, deep(100))
GC.stress = false
Array.new(2000) { "x" * 48 }
p Ruby::Box.enabled?, a, b
