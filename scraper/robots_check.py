"""Check whether robots.txt allows fetching a URL. Run this BEFORE scraping any site.

Usage: python scraper/robots_check.py https://site.dz/path/to/listings

robots.txt is only half of the check: also read the site's Terms of Service.
If either one forbids automated collection, do not scrape the site.
"""
import sys
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

USER_AGENT = "UsedCarStudentProject/0.1 (+mailto:your.email@example.com)"


def check(url: str, user_agent: str = USER_AGENT) -> bool:
    parts = urlparse(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    rp = RobotFileParser(robots_url)
    rp.read()
    allowed = rp.can_fetch(user_agent, url)
    delay = rp.crawl_delay(user_agent)
    print(f"robots.txt : {robots_url}")
    print(f"URL        : {url}")
    print(f"Allowed    : {'YES' if allowed else 'NO — do not scrape this path'}")
    print(f"Crawl-delay: {delay if delay else 'not set (use at least 3 s)'}")
    print("Next step  : read the Terms of Service and record the decision in docs/DATA_CARD.md")
    return allowed


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    check(sys.argv[1])
