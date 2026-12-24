# frozen_string_literal: true

Warning[:experimental] = false

eval(<<~'RUBY')
  def elsewhere(block)
    Thread.new { block.call rescue $!.class }.value
  end
RUBY

raise 'a guest block ran on a second thread' unless elsewhere(proc { 1 }) == ThreadError
Ractor.new { 1 }.value
raise 'a guest block ran on a second thread' unless elsewhere(proc { 1 }) == ThreadError
