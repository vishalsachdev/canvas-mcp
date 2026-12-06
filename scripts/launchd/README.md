# Weekly impact-stats job (macOS launchd)

`com.canvas-mcp.impact-stats.plist` runs `scripts/collect-impact-stats.sh --deploy` every Monday at 9:00 local time. It collects GitHub, PyPI and npm stats, updates the site, and deploys it to Cloudflare Pages.

## Install on a Mac

1. Add `CF_API_TOKEN=<token>` to `~/.env`, then `chmod 600 ~/.env`. Create the token in the Cloudflare dashboard (My Profile > API Tokens > Custom token) with only **Account > Cloudflare Pages > Edit**, scoped to the one account. Never commit it: this repo is public.
2. Fill in the paths and load the job:

```bash
sed -e "s|__REPO__|$PWD|g" -e "s|__HOME__|$HOME|g" scripts/launchd/com.canvas-mcp.impact-stats.plist \
  > ~/Library/LaunchAgents/com.canvas-mcp.impact-stats.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.canvas-mcp.impact-stats.plist
```

Run step 2 from the repo root.

## Check it

- Log: `~/Library/Logs/canvas-mcp-impact-stats.log`.
- Success: `~/.cron-sentinels/impact-stats` is touched only after a run that deployed.
- Status: `launchctl print gui/$(id -u)/com.canvas-mcp.impact-stats | grep "last exit"`.

The job does not commit the updated stats; commit `docs/data/impact.json`, `docs/index.html` and `docs/sitemap.xml` after a run.
