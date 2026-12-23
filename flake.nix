{
  description = "unwrap-launchd-agents — strip the home-manager /bin/sh wait4path wrapper from launchd plists so macOS Login Items shows real binary names";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs = { self, nixpkgs, flake-utils }:
    let
      perSystem = flake-utils.lib.eachDefaultSystem (system:
        let
          pkgs = import nixpkgs { inherit system; };
          package = pkgs.writers.writePython3Bin "unwrap-launchd-agents" {
            flakeIgnore = [ "E501" "W504" "W503" ];
          } (builtins.readFile ./src/unwrap_launchd_agents.py);
        in {
          packages = {
            default = package;
            unwrap-launchd-agents = package;
          };

          checks.unit = pkgs.runCommand "unwrap-launchd-agents-tests" { } ''
            PYTHONPATH=${./src} ${pkgs.python3}/bin/python3 ${./tests/test_unwrap.py}
            touch $out
          '';
        });
    in perSystem // {
      homeManagerModules.default = import ./nix/home-manager.nix { inherit self; };
    };
}
