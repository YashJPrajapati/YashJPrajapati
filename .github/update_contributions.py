"""Rewrites the list of merged pull requests in README.md, between the two marker comments."""
import json
import os
import re
import sys
import urllib.parse
import urllib.request

USER = "YashJPrajapati"
START, END = "<!-- contributions:start -->", "<!-- contributions:end -->"


def search(state):
    """All of the user's public pull requests in other people's repositories."""
    items = []
    # GitHub's search returns at most 1,000 results, 100 at a time.
    for page in range(1, 11):
        query = urllib.parse.urlencode({
            "q": f"author:{USER} type:pr is:public -user:{USER} {state}",
            "sort": "created", "per_page": 100, "page": page,
        })
        request = urllib.request.Request(f"https://api.github.com/search/issues?{query}")
        if os.environ.get("GITHUB_TOKEN"):
            request.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.load(response)
        if result["incomplete_results"]:
            sys.exit("GitHub's search was incomplete, so the README stays as it is.")
        items += result["items"]
        if len(items) >= result["total_count"] or not result["items"]:
            break
    return items


def clean(title):
    """Pull request titles can be edited by other people, so nothing in them may act as markup."""
    title = re.sub(r"^\w+(\([^)]*\))?!?:\s*", "", title).replace("`", "")
    title = " ".join(title.split())
    title = title[:1].upper() + title[1:]
    title = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\*_\[\]|~])", r"\\\1", title)


def render(merged, waiting):
    projects = {}
    for item in sorted(merged, key=lambda i: i["pull_request"]["merged_at"], reverse=True):
        projects.setdefault(item["repository_url"].split("/repos/")[1], []).append(item)
    count = f"{len(merged)} pull request{'s' * (len(merged) != 1)} merged"
    lines = [
        f"**{count}** in {len(projects)} project{'s' * (len(projects) != 1)} run by other people, "
        f"and {waiting} waiting for review. This list updates itself.",
        "",
        "| Project | Merged | Latest |",
        "| --- | --- | --- |",
    ]
    for name, items in sorted(projects.items(), key=lambda p: -len(p[1])):
        query = urllib.parse.quote(f"is:pr is:merged author:{USER}")
        lines.append(
            f"| [{name.split('/')[1]}](https://github.com/{name}) "
            f"| [{len(items)}](https://github.com/{name}/pulls?q={query}) "
            f"| [{clean(items[0]['title'])}]({items[0]['html_url']}) |"
        )
    return "\n".join(lines)


def replace(readme, block):
    if readme.count(START) != 1 or readme.count(END) != 1:
        sys.exit("The README needs each marker comment exactly once.")
    before, rest = readme.split(START)
    return f"{before}{START}\n{block}\n{END}{rest.split(END)[1]}"


def self_test():
    def pull(repo, title, day):
        return {"repository_url": f"https://api.github.com/repos/{repo}", "title": title,
                "html_url": f"https://github.com/{repo}/pull/{day}",
                "pull_request": {"merged_at": f"2026-01-{day:02}T00:00:00Z"}}
    block = render([pull("a/one", "old", 1), pull("b/two", "fix(x): say `why`", 2),
                    pull("a/one", "a|b [c](http://d) <img src=x>", 3)], 4)
    rows = block.splitlines()[4:]
    assert block.startswith("**3 pull requests merged** in 2 projects") and "and 4 waiting" in block
    assert rows[0].startswith("| [one](https://github.com/a/one) | [2](")
    assert r"[A\|b \[c\](http://d) &lt;img src=x&gt;](https://github.com/a/one/pull/3)" in rows[0]
    assert "[Say why](https://github.com/b/two/pull/2)" in rows[1]
    page = replace(f"top\n{START}\nold\n{END}\nend\n", block)
    assert page.startswith("top\n") and page.endswith("\nend\n") and "\nold\n" not in page
    assert replace(page, block) == page


if __name__ == "__main__":
    self_test()
    if sys.argv[1:] == ["--test"]:
        sys.exit()
    merged = search("is:merged")
    if not merged:
        sys.exit("GitHub returned no merged pull requests, so the README stays as it is.")
    block = render(merged, len(search("is:open")))
    with open("README.md", encoding="utf-8", newline="") as file:
        readme = file.read()
    with open("README.md", "w", encoding="utf-8", newline="") as file:
        file.write(replace(readme, block))
