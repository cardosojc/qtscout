# Deploy

QTScout is three containers on one server (`compose.yaml`), deployed by
[Coolify](https://coolify.io) from the Forgejo repository. Nothing in it is tied
to a hosting provider; the only outside service is OpenRouter, for the optional
AI rewrite.

```
browser ──▶ Coolify's proxy (HTTPS) ──▶ web (Next.js) ──/api/*──▶ api (FastAPI) ──▶ SQLite file
                                                      backup, daily ──▶ /srv/qtscout/backups
```

| Service | What | Keeps |
|---|---|---|
| `web` | The UI; the only one with a public address | nothing |
| `api` | Data, login, PDFs (Chromium). Applies new migrations when it starts | volume `data` |
| `backup` | The API's image with another command | `/srv/qtscout/backups`, volume `rclone` |

## Setting it up in Coolify

1. **Repository.** New resource > private repository with a deploy key, from
   Forgejo, branch `production`, build pack Docker Compose, `/compose.yaml`. Add
   the public half of the key to the repository in Forgejo (read-only).
   The branch exists after the first push to `main` that passes the tests.
2. **Domain.** On `web` only: `https://qtscout.cardosojcs.org:3000` (the port is
   the container's). None on `api`: it trusts the address that the proxy reports.
3. **Build arguments.** Advanced > Build: "Managed manually in Dockerfile", so
   that no setting ends up in an image.
4. **Environment variables.** Those in `.env.example`; all are optional.
5. **Deploy.** A new, empty database is made. Then, in the `api` container's
   Terminal, create the first admin and open the link it prints on the app's
   address:

   ```bash
   python scripts/password_link.py you@example.pt --create "Your Name"
   ```
6. **On push.** In Forgejo, a webhook for pushes to `production`, with the URL
   and secret in Coolify under Webhooks (Gitea).

Leave preview deployments off (they would write to the same backups), and
"Delete unused volumes" off in the server's Docker Cleanup.

## Updating

Push to `main` through a pull request. Forgejo Actions
(`.forgejo/workflows/ci.yml`) runs the tests, builds the images and moves
`production`, which Coolify deploys. If a migration fails, the `api` log says
why, the database stays as it was, and the API doesn't start.

## Users

An admin adds people in Definições > Utilizadores and sends each of them the
one-time link shown, to set their password. The key icon makes a new link, for a
forgotten password. If no admin can get in, `scripts/password_link.py` (above,
without `--create`) makes one.

After 20 failed logins from an address, or 50 for an email, in 15 minutes, more
are refused for a while. Restarting `api` forgets them.

## Backups

Once a day the `backup` container copies the database, checks the copy and keeps
it for 90 days in `/srv/qtscout/backups`. It's unhealthy when there has been none
for over a day. These run in its Terminal:

```bash
python -m app.backup now
python -m app.backup restore qtscout-20260131T030000Z.db.gz   # then restart api
```

That is still the same server, so also send them elsewhere: any storage
[rclone](https://rclone.org/overview/) knows will do, encrypted if you add its
"crypt" on top. The files hold members' personal data.

1. `rclone config`, naming it "offsite".
2. Set `BACKUP_REMOTE=offsite:qtscout` and deploy again.
3. `python -m app.backup now`, to try it.

## Moving from Cloudflare

QTScout ran on Cloudflare (Workers, D1, Access) until this version. These steps
only read from there, so they can be rehearsed, and the old deployment stays as
the way back until the last one.

Merging this version doesn't touch the old app: Workers Builds, if still connected
to the GitHub mirror, fails to build it and leaves the running one in place.

1. Set the app up as above, on a temporary domain. Skip creating the admin.
2. Stop using the old app: what's saved there from here on isn't moved.
3. On a computer, copy the data and send it to the server:

   ```bash
   cd apps/api
   npx wrangler@4 login
   uv run python scripts/import_d1.py qtscout-import.db
   gzip qtscout-import.db
   scp qtscout-import.db.gz hetzner:/srv/qtscout/backups/
   ```

   It checks that every row arrived.
4. In the `backup` container: `python -m app.backup restore qtscout-import.db.gz`.
   This replaces everything in the new database.
5. In the `api` container: `python scripts/password_link.py <your email>`. Open
   the link, sign in, and compare meetings, documents and members with the old
   app. Then make links for the other users.
6. Point `qtscout.cardosojcs.org` at the server (DNS), and set it as the domain
   of `web`.
7. Delete `qtscout-import.db.gz` from the computer and the server.
8. Once happy with it, delete from Cloudflare: the Workers `qtscout-web` and
   `qtscout-api`, the D1 database `qtscout`, the R2 buckets `qtscout-backups` and
   `qtscout-web-opennext-cache`, the Flagship app, the Access application
   `qtscout` with its group `qtscout-users`, and the API token
   `qtscout-access-admin`.
9. GitHub: remove the push mirror in Forgejo (the repository's Settings >
   Repository > Mirror settings), then delete the GitHub repository.
