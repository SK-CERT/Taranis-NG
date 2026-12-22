"""Module for Web collector."""

import contextlib
import copy
import datetime as dt
import hashlib
import os
import re
import subprocess
import time
import uuid
from typing import ClassVar
from urllib.parse import quote, unquote, urlparse, urlsplit, urlunsplit

import selenium
from dateutil.parser import parse
from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait
from shared.common import TZ, ignore_exceptions, read_bool_parameter, read_int_parameter, smart_truncate, strip_html
from shared.config_collector import ConfigCollector
from shared.log_manager import logger
from shared.schema.news_item import NewsItemAttribute, NewsItemData
from shared.url_guard import UNSAFE_URL_CHARACTERS, build_guarded_opener, collector_url_problem

from .base_collector import BaseCollector, allowed_targets, not_modified

# "scheme://user:password@" inside any text, e.g. an error message quoting a URL; also with the
# slashes JSON-escaped (":\/\/"), as some browser errors quote it
_URL_USERINFO = re.compile(r"(?:(?<=://)|(?<=:\\/\\/))[^/?#@\s\"'<>\\]*@")
# A user name or password shorter than this is redacted only where it ends the user:password@ part
# of a URL: replaced everywhere, a value like "ab" would mangle every message it happens to occur in.
_MIN_REDACTED_EVERYWHERE = 4


def without_credentials(url: str | None) -> str | None:
    """The URL without the ``user:password@`` part of its host.

    The browser opens the title page with the source's basic-auth credentials in the URL, and a
    relative link on that page resolves to an absolute URL that inherits them; so does the URL
    the browser reports for the page it is on. What is logged, checked or stored as a news
    item's link goes through here first.

    Parameters:
        url (str | None): A URL, possibly with credentials.

    Returns:
        (str | None): The same URL without credentials; ``url`` itself when it has none or is empty.

    Raises:
        ValueError: When the URL cannot be read (``urlsplit``), or when what would be taken off
            holds a backslash, white space or a control character.
    """
    if not url or "@" not in url:
        return url
    parts = urlsplit(url)
    if "@" not in parts.netloc:
        return url
    userinfo, host = parts.netloc.rsplit("@", 1)
    if UNSAFE_URL_CHARACTERS.search(userinfo):
        # A browser ends the host at a backslash: in ``http://10.0.0.1\@example.org/`` what reads
        # as credentials here is the host it opens. Taken off, the URL check would never see it.
        msg = "a backslash, white space or a control character before the '@'"
        raise ValueError(msg)
    return urlunsplit(parts._replace(netloc=host))


# Chrome's own error page: its URL scheme, and the element holding the net:: error code.
_BROWSER_ERROR_PAGE = "return [location.protocol, ((document.getElementById('error-code') || {}).textContent || '').trim()]"


def browser_error_page(browser: WebDriver) -> str | None:
    """Why the browser shows its own error page instead of the site, or None when it shows the site.

    Chrome does not fail the navigation for a certificate it does not trust: ``get()`` returns,
    and the tab holds Chrome's warning page under the site's URL, where no selector matches. (A
    host that does not resolve or refuses the connection does fail the navigation, and Firefox
    fails it for a certificate too.)

    Parameters:
        browser (WebDriver): The browser, after a navigation.

    Returns:
        (str | None): What went wrong, for the log and the source's error message.
    """
    try:
        protocol, code = browser.execute_script(_BROWSER_ERROR_PAGE)
    except Exception:  # no answer means no error page to report
        return None
    if protocol != "chrome-error:":
        return None
    code = code or "an unknown error"
    if "CERT" in code.upper() or "SSL" in code.upper():
        return (
            f"The site's TLS certificate is not trusted ({code}). "
            "Turn on 'Ignore TLS certificate errors' for this source only if that is expected"
        )
    return f"The browser could not load the page ({code})"


class WebCollector(BaseCollector):
    """Collector for gathering data from web page.

    Attributes:
        collector_type (str): The type of the collector.
        name (str): The name of the collector.
        description (str): The description of the collector.
        parameters (list): The list of parameters for the collector.
        auth_username (str): The username for web page authentication.
        auth_password (str): The password for web page authentication.
        web_url (str): The URL of the web page.
        user_agent (str): The user agent for the web page.
        tor_service (bool): The Tor service status.
        check_if_modified (bool): Whether to skip collection when the server reports the content is unchanged.
        pagination_limit (int): The maximum number of pages to visit.
        links_limit (int): The maximum number of article links to process.
        word_limit (int): The limit for the article body.
        selectors (dict): The dictionary of selectors for the web page.
        web_driver_type (str): The type of the web driver.
        client_cert_directory (str): The directory with client's certificates.
        proxy (str): The proxy server.
        proxy_port (int): The proxy port.
        proxy_proto (str): The proxy protocol.
        proxy_host (str): The proxy
    """

    collector_type = "WEB_COLLECTOR"
    config = ConfigCollector().get_config_by_type(collector_type)
    name = config.name
    description = config.description
    parameters = config.parameters
    logger.debug(f"{name}: Selenium version: {selenium.__version__}")

    IMPLICIT_WAIT_SECONDS = 10
    # A single page application draws its list after document ready, so the index page needs
    # longer than the implicit wait before we can conclude the selector matched nothing.
    ARTICLE_ITEMS_WAIT_SECONDS = 20

    SELECTOR_MAP: ClassVar[dict[str, str]] = {
        "id": By.ID,
        "name": By.NAME,
        "xpath": By.XPATH,
        "tag_name": By.TAG_NAME,
        "tag": By.TAG_NAME,
        "class_name": By.CLASS_NAME,
        "class": By.CLASS_NAME,
        "css_selector": By.CSS_SELECTOR,
        "css": By.CSS_SELECTOR,
    }

    @staticmethod
    def __get_prefix_and_selector(element_selector: str) -> tuple[str, str]:
        """Extract the prefix and selector from the given element_selector.

        Parameters:
            element_selector (str): The element selector in the format "prefix: selector".

        Returns:
            tuple: A tuple containing the prefix and selector as separate strings.
        """
        selector_split = element_selector.split(":", 1)
        correct_size = 2
        if len(selector_split) != correct_size:
            return "", ""
        prefix = selector_split[0].strip().lower()
        selector = selector_split[1].lstrip()
        return prefix, selector

    def __get_element_locator(self, element_selector: str) -> tuple[By, str] | None:
        """Extract a single element from the headless browser by selector.

        Parameters:
            element_selector (str): The selector used to locate the element.

        Returns:
            locator (tuple): A tuple containing the locator type and the selector.
        """
        prefix, selector = self.__get_prefix_and_selector(element_selector)

        by = self.SELECTOR_MAP.get(prefix)
        if by and selector:
            return (by, selector)
        return None

    def __find_element_by(self, driver: WebDriver, element_selector: str) -> WebElement | None:
        """Extract single element from the headless browser by selector.

        Parameters:
            driver: The headless browser driver.
            element_selector: The selector used to locate the element.

        Returns:
            The extracted element.
        """
        prefix, selector = self.__get_prefix_and_selector(element_selector)

        by = self.SELECTOR_MAP.get(prefix)
        if by and selector:
            try:
                return driver.find_element(by, selector)
            except NoSuchElementException:
                return None
        return None

    def __find_element_text_by(self, driver: WebDriver, element_selector: str) -> str:
        """Find the text of an element identified by the given selector using the provided driver.

        Parameters:
            driver: The driver object used to interact with the web page.
            element_selector: The selector used to locate the element.
            return_none (bool): A boolean indicating whether to return None if the element is not found.
                         If set to False, an empty string will be returned instead.
                         Defaults to False.

        Returns:
            The text of the element if found, otherwise None or an empty string based on the value of return_none.
        """
        try:
            if element_selector:
                ret = self.__find_element_by(driver, element_selector)
                if ret:
                    text = ret.text
                    if not text:
                        # .text is the rendered text, so it is empty for anything the page does not
                        # display - <head><title> above all. textContent reads it regardless.
                        text = (ret.get_attribute("textContent") or "").strip()
                    if not text:
                        self.source.logger.warning(f"Element found, but text content is empty: {element_selector}")
                    return text
                self.source.logger.warning(f"Element not found: {element_selector}")
            return ""
        except NoSuchElementException:
            return ""

    def __find_element_html_by(self, driver: WebDriver, element_selector: str) -> str:
        """Find the html source of an element identified by the given selector using the provided driver.

        Parameters:
            driver: The driver object used to interact with the web page.
            element_selector: The selector used to locate the element.
            return_none (bool): A boolean indicating whether to return None if the element is not found.
                         If set to False, an empty string will be returned instead.
                         Defaults to False.

        Returns:
            The html source of the element if found, otherwise None or an empty string based on the value of return_none.
        """
        try:
            if element_selector:
                found = self.__find_elements_by(driver, element_selector)
                if found:
                    # Every match, not just the first: a body is often several blocks rather than
                    # one wrapper, which is what selectors like "h2 + p" or "section > *" express.
                    # Taking only the first silently dropped the rest of the article.
                    html = "".join(element.get_attribute("outerHTML") or "" for element in found)
                    if all(not (element.get_attribute("innerHTML") or "") for element in found):
                        self.source.logger.warning(f"Element found, but html content is empty: {element_selector}")
                    return html
                self.source.logger.warning(f"Element not found: {element_selector}")
            return ""
        except NoSuchElementException:
            return ""

    def __find_elements_by(self, driver: WebDriver, element_selector: str) -> list[WebElement]:
        """Extract list of elements from the headless browser by selector.

        Parameters:
            driver: The headless browser driver.
            element_selector: The selector used to locate the elements.

        Returns:
            A list of elements found using the given selector.
        """
        prefix, selector = self.__get_prefix_and_selector(element_selector)

        by = self.SELECTOR_MAP.get(prefix)
        if by and selector:
            try:
                return driver.find_elements(by, selector)
            except NoSuchElementException:
                return []
        return []

    def __safe_find_elements_by(self, driver: WebDriver, element_selector: str) -> list[WebElement] | None:
        """Safely find elements by the given element selector using the provided driver.

        Parameters:
            driver (WebDriver): The driver object used to interact with the web page.
            element_selector (str): The selector used to locate the elements.

        Returns:
            A list of elements matching the given selector, or None if no elements are found.
        """
        try:
            elements = self.__find_elements_by(driver, element_selector)
            return elements or None
        except NoSuchElementException:
            return None

    def __wait_for_article_items(self, browser: WebDriver) -> None:
        """Give a JavaScript-rendered index page time to draw its article links.

        ``browser.get()`` returns on document ready, which on a single page application is
        before the list of articles exists. The implicit wait is too short for the slowest of
        them, and combining it with an explicit wait makes every poll pay it, so it is turned
        off for the duration and restored afterwards.

        A timeout is not an error here: the caller reports the empty result.

        Parameters:
            browser (WebDriver): The browser instance.
        """
        locator = self.__get_element_locator(self.selectors["single_article_link"])
        if locator is None:
            return
        browser.implicitly_wait(0)
        try:
            with contextlib.suppress(TimeoutException):
                WebDriverWait(browser, self.ARTICLE_ITEMS_WAIT_SECONDS).until(ec.presence_of_all_elements_located(locator))
            # The list keeps growing while the page hydrates, and every element found before the
            # last redraw goes stale. Wait for the count to settle before the caller takes hold
            # of them, or iterating them raises StaleElementReferenceException.
            previous = -1
            deadline = time.monotonic() + self.ARTICLE_ITEMS_WAIT_SECONDS
            while time.monotonic() < deadline:
                current = len(browser.find_elements(*locator))
                if current and current == previous:
                    break
                previous = current
                time.sleep(1)
        finally:
            browser.implicitly_wait(self.IMPLICIT_WAIT_SECONDS)

    def __wait_for_new_tab(self, browser: WebDriver, timeout: int, current_tab: str) -> None:
        """Wait for a new tab to open in the browser.

        Parameters:
            browser (WebDriver): The browser instance.
            timeout (int): The maximum time to wait for a new tab to open, in seconds.
            current_tab (str): The current tab handle.

        Raises:
            TimeoutException: If a new tab does not open within the specified timeout.
        """
        yield
        WebDriverWait(browser, timeout).until(lambda browser: len(browser.window_handles) != 1)
        for tab in browser.window_handles:
            if tab != current_tab:
                browser.switch_to.window(tab)
                return

    def __close_other_tabs(self, browser: WebDriver, handle_to_keep: str, fallback_url: str) -> bool:
        """Close all browser tabs except for the specified handle.

        Parameters:
            browser (WebDriver): The browser instance.
            handle_to_keep (str): The handle of the tab to keep open.
            fallback_url (str): The URL to load if tab restoration fails.

        Returns:
            (bool): True if the tab restoration is successful and the current window handle matches the handle_to_keep, False otherwise.
        """
        try:
            handles_to_close = copy.copy(browser.window_handles)
            for handle_to_close in handles_to_close:
                if handle_to_close != handle_to_keep:
                    browser.switch_to.window(handle_to_close)
                    browser.close()
                    # time.sleep(1)
                if len(browser.window_handles) == 1:
                    break
            browser.switch_to.window(handle_to_keep)
        except Exception as error:
            self.source.logger.error(f"Browser tab restoration failed, reloading the title page: {self.__redacted(error)}")  # noqa: TRY400 - a traceback would quote the URL unredacted
            try:
                # last resort - at least try to reopen the original page
                browser.get(fallback_url)
                return True
            except Exception as error:
                self.source.logger.error(f"Fallback to the original page failed: {self.__redacted(error)}")  # noqa: TRY400 - a traceback would quote the URL unredacted
                return False
        return browser.current_window_handle == handle_to_keep

    def __parse_settings(self) -> bool:
        """Load the collector settings to instance variables.

        Returns:
            bool: True if the settings were successfully loaded, False otherwise.
        """
        self.auth_username = self.source.param_key_values["AUTH_USERNAME"]
        self.auth_password = self.source.param_key_values["AUTH_PASSWORD"]

        # parse the URL
        web_url = self.source.param_key_values["WEB_URL"]
        if not web_url:
            self.source.logger.error("Web URL is not set. Skipping collection.")
            return False

        # Web pages only. A local file or directory, or any other scheme a browser understands
        # (file:, view-source:, chrome:), is refused when the URL is checked below.
        web_url = web_url.strip()
        web_url = web_url if re.search(r"^[a-z][a-z0-9+.-]*://", web_url.lower()) else f"https://{web_url}"
        # The source's URL stays without credentials: it is logged, checked, and stored as the
        # source of every news item, where every analyst reads it. Only the browser is handed the
        # page's basic-auth credentials, in the URL it opens the title page with.
        try:
            bare_url = without_credentials(web_url)
        except ValueError:
            # not quoted, and no traceback: the URL may hold credentials
            self.source.logger.error("Web URL is not a valid URL. Skipping collection.")  # noqa: TRY400
            return False
        if bare_url != web_url:
            # Credentials typed into the URL itself are the page's credentials, like the AUTH_*
            # parameters, which win when both are set.
            if self.auth_username and self.auth_password:
                self.source.logger.info("Web URL has credentials of its own; the AUTH_USERNAME and AUTH_PASSWORD parameters are used")
            else:
                typed = urlsplit(web_url)
                self.auth_username, self.auth_password = unquote(typed.username or ""), unquote(typed.password or "")
        self.source.url = bare_url
        self.title_page_url = self.__with_credentials(bare_url)

        # parse other arguments
        self.source.user_agent = self.source.param_key_values["USER_AGENT"]
        self.tor_service = read_bool_parameter("TOR", default_value=False, object_dict=self.source)
        self.check_if_modified = read_bool_parameter("CHECK_IF_MODIFIED", default_value=True, object_dict=self.source)
        # Certificates are checked unless the source opts out. A parameter the node has not
        # been told about yet (no migration since it was added) reads as false.
        self.ignore_tls_errors = read_bool_parameter("IGNORE_TLS_ERRORS", default_value=False, object_dict=self.source)
        self.pagination_limit = read_int_parameter("PAGINATION_LIMIT", 1, self.source)
        self.links_limit = read_int_parameter("LINKS_LIMIT", 0, self.source)
        self.word_limit = read_int_parameter("WORD_LIMIT", 0, self.source)

        self.selectors = {}

        self.selectors["popup_close"] = self.source.param_key_values["POPUP_CLOSE_SELECTOR"]
        self.selectors["next_page"] = self.source.param_key_values["NEXT_BUTTON_SELECTOR"]
        self.selectors["load_more"] = self.source.param_key_values["LOAD_MORE_BUTTON_SELECTOR"]
        self.selectors["single_article_link"] = self.source.param_key_values["SINGLE_ARTICLE_LINK_SELECTOR"]

        self.selectors["title"] = self.source.param_key_values["TITLE_SELECTOR"]
        self.selectors["article_description"] = self.source.param_key_values["ARTICLE_DESCRIPTION_SELECTOR"]
        self.selectors["article_full_text"] = self.source.param_key_values["ARTICLE_FULL_TEXT_SELECTOR"]
        self.selectors["published"] = self.source.param_key_values["PUBLISHED_SELECTOR"]
        self.selectors["author"] = self.source.param_key_values["AUTHOR_SELECTOR"]
        self.selectors["attachment"] = self.source.param_key_values["ATTACHMENT_SELECTOR"]
        self.selectors["additional_id"] = self.source.param_key_values["ADDITIONAL_ID_SELECTOR"]

        self.web_driver_type = self.source.param_key_values["WEBDRIVER"]
        self.client_cert_directory = self.source.param_key_values["CLIENT_CERT_DIR"]

        # Use get_proxy_handler from BaseCollector
        self.source.proxy = self.source.param_key_values["PROXY_SERVER"]
        self.source.parsed_proxy = self.get_parsed_proxy()
        self.via_proxy = bool(self.tor_service or self.source.parsed_proxy)

        problem = self.__url_problem(bare_url)
        if problem:
            self.source.logger.error(f"{problem}. Skipping collection.")
            return False

        return True

    def __with_credentials(self, url: str) -> str:
        """The URL with the page's basic-auth credentials in it, for the browser only.

        User name and password are percent-encoded, so a ``@``, ``:`` or ``/`` in them cannot
        change where the browser goes. The query and fragment are kept.

        Parameters:
            url (str): The source's URL, without credentials.

        Returns:
            (str): The URL to open, or ``url`` itself when no credentials are set.
        """
        if not (self.auth_username and self.auth_password):
            return url
        parsed = urlparse(url)
        userinfo = f"{quote(self.auth_username, safe='')}:{quote(self.auth_password, safe='')}"
        return parsed._replace(netloc=f"{userinfo}@{parsed.netloc}").geturl()

    def __redacted(self, message: object) -> str:
        """A log message with the credentialed title-page URL replaced by the bare one.

        Browser errors may quote the URL the browser was asked to open, and not always as it is:
        Firefox's error page carries it percent-encoded (``u=https%3A//user%3Apass%40host``),
        other messages JSON-escaped. So the page's user name and password are also replaced
        wherever they occur, raw or percent-encoded once or twice.

        Parameters:
            message (object): The message, or an exception.

        Returns:
            (str): The message, safe to log.
        """
        text = str(message)
        title_page_url = getattr(self, "title_page_url", None)
        if title_page_url and title_page_url != self.source.url:
            text = text.replace(title_page_url, self.source.url)
        # any other URL the browser built from the title page carries the credentials too
        text = _URL_USERINFO.sub("", text)
        secrets = self.__credentials_pattern()
        return secrets.sub("***", text) if secrets else text

    def __credentials_pattern(self) -> re.Pattern[str] | None:
        """What the page's user name and password may look like in a message; None when none is set.

        Each alone and as the ``user:password`` of a URL, raw and percent-encoded (``quote`` with
        and without ``/`` kept) once and twice. A form shorter than ``_MIN_REDACTED_EVERYWHERE``
        matches only right before ``@`` (or ``@`` encoded once or twice).

        Returns:
            (re.Pattern | None): The pattern, longest forms first.
        """
        username = getattr(self, "auth_username", "") or ""
        password = getattr(self, "auth_password", "") or ""
        values = {username, password} - {""}
        if username and password:
            values |= {f"{username}:{password}", f"{quote(username, safe='')}:{quote(password, safe='')}"}
        forms = set()
        for value in values:
            for once in (quote(value, safe=""), quote(value)):
                forms |= {value, once, quote(once, safe=""), quote(once)}
        if not forms:
            return None
        return re.compile(
            "|".join(
                re.escape(form) if len(form) >= _MIN_REDACTED_EVERYWHERE else f"{re.escape(form)}(?=@|%40|%2540)"
                for form in sorted(forms, key=len, reverse=True)
            ),
        )

    def __url_problem(self, url: str) -> str | None:
        """Why the browser must not open (or have ended up on) a URL; None when it may.

        See ``shared.url_guard``: http(s) only, and no internal address unless the
        collectors node allows it. Asked for the source's URL, for every article link before it is
        opened, and for the address the browser landed on, since it follows redirects itself.

        Parameters:
            url (str): The URL.

        Returns:
            (str | None): The reason, or None.
        """
        return collector_url_problem(url, via_proxy=self.via_proxy, allowed=allowed_targets(self.source))

    def __get_headless_driver_chrome(self) -> WebDriver:
        """Initialize and return Chrome driver.

        Returns:
            WebDriver: The initialized Chrome driver.
        """
        self.source.logger.debug("Initializing Chrome driver...")

        chrome_driver_executable = os.environ.get("SELENIUM_CHROME_DRIVER_PATH", "/usr/bin/chromedriver")

        chrome_options = ChromeOptions()
        chrome_options.page_load_strategy = "normal"  # .get() returns on document ready
        chrome_options.add_argument("start-maximized")
        chrome_options.add_argument("disable-infobars")
        chrome_options.add_argument("--disable-extensions")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--headless")
        chrome_options.add_argument("--incognito")
        chrome_options.accept_insecure_certs = self.ignore_tls_errors
        if self.ignore_tls_errors:
            chrome_options.add_argument("--ignore-certificate-errors")
        if self.source.user_agent:
            chrome_options.add_argument("user-agent=" + self.source.user_agent)
        if self.tor_service:
            socks_proxy = "socks5://127.0.0.1:9050"
            chrome_options.add_argument(f"--proxy-server={socks_proxy}")
        elif self.source.parsed_proxy:
            chrome_options.add_argument(f"--proxy-server={self.source.parsed_proxy.geturl()}")

        chrome_service = ChromeService(executable_path=chrome_driver_executable)
        driver = webdriver.Chrome(service=chrome_service, options=chrome_options)
        self.source.logger.debug("Chrome driver initialized.")
        return driver

    def __get_headless_driver_firefox(self) -> WebDriver:
        """Initialize and return Firefox driver.

        Returns:
            WebDriver: The initialized Firefox driver.
        """
        self.source.logger.debug("Initializing Firefox driver...")

        firefox_driver_executable = os.environ.get("SELENIUM_FIREFOX_DRIVER_PATH", "/usr/local/bin/geckodriver")

        core_url = os.environ.get("TARANIS_NG_CORE_URL", "http://core")
        core_url_host = urlparse(core_url).hostname  # get only the hostname from URL

        firefox_options = FirefoxOptions()
        firefox_options.page_load_strategy = "normal"  # .get() returns on document ready
        firefox_options.add_argument("--headless")
        firefox_options.add_argument("--incognito")
        # Firefox has no --ignore-certificate-errors switch; the capability is what counts.
        firefox_options.accept_insecure_certs = self.ignore_tls_errors

        if self.source.user_agent:
            # Firefox has no user-agent switch; passing one as an argument is silently ignored,
            # so the configured USER_AGENT never reached the site. This preference is the way.
            firefox_options.set_preference("general.useragent.override", self.source.user_agent)

        if self.tor_service:
            firefox_options.set_preference("network.proxy.type", 1)  # manual proxy config
            firefox_options.set_preference("network.proxy.socks", "127.0.0.1")
            firefox_options.set_preference("network.proxy.socks_port", 9050)
            firefox_options.set_preference("network.proxy.no_proxies_on", f"localhost, ::1, 127.0.0.1, {core_url_host}, 127.0.0.0/8")

        elif self.source.parsed_proxy:
            firefox_options.set_preference("network.proxy.type", 1)  # manual proxy config
            firefox_options.set_preference("network.proxy.no_proxies_on", f"localhost, ::1, 127.0.0.1, {core_url_host}, 127.0.0.0/8")
            if self.source.parsed_proxy.scheme in ["http", "https"]:
                firefox_options.set_preference("network.proxy.http", self.source.parsed_proxy.hostname)
                firefox_options.set_preference("network.proxy.http_port", int(self.source.parsed_proxy.port))
                firefox_options.set_preference("network.proxy.ssl", self.source.parsed_proxy.hostname)
                firefox_options.set_preference("network.proxy.ssl_port", int(self.source.parsed_proxy.port))
            elif self.source.parsed_proxy.scheme in ["socks5", "socks4"]:
                firefox_options.set_preference("network.proxy.socks", self.source.parsed_proxy.hostname)
                firefox_options.set_preference("network.proxy.socks_port", int(self.source.parsed_proxy.port))
        else:
            firefox_options.set_preference("network.proxy.type", 0)  # no proxy

        firefox_service = FirefoxService(executable_path=firefox_driver_executable)
        driver = webdriver.Firefox(service=firefox_service, options=firefox_options)

        self.source.logger.debug("Firefox driver initialized.")
        return driver

    def __get_headless_driver(self) -> WebDriver | None:
        """Initialize and return a headless browser driver.

        Returns:
            browser: The headless browser driver
        """
        try:
            if self.web_driver_type.lower() == "firefox":
                browser = self.__get_headless_driver_firefox()
            else:
                browser = self.__get_headless_driver_chrome()
            browser.implicitly_wait(self.IMPLICIT_WAIT_SECONDS)  # how long to wait for elements when selector doesn't match
            return browser
        except Exception as error:
            self.source.logger.exception(f"Get headless driver failed: {error}")
            return None

    def __dispose_of_headless_driver(self, driver: WebDriver) -> None:
        """Destroy the headless browser driver, and its browser.

        Parameters:
            driver: The headless browser driver to be disposed of.
        """
        try:
            driver.quit()
        except Exception as error:
            self.source.logger.error(f"Could not quit the headless browser driver: {self.__redacted(error)}")  # noqa: TRY400 - a traceback would quote the URL unredacted

    def __run_tor(self) -> None:
        """Run The Onion Router service in a subprocess."""
        self.source.logger.info("Initializing TOR")
        subprocess.Popen(["tor"])  # noqa: S607
        time.sleep(3)

    @ignore_exceptions
    def collect(self) -> None:
        """Collect news items from this source (main function)."""
        if not self.__parse_settings():
            return
        self.news_items = []

        if self.tor_service:
            self.__run_tor()

        proxy_handler = self.get_proxy_handler() if self.source.parsed_proxy else None
        allowed = allowed_targets(self.source)
        self.source.opener = (
            build_guarded_opener(proxy_handler, via_proxy=True, allowed=allowed) if proxy_handler else build_guarded_opener(allowed=allowed)
        )
        url_not_modified = False
        if self.source.last_collected and self.check_if_modified:
            url_not_modified = not_modified(self.source)
            if url_not_modified:
                self.source.logger.info("Will not collect the feed because nothing has changed.")
                return

        if not url_not_modified:
            total_failed_articles = self.__browse_title_page(self.title_page_url)

            if total_failed_articles > 0:
                self.source.logger.debug(f"{total_failed_articles} article(s) failed")
            self.publish(self.news_items)

    def __browse_title_page(self, index_url: str) -> int:
        """Spawn a browser, download the title page for parsing, call parser.

        Parameters:
            index_url (str): The URL of the title page.
        """
        browser = self.__get_headless_driver()
        if browser is None:
            self.source.logger.error("Error initializing the headless browser")
            return 0

        self.source.logger.info(f"Requesting title page: {self.source.url}")
        try:
            browser.get(index_url)
        except Exception as error:
            self.source.logger.error(f"Obtaining title page failed: {self.__redacted(error)}")  # noqa: TRY400 - a traceback would quote the URL unredacted
            self.__dispose_of_headless_driver(browser)
            return 0

        error_page = browser_error_page(browser)
        if error_page:
            self.source.logger.error(f"{error_page}. Skipping collection.")
            self.__dispose_of_headless_driver(browser)
            return 0

        # The browser follows redirects on its own; where it ended up is checked before it is read.
        problem = self.__url_problem(without_credentials(browser.current_url))
        if problem:
            self.source.logger.error(f"{problem}. The title page redirected there; skipping collection.")
            self.__dispose_of_headless_driver(browser)
            return 0

        # if there is a popup selector, click on it!
        if self.selectors["popup_close"]:
            popup = None
            try:
                popup = WebDriverWait(browser, 10).until(
                    ec.presence_of_element_located(self.__get_element_locator(self.selectors["popup_close"])),
                )
            except Exception as error:
                self.source.logger.error(f"Popup find failed: {self.__redacted(error)}")  # noqa: TRY400 - a traceback would quote the URL unredacted
            if popup is not None:
                try:
                    popup.click()
                except Exception as error:
                    self.source.logger.error(f"Popup click failed: {self.__redacted(error)}")  # noqa: TRY400 - a traceback would quote the URL unredacted

        # if there is a "load more" selector, click on it!
        page = 1
        while self.selectors["load_more"] and page < self.pagination_limit:
            try:
                load_more = WebDriverWait(browser, 5).until(
                    ec.element_to_be_clickable(self.__get_element_locator(self.selectors["load_more"])),
                )
                # TODO (*): check for None

                try:
                    action = ActionChains(browser)
                    action.move_to_element(load_more)
                    load_more.click()
                except Exception:
                    browser.execute_script("arguments[0].scrollIntoView(true);", load_more)
                    load_more.click()

                try:
                    WebDriverWait(browser, 5).until(ec.staleness_of(load_more))
                except Exception as error:
                    self.source.logger.error(f"WebDriverWait failed: {self.__redacted(error)}")  # noqa: TRY400 - a traceback would quote the URL unredacted

            except Exception:
                break
            page += 1

        title_page_handle = browser.current_window_handle
        total_failed_articles = 0
        while True:
            try:
                failed_articles = self.__process_title_page_articles(browser, title_page_handle, index_url)
                total_failed_articles += failed_articles

                # safety cleanup
                if not self.__close_other_tabs(browser, title_page_handle, fallback_url=index_url):
                    self.source.logger.error("Page crawl failed (after-crawl clean up)")
                    break
            except Exception as error:
                self.source.logger.error(f"Page crawl failed: {self.__redacted(error)}")  # noqa: TRY400 - a traceback would quote the URL unredacted
                break

            if page >= self.pagination_limit or not self.selectors["next_page"]:
                if self.pagination_limit > 1:
                    self.source.logger.info("Page limit reached")
                break

            # visit next page of results
            page += 1
            self.source.logger.info("Clicking 'next page'")
            try:
                next_page = self.__find_element_by(browser, self.selectors["next_page"])
                # TODO (*): check for None
                ActionChains(browser).move_to_element(next_page).click(next_page).perform()
            except Exception:
                self.source.logger.info("This was the last page")
                break

        self.__dispose_of_headless_driver(browser)

        return total_failed_articles

    def __process_title_page_articles(self, browser: WebDriver, title_page_handle: str, index_url: str) -> int:
        """Parse the title page for articles.

        Parameters:
            browser (WebDriver): The browser instance.
            title_page_handle (str): The handle of the title page tab.
            index_url (str): The URL of the title page.

        Returns:
            failed_articles (int): A number of failed articles.
        """
        failed_articles = 0
        self.__wait_for_article_items(browser)
        article_items = self.__safe_find_elements_by(browser, self.selectors["single_article_link"])
        if article_items is None:
            self.source.logger.warning("Invalid page or incorrect selector for article items")
            return 1

        index_url_just_before_click = browser.current_url

        # print(browser.page_source, flush=True)
        for count, item in enumerate(article_items, 1):
            # try:
            #     print("H: {0} {1:.200}".format(count, item.get_attribute('outerHTML')), flush=True)
            # except Exception as ex:
            #     pass
            # if first item works but next items have problems - it's because this:
            # https://www.selenium.dev/documentation/webdriver/troubleshooting/errors/#stale-element-reference-exception
            # The browser opens the link as it is: resolved against the title page, it may carry the
            # page's credentials, which the article page needs too. Logs and checks see it without.
            link = item.get_attribute("href")
            try:
                shown_link = without_credentials(link)
            except ValueError as error:  # only this link: the URL check could not read it either
                failed_articles += 1
                self.source.logger.warning(
                    f"Refusing to open '{self.__redacted(link)}': not a valid URL ({self.__redacted(error)}). "
                    f"Skipping article {count}/{len(article_items)}.",
                )
                continue
            problem = self.__url_problem(shown_link) if link else None
            if problem:
                failed_articles += 1
                self.source.logger.warning(f"{problem}. Skipping article {count}/{len(article_items)}.")
                continue
            try:
                if link:
                    scope = browser
                    self.source.logger.info(f"Visiting article {count}/{len(article_items)}: {shown_link}")
                    method_type_1 = 1
                    method_type_2 = 2
                    method_type_3 = 3
                    click_method = method_type_1  # TODO (*): some day, make this user-configurable with tri-state enum
                    if click_method == method_type_1:
                        browser.switch_to.new_window("tab")
                        browser.get(link)
                    elif click_method == method_type_2:
                        browser.move_to_element(item)
                        ActionChains(browser).key_down(Keys.CONTROL).click(item).key_up(Keys.CONTROL).perform()
                        self.__wait_for_new_tab(browser, 15, title_page_handle)
                    elif click_method == method_type_3:
                        browser.move_to_element(item)
                        item.send_keys(Keys.CONTROL + Keys.RETURN)
                        self.__wait_for_new_tab(browser, 15, title_page_handle)
                    time.sleep(1)
                else:
                    self.source.logger.info(f"Visiting article {count}/{len(article_items)} on single page")
                    scope = item

            except Exception as error:
                failed_articles += 1
                self.source.logger.error(f"Failed to get link for article {count}/{len(article_items)}: {self.__redacted(error)}")  # noqa: TRY400 - a traceback would quote the URL unredacted
                continue

            try:
                # A link may redirect; the page the browser landed on is checked before it is read.
                problem = None
                if link:
                    problem = browser_error_page(browser)
                    landed = None if problem else self.__url_problem(without_credentials(browser.current_url))
                    problem = problem or (f"{landed}. The article link redirected there" if landed else None)
                news_item = None if problem else self.__process_article_page(browser, scope)
                if news_item:
                    self.sanitize_news_item(news_item, self.source)
                    news_item.print_news_item(self.source.logger)
                    self.news_items.append(news_item)
                elif problem:
                    failed_articles += 1
                    self.source.logger.warning(f"{problem}; skipping it.")
                else:
                    failed_articles += 1
                    self.source.logger.warning("Parsing an article failed")
            except Exception as error:
                failed_articles += 1
                self.source.logger.error(f"Parsing an article failed: {self.__redacted(error)}")  # noqa: TRY400 - a traceback would quote the URL unredacted

            if len(browser.window_handles) == 1:
                back_clicks = 1
                max_back_clicks = 3
                while browser.current_url != index_url_just_before_click:
                    browser.back()
                    back_clicks += 1
                    if back_clicks > max_back_clicks:
                        self.source.logger.warning("Error during page crawl (cannot restore window after crawl)")
            elif not self.__close_other_tabs(browser, title_page_handle, fallback_url=index_url):
                self.source.logger.warning("Error during page crawl (after-crawl clean up)")
                break
            if self.links_limit > 0 and count >= self.links_limit:
                self.source.logger.debug(f"Limit for article links reached ({self.links_limit})")
                break

        return failed_articles

    def __process_article_page(self, browser: WebDriver, scope: WebElement) -> NewsItemData | None:
        """Parse a single article.

        Parameters:
            browser (WebDriver): The browser instance.

        Returns:
            news_item (NewsItemData): The parsed news item.
        """
        # stored as the news item's link, which every analyst reads
        current_url = without_credentials(browser.current_url)

        # print(browser.page_source, flush=True)

        title = self.__find_element_text_by(scope, self.selectors["title"])

        content = self.__find_element_html_by(scope, self.selectors["article_full_text"])
        # we use html content, so word_limit is not possible here

        if not title and not content:
            # Neither selector matched, so this is not the article: a page that never finished
            # rendering, or a browser error page. Whatever a description selector picks up there
            # is not a news item - it would be stored with that stray text as its title.
            self.source.logger.warning(f"Neither title nor content found, not an article page: {current_url}")
            return None

        review = self.__find_element_text_by(scope, self.selectors["article_description"]) if self.selectors["article_description"] else ""
        if not review:
            review = strip_html(content)  # fix html content otherwise we damage tags by next smart_truncate and final sanitization will fail
        if self.word_limit > 0:
            review = " ".join(re.compile(r"\s+").split(review)[: self.word_limit])

        if not title:
            self.source.logger.debug("Using review for title")
            title = review
        title = smart_truncate(title, 100)
        review = smart_truncate(review)

        extracted_date = None
        published_str = self.__find_element_text_by(scope, self.selectors["published"])
        if published_str:
            try:
                extracted_date = parse(published_str, fuzzy=True)
            except (ValueError, OverflowError):
                # Text the parser cannot read as a date ("yesterday", a month in another language)
                # raised here, and the whole article was dropped for it.
                self.source.logger.debug(f"Could not read '{published_str}' as a date, using the time of collection")
        now = dt.datetime.now(TZ)
        published_str = extracted_date.strftime("%d.%m.%Y - %H:%M") if extracted_date else now.strftime("%d.%m.%Y - %H:%M")

        link = current_url

        author = self.__find_element_text_by(scope, self.selectors["author"])

        for_hash = author + title + review
        news_item = NewsItemData(
            uuid.uuid4(),
            hashlib.sha256(for_hash.encode()).hexdigest(),
            title,
            review,
            self.source.url,
            link,
            published_str,
            author,
            now,
            content,
            self.source.id,
            [],
        )

        if self.selectors["additional_id"]:
            value = self.__find_element_text_by(browser, self.selectors["additional_id"])
            if value:
                key = "Additional_ID"
                binary_mime_type = ""
                binary_value = ""
                attribute = NewsItemAttribute(key, value, binary_mime_type, binary_value)
                news_item.attributes.append(attribute)
        return news_item
