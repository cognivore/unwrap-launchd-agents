# unwrap-launchd-agents

Make macOS Login Items / Background Items show real binary names again, even when those binaries are managed by home-manager.

## The problem

Home Manager wraps every `launchd.agents.*` ProgramArguments with

```
/bin/sh -c '/bin/wait4path /nix/store && exec <real binary> ...'
```

so the agent doesn't fail at boot before `/nix` is mounted. The side effect: macOS Login Items reads `ProgramArguments[0]` to identify each agent, sees `sh`, and shows every managed agent as **"sh / Item from unidentified developer"**. Once you have a handful of agents your Login Items panel becomes a row of identical "sh" entries — useless for spotting and disabling individual ones.

## What this module does

While home-manager builds a generation, the module rewrites its plists so that `ProgramArguments[0]` is the actual binary. Home-manager then installs those: launchd never sees a wrapped agent, macOS never announces an `sh`, and a switch leaves unchanged agents running.

- **Every layer goes.** Modules that add a `wait4path` wrapper of their own leave one inside home-manager's.
- **Nothing else is stripped.** A script that does more than wait for the Nix store is kept, and fails the build with the agent's name: put it in a `pkgs.writeShellScript`, whose name macOS shows.

An activation hook after `setupLaunchAgents` then:

- **Repairs plists from elsewhere** in `~/Library/LaunchAgents` that carry the same wrapper, restarting an agent only when its command changed (a hash in `<plist>.unwrap-state.json`).
- **Starts what was left unloaded**: any agent with `RunAtLoad` or `KeepAlive` that `launchctl list` does not know.

## Caveat

Dropping the `/bin/sh` wrapper also drops the `wait4path` safety. On cold boot before `/nix` is mounted, launchd retries the agent under `KeepAlive` — same outcome, a few extra restart cycles in the log. Don't enable this on a host where you have a launchd agent that *must* run early before `/nix` is up.

## Usage

```nix
{
  inputs.unwrap-launchd-agents.url = "github:cognivore/unwrap-launchd-agents";

  # in your home configuration
  imports = [ inputs.unwrap-launchd-agents.homeManagerModules.default ];

  programs.unwrap-launchd-agents.enable = true;
}
```

After the next `home-manager switch`, Login Items in System Settings shows real names.

## Standalone

The script is also exposed as a flake package so you can run it ad-hoc:

```sh
nix run github:cognivore/unwrap-launchd-agents
```

## Platform

macOS only.

## License

MIT.
