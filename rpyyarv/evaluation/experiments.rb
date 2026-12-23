# frozen_string_literal: true

module EvaluationConfig
  ENGINES = %w[cruby cruby+yjit cruby+zjit rpyyarv rpyyarv-jit].freeze
  REFERENCES = {
    "cruby" => "cruby",
    "yjit" => "cruby+yjit",
    "zjit" => "cruby+zjit",
    "truffleruby" => "truffleruby",
    "truffleruby_native" => "truffleruby-native",
    "jruby" => "jruby"
  }.freeze
  GC_LIMITS = [16_384, 4096, 1024].freeze
  GC_NURSERIES = [1 << 30, 4 << 20, 128 << 10].freeze

  ABLATIONS = {
    "baseline" => {},
    "gc-no-hook" => { "RPYYARV_GC_NO_HOOK" => "1" },
    "gc-stress" => { "RPYYARV_GC_STRESS" => "1" },
    "fast-paths-off" => { "RPYYARV_FAST_PATHS" => "0" },
    "method-invalidation-global" =>
      { "RPYYARV_METHOD_INVALIDATION" => "global" },
    "class-invalidation-global" =>
      { "RPYYARV_CLASS_INVALIDATION" => "global" },
    "constant-invalidation-global" =>
      { "RPYYARV_CONSTANT_INVALIDATION" => "global" },
    "jit-params-eager" =>
      { "RPYYARV_JITPARAM" => "function_threshold=100,trace_eagerness=25" },
    "jit-params-lazy" =>
      { "RPYYARV_JITPARAM" => "function_threshold=1619,trace_eagerness=200" }
  }.freeze
  DEFAULT_ABLATIONS = (ABLATIONS.keys - ["gc-stress"]).freeze

  BUILD_ABLATIONS = {
    "mark-forces-virtualizables" =>
      "make build-jit PYPY=FORK, with FORK a branch of the RPython fork that " \
      "reverts \"jit: let a collector's mark hook read a virtualizable " \
      "without forcing it\"",
    "externals-do-not-force" =>
      "make build-jit PYPY=FORK, with FORK a branch of the RPython fork that " \
      "reverts \"Derive forcing a virtualizable from the host collection\"",
    "no-quasiimmut" => "debug build with quasi-immutable fields disabled"
  }.freeze

  DELEGATION_CLASSES = [
    [/refine|using/i, "structural/refinements"],
    [/C ext|\.bundle|\.so\b/i, "structural/c-extension"],
    [/Thread|Ractor/i, "structural/threads"],
    [/is not implemented/i, "engineering/loader"],
    [//, "engineering/runtime"]
  ].freeze

  CLAIMS = {
    "performance" => "End-to-end comparison across all five engines",
    "value-direct" => "Fast path versus residual CRuby call",
    "boundary" => "Frequency and identity of remaining CRuby delegation",
    "compatibility" => "Native, delegated, unsupported, and failed cases",
    "implementation" => "RPyYARV-owned implementation surface",
    "gc-fiber" => "Two-runtime integration under stress",
    "warmup-memory" => "Startup, compilation, RSS, traces, and bridges",
    "mechanism" => "Per-case explanation of wins and losses"
  }.freeze
end
