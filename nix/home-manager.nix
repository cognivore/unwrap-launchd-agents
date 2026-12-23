# home-manager module: unwrap the generation's launchd plists while it is
# built, so that home-manager installs them unwrapped and leaves the unchanged
# ones running. After `setupLaunchAgents`, the script also repairs plists this
# generation does not own and starts agents that were left unloaded.
#
# Usage:
#
#   imports = [ inputs.unwrap-launchd-agents.homeManagerModules.default ];
#   programs.unwrap-launchd-agents.enable = true;

{ self }:
{ config, lib, pkgs, ... }:

let
  cfg = config.programs.unwrap-launchd-agents;
  package = self.packages.${pkgs.system}.default;
in
{
  options.programs.unwrap-launchd-agents = {
    enable = lib.mkEnableOption ''
      Strip the /bin/sh `wait4path && exec` wrapper from each home-manager
      launchd plist, so that macOS Login Items shows real binary names. An
      agent whose command is itself a shell script fails the build.
    '';
  };

  config = lib.mkIf cfg.enable {
    home.packages = [ package ];

    home.extraBuilderCommands = lib.mkAfter ''
      ${package}/bin/unwrap-launchd-agents --build "$out/LaunchAgents" "$out/LaunchAgents.unwrapped"
      rm "$out/LaunchAgents"
      mv "$out/LaunchAgents.unwrapped" "$out/LaunchAgents"
    '';

    home.activation.unwrapLaunchAgents =
      lib.hm.dag.entryAfter [ "setupLaunchAgents" ] ''
        run ${package}/bin/unwrap-launchd-agents
      '';
  };
}
