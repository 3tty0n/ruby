module ForeignEngine
  NAMES = %w[truffleruby truffleruby-native jruby].freeze
  CRUBY_KEYS = %w[DYLD_LIBRARY_PATH LD_LIBRARY_PATH RUBYLIB RUBYOPT
                  GEM_HOME GEM_PATH BUNDLE_PATH BUNDLE_APP_CONFIG].freeze

  def self.foreign?(name) = NAMES.include?(name)

  def self.clean_env = CRUBY_KEYS.to_h { |k| [k, nil] }

  def self.env(name, gems_root)
    gems = "#{gems_root}-#{name}"
    return clean_env unless File.directory?(gems)

    clean_env.merge("GEM_HOME" => gems, "GEM_PATH" => gems,
                    "BUNDLE_PATH" => gems,
                    "BUNDLE_APP_CONFIG" => File.join(gems, ".bundle"))
  end
end
