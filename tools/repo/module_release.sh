#!/usr/bin/env bash
# Huyền Thoại FC – module release helper (see docs/VERSIONING.md)
#   tools/repo/module_release.sh commit <id> "<summary>" [review_zip]   -> module commit + release.json (SHA) commit
#   tools/repo/module_release.sh tag <id> ["<acceptance note>"]          -> annotated tag module-<id>-accepted (only after user acceptance)
#   tools/repo/module_release.sh artifact <id> <file> <drive_link>       -> record a Drive artefact (name, size, sha256, link) in artifacts.json
#   tools/repo/module_release.sh push                                    -> push main + tags (ONLY when the project owner says "push")
# Rule (owner, 2026-11-30): nothing is pushed to GitHub unless the owner explicitly asks; commit/tag stay local until then.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; cd "$ROOT"
CMD="${1:?commit|tag|artifact|push}"
if [ "$CMD" = "push" ]; then
  git -c push.negotiate=true push origin main && git push origin --tags
  git ls-remote origin | head -20; exit 0
fi
ID="${2:?module id, e.g. 06.2}"
DOC="docs/modules/$ID"; mkdir -p "$DOC"
PY="$(command -v python3 || command -v python)"

case "$CMD" in
commit)
  SUMMARY="${3:?summary}"; ZIP="${4:-}"
  # refuse to commit secrets that slipped past .gitignore
  if git add -A --dry-run | grep -Eiq '(\.env|credential|secret|token|\.pem|\.key)'; then
    echo "ABORT: a file name looks like a credential:"; git add -A --dry-run | grep -Ei '(\.env|credential|secret|token|\.pem|\.key)'; exit 3
  fi
  git add -A
  if git diff --cached --name-only | xargs -r grep -lIE '(ghp_|github_pat_|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30}|-----BEGIN [A-Z ]*PRIVATE KEY)' 2>/dev/null; then
    echo "ABORT: secret-like content staged"; exit 3
  fi
  git commit -q -m "Module $ID: $SUMMARY"
  SHA="$(git rev-parse HEAD)"
  ZSHA=""; ZSIZE=""
  if [ -n "$ZIP" ] && [ -f "$ZIP" ]; then ZSHA="$(sha256sum "$ZIP" | cut -d' ' -f1)"; ZSIZE="$(stat -c %s "$ZIP" 2>/dev/null || stat -f %z "$ZIP")"; fi
  GV="$( ("${GODOT_PATH:-godot}" --version 2>/dev/null || true) | head -1)"
  "$PY" - "$DOC/release.json" "$ID" "$SHA" "$SUMMARY" "$GV" "$ZIP" "$ZSHA" "$ZSIZE" <<'EOF'
import json, sys, datetime, platform
p, mid, sha, summ, gv, z, zs, zsz = sys.argv[1:9]
json.dump({"module": mid, "commit_sha": sha, "summary": summ, "committed": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
           "godot_version": gv or None, "python": platform.python_version(),
           "review_zip": ({"name": z.split("/")[-1], "sha256": zs, "bytes": int(zsz)} if zs else None),
           "accepted_tag": None}, open(p, "w"), indent=2)
EOF
  git add "$DOC/release.json"; git commit -q -m "docs($ID): record release $SHA"
  echo "MODULE_COMMIT_SHA=$SHA"
  echo "(local only - push when the owner says: tools/repo/module_release.sh push)"
  ;;
tag)
  NOTE="${3:-accepted by user}"
  SHA="$("$PY" -c 'import json,sys;print(json.load(open(sys.argv[1]))["commit_sha"])' "$DOC/release.json")"
  TAG="module-$ID-accepted"
  git rev-parse -q --verify "refs/tags/$TAG" >/dev/null && { echo "tag $TAG already exists - tags are never moved"; exit 4; }
  git tag -a "$TAG" "$SHA" -m "Module $ID accepted: $NOTE"
  "$PY" -c 'import json,sys;p=sys.argv[1];d=json.load(open(p));d["accepted_tag"]=sys.argv[2];json.dump(d,open(p,"w"),indent=2)' "$DOC/release.json" "$TAG"
  git add "$DOC/release.json"; git commit -q -m "docs($ID): accepted, tag $TAG"
  echo "TAG=$TAG -> $SHA (local only - push when the owner says)"
  ;;
artifact)
  F="${3:?file}"; LINK="${4:?drive link or id}"
  "$PY" - "$DOC/artifacts.json" "$F" "$LINK" <<'EOF'
import json, sys, hashlib, os, datetime
p, f, link = sys.argv[1:4]
d = json.load(open(p)) if os.path.exists(p) else {"storage": "Google Drive HuyenThoaiFC/reviews", "files": []}
d["files"] = [x for x in d["files"] if x["name"] != os.path.basename(f)]
d["files"].append({"name": os.path.basename(f), "bytes": os.path.getsize(f), "sha256": hashlib.sha256(open(f, "rb").read()).hexdigest(),
                   "drive": link, "uploaded": datetime.datetime.now().astimezone().isoformat(timespec="seconds")})
json.dump(d, open(p, "w"), indent=2, ensure_ascii=False)
EOF
  echo "recorded $(basename "$F") in $DOC/artifacts.json"
  ;;
*) echo "unknown command $CMD"; exit 2;;
esac
