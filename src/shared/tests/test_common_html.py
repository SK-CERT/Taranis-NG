"""Tests for the HTML helpers every collector runs its content through.

``simplify_html_text`` is the last thing standing between a collected page or email and
the database, and the news item detail view renders its output with ``v-html``. So the
two properties asserted here are: text is never lost to markup the application does not
render itself, and nothing outside the allowlist survives.
"""

import time
from collections.abc import Callable

import pytest
from bs4 import BeautifulSoup, Comment, NavigableString, Tag
from shared.common import (
    ALLOWED_HTML_ATTRS,
    ALLOWED_HTML_TAGS,
    BLOCK_HTML_TAGS,
    DISCARDED_HTML_TAGS,
    SEPARATED_HTML_TAGS,
    remove_empty_html_tags,
    resolve_relative_links,
    sanitize_content_html,
    simplify_html_text,
    strip_html,
    text_to_simple_html,
)

from shared import common

# One of the inputs below starts with an XML declaration, which Beautiful Soup remarks on.
pytestmark = pytest.mark.filterwarnings("ignore:It looks like you're using an HTML parser to parse an XML document")


def test_allowed_tags_are_kept_with_their_href() -> None:
    html = '<p>See <a href="https://example.com/" class="link">this</a>.</p>'

    assert simplify_html_text(html) == '<p>See <a href="https://example.com/">this</a>.</p>'


def test_unsupported_tag_is_unwrapped_and_keeps_its_text() -> None:
    # <article> is not rendered, but everything a sender wrote inside it still is.
    assert "the text" in simplify_html_text("<article>the text</article>")


def test_full_html_document_keeps_its_body() -> None:
    html = "<html><head><title>Subject</title></head><body><p>Body text</p></body></html>"

    result = simplify_html_text(html)

    assert "<p>Body text</p>" in result
    assert "Subject" not in result  # the <head> goes, with everything in it


def test_table_layout_keeps_its_cells_and_row_breaks() -> None:
    html = "<table><tr><td>First</td><td>Second</td></tr><tr><td>Third</td></tr></table>"

    result = simplify_html_text(html)

    # Cells stay on their row's line, rows are separated by the <div> a row becomes.
    assert "First Second" in strip_html(result)
    assert result.count("<div>") >= 2
    assert "<td>" not in result


def test_script_and_style_are_dropped_with_their_content() -> None:
    html = "<div><style>p { color: red }</style><script>alert(1)</script><p>Body</p></div>"

    result = simplify_html_text(html)

    assert "alert" not in result
    assert "color: red" not in result
    assert "<p>Body</p>" in result


def test_comments_are_dropped() -> None:
    # Outlook conditional comments are pure bulk in an HTML email.
    assert "mso" not in simplify_html_text("<!--[if mso]><p>hidden</p><![endif]--><p>Body</p>")


def test_event_handler_attributes_do_not_survive() -> None:
    result = simplify_html_text('<p onclick="steal()">Body</p><img src="x" onerror="steal()">')

    assert "onclick" not in result
    assert "onerror" not in result


def test_preformatted_text_is_escaped_not_parsed() -> None:
    # A plain text email quoting a bracketed URL keeps it; unescaped it would be read as
    # a tag and disappear.
    result = text_to_simple_html("Advisory at <https://example.com/a>\n  indented", preformatted_text=True)

    assert result == "<pre>Advisory at &lt;https://example.com/a&gt;\n  indented</pre>"
    assert simplify_html_text(result) == result


def test_preformatted_text_survives_the_full_sanitization_chain() -> None:
    content = text_to_simple_html("line one\nline two", preformatted_text=True)

    assert remove_empty_html_tags(simplify_html_text(content)) == "<pre>line one\nline two</pre>"


def test_empty_text_stays_empty() -> None:
    assert text_to_simple_html("", preformatted_text=True) == ""
    assert text_to_simple_html(None, preformatted_text=False) == ""


def test_root_relative_link_is_resolved_against_the_source_page() -> None:
    # Left relative, the GUI resolves this against the Taranis origin and the link points
    # back at this instance instead of the advisory it was collected from.
    html = '<a href="/security/security-advisories/cve-2026-75889/">Alloy</a>'

    result = resolve_relative_links(html, "https://grafana.com/security/security-advisories/")

    assert result == '<a href="https://grafana.com/security/security-advisories/cve-2026-75889/">Alloy</a>'


def test_path_relative_link_is_resolved_against_the_source_page() -> None:
    html = '<a href="cve-2026-75889/">Alloy</a>'

    result = resolve_relative_links(html, "https://grafana.com/security/security-advisories/")

    assert 'href="https://grafana.com/security/security-advisories/cve-2026-75889/"' in result


def test_absolute_and_non_network_links_are_left_alone() -> None:
    html = '<a href="https://example.com/a">a</a><a href="mailto:x@example.com">b</a>'

    assert resolve_relative_links(html, "https://grafana.com/security/") == html


def test_missing_base_url_leaves_the_html_untouched() -> None:
    # Manually entered items have no source page to resolve against.
    html = '<a href="/relative">a</a>'

    assert resolve_relative_links(html, "") == html


def test_links_survive_the_full_sanitization_chain_absolute() -> None:
    # The order the collectors use: simplify, then resolve, then drop empties.
    content = '<table><tr><td><a href="/a/b" class="x">Advisory</a></td></tr></table>'

    result = remove_empty_html_tags(resolve_relative_links(simplify_html_text(content), "https://example.com/list/"))

    assert '<a href="https://example.com/a/b">Advisory</a>' in result


@pytest.mark.parametrize(
    "html",
    [
        "<html><head><title>T</title><style>x{}</style></head><body><p>a<p>b</p></p></body></html>",
        "<table><tr><td>c</td><th>d</th></tr></table><article><section>deep</section></article>",
        '<div><span></span><p> </p><p><b></b><br></p><img src="x"><a href="/rel">link</a><a href="">e</a></div>',
        "<p>unclosed <b>bold <i>both</p> tail &amp; &lt;tag&gt; &nbsp; x</p>",
        "<!--[if mso]><p>hidden</p><![endif]--><ul><li></li><li>item</li></ul>",
        '<pre>  keep\n  spaces &lt;a&gt;</pre><code></code><p onclick="x()">txt</p><script>alert(1)</script>',
        "<ul><li><ul><li></li></ul></li></ul><div><div><div></div></div></div>after",
        "plain text",
        "",
    ],
)
@pytest.mark.parametrize("base_url", ["https://example.com/list/", ""])
def test_one_pass_sanitizing_matches_the_three_step_chain(html: str, base_url: str) -> None:
    # Collectors and manual entry use the one-pass form; it must store exactly what the chain did.
    chained = remove_empty_html_tags(resolve_relative_links(simplify_html_text(html), base_url))

    assert sanitize_content_html(html, base_url) == chained


def remove_empty_tags_the_former_way(soup: BeautifulSoup) -> None:
    """Removing empty tags as it was done before it became one pass, kept as the reference.

    Each run over the document removes only the innermost empty tags and reads the text of
    every tag in full: cubic in the depth of the nesting.
    """
    changed = True
    while changed:
        changed = False
        for tag in soup.find_all():
            if tag.name in ["br", "img"]:
                continue
            if not tag.get_text(strip=True) and not tag.find_all():
                tag.decompose()
                changed = True


def remove_empty_html_tags_the_former_way(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    remove_empty_tags_the_former_way(soup)
    return str(soup).strip()


def simplify_soup_the_former_way(soup: BeautifulSoup) -> None:
    """``_simplify_soup`` as it was before it became one walk, kept as the reference.

    Every node is taken out with Beautiful Soup's own ``extract()``, ``decompose()`` or
    ``unwrap()``, which look the node up among its siblings and go down to the last node inside
    it each time: quadratic in the number of siblings and in the depth of the nesting.
    """
    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        comment.extract()
    for tag in soup.find_all(list(DISCARDED_HTML_TAGS)):
        tag.decompose()
    for tag in soup.find_all(name=True):
        if tag.name in ALLOWED_HTML_TAGS:
            tag.attrs = {k: v for k, v in tag.attrs.items() if k in ALLOWED_HTML_ATTRS.get(tag.name, [])}
        elif tag.name in BLOCK_HTML_TAGS:
            tag.name = "div"
            tag.attrs = {}
        else:
            if tag.name in SEPARATED_HTML_TAGS:
                tag.append(" ")
            tag.unwrap()


def simplify_html_text_the_former_way(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    simplify_soup_the_former_way(soup)
    return str(soup)


def sanitize_content_html_the_former_way(html: str, base_url: str) -> str:
    # The same parsed tree goes through all three steps, as in sanitize_content_html().
    soup = BeautifulSoup(html, "html.parser")
    simplify_soup_the_former_way(soup)
    if base_url:
        common._resolve_links_in_soup(soup, base_url)
    remove_empty_tags_the_former_way(soup)
    return str(soup).strip()


EMPTY_TAG_CASES = [
    # Nested empties, alone and next to text.
    "<b><b><b></b></b></b>",
    "<p>x</p>" + "<b>" * 40 + "</b>" * 40,
    "<div><p><span><i></i></span></p></div>tail",
    "<div><b></b><i></i><u></u></div>",
    "<ul><li><b></b></li><li><i> </i></li></ul>",
    "<ul><li><ul><li></li></ul></li></ul><div><div><div></div></div></div>after",
    "<div><div><div>deep text</div></div></div>",
    "<div><div></div>text<div></div></div>",
    "<div>" + "<b></b>" * 30 + "x" + "<i></i>" * 30 + "</div>",
    "<div>" + "<b>x</b><b></b>" * 30 + "</div>",
    # Empties with attributes: an attribute does not make a tag worth keeping.
    '<a href="https://example.com/"></a>',
    '<span class="icon icon-warning"></span><p id="x" data-a="1"></p>',
    '<div id="anchor"><a name="top"></a></div>',
    '<p style="margin:0"><span lang="en"> </span></p>',
    # Whitespace only, in every spelling str.strip() knows.
    "<p> </p>",
    "<p>\n\t </p>",
    "<p>&nbsp;</p>",
    "<p>\u3000</p>",
    "<p>&#8203;</p>",  # a zero-width space is not whitespace: the tag stays
    "<div> <b> </b> </div>",
    " <p> </p> ",
    "<pre>\n\n</pre>",
    "<pre>  </pre><code>\t</code>",
    # Void elements: <br> and <img> stay and keep what is around them, the others do not.
    "<br>",
    "<p><br></p>",
    "<p><br/></p>",
    '<img src="x.png">',
    '<p><img src="x.png"></p>',
    "<div><br><b></b></div>",
    "<div><b><br></b><i></i></div>",
    "<b><img></b>",
    "<br><br><br>",
    "<hr>",
    "<p><hr></p>",
    "<div><hr><hr></div>",
    "<p><input type=text></p>",
    "<p><wbr></p>",
    # Text mixed with empties.
    "text <b></b> more",
    "<b>bold</b><i></i> and <u> </u>tail",
    "a<p></p>b<p>c</p>d",
    "<p>a<b></b>b</p>",
    "<p>x<span><span></span></span>y<span><span>z</span></span></p>",
    "x<br>y<br>z",
    '<div><span></span><p> </p><p><b></b><br></p><img src="x"><a href="/rel">link</a><a href="">e</a></div>',
    "<table><tr><td></td><td> </td></tr><tr><td>x</td></tr></table>",
    # Comments and the strings Beautiful Soup does not count as text.
    "<p><!-- only a comment --></p>",
    "<div><!-- c --><b></b></div>after",
    "<p>a<!-- c -->b</p>",
    "<!--[if mso]><p>hidden</p><![endif]--><ul><li></li><li>item</li></ul>",
    "<script>var a = 1;</script>",
    "<div><script>x()</script></div>",
    "<style>p{}</style><p></p>",
    "<template><p>inside</p></template>",
    "<ruby>kanji<rt>kan</rt></ruby>",
    "<p><rt>kan</rt></p>",
    "<rt><b>kan</b></rt>",
    "<!DOCTYPE html><html><body></body></html>",
    # Markup that is not well formed.
    "<p><b>",
    "</p></b>",
    "<p><b></p></b>",
    "<p>unclosed <b>bold <i>both</p> tail &amp; &lt;tag&gt; &nbsp; x</p>",
    "<li>one<li><li>three",
    "<a href='x'",
    "&amp;<i>&lt;</i>",
    "plain text",
    "",
]


@pytest.mark.parametrize("html", EMPTY_TAG_CASES)
def test_empty_tags_are_removed_as_they_were_before_the_single_pass(html: str) -> None:
    assert remove_empty_html_tags(html) == remove_empty_html_tags_the_former_way(html)


@pytest.mark.parametrize("html", EMPTY_TAG_CASES)
@pytest.mark.parametrize("base_url", ["https://example.com/list/", ""])
def test_sanitizing_stores_what_it_did_before_the_single_pass(html: str, base_url: str) -> None:
    assert sanitize_content_html(html, base_url) == sanitize_content_html_the_former_way(html, base_url)


def number_sequence(seed: int) -> Callable[[int], int]:
    """A repeatable source of numbers below a bound: the same markup on every run."""
    state = seed

    def below(bound: int) -> int:
        nonlocal state
        state = (state * 6364136223846793005 + 1442695040888963407) % 2**64
        return (state >> 33) % bound

    return below


def generated_markup(below: Callable[[int], int], depth: int = 0) -> str:
    """Markup with tags of every kind the sanitizer tells apart, some empty, some left unclosed."""
    names = ["p", "div", "b", "i", "span", "a", "ul", "li", "br", "img", "pre", "table", "tr", "td", "section", "font", "script", "hr", "rt"]
    texts = ["", "", " ", "\n", "&nbsp;", "text", "a b", "&amp;", "<!-- c -->", " tail "]
    attributes = ["", "", ' class="c"', ' href="/rel"', ' id="i" style="x:y"']
    parts = []
    for _ in range(below(5)):
        if depth > 6 or below(100) < 35:
            parts.append(texts[below(len(texts))])
            continue
        name = names[below(len(names))]
        opening = f"<{name}{attributes[below(len(attributes))]}>"
        if name in ("br", "img", "hr") and below(100) < 80:
            parts.append(opening)
        else:
            parts.append(opening + generated_markup(below, depth + 1) + (f"</{name}>" if below(100) < 90 else ""))
    return "".join(parts)


def test_generated_markup_comes_out_as_it_did_before_the_single_pass() -> None:
    below = number_sequence(20261214)

    for _ in range(400):
        html = generated_markup(below)
        assert remove_empty_html_tags(html) == remove_empty_html_tags_the_former_way(html), html
        assert sanitize_content_html(html, "") == sanitize_content_html_the_former_way(html, ""), html


def test_the_tree_is_left_whole_after_empty_tags_are_removed() -> None:
    # Children are taken out of their parent's list directly; what Beautiful Soup walks when
    # it writes the markup out (next_element) must still be what the lists hold.
    soup = BeautifulSoup("<div><b></b>one<i><u></u></i><p>two<span></span></p><b></b></div><b></b>tail<i></i>", "html.parser")
    common._remove_empty_tags_in_soup(soup)

    by_lists = []
    pending = [soup]
    while pending:
        node = pending.pop()
        children = getattr(node, "contents", [])
        for position, child in enumerate(children):
            assert child.parent is node
            assert child.previous_sibling is (children[position - 1] if position else None)
            assert child.next_sibling is (children[position + 1] if position + 1 < len(children) else None)
        if node is not soup:
            by_lists.append(node)
        pending.extend(reversed(children))
    assert [id(node) for node in soup.descendants] == [id(node) for node in by_lists]
    assert str(soup) == "<div>one<p>two</p></div>tail"


@pytest.mark.parametrize(
    ("name", "html", "expected_length"),
    [
        # 800 of these took 22.6 s, and the time grew with the cube of the depth.
        ("nested empty tags", "<p>x</p>" + "<b>" * 50000 + "</b>" * 50000, len("<p>x</p>")),
        ("nested tags around text", "<b>" * 50000 + "x" + "</b>" * 50000, 350001),
        ("an empty tag at every level", "<div><i></i>" * 20000 + "x" + "</div>" * 20000, 220001),
        ("empty tags side by side", "<div>" + "<b></b>" * 50000 + "</div>", 0),
        ("every other tag empty", "<div>" + "<b>x</b><b></b>" * 50000 + "</div>", 400011),
    ],
)
def test_removing_empty_tags_takes_time_in_proportion_to_the_markup(name: str, html: str, expected_length: int) -> None:
    # Far beyond Python's recursion limit of 1000 as well: nothing here may call itself per level.
    # On a tree parsed here: the functions that take markup keep only the text of markup this deep.
    soup = BeautifulSoup(html, "html.parser")
    started = time.perf_counter()
    common._remove_empty_tags_in_soup(soup)
    elapsed = time.perf_counter() - started

    assert len(str(soup).strip()) == expected_length, name
    # Measured well under a second. The former loop would need hours.
    assert elapsed < 20, f"{name}: {elapsed:.1f} s"


def test_sanitizing_deeply_nested_empty_tags_is_quick() -> None:
    started = time.perf_counter()
    result = sanitize_content_html("<p>x</p>" + "<b>" * 50000 + "</b>" * 50000, "https://example.com/")
    elapsed = time.perf_counter() - started

    # Nested this deep, markup is kept as its text (see the last part of this file).
    assert result == "x"
    assert elapsed < 20, f"{elapsed:.1f} s"


# --- simplifying in one walk ------------------------------------------------------------------
#
# _simplify_soup() used to take the nodes out one at a time (simplify_soup_the_former_way above).
# It now decides every node once, puts the tree together from what stays, and sets the links
# Beautiful Soup walks by at the end. What it leaves has to be the tree it left before, node for
# node - and, whatever the markup, nothing but allowed tags and allowed attributes.

SIMPLIFY_CASES = [
    # Ordinary markup: a page, a table, lists, links, attributes.
    '<p>See <a href="https://example.com/" class="link">this</a>.</p>',
    "<html><head><title>Subject</title></head><body><p>Body text</p></body></html>",
    "<table><tr><td>First</td><td>Second</td></tr><tr><td>Third</td></tr></table>",
    "<table><caption>c</caption><thead><tr><th>h</th></tr></thead><tbody><tr><td>d</td></tr></tbody><tfoot></tfoot></table>",
    "<html><head><title>T</title><style>x{}</style></head><body><p>a<p>b</p></p></body></html>",
    "<section><h5>h</h5><h6>h</h6><address>a</address></section>",
    "<dl><dt>t</dt><dd>d</dd></dl>",
    "<figure><img src=x><figcaption>c</figcaption></figure>",
    "<colgroup><col><col></colgroup>",
    "<h1>1</h1><h2>2</h2><h3>3</h3><h4>4</h4><h5>5</h5><h6>6</h6>",
    '<a href="/x" title="t" onclick="e()" target=_blank rel=nofollow>l</a>',
    '<span style="x" class="a b" id=i data-x=1>s</span>',
    '<div class="a" hidden><div id=b><div style="c">x</div></div></div>',
    "<hr class=x id=y>",
    '<p onclick="steal()">Body</p><img src="x" onerror="steal()">',
    "<center><font><center>x</center></font></center>",
    "<font><font><font>deep</font></font></font>",
    "<ruby>kanji<rt>kan</rt></ruby><rp>(</rp><rt>kan</rt><rp>)</rp>",
    "<o:p>office</o:p><svg:rect>x</svg:rect><x-custom a=1>custom</x-custom>",
    "<FONT>x</FONT><DIV CLASS=a>y</DIV><a HREF=/x Href=/y>case</a>",
    "<p>caf\u00e9 \u4e2d\u6587</p>&nbsp;&copy;&#x41;&bogus;&",
    "<p>\r\nline\r\n</p>\x00<p>nul\x00</p>",
    # Comments in every position.
    "<!-- first -->",
    "<!-- a --><!-- b -->",
    "x<!-- c -->y",
    "<!-- c -->x",
    "x<!-- c -->",
    "<p><!-- only --></p>",
    "<p>a<!-- c -->b</p>",
    "<p><!-- c -->a</p><!-- d -->",
    "<font><!-- in an unwrapped tag -->x</font>",
    "<font><!-- a --></font><font><!-- b --></font>",
    "<td><!-- in a cell --></td>",
    "<td>a<!-- c --></td><td><!-- c -->b</td>",
    "<table><!-- t --><tr><!-- r --><td>x</td></tr></table>",
    "<script><!-- not a comment to the parser --></script>after",
    "<head><!-- in head --></head>after",
    "<div><!-- 1 --><span><!-- 2 --><b><!-- 3 -->x<!-- 4 --></b><!-- 5 --></span><!-- 6 --></div>",
    "<!--[if gte mso 9]><xml><o:p>x</o:p></xml><![endif]-->y",
    "<!--[if mso]><p>hidden</p><![endif]--><p>Body</p>",
    "<![if !mso]><p>shown</p><![endif]>",
    "<!-- unclosed comment <p>x</p>",
    "<!---->",
    "<!-->x",
    "<!-- a -- b -->x",
    "<p>x</p><!--",
    "<a href='/x'><!-- c --></a>",
    "<pre><!-- c -->\n code</pre>",
    "<br><!-- c --><br>",
    "<!-- <script>alert(1)</script> -->safe",
    # An empty comment inside <pre>: see test_an_empty_comment_inside_pre_stays_as_it_did.
    "<pre><!----></pre>",
    "<pre>a<!---->b</pre>",
    "<pre><b><!----></b>x</pre>",
    "<pre><!--></pre>x",
    "<div><pre><td><!----></td></pre></div>",
    "<textarea><!----></textarea>x",
    # Discarded tags, inside each other and inside unwrapped tags.
    "<script>a</script>",
    "<script>a</script><script>b</script>x",
    "<head><title>T</title><meta charset=x><link rel=y><style>s{}</style></head>b",
    "<form><input name=a><select><option>1</option></select><textarea>t</textarea><button>go</button></form>after",
    "<svg><title>t</title><script>s</script><circle r=1></circle></svg>x",
    "<object><embed src=x><object>inner</object></object>y",
    "<font><script>a</script>x</font>",
    "<font><font><style>s</style>x</font></font>",
    "<td><script>s</script>cell</td>",
    "<td><form>f</form></td><td>b</td>",
    "<p>a<script>s</script>b</p>",
    "<div><noscript><p>n</p></noscript><iframe src=x>i</iframe></div>",
    "<template><p>t</p><script>s</script></template>x",
    "<math><mi>x</mi></math>y<frameset><frame src=a></frameset>z",
    "<applet>a</applet><base href=/x>b<select><option>1<option>2</select>t",
    "<script><script>x</script></script>y",
    "<style></style><title></title><p>x</p>",
    "<form><p>inside a form left open",
    "<b><form><i>x</i></form></b>",
    "<span><svg><span>x</span></svg></span>",
    "<head><head>x</head></head>",
    "<textarea><b>bold</b></textarea>",
    "<button><font>x</font></button><font><button>y</button></font>",
    "<meta><link><base><input><embed>text",
    "<p><script>",
    "<script>unclosed",
    # Table cells, nested and side by side.
    "<td>a</td>",
    "<td>a</td><td>b</td>",
    "<th>a</th><td>b</td><th>c</th>",
    "<td><td>a</td></td>",
    "<td>a<td>b<td>c",
    "<td></td>",
    "<td></td><td></td>",
    "<td><b>a</b></td><td><i>b</i></td>",
    "<td><font>a</font></td><font><td>a</td></font>",
    "<td><table><tr><td>inner</td></tr></table></td>",
    "<tr><td>a</td>text<td>b</td></tr>",
    "<td> </td><td>\n</td>",
    "<td><p>a</p><p>b</p></td>",
    "<td><!-- c --></td><td><script>s</script></td>",
    "<p><td>a</td></p>",
    "<td>a</td> <td>b</td>",
    "<th><th><th>x</th></th></th>",
    "<td>a</td><td><td>b</td><td>c</td></td>",
    "<a href=/x><td>cell</td></a><td><a href=/x>link</a></td>",
    # Doctype, CDATA, processing instructions, declarations.
    "<!DOCTYPE html><html><body></body></html>",
    "<!doctype html><p>x</p>",
    "<![CDATA[x]]><p></p>",
    "<p><![CDATA[ in p ]]></p>",
    "<?xml version='1.0'?><p></p>",
    "<?php echo 1; ?>x<p><?pi x?></p>",
    "<!ELEMENT br EMPTY>x<!ENTITY a 'b'><p>x</p>",
    "<font><!DOCTYPE x>y</font>",
    "<td><![CDATA[c]]></td>",
    "<script><![CDATA[x]]></script>y",
    "<!DOCTYPE html><!-- c --><html><!-- d --><head></head><body>b</body></html>",
    "<pre><![CDATA[]]><?></pre>",
    # Markup that is not well formed, tags closed in the wrong order.
    "<p><b>",
    "</p></b>",
    "<p><b></p></b>",
    "<<p>>",
    "<p <b>x</b>",
    "<a href='x'",
    "<b></b",
    "<b><i>x</b></i>",
    "<i><b>x</i>y</b>z",
    "<font><b>x</font>y</b>",
    "<b><font>x</b>y</font>",
    "<td><b>x</td>y</b>",
    "<table><td>x</table>y</td>",
    "</font>x",
    "x</div></div>",
    "<div></span>x</div>",
    "<p>a<p>b<p>c",
    "<ul><li>a<li>b</ul>",
    "<a href=/1><a href=/2>x</a></a>",
    "<font color=red size=1>x",
    "<p/>x<br/>x<br></br>y<div/>x<font/>x<td/>x<script/>x",
    '<a href="x" href="y">dup</a>',
    "<b <i>>x</i></b>",
    "<1>x</1>< p>x</ p>",
    "<p\n class=a\n>x</p\n>",
    "<a href=java&#115;cript:alert(1)>x</a>",
    "<!-->",
    "<!",
    "<",
    ">",
    "</",
    "<>",
    "</>",
]


def nodes_in_lists(root: Tag) -> list:
    """Everything inside a tag or a document, as its lists of children hold it, in document order."""
    found = []
    pending = list(reversed(root.contents))
    while pending:
        node = pending.pop()
        found.append(node)
        if isinstance(node, Tag):
            pending.extend(reversed(node.contents))
    return found


def tree_of(soup: BeautifulSoup) -> list[tuple]:
    """The tree as data: for every node how deep it is, what kind of node it is, and what it holds."""
    rows = []
    pending = [(child, 0) for child in reversed(soup.contents)]
    while pending:
        node, depth = pending.pop()
        if isinstance(node, Tag):
            rows.append((depth, "tag", node.name, sorted(node.attrs.items(), key=str), node.can_be_empty_element))
            pending.extend((child, depth + 1) for child in reversed(node.contents))
        else:
            # The kind matters too: a doctype, a CDATA section and ruby text are written and counted differently.
            rows.append((depth, type(node).__name__, str(node)))
    return rows


def assert_links_are_whole(soup: BeautifulSoup) -> None:
    """What Beautiful Soup walks by - parent, siblings, next and previous element - is what the lists of children hold."""
    by_lists = nodes_in_lists(soup)
    for holder in [soup, *(node for node in by_lists if isinstance(node, Tag))]:
        previous = None
        for child in holder.contents:
            assert child.parent is holder
            assert child.previous_sibling is previous
            if previous is not None:
                assert previous.next_sibling is child
            previous = child
        if previous is not None:
            assert previous.next_sibling is None
        # descendants reads the end of a tag off its next sibling's previous_element.
        assert [id(node) for node in holder.descendants] == [id(node) for node in nodes_in_lists(holder)]
    chain = []
    element = soup.next_element
    previous = soup
    while element is not None:
        assert element.previous_element is previous
        chain.append(element)
        previous = element
        element = element.next_element
    assert [id(node) for node in chain] == [id(node) for node in by_lists]


def ids_of_what_goes(soup: BeautifulSoup) -> set[int]:
    """Before simplifying: comments, discarded tags and all that is inside them, and the tags that are only unwrapped."""
    going = set()
    pending = [(child, False) for child in soup.contents]
    while pending:
        node, inside_discarded = pending.pop()
        if isinstance(node, Tag):
            discarded = inside_discarded or node.name in DISCARDED_HTML_TAGS
            if discarded or node.name not in ALLOWED_HTML_TAGS | BLOCK_HTML_TAGS:
                going.add(id(node))
            pending.extend((child, discarded) for child in node.contents)
        elif inside_discarded or (isinstance(node, Comment) and node):
            going.add(id(node))
    return going


def everything_reachable(soup: BeautifulSoup) -> dict[int, object]:
    """Every node that can be got to from the document, by any link there is."""
    reached: dict[int, object] = {}
    pending: list = [soup]
    while pending:
        node = pending.pop()
        if node is None or id(node) in reached:
            continue
        reached[id(node)] = node
        pending.extend([node.parent, node.next_sibling, node.previous_sibling, node.next_element, node.previous_element])
        if isinstance(node, Tag):
            pending.extend(node.contents)
    return reached


def assert_simplified_as_before(html: str) -> None:
    former = BeautifulSoup(html, "html.parser")
    simplify_soup_the_former_way(former)
    simplified = BeautifulSoup(html, "html.parser")
    common._simplify_soup(simplified)

    # The same tree, node for node: adjacent strings are not run together, and each is of the kind it was.
    assert tree_of(simplified) == tree_of(former)
    assert simplified.get_text() == former.get_text()
    assert simplified.get_text(separator=" ", strip=True) == former.get_text(separator=" ", strip=True)
    # And the same text from everything that is built on it.
    assert simplify_html_text(html) == simplify_html_text_the_former_way(html)
    for base_url in ("https://example.com/list/", ""):
        assert sanitize_content_html(html, base_url) == sanitize_content_html_the_former_way(html, base_url)
        chained = remove_empty_html_tags_the_former_way(resolve_relative_links(simplify_html_text_the_former_way(html), base_url))
        assert remove_empty_html_tags(resolve_relative_links(simplify_html_text(html), base_url)) == chained
    assert remove_empty_html_tags(html) == remove_empty_html_tags_the_former_way(html)


def assert_simplified_is_safe_and_whole(html: str) -> None:
    soup = BeautifulSoup(html, "html.parser")
    before = nodes_in_lists(soup)  # held to the end, so that no id is given out a second time
    going = ids_of_what_goes(soup)
    staying = {id(node) for node in before} - going

    common._simplify_soup(soup)

    reached = everything_reachable(soup)
    # Nothing that was dropped can be got to any more, by any link: not a comment, not a discarded
    # tag or anything inside one, not a tag that was unwrapped.
    assert not going & set(reached)
    for node in reached.values():
        if node is soup:
            continue
        if isinstance(node, Tag):
            # Every tag left is an allowed one (a block tag has become a <div>), with allowed attributes only.
            assert node.name in ALLOWED_HTML_TAGS
            assert set(node.attrs) <= set(ALLOWED_HTML_ATTRS.get(node.name, []))
        else:
            assert not (isinstance(node, Comment) and node)
        # What is there was there before and was to stay, or is the blank put after a table cell.
        assert id(node) in staying or (type(node) is NavigableString and node == " ")
    # Everything that was to stay is still there.
    assert staying <= set(reached)

    # The tree is one the steps that follow can walk.
    assert_links_are_whole(soup)
    common._resolve_links_in_soup(soup, "https://example.com/list/")
    assert_links_are_whole(soup)
    common._remove_empty_tags_in_soup(soup)
    assert_links_are_whole(soup)
    assert str(soup).strip() == sanitize_content_html(html, "https://example.com/list/")


@pytest.mark.parametrize("html", SIMPLIFY_CASES + EMPTY_TAG_CASES)
def test_simplifying_gives_what_it_gave_before_the_single_walk(html: str) -> None:
    assert_simplified_as_before(html)


@pytest.mark.parametrize("html", SIMPLIFY_CASES + EMPTY_TAG_CASES)
def test_what_simplifying_leaves_is_allowed_markup_only_in_a_whole_tree(html: str) -> None:
    assert_simplified_is_safe_and_whole(html)


def generated_document(below: Callable[[int], int], depth: int = 0) -> str:
    """Markup of every kind the simplifier tells apart, in every place: tags left open or closed by the wrong tag too."""
    names = [
        *("p", "div", "b", "i", "span", "a", "ul", "li", "br", "pre", "code", "blockquote", "h1"),  # allowed
        *("table", "tr", "tbody", "section", "h5", "hr", "center", "dl", "dd"),  # block
        *("td", "th", "td", "th"),  # followed by a blank
        *("font", "html", "body", "img", "label", "rt", "ruby", "o:p", "x-y", "tt"),  # unwrapped
        *("script", "style", "head", "title", "form", "svg", "template", "noscript"),  # discarded
        *("select", "option", "input", "meta", "textarea", "iframe"),
    ]
    texts = [
        *("", " ", "\n", "&nbsp;", "text", "a b", "&amp;", " tail ", "<", ">", "&lt;p&gt;"),
        *("<!-- c -->", "<!---->", "<!-- <b>x</b> -->", "<!--[if mso]>m<![endif]-->"),
        *("<![CDATA[d]]>", "<?pi?>", "<!DOCTYPE html>", "<!ELEMENT x>"),
    ]
    attributes = ["", "", ' class="c"', ' href="/rel"', ' href="https://example.org/a"', ' id="i" style="x:y"', " hidden", ' onclick="x()"']
    parts = []
    for _ in range(below(5)):
        if depth > 7 or below(100) < 30:
            parts.append(texts[below(len(texts))])
            continue
        name = names[below(len(names))]
        opening = f"<{name}{attributes[below(len(attributes))]}>"
        if name in ("br", "img", "hr", "input", "meta") and below(100) < 80:
            parts.append(opening)
            continue
        inside = generated_document(below, depth + 1)
        closing = below(100)
        if closing < 80:
            parts.append(f"{opening}{inside}</{name}>")
        elif closing < 90:
            parts.append(opening + inside)
        else:
            parts.append(f"{opening}{inside}</{names[below(len(names))]}>")
    return "".join(parts)


def test_generated_documents_are_simplified_as_before_and_safely() -> None:
    below = number_sequence(20261214)

    for _ in range(400):
        html = generated_document(below)
        assert_simplified_as_before(html)
        assert_simplified_is_safe_and_whole(html)


def test_nothing_of_what_is_dropped_survives() -> None:
    html = (
        '<div onclick="marker()" class="marker"><!-- marker --><script>marker()</script><style>.marker{}</style>'
        '<form action="/marker"><p>marker</p><input value="marker"></form><svg><text>marker</text></svg>'
        '<font color="marker">kept</font><a href="/ok" onmouseover="marker()" title="marker">link</a></div>'
    )

    assert simplify_html_text(html) == '<div>kept<a href="/ok">link</a></div>'


def test_a_table_cell_is_followed_by_a_blank_of_its_own() -> None:
    soup = BeautifulSoup("<table><tr><td>a</td><td><b>b</b></td><th></th><td><td>c</td></td></tr></table>", "html.parser")

    common._simplify_soup(soup)

    assert str(soup) == "<div><div>a <b>b</b>  c  </div></div>"
    row = soup.div.div
    # Each blank is a string of its own, and a plain one: nothing is run together with the text before it.
    assert [(type(node).__name__, str(node)) for node in row.contents if not isinstance(node, Tag)] == [
        ("NavigableString", "a"),
        ("NavigableString", " "),
        ("NavigableString", " "),
        ("NavigableString", " "),
        ("NavigableString", "c"),
        ("NavigableString", " "),
        ("NavigableString", " "),
    ]


def test_a_doctype_a_cdata_section_and_a_processing_instruction_stay_as_they_did() -> None:
    html = "<!DOCTYPE html><?pi x?><p><![CDATA[d]]>x</p>"

    assert simplify_html_text(html) == simplify_html_text_the_former_way(html) == "<!DOCTYPE html>\n<?pi x?><p><![CDATA[d]]>x</p>"


def test_an_empty_comment_inside_pre_stays_as_it_did() -> None:
    # Everywhere else the parser makes a blank of an empty comment, and it goes like any comment.
    # Inside <pre> it stays empty, and find_all(), which used to pick the comments, passes over
    # whatever is empty. It was left in then and is left in now: what is stored for the same
    # markup was not to change with the rewrite. It holds nothing.
    html = "<pre>a<!---->b<!-- c --></pre><p>c<!---->d</p>"

    assert simplify_html_text_the_former_way(html) == "<pre>a<!---->b</pre><p>cd</p>"
    assert simplify_html_text(html) == "<pre>a<!---->b</pre><p>cd</p>"


@pytest.mark.parametrize(
    ("name", "html", "expected_length"),
    [
        # Measured with the former function: 8000 nested <font> 4.8 s, 50 000 of them 217 s.
        ("nested unwrapped tags", "<font>" * 50000 + "x" + "</font>" * 50000, 1),
        ("nested table cells", "<td>" * 50000 + "x" + "</td>" * 50000, 1),
        ("nested block tags", "<section>" * 50000 + "x" + "</section>" * 50000, 550001),
        ("nested allowed tags", '<span class="c">' * 50000 + "x" + "</span>" * 50000, 650001),
        # 20 000 of these took 6.4 s, 100 000 took 186 s.
        ("unwrapped tags side by side", "<div>" + "<font>x</font>" * 50000 + "</div>", 50011),
        ("a tag with many children unwrapped", "<body>" + "<p>x</p>" * 50000 + "</body>", 400000),
        ("table cells side by side", "<tr>" + "<td>x</td>" * 50000 + "</tr>", 100011),
        # Comments and discarded tags next to what stays: 20 000 of each pair took 6.6 and 7.0 s.
        ("comments between text", "<div>" + "x<!-- c -->" * 50000 + "</div>", 50011),
        ("discarded tags between tags", "<div>" + "<b>x</b><script>s()</script>" * 30000 + "</div>", 240011),
        ("comments side by side", "<div>" + "<!-- c -->" * 50000 + "x</div>", 12),
        ("discarded tags side by side", "<div>" + "<script>s()</script>" * 50000 + "x</div>", 12),
    ],
)
def test_simplifying_takes_time_in_proportion_to_the_markup(name: str, html: str, expected_length: int) -> None:
    # 50 000 levels are far beyond Python's recursion limit of 1000: nothing here may call itself per level.
    soup = BeautifulSoup(html, "html.parser")
    started = time.perf_counter()
    common._simplify_soup(soup)
    elapsed = time.perf_counter() - started

    # Measured at 0.2 s at most. The former function needs 15 s and more for all but the last two.
    assert elapsed < 10, f"{name}: {elapsed:.1f} s"
    # And the steps that follow can work on what it left.
    common._remove_empty_tags_in_soup(soup)
    assert len(str(soup).strip()) == expected_length, name


# --- markup no article has --------------------------------------------------------------------
#
# Building a tree costs Beautiful Soup time with the square of the nesting depth, and writing a
# deep tree out raises RecursionError. Markup nested deeper than MAX_HTML_DEPTH or longer than
# MAX_HTML_LENGTH is read in one pass without a tree, and only its text is kept.

DEEP = common.MAX_HTML_DEPTH + 2


@pytest.mark.parametrize(
    ("name", "html", "text"),
    [
        # 800 levels of this (6 kB) raised RecursionError where the tree was written out: a mail
        # anybody can send cost the collected mailbox its whole run.
        ("a tag and text at every level", "<b>" * 800 + "x" + "s</b>" * 800, "xs" + " s" * 799),
        # Half a megabyte of it took a quarter of a minute to parse, a megabyte minutes.
        ("the same, far deeper", "<b>" * 50000 + "x" + "s</b>" * 50000, "xs" + " s" * 49999),
        ("nested allowed tags", "<p>" * DEEP + "a &amp; b" + "</p>" * DEEP, "a &amp; b"),
        ("tags never closed", "<div>" * DEEP + "x", "x"),
        # End tags that close nothing do not make the markup any shallower.
        ("stray end tags in between", "<b></i>" * DEEP + "x", "x"),
        ("a script inside", "<b>" * DEEP + "x<script>alert(1)</script><style>p{}</style>y" + "</b>" * DEEP, "x y"),
        ("markup in the text", "<b>" * DEEP + "&lt;img src=x onerror=alert(1)&gt;" + "</b>" * DEEP, "&lt;img src=x onerror=alert(1)&gt;"),
    ],
)
def test_markup_nested_deeper_than_any_article_is_kept_as_its_text(name: str, html: str, text: str) -> None:
    started = time.perf_counter()
    results = {
        sanitize_content_html(html, "https://example.com/"),
        sanitize_content_html(html, ""),
        simplify_html_text(html),
        remove_empty_html_tags(html),
    }
    elapsed = time.perf_counter() - started

    assert results == {text}, name
    assert elapsed < 10, f"{name}: {elapsed:.1f} s"
    assert common.strip_html(html) == text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")


def test_markup_as_deep_as_the_limit_keeps_its_tags() -> None:
    html = "<div>" * common.MAX_HTML_DEPTH + "x" + "</div>" * common.MAX_HTML_DEPTH

    assert sanitize_content_html(html, "") == html


@pytest.mark.parametrize(
    "html",
    [
        # Long and wide is not deep: tags that hold nothing and tags closed where they open add no level.
        "<p>" + "line<br>" * 2000 + "</p>",
        "<div>" + '<a href="https://example.com/a">a</a><hr/>' * 2000 + "</div>",
        "<div>" + "<p>x</p>" * 5000 + "</div>",
        "<ul>" + "<li><b>a</b> <i>b</i></li>" * 3000 + "</ul>",
    ],
)
def test_long_markup_that_is_not_deep_is_sanitized_as_before(html: str) -> None:
    soup = BeautifulSoup(html, "html.parser")
    common._simplify_soup(soup)
    common._remove_empty_tags_in_soup(soup)

    assert sanitize_content_html(html, "") == str(soup).strip()
    assert "<" in sanitize_content_html(html, "")


def test_markup_longer_than_the_limit_is_kept_as_its_text(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(common, "MAX_HTML_LENGTH", 1000)
    html = "<p>" + "word " * 300 + "</p><script>alert(1)</script>"

    assert sanitize_content_html(html, "") == ("word " * 300).strip()
    assert sanitize_content_html("<p>short</p>", "") == "<p>short</p>"


def test_markup_with_more_tags_than_an_article_is_kept_as_its_text(monkeypatch: pytest.MonkeyPatch) -> None:
    # Building the tree takes time per tag: side by side they need no depth to take long.
    monkeypatch.setattr(common, "MAX_HTML_TAGS", 400)

    assert sanitize_content_html("<p>x</p>" * 400, "") == "<p>x</p>" * 400
    assert sanitize_content_html("<p>x</p>" * 401, "") == " ".join("x" * 401)
    assert sanitize_content_html("<p>" + "x<br/>" * 400 + "</p>", "") == " ".join("x" * 400)


def test_markup_that_nests_many_tags_deeply_is_kept_as_its_text(monkeypatch: pytest.MonkeyPatch) -> None:
    # Within the depth that can be written out, yet deep everywhere: the time to build the tree
    # grows with the depth at which every tag opens, summed.
    monkeypatch.setattr(common, "MAX_HTML_NESTING", 20_000)
    block = "<i>" * 100 + "x" + "</i>" * 100  # the tags open at depths 0 to 99: 4950 in all

    assert sanitize_content_html(block * 4, "") == block * 4
    assert sanitize_content_html(block * 5, "") == "x x x x x"


def test_the_worst_markup_within_the_limits_is_sanitized_in_seconds() -> None:
    shapes = {
        "as deep as allowed, a third of the nesting allowed": ("<b>" * 256 + "x" + "s</b>" * 256) * 20,
        "a third of the tags allowed": "<p>some text here</p>" * (common.MAX_HTML_TAGS // 3),
        "far beyond every limit": ("<b>" * 256 + "x" + "s</b>" * 256) * 2000,
    }
    for name, html in shapes.items():
        started = time.perf_counter()
        sanitize_content_html(html, "https://example.com/")
        elapsed = time.perf_counter() - started

        # Measured at about one second each (three times that at the limits); without the
        # limits the last one took over a minute.
        assert elapsed < 30, f"{name}: {elapsed:.1f} s"
