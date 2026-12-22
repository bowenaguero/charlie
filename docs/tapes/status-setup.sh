#!/usr/bin/env bash
# Gives status.tape a clone that is three commits behind its remote. Run it from the repo root before the tape.
set -euo pipefail

demo=/tmp/charlie-demo/behind
url=https://github.example.com/acme/content
mkdir -p /tmp/charlie-demo
mkdir "$demo"
git clone -q --bare demo/content "$demo/origin.git"
git -C "$demo/origin.git" branch -M main

# Charlie shows the URL it was given, so git swaps in the local copy behind it.
export GIT_CONFIG_GLOBAL="$demo/gitconfig" XDG_CONFIG_HOME="$demo/config" XDG_DATA_HOME="$demo/data"
git config --global "url.file://$demo/origin.git.insteadOf" "$url"
git config --global user.name demo
git config --global user.email demo@example.com
charlie setup "$url"

git clone -q "$demo/origin.git" "$demo/work"
for change in "Tune phishing playbook" "Add sender check" "Fix typo"; do
    git -C "$demo/work" commit -q --allow-empty -m "$change"
done
git -C "$demo/work" push -q
