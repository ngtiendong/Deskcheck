"""Fingerprint every source URL in the venue rules; report the ones that changed."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from deskcheck.net import http_get
from deskcheck.rules import available_venues, load_rules

ap = argparse.ArgumentParser()
ap.add_argument("--state", default=".github/rules-state.json")
args = ap.parse_args()
state_path = Path(args.state)
state = json.loads(state_path.read_text()) if state_path.exists() else {}
changed = []
for venue in available_venues():
    for name, url in load_rules(venue).get("sources", {}).items():
        try:
            body = http_get(url) or ""
        except ConnectionError as e:
            print(f"skip {url}: {e}")
            continue
        text = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", body, flags=re.S)
        text = re.sub(r"\s+", " ", text)
        digest = hashlib.sha256(text.encode()).hexdigest()
        key = f"{venue}:{name}"
        if key in state and state[key]["sha256"] != digest:
            changed.append(url)
        state[key] = {"url": url, "sha256": digest}
state_path.parent.mkdir(parents=True, exist_ok=True)
state_path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
print("changed:", changed)
if os.environ.get("GITHUB_OUTPUT"):
    with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
        fh.write(f"changed={' '.join(changed)}\n")
