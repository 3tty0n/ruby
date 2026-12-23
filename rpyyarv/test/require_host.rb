require 'tmpdir'
require 'fileutils'

def outcome
  yield
rescue Exception => e
  "#{e.class}: #{e.message.gsub(Dir.tmpdir, 'TMP').gsub(/rq\d[^\/ ]*/, 'DIR')}"
end

def features(dir)
  $LOADED_FEATURES.select {|f| f.start_with?(dir) }.map {|f| f.delete_prefix(dir) }
end

dir = File.realpath(Dir.mktmpdir('rq'))
at_exit { FileUtils.rm_rf(dir) }
file = lambda do |name, text|
  FileUtils.mkdir_p(File.dirname(File.join(dir, name)))
  File.write(File.join(dir, name), text)
end
$LOAD_PATH.unshift(dir)

file['twice.rb', '$twice = ($twice || 0) + 1']
p require('twice'), require('twice'), require('twice.rb')
p require(File.join(dir, 'twice')), require(File.join(dir, 'twice.rb'))
Dir.chdir(dir) { p require('./twice') }
p $twice, features(dir)
f = $LOADED_FEATURES.find {|x| x.end_with?('/twice.rb') }
p f.frozen?, f.encoding

file['self_view.rb', '$seen = $LOADED_FEATURES.any? {|x| x.end_with?("/self_view.rb") }; $again = require("self_view")']
p require('self_view'), $seen, $again

file['sub/rel.rb', 'require_relative "peer"; require_relative "../twice"; $rel = PEER']
file['sub/peer.rb', 'PEER = :peer']
p require('sub/rel'), $rel, require('sub/peer'), $twice

file['dotted.name.rb', '$dotted = true']
p require('dotted.name'), $dotted

file['auto.rb', 'module Auto; V = 41; end']
Object.autoload(:Auto, 'auto')
p Object.autoload?(:Auto), Auto::V, Object.autoload?(:Auto), require('auto')
file['auto_loop.rb', 'module AutoLoop; W = defined?(AutoLoop) ; end; require "auto_loop"']
autoload :AutoLoop, 'auto_loop'
p AutoLoop::W

file['flaky.rb', '$tries = ($tries || 0) + 1; raise "boom" if $tries < 3; $ok = $tries']
2.times { puts outcome { require 'flaky' } }
p features(dir).include?('/flaky.rb')
p require('flaky'), $ok, require('flaky')
file['thrower.rb', 'throw :out, 9 unless $caught']
p catch(:out) { require 'thrower' }
$caught = true
p require('thrower'), require('thrower')
file['broken.rb', 'def (']
2.times { p((begin; require 'broken'; rescue SyntaxError => e; e.class; end)) }
file['broken.rb', '$mended = 1']
p require('broken'), $mended

p $LOADED_FEATURES.delete_if {|x| x.end_with?('/twice.rb') }.any? {|x| x.end_with?('/twice.rb') }
p require('twice'), $twice, require('twice')
file['virtual.rb', '$virtual = true']
$LOADED_FEATURES << File.join(dir, 'virtual.rb')
p require('virtual'), $virtual
$LOADED_FEATURES.unshift('made_up.rb')
p require('made_up'), require('twice'), require('auto')
$LOADED_FEATURES.push(+'late.rb')
file['late.rb', '$late = 1']
p require('late'), $late, $LOADED_FEATURES.last.frozen?
file['editor.rb', '$LOADED_FEATURES.push("edited.rb")']
p require('editor'), require('editor'), require('edited')

file['real/target.rb', '$target = ($target || 0) + 1']
File.symlink(File.join(dir, 'real'), File.join(dir, 'link'))
File.symlink(File.join(dir, 'real/target.rb'), File.join(dir, 'alias.rb'))
p require('real/target'), require('link/target'), require('alias'), $target
p features(dir).grep(/target|alias/)
file['real/second.rb', '$second = ($second || 0) + 1']
p require('link/second'), require('real/second'), $second

puts outcome { require "nul\0byte" }
puts outcome { require 'absent_file' }
puts outcome { require File.join(dir, 'absent.rb') }
puts outcome { require_relative 'absent_file' }

file['cold.rb', '$cold = ($cold || 0) + 1']
kept = $LOADED_FEATURES.dup
$LOADED_FEATURES.freeze
puts outcome { require 'cold' }
p $cold, $LOADED_FEATURES == kept
