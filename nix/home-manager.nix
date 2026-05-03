# home-manager module: hook into activation right after `setupLaunchAgents`
# and run the unwrap script. The script lives in the flake's default
# package, so it's immutable in /nix/store.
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
      launchd plist after activation. Cleans up macOS Login Items.
    '';
  };

  config = lib.mkIf cfg.enable {
    home.packages = [ package ];

    home.activation.unwrapLaunchAgents =
      lib.hm.dag.entryAfter [ "setupLaunchAgents" ] ''
        run ${package}/bin/unwrap-launchd-agents
      '';
  };
}
