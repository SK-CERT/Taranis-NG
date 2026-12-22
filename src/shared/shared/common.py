"""Common functions used across whole application."""

import os
import re
from collections.abc import Callable
from functools import wraps
from html import escape
from html.parser import HTMLParser
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup, Comment

from shared.log_manager import logger

TZ = ZoneInfo(os.getenv("TZ", "UTC"))

# Tags kept as-is. Same list as the GUI's DOMPurify allowlist
# (src/gui/src/utils/sanitizeNewsItemHtml.ts), so what is stored is also what renders.
ALLOWED_HTML_TAGS = {
    "p",
    "h1",
    "h2",
    "h3",
    "h4",
    "ul",
    "ol",
    "li",
    "b",
    "strong",
    "i",
    "em",
    "a",
    "pre",
    "code",
    "br",
    "div",
    "span",
    "blockquote",
    "mark",
    "small",
    "del",
    "ins",
    "sup",
    "sub",
    "u",
    "s",
}
ALLOWED_HTML_ATTRS = {"a": ["href"]}

# Tags dropped together with everything inside them: their content is styling, scripting
# or metadata, never body text. This mirrors DOMPurify's FORBID_CONTENTS handling.
DISCARDED_HTML_TAGS = {
    "applet",
    "base",
    "button",
    "embed",
    "form",
    "frame",
    "frameset",
    "head",
    "iframe",
    "input",
    "link",
    "math",
    "meta",
    "noscript",
    "object",
    "option",
    "script",
    "select",
    "style",
    "svg",
    "template",
    "textarea",
    "title",
}

# Everything else is unwrapped, keeping its text. For block-level tags that would glue
# two lines together, so they become a plain <div> instead - nested <div>s still render
# as a single line break. Table rows are the reason this matters: HTML mail is usually
# laid out in tables, and <td>/<th> are unwrapped so a row stays on one line.
BLOCK_HTML_TAGS = {
    "address",
    "article",
    "aside",
    "caption",
    "center",
    "colgroup",
    "dd",
    "dl",
    "dt",
    "fieldset",
    "figcaption",
    "figure",
    "footer",
    "h5",
    "h6",
    "header",
    "hr",
    "legend",
    "main",
    "nav",
    "section",
    "table",
    "tbody",
    "tfoot",
    "thead",
    "tr",
}

# Unwrapped inline tags that need a separator, or their text runs into the next cell.
SEPARATED_HTML_TAGS = {"td", "th"}


# Markup beyond one of these is kept as its text alone (see _parse). No article comes near any
# of them: pages nest a few dozen levels deep and hold some thousands of tags. The depth is what
# Beautiful Soup can still write out; the number of tags and the sum of the depths at which they
# open are what building the tree costs, and bound it to some seconds.
MAX_HTML_DEPTH = 256
MAX_HTML_TAGS = 100_000
MAX_HTML_NESTING = 2_000_000
MAX_HTML_LENGTH = 16 * 1024 * 1024
# Tags that never hold anything, so never add a level (as the HTML parser of bs4 has them).
VOID_HTML_TAGS = frozenset(
    {"area", "base", "basefont", "bgsound", "br", "col", "command", "embed", "frame", "hr", "image", "img", "input", "isindex", "keygen"}
    | {"link", "menuitem", "meta", "nextid", "param", "source", "spacer", "track", "wbr"},
)


class _Outline(HTMLParser):
    """Reads markup without building a tree: how deep its tags nest, and its text."""

    def __init__(self) -> None:
        """Start with nothing open and nothing read."""
        super().__init__(convert_charrefs=True)
        self.open: list[str] = []
        self.too_deep = False
        self.tags = 0
        self.nesting = 0
        self.text: list[str] = []
        self._discarded = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:  # noqa: ARG002 - the signature of HTMLParser
        """Note an opened tag, up to one level past the limit (deeper ones change nothing)."""
        self.tags += 1
        if tag in VOID_HTML_TAGS:
            return
        if tag in DISCARDED_HTML_TAGS:
            self._discarded += 1
        self.nesting += len(self.open)
        if len(self.open) > MAX_HTML_DEPTH:
            self.too_deep = True
            return
        self.open.append(tag)

    def handle_startendtag(self, tag: str, attrs: list) -> None:  # noqa: ARG002 - the signature of HTMLParser
        """A tag closed where it opens adds no level."""
        self.tags += 1

    @property
    def beyond_an_article(self) -> bool:
        """Whether a tree of this markup would be too deep to write out or take too long to build."""
        return self.too_deep or self.tags > MAX_HTML_TAGS or self.nesting > MAX_HTML_NESTING

    def handle_endtag(self, tag: str) -> None:
        """Close the innermost open tag of that name with all inside it; a stray end tag closes nothing."""
        if tag in DISCARDED_HTML_TAGS and self._discarded:
            self._discarded -= 1
        for index in range(len(self.open) - 1, -1, -1):
            if self.open[index] == tag:
                del self.open[index:]
                return

    def handle_data(self, data: str) -> None:
        """Keep the text, except what tags without body text hold (a script, a style sheet)."""
        if not self._discarded and data.strip():
            self.text.append(data.strip())


def _parse(html_string: str) -> BeautifulSoup:
    """Parse markup for the functions below; markup no article has, as its text alone.

    Building the tree costs bs4 time in proportion to the square of how deep the tags nest,
    and writing a tree out fails with RecursionError from some four hundred levels on: 6 kB of
    nested tags were enough for the error, half a megabyte for a quarter of a minute, and one
    megabyte kept a worker busy for minutes. The functions below run on whatever a feed, a
    page, a mail or a user sends, so markup with many tags is first read without a tree, in
    one pass, and when it is beyond what an article has (the limits above) only its text goes
    on, escaped.

    Args:
        html_string (string): The markup.

    Returns:
        BeautifulSoup: The parsed markup, or the parsed text of markup beyond the limits.
    """
    # Fewer "<" than levels allowed: it cannot be deep, and is parsed as it is.
    if isinstance(html_string, str) and (len(html_string) > MAX_HTML_LENGTH or html_string.count("<") > MAX_HTML_DEPTH):
        outline = _Outline()
        outline.feed(html_string)
        outline.close()
        if outline.beyond_an_article or len(html_string) > MAX_HTML_LENGTH:
            logger.warning(
                f"Markup of {len(html_string)} characters and {outline.tags} tags is longer or nested deeper than an article: "
                "only its text is kept",
            )
            html_string = escape(" ".join(outline.text))
    return BeautifulSoup(html_string, "html.parser")


def simplify_html_text(html_string: str) -> str:
    """Return text with only allowed tags preserved.

    Tags carrying no body text (``<script>``, ``<style>``, ``<head>``...) are dropped with
    their content; every other unsupported tag is unwrapped, so its text survives. That
    matters for anything wrapped in markup this application does not render itself - a
    full ``<html>`` document or a table-based HTML email would otherwise come out empty.

    Args:
        html_string (string): The HTML string.

    Returns:
        string: The simplified string with only allowed tags.
    """
    soup = _parse(html_string)
    _simplify_soup(soup)
    return _markup(soup)


def _markup(soup: BeautifulSoup) -> str:
    """Write a parsed document out; only its text when the markup is nested too deeply for that.

    While bs4 writes a document it compares tags with their whole subtrees, one level of Python
    recursion for every level of nesting: a few hundred nested tags that each hold a tag and
    some text raise RecursionError, and 6 kB of markup is enough for it. The collectors
    sanitize all items of a run together, so one such item - a mail anybody can send to a
    collected mailbox - cost the whole run, on every run. Markup like that is no article: its
    text is kept, escaped, and the markup is dropped.

    Args:
        soup (BeautifulSoup): The parsed markup.

    Returns:
        string: The markup, or the escaped text of markup that cannot be written out.
    """
    try:
        return str(soup)
    except RecursionError:
        return escape(soup.get_text(" ", strip=True))


def _simplify_soup(soup: BeautifulSoup) -> None:
    """Reduce parsed markup to the allowed tags, in one walk through it.

    Each node is decided once. A comment and a discarded tag are left out, the tag with
    everything inside it. An allowed tag stays with its allowed attributes, a block tag stays
    as a ``<div>`` without any. Every other tag is left out and what is inside it goes where
    the tag stood, followed by a blank for a table cell.

    The tree is put together anew from what stays, and only then are the links Beautiful Soup
    walks by set, once for every node. Taking the nodes out with ``extract()``, ``decompose()``
    and ``unwrap()`` kept those links right after each step, and each step looked its node up
    among its siblings and went down to the last node inside it: quadratic in the number of
    siblings and in the depth of the nesting, several seconds for 100 kB of markup.

    Args:
        soup (BeautifulSoup): The parsed markup, changed in place.
    """
    # Everything that stays, in document order, and each node that holds others with its new children.
    staying: list = []
    holders: list = [(soup, [])]
    # Not a function that calls itself for the tags inside a tag: markup nests deeper than
    # Python lets a function. One entry for each tag being gone through: the rest of its
    # children, the list they go to, and whether a blank follows them.
    walk: list = [(iter(soup.contents), holders[0][1], False)]
    while walk:
        children, target, separated = walk[-1]
        for child in children:
            if isinstance(child, str):
                # A string. Only comments go; a doctype or a CDATA section is no comment. Nor
                # does an empty comment go, which the parser leaves empty only inside <pre>:
                # find_all(), which used to pick the comments, passes over what is empty, and
                # what is stored for the same markup is not to change with this rewrite.
                if not (isinstance(child, Comment) and child):
                    target.append(child)
                    staying.append(child)
                continue
            if child.name in DISCARDED_HTML_TAGS:
                continue
            if child.name in ALLOWED_HTML_TAGS or child.name in BLOCK_HTML_TAGS:
                if child.name in ALLOWED_HTML_TAGS:
                    child.attrs = {k: v for k, v in child.attrs.items() if k in ALLOWED_HTML_ATTRS.get(child.name, [])}
                else:
                    child.name = "div"
                    child.attrs = {}
                target.append(child)
                staying.append(child)
                holders.append((child, []))
                walk.append((iter(child.contents), holders[-1][1], False))
            else:
                # Unwrapped: its children go to the list the tag itself would have gone to.
                walk.append((iter(child.contents), target, child.name in SEPARATED_HTML_TAGS))
            break
        else:
            walk.pop()
            if separated:
                separator = soup.new_string(" ")
                target.append(separator)
                staying.append(separator)

    for holder, children in holders:
        holder.contents = children
        previous = None
        for child in children:
            child.parent = holder
            child.previous_sibling = previous
            child.next_sibling = None
            if previous is not None:
                previous.next_sibling = child
            previous = child
    previous = soup
    for element in staying:
        element.previous_element = previous
        previous.next_element = element
        previous = element
    previous.next_element = None


def resolve_relative_links(html_string: str, base_url: str) -> str:
    """Rewrite relative ``<a href>`` targets against the page the markup was collected from.

    Collected content keeps whatever the source site wrote, and sites routinely link
    root-relatively (``/security/advisory-1``). Selenium hands back the literal markup for
    ``innerHTML``, so those hrefs stay relative even though the item's own link is absolute.
    Stored that way, the browser rendering a news item resolves them against the Taranis
    origin and the link points back at this instance instead of the source. Resolving them
    once, at collection time, keeps the GUI, presenters and publishers consistent.

    Absolute URLs and non-network schemes (``mailto:``, and anything else ``urljoin`` treats
    as non-relative) pass through untouched.

    Args:
        html_string (string): The HTML string.
        base_url (string): The URL the markup was collected from. Falsy leaves the HTML as is.

    Returns:
        string: The HTML with every ``<a href>`` resolved against base_url.
    """
    if not base_url or not html_string:
        return html_string
    soup = _parse(html_string)
    _resolve_links_in_soup(soup, base_url)
    return _markup(soup)


def _resolve_links_in_soup(soup: BeautifulSoup, base_url: str) -> None:
    for tag in soup.find_all("a", href=True):
        tag["href"] = urljoin(base_url, tag["href"])


def remove_empty_html_tags(html_string: str) -> str:
    """Remove empty HTML tags from the given string.

    Args:
        html_string (string): The HTML string.

    Returns:
        string: The string without empty HTML tags.
    """
    soup = _parse(html_string)
    _remove_empty_tags_in_soup(soup)
    return _markup(soup).strip()


def _remove_empty_tags_in_soup(soup: BeautifulSoup) -> None:
    """Remove every tag that holds neither text nor a tag that stays, in one pass.

    The tags are gone through from the last to the first, so each is reached after everything
    inside it has been decided and what is empty inside it has been dropped. The former loop
    removed only the innermost empty tags on each run over the whole document and read the
    text of every tag in full each time: cubic in the depth of the nesting, 800 nested empty
    tags (under 6 kB) took over 20 seconds.

    Args:
        soup (BeautifulSoup): The parsed markup, changed in place.
    """
    # By id(): a tag hashes and compares by its markup, which costs a rendering every time.
    holding_a_tag = set()
    empty_children = {}
    # The document comes last, for the empty tags that have no tag around them.
    for tag in (*reversed(soup.find_all()), soup):
        empty = empty_children.pop(id(tag), None)
        if empty:
            # Taken out of the list of children all at once. decompose() looks its tag up from
            # the start of that list every time, which is quadratic for a tag with many empty
            # children; with no parent set it only unlinks the tag from its neighbours.
            dropped = {id(child) for child in empty}
            tag.contents = [child for child in tag.contents if id(child) not in dropped]
            for child in empty:
                child.parent = None
                child.decompose()
        if tag is soup:
            break
        # Certain tags are allowed to be empty. Any other is removed when it has no text
        # content and no tag inside it; with no tag left inside, the text read is its own only.
        if tag.name not in ["br", "img"] and id(tag) not in holding_a_tag and not tag.get_text(strip=True):
            empty_children.setdefault(id(tag.parent), []).append(tag)
        else:
            holding_a_tag.add(id(tag.parent))


def sanitize_content_html(html_string: str, base_url: str) -> str:
    """Simplify collected HTML, resolve its relative links and drop its empty tags, in one parse.

    The result is that of ``remove_empty_html_tags(resolve_relative_links(simplify_html_text(html),
    base_url))``, which parses and serializes the markup three times: for a large item (a CSAF
    advisory runs to hundreds of kB) the costliest part of storing it.

    Args:
        html_string (string): The HTML string.
        base_url (string): The URL the markup was collected from. Falsy leaves links as they are.

    Returns:
        string: The sanitized HTML.
    """
    soup = _parse(html_string)
    _simplify_soup(soup)
    if base_url:
        _resolve_links_in_soup(soup, base_url)
    _remove_empty_tags_in_soup(soup)
    return _markup(soup).strip()


def strip_html(html_string: str) -> str:
    """Strip HTML tags from the given string.

    Args:
        html_string (string): The HTML string.

    Returns:
        string: The string without HTML tags.

    """
    soup = _parse(html_string)
    return soup.get_text(separator=" ", strip=True)


def text_to_simple_html(text: str, preformatted_text: bool) -> str:
    """Convert a plain text string into a simple, safe HTML fragment.

    - Escapes HTML special characters.
    - Converts CRLF / CR / LF to <br> or to <pre>.

    Args:
        text: input string (None treated as empty).
        preformatted_text: if True, wrap the text in <pre> tags instead of <p> and <br>.

    Returns:
        A safe HTML fragment.
    """
    if not text:
        return ""
    if preformatted_text:
        # Escaped, not stripped: <pre> is used where the line breaks and indentation are
        # the point, and an unescaped '<' would be parsed as a tag and dropped by
        # simplify_html_text - taking things like <https://example.com/> with it.
        return f"<pre>{escape(text)}</pre>"
    escaped = strip_html(text)
    normalized = escaped.replace("\r\n", "\n").replace("\r", "\n")
    with_br = normalized.replace("\n", "<br>")
    return f"<p>{with_br}</p>"


def smart_truncate(content: str, length: int = 500, suffix: str = " [...]") -> str:
    """Truncate the given content to a specified length and adds a suffix if necessary.

    Args:
        content (str): The content to be truncated.
        length (int): The maximum length of the truncated content. Default is 500.
        suffix (str): The suffix to be added at the end of the truncated content. Default is " [...]".

    Returns:
        (str): The truncated content.

    """
    if len(content) <= length:
        return clean_whitespace(content)
    truncated = re.compile(r"\s+").split(content[: length + 1])[0:-1]
    if truncated:
        return " ".join(truncated) + suffix
    return content[:length] + suffix  # cut at length if no spaces exist


def clean_whitespace(string: str) -> str:
    """Replace whitespace (spaces, tabs, newlines) for single space.

    Args:
        string (string): The string to be replaced.

    Returns:
        string: The string without whitespace.

    """
    return re.sub(r"\s+", " ", string.strip())


def read_int_parameter(name: str, default_value: int, object_dict: dict) -> int:
    """Read an integer parameter from a source dictionary.

    Args:
        name (str): The name of the parameter to read.
        default_value (int): The default value to return if the parameter is not found or is not a valid integer.
        object_dict (dict): The dictionary containing the parameter values.

    Returns:
        val (int): The value of the parameter, or the default value if the parameter is not found or is not a valid integer.

    """
    val = default_value
    try:
        par_val = object_dict.param_key_values[name]
        if par_val != "":
            val = int(par_val)
            if val <= 0:
                val = default_value
    except KeyError:
        logger.error(f"Integer parameter '{name}' doesn't exist. Use 'python db_migration.py regenerate' to rebuild parameters.")
    except Exception:
        object_dict.logger.exception("Reading of integer parameter failed")
    return val


def read_str_parameter(name: str, default_value: str, object_dict: dict) -> str:
    """Read a string parameter from a source dictionary.

    Args:
        name (str): The name of the parameter to read.
        default_value (str): The default value to return if the parameter is not found.
        object_dict (dict): The dictionary containing the parameter values.

    Returns:
        val (str): The value of the parameter, or the default value if the parameter is not found.

    """
    val = default_value
    try:
        par_val = object_dict.param_key_values[name]
        if par_val != "":
            val = par_val
    except KeyError:
        logger.error(f"String parameter '{name}' doesn't exist. Use 'python db_migration.py regenerate' to rebuild parameters.")
    except Exception:
        logger.exception("Reading of string parameter failed")
    return val


def read_bool_parameter(name: str, *, default_value: bool, object_dict: dict) -> bool:
    """Read a boolean parameter from a source dictionary.

    Args:
        name (str): The name of the parameter to read.
        default_value (bool): The default value to return if the parameter is not found or is not a valid boolean.
        object_dict (dict): The dictionary containing the parameter values.

    Returns:
        val (bool): The value of the parameter, or the default value if the parameter is not found or is not a valid boolean.
    """
    val = default_value
    try:
        par_val = object_dict.param_key_values[name]
        if par_val.lower() in ["true", "yes", "1"]:
            val = True
        elif par_val.lower() in ["false", "no", "0"]:
            val = False
    except KeyError:
        logger.error(f"Boolean parameter '{name}' doesn't exist. Use 'python db_migration.py regenerate' to rebuild parameters.")
    except Exception:
        object_dict.logger.exception("Reading of boolean parameter failed")
    return val


def ignore_exceptions(func: Callable) -> Callable:
    """Wrap scheduled action with exception handling."""

    @wraps(func)
    def wrapper(self: object) -> None:
        """Handle exceptions during scheduled runs.

        Raises:
            Exception: If an unhandled exception occurs during the run.

        """
        try:
            func(self)
        except Exception:
            logger.exception("An unhandled exception occurred during scheduled run")

    return wrapper
