RubyVM::InstructionSequence.compile(<<~RUBY).eval
  class Keeper
    def initialize = @kept = []
    def direct(&b) = @kept << b
    def tested(&b) = b ? @kept << b : raise
    def asked(&b)
      b.nil?
      @kept << b
    end
    def passed(&b) = b ? tested(&b) : raise
    def nested(&b) = [1].each { @kept << (b || raise) }
    def late(&b)
      b.arity
      @kept << -> { yield }
    end
    def binding_of(&b)
      b.arity
      @kept << binding.local_variable_get(:b)
    end
    def answers = @kept.map(&:call)
  end
RUBY

def fill(keeper, how)
  4.times { |i| keeper.public_send(how) { "#{how}#{i}" } }
  keeper.answers
end

%i[direct tested asked passed nested late binding_of].each do |how|
  p fill(Keeper.new, how)
end

def direct_call(keeper)
  keeper.tested { :a }
  keeper.tested { :b }
  keeper.answers
end
50.times { direct_call(Keeper.new) }
p direct_call(Keeper.new)
