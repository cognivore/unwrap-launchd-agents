# unwrap-launchd-agents

Make macOS Login Items / Background Items show real binary names again, even when those binaries are managed by home-manager.

## The problem

Home Manager wraps every `launchd.agents.*` ProgramArguments with

```
/bin/sh -c '/bin/wait4path /nix/store && exec <real binary> ...'
```

so the agent doesn't fail at boot before `/nix` is mounted. The side effect: macOS Login Items reads `ProgramArguments[0]` to identify each agent, sees `sh`, and shows every managed agent as **"sh / Item from unidentified developer"**. Once you have a handful of agents your Login Items panel becomes a row of identical "sh" entries — useless for spotting and disabling individual ones.

## What this module does

A home-manager activation hook (running right after `setupLaunchAgents`) walks every plist in `~/Library/LaunchAgents`, detects the wrap pattern, extracts the real argv from `&& exec ...`, and rewrites the plist so `ProgramArguments[0]` is the actual binary path.

It also:

- **Bootout + bootstrap only on actual change.** Each plist gets a sidecar `<plist>.unwrap-state.json` storing a hash of the extracted argv. If the hash matches, the plist is rewritten in place (so Login Items stays clean) but the agent is *not* bounced. Naive "always reload" had a habit of racing slow-to-start daemons into staying unloaded.
- **Safety-net bootstrap.** After processing, walks every plist on disk and re-bootstraps anything that wants to be loaded (RunAtLoad or KeepAlive) but is missing from `launchctl list`. Catches the cases where home-manager's own setupLaunchAgents bounce raced.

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

The next `home-manager switch` rewrites every plist, then re-bootstraps the ones whose argv changed. You should see "Login Items shows real names" the next time you open System Settings.

## Standalone

The script is also exposed as a flake package so you can run it ad-hoc:

```sh
nix run github:cognivore/unwrap-launchd-agents
```

## Platform

macOS only.

## License

MIT.
