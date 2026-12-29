# DSH Deploy Kit Community v0.2.0-beta.2

[中文](README.md) · [Agent guide in Chinese](AGENTS.md) · [Security](SECURITY.md) · [Attribution](NOTICE.md)

This single-user preview runs DeepSeek Harness Privacy Fork in a rootless Podman Cell. DSH receives a scoped LiteLLM Virtual Key. PostgreSQL stores gateway records. Squid handles HTTP egress. The default **lab** connects only to a local fixture on four internal networks. The first dependency build needs the internet and executes upstream code. Use synthetic data on an isolated machine while image findings are under review.

## Compatibility

Use a fresh ARM64 instance. The database now starts directly as UID 70 on PostgreSQL 18.7 Alpine. Never attach older volumes or move a beta.1 snapshot into this release. LiteLLM is pinned to 1.115.1. The Debian 13 slim Cell retains Node, pnpm, Python, venv, Git and curl. Compilers, OpenSSH, uv, mise and the bundled Tencent Meeting CLI are omitted. See SECURITY.md for the optional offline Trivy release check. Host kernel updates remain the administrator’s responsibility.

## First run on Debian 13 ARM64

Use a regular account, 4 CPUs, 9 GiB RAM and 40 GiB free disk space. Verify the archive against a trusted checksum before extracting it. Review the scripts. In the extracted directory, keep the same shell and save the path printed below. Stop on any error.

```sh
umask 077
export DSHKIT_HOME="$(mktemp -d "$HOME/dshkit-community.XXXXXXXX")"
test -n "$DSHKIT_HOME" && printf '%s\n' "$DSHKIT_HOME"
```

Install any missing dependencies on a fresh machine with permission.

```sh
sudo apt-get update
sudo apt-get install -y --no-install-recommends podman catatonit uidmap slirp4netns passt netavark aardvark-dns dbus-user-session fuse-overlayfs git curl ca-certificates xz-utils python3
command -v catatonit
podman info --format '{{.Host.Security.Rootless}}'
podman unshare cat /proc/self/uid_map
podman unshare cat /proc/self/gid_map
```

Expect true. Re-login if the user bus is unavailable. The first and third columns give container start and count. Both maps must include IDs 65532 and 584792. If either is missing, stop. Have the administrator assign sufficient non-overlapping subordinate ranges. On a new dedicated user with no workloads, run podman system migrate and check again. That command can stop containers. Never run it on a shared installation as part of this test.

Use Python 3.10+ and Node.js 24.2+ from a trusted source. The [Debian section](README.md#debian-13-arm64) includes checksum verification and a user-local ARM64 Node installation. Use rootless Podman from the user account throughout. Never run the kit with sudo.

```sh
python3 -IB tests/check-clean.py
python3 -IB prepare.py
```

If only images are missing, review images.json and approve network access before running python3 -IB prepare.py --fetch. Check prepare.py again. Keep loopback ports 23080 and 24000 free or change both in a private working copy after integrity verification.

```sh
python3 -IB tests/unit.py
node --test shared/test.mjs
python3 -IBu tests/rehearse.py
```

Expect 27 routes and 54 successful fixture calls. The script prints a random instance name. Use ./kit status NAME and ./kit report NAME. Keep usage.html private. Use ./kit down NAME to remove containers and networks while keeping volumes. Use ./kit up NAME to resume. After down, ./kit backup NAME creates a sensitive unencrypted backup. Restore only trusted snapshots to a new name with identical images. Purge permanently removes volumes and requires a separate confirmation. The private directory remains.

## Scope

The API catalogue contains OpenAI Responses, Gemini and OpenCode Go. The standalone scheduler is a library with tests. API routes do not use it. Lab coverage does not establish upstream access, model availability, costs or account permission. The usage page reports local aggregates. Unknown cache counters are excluded.

After security review, live use requires a separate instance, explicit approval, a private config with mode live, a subset of modules and unused ports. Enter your own keys in a trusted terminal only. Public internet access via Squid and billable upstream calls are possible. The host account and engine can read credentials. Never expose ports beyond loopback or mount host secrets into the Cell. See the [security notes](SECURITY.md) and [maintenance guide](docs/operations.md) before proceeding. No live traffic is needed for acceptance.
