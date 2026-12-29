"""Tiny self-check for wp-post's Markdown renderer.

Run with:  python3 test_render.py
No test framework needed.
"""

import importlib.util
import os
import re
import sys

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("wp_post", os.path.join(here, "wp-post.py"))
wp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wp)


def eq(actual, expected, what):
    if actual != expected:
        print(f"FAIL: {what}\n  expected: {expected!r}\n  actual:   {actual!r}")
        return 1
    return 0


fails = 0

fails += eq(wp.markdown_to_html("# Hi"), "<h1>Hi</h1>", "h1")
fails += eq(wp.markdown_to_html("## Sub"), "<h2>Sub</h2>", "h2")
fails += eq(wp.markdown_to_html("**bold**"), "<p><strong>bold</strong></p>", "bold")
fails += eq(wp.markdown_to_html("*it*"), "<p><em>it</em></p>", "italic")
fails += eq(wp.markdown_to_html("~~gone~~"), "<p><del>gone</del></p>", "strike")
fails += eq(wp.markdown_to_html("`x`"), "<p><code>x</code></p>", "inline code")
fails += eq(wp.markdown_to_html("[t](https://a.b)"), '<p><a href="https://a.b">t</a></p>', "link")
fails += eq(wp.markdown_to_html("<https://a.b>"), '<p><a href="https://a.b">https://a.b</a></p>', "autolink")
fails += eq(wp.markdown_to_html("![a](https://a.b/i.png)"),
           '<p><img src="https://a.b/i.png" alt="a" /></p>', "image")
fails += eq(wp.markdown_to_html("a & b < c"), "<p>a &amp; b &lt; c</p>", "html escape")
fails += eq(wp.markdown_to_html("para one\nline two"), "<p>para one line two</p>", "paragraph join")

ol = wp.markdown_to_html("1. first\n   wrapped\n2. second\n")
fails += eq(ol.count("<ol>"), 1, "one <ol> for wrapped ordered list")
fails += eq(ol.count("<li>"), 2, "two ordered items")
fails += 0 if "first wrapped" in ol else 1

ul = wp.markdown_to_html("- a\n- b\n")
fails += eq(ul, "<ul>\n<li>a</li>\n<li>b</li>\n</ul>", "unordered list")

blk = wp.markdown_to_html("> quoted\n> more\n")
fails += 0 if "<blockquote>" in blk and "quoted more" in blk else 1

tbl = wp.markdown_to_html("| a | b |\n|---|---|\n| 1 | 2 |\n")
fails += 0 if "<table>" in tbl and "<th>" in tbl and "<td>1</td>" in tbl else 1

code = wp.markdown_to_html("```python\nx = 1 < 2\n```\n")
fails += 0 if '<code class="language-python">x = 1 &lt; 2</code>' in code else 1

hr = wp.markdown_to_html("---\n")
fails += eq(hr, "<hr />", "horizontal rule")

# balanced tags for a mixed document
doc = open("/tmp/opencode/features.md").read() if os.path.exists("/tmp/opencode/features.md") else ""
if doc:
    h = wp.markdown_to_html(doc)
    for t in ("h1", "h2", "h3", "p", "ul", "ol", "li", "strong", "em", "table", "blockquote", "pre", "code", "a"):
        o = len(re.findall(f"<{t}[ >]", h))
        c = len(re.findall(f"</{t}>", h))
        if o != c:
            print(f"FAIL: unbalanced <{t}>: {o} open, {c} close")
            fails += 1

if fails:
    print(f"{fails} failure(s)")
    sys.exit(1)
print("all tests passed")
