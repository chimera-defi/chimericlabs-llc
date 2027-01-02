"""Current and hover nav underlines in assets/site.css must beat article.css's text-decoration:none. Run: python3 -m unittest tests/test_site_css.py"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CSS = (ROOT / "assets/site.css").read_text(encoding="utf-8")
ARTICLE = (ROOT / "assets/article.css").read_text(encoding="utf-8")
PAGE = (ROOT / "research/wren/jobs/index.html").read_text(encoding="utf-8")


def weight(selector):
    selector = re.sub(r":not\(([^)]*)\)", r"\1", selector)
    ids = len(re.findall(r"#[\w-]+", selector))
    classes = len(re.findall(r"\.[\w-]+|\[[^\]]+\]|:[a-zA-Z-]+", selector))
    types = len(re.findall(r"(?:^|\s|>)([a-zA-Z][\w-]*)", selector))
    return (ids, classes, types)


class SiteCss(unittest.TestCase):
    def test_current_and_hover_nav_underline_survive_article_css(self):
        self.assertLess(PAGE.index('href="../../../assets/site.css"'), PAGE.index('href="../../../assets/article.css"'))
        self.assertRegex(ARTICLE, r"\.site-nav a:not\(\.fl-btn\)\s*\{[^}]*text-decoration:\s*none")
        rule = re.search(r"([^{}]*aria-current[^{}]*)\{([^{}]*text-decoration:\s*underline[^{}]*)\}", CSS)
        self.assertIsNotNone(rule)
        current, hover = (part.strip() for part in rule.group(1).split(","))
        self.assertGreater(weight(current), weight(".site-nav a:not(.fl-btn)"))
        self.assertGreater(weight(hover), weight(".site-nav a:not(.fl-btn):hover"))


if __name__ == "__main__":
    unittest.main()
