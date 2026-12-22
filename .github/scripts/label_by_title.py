"""Label an issue or a pull request by its title.

Run by the Labeler workflow when an issue or a pull request is opened, reopened or
retitled, to filter them by type. The labels a title gives replace the others of the list
below; a title that gives none leaves the labels as they are, so a label set by hand
stays. By hand, to label an older pull request, or to see what a title would get::

    GH_TOKEN=$(gh auth token) GITHUB_REPOSITORY=klima-aero/my-project \
        python3 .github/scripts/label_by_title.py pr 42 "feat(api): add the export"
    python3 .github/scripts/label_by_title.py --dry-run issue 0 "[Bug]: the export fails"

Standard library and the gh CLI only, on the runner's Python (3.11+). Creates a missing
label, with the color and description below.
"""

import argparse
import json
import os
import re
import subprocess


# A Conventional Commits title, type(scope)!: subject, as pull requests have.
CONVENTIONAL = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[^)]*)\))?(?P<breaking>!)?: ")
# The prefix of the issue forms (.github/ISSUE_TEMPLATE), which also set the label.
ISSUE_FORM = re.compile(r"^\[(?P<form>[A-Za-z]+)\]:")
# The Conventional Commits type each issue form stands for.
FORMS = {"bug": "fix", "feature": "feat"}
# The label of each type, for a pull request and for an issue.
TYPES = {
    "pr": {"feat": "feature", "fix": "fix", "perf": "performance", "docs": "documentation"},
    "issue": {"feat": "feature", "fix": "bug", "perf": "performance", "docs": "documentation"},
}
DEPENDENCY_SCOPES = {"deps", "deps-dev"}
# The labels a title gives: name -> (color, description). bug, documentation and
# dependencies are GitHub's and Dependabot's own.
LABELS = {
    "feature": ("a2eeef", "New feature or request"),
    "fix": ("d93f0b", "Fixes a bug"),
    "bug": ("d73a4a", "Something isn't working"),
    "performance": ("fbca04", "Faster or lighter"),
    "documentation": ("0075ca", "Improvements or additions to documentation"),
    "breaking": ("b60205", "Breaking change: a ! in the title"),
    "security": ("5319e7", "Security fix: scope security in the title"),
    "dependencies": ("0366d6", "Pull requests that update a dependency file"),
}


def labels_for(title: str, kind: str) -> set[str]:
    """Return the labels a title gives to an issue or a pull request (`kind`)."""
    types = TYPES[kind]
    if form := ISSUE_FORM.match(title):
        type_ = FORMS.get(form["form"].lower())
        return {types[type_]} if type_ else set()
    match = CONVENTIONAL.match(title)
    if match is None:
        return set()
    if match["scope"] in DEPENDENCY_SCOPES:
        return {"dependencies"}
    labels = {types[match["type"]]} if match["type"] in types else set()
    if match["breaking"]:
        labels.add("breaking")
    if match["scope"] == "security":
        labels.add("security")
    return labels


def gh_api(*args: str) -> str:
    """Return the output of a `gh api` call."""
    command = ["gh", "api", *args]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout  # noqa: S603


def apply(number: int, wanted: set[str]) -> None:
    """Give the issue or pull request `wanted` as its only labels among LABELS."""
    repository = f"repos/{os.environ['GITHUB_REPOSITORY']}"
    issue = f"{repository}/issues/{number}"
    current = {label["name"] for label in json.loads(gh_api(f"{issue}/labels"))}
    for name in sorted((current & LABELS.keys()) - wanted):
        gh_api("--method", "DELETE", f"{issue}/labels/{name}")
        print(f"removed {name}")
    for name in sorted(wanted - current):
        try:
            gh_api(f"{repository}/labels/{name}")
        except subprocess.CalledProcessError:
            color, description = LABELS[name]
            gh_api(
                f"{repository}/labels",
                "-f",
                f"name={name}",
                "-f",
                f"color={color}",
                "-f",
                f"description={description}",
            )
            print(f"created the label {name}")
        gh_api(f"{issue}/labels", "-f", f"labels[]={name}")
        print(f"added {name}")


def main() -> None:
    """Label the issue or pull request given by its kind, number and title."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("kind", choices=TYPES, help="an issue or a pull request (pr)")
    parser.add_argument("number", type=int, help="the issue's or pull request's number")
    parser.add_argument("title", help="its title")
    parser.add_argument("--dry-run", action="store_true", help="print the labels, change nothing")
    args = parser.parse_args()
    wanted = labels_for(args.title, args.kind)
    print(f"{args.title!r}: {', '.join(sorted(wanted)) or 'no label from the title'}")
    if wanted and not args.dry_run:
        apply(args.number, wanted)


if __name__ == "__main__":
    main()
