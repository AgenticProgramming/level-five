"""Fuzz markdown_fences against pandoc. Scratch, deleted before the stage ends."""
import json
import random
import subprocess
import sys

sys.path.insert(0, sys.argv[1])
sys.path.insert(0, sys.argv[2])
import markdown_fences  # noqa: E402
from check_fences import pandoc_fenced  # noqa: E402

POOL = ["```", "~~~", "- ```", "  ```", "> ```", "1. ```", "\t```", "    ```", "<div>",
        "</div>", "<!--", "-->", "", "", "", "text", "- item", "  - nested", "> quote", ">",
        "```\t", "``` ", "````", "* * *", "---", "===", "# h", "<pre>", "</pre>", "-\t```",
        " - ```", "   ```", "  text", "    text", "\ttext", "1) x", "2. x", "- ", "-",
        "  > ```", ">  ```", "> - ```", "-  ```", "-     ```", "  ~~~", "``` py", "~~~ a`b",
        "``` a`b", "<!-- l5-sync-key: k -->", "<span>", "<a href='x'>", "     text",
        "-\ttext", "\t- ```", "  \t```", "1.  ```", "10. ```", "  1. ```", ">\t```",
        "<script>", "<?x", "?>", "*\t```", "+ ```", "  + ```", "    - ```",
        ">> ```", "> > ```", "   > ```", "- > ```", "> 1. ```", "<details>", "</details>",
        "<!-- x -->", "```` ", "~~~~", "   ~~~", "\t\t```", " \t```", "1.\t```", "*  ```",
        "- - -", "-   - ```", "  ```\t ", "```  \t", "> ", ">>", "- >", "   - ```"]
POOL = [one for one in POOL if one not in ("</script>", "</pre>", "<span>", "<a href='x'>")]


def batch_pandoc(texts):
    return [pandoc_fenced(t) for t in texts]


def main():
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    count = int(sys.argv[4]) if len(sys.argv) > 4 else 300
    rng = random.Random(seed)
    failures = []
    for n in range(count):
        size = rng.randint(1, 8)
        text = "\n".join(rng.choice(POOL) for _ in range(size))
        mine = markdown_fences.fenced_lines(text)
        theirs = pandoc_fenced(text)
        if mine != theirs:
            failures.append((text, mine, theirs))
    failures.sort(key=lambda f: len(f[0]))
    for text, mine, theirs in failures[:8]:
        print("DIFF", json.dumps(text))
        for line, a, b in zip(markdown_fences.lines(text), mine, theirs):
            print(f"   {'  ' if a == b else '!!'} mine={a!s:5} pandoc={b!s:5} {line!r}")
    print(f"{count - len(failures)} of {count} agree")


main()
