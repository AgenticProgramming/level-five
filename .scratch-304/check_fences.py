"""Cross-check markdown_fences.fenced_lines against pandoc's CommonMark reader.

Scratch, deleted before the stage ends.
"""
import json
import subprocess
import sys

sys.path.insert(0, sys.argv[1])
import markdown_fences  # noqa: E402


def pandoc_fenced(text: str) -> list[bool]:
    lines = markdown_fences.lines(text)
    out = subprocess.run(["pandoc", "-f", "commonmark+sourcepos", "-t", "json"],
                         input=text.encode("utf-8"), capture_output=True, check=True).stdout
    doc = json.loads(out)
    fenced = [False] * len(lines)

    def walk(node):
        if isinstance(node, dict):
            if node.get("t") == "CodeBlock":
                attrs = node["c"][0][2]
                positions = [value for key, value in attrs if key == "data-pos"]
                if positions:
                    pos = positions[-1]
                    covered = []
                    for segment in pos.split(";"):
                        start, end = segment.split("-")
                        sl, sc = map(int, start.split(":"))
                        el, ec = map(int, end.split(":"))
                        last = el if ec > 1 else el - 1
                        covered.append((sl, sc))
                        covered.extend((i, 1) for i in range(sl + 1, max(sl, last) + 1))
                    sl, sc = covered[0]
                    first = lines[sl - 1].expandtabs(4)
                    rest = first[sc - 1:].lstrip(" \t") if sc - 1 < len(first) else ""
                    content = node["c"][1]
                    content_lines = len(content.split("\n")) if content else 0
                    distinct = sorted({i for i, _ in covered})
                    if rest[:3] in ("```", "~~~") and len(distinct) > content_lines:
                        for i, _ in covered:
                            if i - 1 < len(fenced):
                                fenced[i - 1] = True
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(doc["blocks"])
    return fenced


def compare(name, text, verbose=True):
    mine = markdown_fences.fenced_lines(text)
    theirs = pandoc_fenced(text)
    if mine != theirs:
        print(f"DIFF {name}")
        if verbose:
            for i, (line, a, b) in enumerate(zip(markdown_fences.lines(text), mine, theirs)):
                mark = "  " if a == b else "!!"
                print(f"  {mark} {i+1:3d} mine={a!s:5} pandoc={b!s:5} {line!r}")
        return False
    return True


if __name__ == "__main__":
    cases = json.load(open(sys.argv[2], encoding="utf-8"))
    bad = 0
    for name, text in cases.items():
        if not compare(name, text):
            bad += 1
    print(f"{len(cases) - bad} of {len(cases)} agree")
