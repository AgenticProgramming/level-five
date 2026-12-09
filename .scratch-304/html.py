"""Print pandoc's CommonMark HTML for each argument. Scratch."""
import subprocess
import sys

for text in sys.argv[1:]:
    text = text.encode().decode("unicode_escape")
    out = subprocess.run(["pandoc", "-f", "commonmark", "-t", "html"],
                         input=text.encode(), capture_output=True).stdout.decode()
    print(repr(text))
    print(out)
    print("-----")
