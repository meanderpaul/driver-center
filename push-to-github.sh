#!/bin/sh
# Push Driver Center to a public GitHub repo: github.com/meanderpaul/driver-center
#
# Run from this folder:   ./push-to-github.sh "Optional commit message"
# First time: creates the repo (needs the GitHub CLI, signed in with `gh auth login`).
# After that: commits any changes and pushes them.
set -eu
cd "$(dirname "$0")"

OWNER=meanderpaul
REPO=driver-center
MESSAGE=${1:-"Update Driver Center"}
DESCRIPTION="Friendly driver and firmware manager for Ubuntu, made for people coming from Windows"

command -v git >/dev/null 2>&1 || { echo "Install git first: sudo apt install git"; exit 1; }

if ! git config user.name >/dev/null || ! git config user.email >/dev/null; then
    echo "Set your git name and email first, for example:"
    echo "  git config --global user.name \"Meanderpaul\""
    echo "  git config --global user.email \"meanderpaul@users.noreply.github.com\""
    exit 1
fi

if [ ! -d .git ]; then
    git init -b main
    MESSAGE=${1:-"Driver Center 1.1.0"}
fi

git add -A
if git diff --cached --quiet; then
    echo "No changes to commit."
else
    git commit -m "$MESSAGE"
fi

if ! git remote get-url origin >/dev/null 2>&1; then
    if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
        if gh repo view "$OWNER/$REPO" >/dev/null 2>&1; then
            git remote add origin "https://github.com/$OWNER/$REPO.git"
        else
            gh repo create "$OWNER/$REPO" --public --description "$DESCRIPTION" \
                --homepage "https://meanderpaul.github.io/Zanzsoftwares/" \
                --source . --remote origin
        fi
    else
        echo "The GitHub CLI isn't installed or signed in."
        echo "Either run:  sudo apt install gh && gh auth login   then run this script again,"
        echo "or create an empty public repo named $REPO at https://github.com/new and run:"
        echo "  git remote add origin https://github.com/$OWNER/$REPO.git"
        echo "  ./push-to-github.sh"
        exit 1
    fi
fi

git push -u origin main

VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' src/driver_center/__init__.py)
echo
echo "Pushed to https://github.com/$OWNER/$REPO"
echo "To publish the .deb as a release, tag this version:"
echo "  git tag v$VERSION && git push origin v$VERSION"
