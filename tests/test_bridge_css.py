"""Theme forcing in assets/field-lab/bridge.css follows tokens.css (OS, data-theme). Run: python3 -m unittest tests/test_bridge_css.py"""
import pathlib
import re
import unittest

BRIDGE = pathlib.Path(__file__).resolve().parents[1] / "assets/field-lab/bridge.css"


def rules(css, dark_os):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out = []
    i = 0
    while i < len(css):
        start = css.find("{", i)
        if start < 0:
            break
        head = css[i:start].strip()
        depth, j = 1, start + 1
        while depth:
            depth += (css[j] == "{") - (css[j] == "}")
            j += 1
        body = css[start + 1:j - 1]
        if head.startswith("@media"):
            if ("prefers-color-scheme: dark" in head) == dark_os:
                out.extend((sel.strip(), decl) for sel, decl in rules(body, dark_os))
        else:
            out.append((head, body))
        i = j
    return out


def matches(selector, tag, theme):
    if selector == "[data-theme=\"dark\"]":
        return theme == "dark"
    if selector == "[data-theme=\"light\"]":
        return theme == "light"
    if selector.startswith("html:root"):
        if tag != "html":
            return False
        m = re.search(r":not\(\[data-theme=\"(\w+)\"\]\)", selector)
        return not m or theme != m.group(1)
    return False


def specificity(selector):
    return (selector.count(":"), 1 if selector.startswith("html") else 0)


def data_claude(css, dark_os, tag, theme, inherited=None):
    found = []
    for order, (head, body) in enumerate(rules(css, dark_os)):
        val = re.search(r"--data-claude:\s*([^;]+);", body)
        if not val:
            continue
        for sel in head.split(","):
            sel = sel.strip()
            if matches(sel, tag, theme):
                found.append((specificity(sel), order, val.group(1).strip()))
    if not found:
        return inherited
    return max(found)[2]


class BridgeCss(unittest.TestCase):
    def test_data_palette_follows_os_and_explicit_theme(self):
        css = BRIDGE.read_text(encoding="utf-8")
        light, dark = "#94570f", "#e0a872"
        for os_dark in (False, True):
            for theme, expected in ((None, dark if os_dark else light), ("light", light), ("dark", dark)):
                with self.subTest(os_dark=os_dark, theme=theme):
                    root = data_claude(css, os_dark, "html", theme)
                    self.assertEqual(root, expected)
                    for child_theme, child_expected in (("light", light), ("dark", dark)):
                        self.assertEqual(
                            data_claude(css, os_dark, "body", child_theme, inherited=root), child_expected)


if __name__ == "__main__":
    unittest.main()
