#!/usr/bin/env python3
"""Builds Oriel's download page from this repository's GitHub releases.

    python3 site/build.py                    # reads the releases from GitHub, writes _site/
    python3 site/build.py --releases r.json  # from a saved copy of the releases list

The page is plain files: index.html, download/index.html (always forwards to
the newest .dmg), latest.json and the assets. Python's standard library only.
"""

import argparse
import datetime
import hashlib
import html
import json
import os
import re
import shutil
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SKIPPED_SECTIONS = {"requirements", "install", "files"}  # said once on the page


def api(path):
    request = urllib.request.Request(
        "https://api.github.com/" + path,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "oriel-site-build"},
    )
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        request.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


# Release notes: the small part of Markdown they are written in.

def inline(text):
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for part in parts:
        if len(part) > 2 and part.startswith("`") and part.endswith("`"):
            out.append("<code>" + html.escape(part[1:-1], quote=False) + "</code>")
            continue
        part = html.escape(part, quote=False)
        part = re.sub(
            r"\[([^\]]+)\]\((https?://[^\s)]+)\)",
            lambda m: '<a href="%s">%s</a>' % (m.group(2).replace('"', "%22"), m.group(1)),
            part,
        )
        part = re.sub(
            r'(?<![">])\bhttps?://[^\s<)]*[^\s<).,;:]',
            lambda m: '<a href="%s">%s</a>' % (m.group(0).replace('"', "%22"), m.group(0)),
            part,
        )
        part = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", part)
        out.append(part)
    return "".join(out)


def notes_html(markdown, heading_shift=2):
    """Markdown to HTML: headings, paragraphs, nested lists, bold, code, links."""
    lines = markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out = []
    paragraph = []
    items = []       # open <li> elements, as their indents
    skipping = False

    def end_paragraph():
        if paragraph:
            out.append("<p>" + inline(" ".join(paragraph)) + "</p>")
            paragraph.clear()

    def end_lists(to_indent=-1):
        while items and items[-1] > to_indent:
            items.pop()
            out.append("</li></ul>")

    for line in lines:
        heading = re.match(r"(#{1,6})\s+(.*?)\s*#*$", line)
        if heading:
            end_paragraph()
            end_lists()
            level, title = len(heading.group(1)), heading.group(2)
            if level <= 2:
                skipping = title.strip().lower() in SKIPPED_SECTIONS
            if not skipping:
                level = min(level + heading_shift, 6)
                out.append("<h%d>%s</h%d>" % (level, inline(title), level))
            continue
        if skipping:
            continue
        if not line.strip():
            end_paragraph()
            continue
        indent = len(line) - len(line.lstrip(" "))
        item = re.match(r"\s*[-*]\s+(.*)", line)
        if item:
            end_paragraph()
            if items and indent > items[-1]:
                out.append("<ul>")
            else:
                end_lists(indent)
                if items:               # same level: next item
                    items.pop()
                    out.append("</li>")
                else:
                    out.append("<ul>")
            items.append(indent)
            out.append("<li>" + inline(item.group(1)))
            continue
        if items and indent > 0:
            end_lists(indent - 1)
            if items:                   # more text of the item above
                out.append("<p>" + inline(line.strip()) + "</p>")
                continue
        end_lists()
        paragraph.append(line.strip())
    end_paragraph()
    end_lists()
    return "\n".join(out)


def size_text(n):
    mb = n / 1e6
    if mb >= 1000:
        return "%.1f GB" % (mb / 1000)
    if mb >= 10:
        return "%d MB" % round(mb)
    if mb >= 1:
        return "%.1f MB" % mb
    return "%d KB" % max(1, round(n / 1000))


def date_text(iso):
    d = datetime.datetime.strptime(iso[:10], "%Y-%m-%d")
    return "%d %s %d" % (d.day, d.strftime("%B"), d.year)


def describe(release):
    """The parts of a GitHub release the page shows."""
    tag = release["tag_name"]
    dmg = source = sums = None
    for asset in release.get("assets", []):
        name = asset["name"]
        if name.endswith(".dmg") and dmg is None:
            dmg = asset
        elif name.endswith("-source.tar.gz"):
            source = asset
        elif name == "SHA256SUMS":
            sums = asset
    sha256 = ""
    if dmg and (dmg.get("digest") or "").startswith("sha256:"):
        sha256 = dmg["digest"][len("sha256:"):]
    return {
        "tag": tag,
        "version": tag[1:] if tag.startswith("v") else tag,
        "title": release.get("name") or tag,
        "date": release.get("published_at") or release.get("created_at") or "",
        "prerelease": bool(release.get("prerelease")),
        "page": release.get("html_url", ""),
        "dmg": dmg,
        "source": source,
        "sums": sums,
        "sha256": sha256,
        "notes": notes_html(release.get("body") or ""),
    }


def fill(template, values):
    def value(match):
        key = match.group(1)
        if key not in values:
            sys.exit("template: no value for {{%s}}" % key)
        return values[key]
    return re.sub(r"\{\{(\w+)\}\}", value, template)


def version_block(r, latest, first):
    e = lambda s: html.escape(str(s), quote=True)
    badges = ""
    if r is latest:
        badges = '<span class="badge badge-latest">Latest</span>'
    elif r["prerelease"]:
        badges = '<span class="badge">Preview</span>'
    files = []
    if r["dmg"]:
        files.append(
            '<a class="file file-main" href="%s"><svg viewBox="0 0 24 24" aria-hidden="true">'
            '<path d="M12 4v11m0 0l-4.5-4.5M12 15l4.5-4.5M5 19h14"/></svg>'
            '%s <span>%s</span></a>'
            % (e(r["dmg"]["browser_download_url"]), e(r["dmg"]["name"]), size_text(r["dmg"]["size"]))
        )
    if r["source"]:
        files.append(
            '<a class="file" href="%s">Source of the open-source parts <span>%s</span></a>'
            % (e(r["source"]["browser_download_url"]), size_text(r["source"]["size"]))
        )
    if r["sums"]:
        files.append('<a class="file" href="%s">Checksums</a>' % e(r["sums"]["browser_download_url"]))
    sha = ""
    if r["sha256"]:
        sha = (
            '<p class="sha"><span>SHA-256 of %s</span><code>%s</code></p>'
            % (e(r["dmg"]["name"]), e(r["sha256"]))
        )
    return (
        '<details class="version" id="%s"%s>\n'
        '<summary><span class="version-name">%s</span>%s'
        '<time datetime="%s">%s</time>'
        '<svg class="chevron" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg></summary>\n'
        '<div class="version-body">\n<div class="files">%s</div>\n%s\n<div class="notes">\n%s\n</div>\n</div>\n'
        "</details>"
        % (
            e(r["tag"]), " open" if first else "", e(r["title"]), badges,
            e(r["date"][:10]), date_text(r["date"]) if r["date"] else "",
            "\n".join(files), sha, r["notes"],
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "gangdol2012/oriel-releases"))
    parser.add_argument("--releases", help="a saved copy of the releases list (JSON) instead of asking GitHub")
    parser.add_argument("--latest", help="tag of the latest release (with --releases; default: the newest full release)")
    parser.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "_site"))
    parser.add_argument("--url", default=os.environ.get("SITE_URL", ""),
                        help="the page's public address, for link previews (https://…/)")
    args = parser.parse_args()

    if args.releases:
        with open(args.releases) as f:
            raw = json.load(f)
        latest_tag = args.latest
    else:
        raw = api("repos/%s/releases?per_page=100" % args.repo)
        try:
            latest_tag = api("repos/%s/releases/latest" % args.repo)["tag_name"]
        except Exception:
            latest_tag = None

    raw = [r for r in raw if not r.get("draft")]
    raw.sort(key=lambda r: r.get("published_at") or "", reverse=True)
    releases = [describe(r) for r in raw]
    full = [r for r in releases if not r["prerelease"] and r["dmg"]]
    if not full:
        sys.exit("no published release with a .dmg")
    latest = next((r for r in full if r["tag"] == latest_tag), full[0])
    releases.remove(latest)
    releases.insert(0, latest)

    out = args.out
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(os.path.join(out, "download"))
    shutil.copytree(os.path.join(HERE, "assets"), os.path.join(out, "assets"))
    with open(os.path.join(HERE, "style.css"), "rb") as f:
        css = f.read()
    with open(os.path.join(out, "style.css"), "wb") as f:
        f.write(css)
    cname = os.path.join(HERE, "CNAME")
    if os.path.exists(cname):
        shutil.copy(cname, os.path.join(out, "CNAME"))
    open(os.path.join(out, ".nojekyll"), "w").close()

    url = args.url.rstrip("/") + "/" if args.url else ""
    e = lambda s: html.escape(str(s), quote=True)
    dmg = latest["dmg"]
    values = {
        "version": e(latest["version"]),
        "dmg_url": e(dmg["browser_download_url"]),
        "dmg_name": e(dmg["name"]),
        "dmg_size": size_text(dmg["size"]),
        "date": date_text(latest["date"]),
        "versions": "\n".join(version_block(r, latest, i == 0) for i, r in enumerate(releases)),
        "releases_url": e("https://github.com/%s/releases" % args.repo),
        "css": "style.css?v=" + hashlib.sha256(css).hexdigest()[:10],
        "site_url": e(url),
        "og_image": e(url + "assets/og.jpg"),
        "year": str(datetime.date.today().year),
    }
    with open(os.path.join(HERE, "index.template.html")) as f:
        page = fill(f.read(), values)
    with open(os.path.join(out, "index.html"), "w") as f:
        f.write(page)

    with open(os.path.join(out, "download", "index.html"), "w") as f:
        f.write(
            '<!doctype html>\n<html lang="en"><meta charset="utf-8">\n'
            "<title>Download Oriel %s</title>\n"
            '<meta name="robots" content="noindex">\n'
            '<meta http-equiv="refresh" content="0; url=%s">\n'
            '<p>Downloading Oriel %s. If nothing happens, <a href="%s">download %s</a>.</p>\n</html>\n'
            % (values["version"], values["dmg_url"], values["version"], values["dmg_url"], values["dmg_name"])
        )

    with open(os.path.join(out, "latest.json"), "w") as f:
        json.dump(
            {
                "version": latest["version"],
                "date": latest["date"],
                "url": dmg["browser_download_url"],
                "name": dmg["name"],
                "size": dmg["size"],
                "sha256": latest["sha256"],
            },
            f, indent=2,
        )
        f.write("\n")

    print("Oriel %s (%s), %d versions -> %s" % (latest["version"], dmg["name"], len(releases), out))


if __name__ == "__main__":
    main()
