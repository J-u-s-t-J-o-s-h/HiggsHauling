"""Run against a local production build. Does not follow redirects."""
import argparse
import http.client
import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

HOST = "https://www.higgshauling.com"
CITIES = json.loads(Path(__file__).with_name("routes.json").read_text())
PATHS = ["/", "/terms-and-conditions"] + ["/service-areas/" + s for s in CITIES]
INVALID = ["/service-areas/not-a-real-city", "/service-areas/lawton-extra",
           "/service-areas/LAWTON", "/service-areas/medicinepark",
           "/service-areas/lawton/extra", "/service-areas",
           "/service-areas/not-a-real-city?utm_source=audit", "/service-areas/constructor"]
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


class Page(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        self.head = False
        self.canonicals, self.og, self.robots, self.schema, self.links = [], [], [], [], []
        self.json_text = None
        self.feed(raw)
        self.close()
        if self.json_text is not None:
            raise ValueError("Unclosed JSON-LD")

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "head":
            self.head = True
        elif tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonicals.append((self.head, a.get("href")))
        elif tag == "meta":
            if a.get("name", "").lower() in ("robots", "googlebot"):
                self.robots.append(a["content"])
            if a.get("property") == "og:url":
                self.og.append(a["content"])
        elif tag == "script" and a.get("type") == "application/ld+json":
            self.json_text = ""
        elif tag == "a":
            self.links.append(a.get("href", ""))

    def handle_data(self, text):
        if self.json_text is not None:
            self.json_text += text

    def handle_endtag(self, tag):
        if tag == "head":
            self.head = False
        if tag == "script" and self.json_text is not None:
            obj = json.loads(self.json_text)
            self.json_text = None
            self.schema.append(obj)

    def directives(self, headers):
        return set(re.findall(r"[a-z-]+", " ".join(self.robots + [headers.get("x-robots-tag", "")]).lower()))


def get(path):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=15)
    try:
        c.request("GET", path, headers={"User-Agent": "Googlebot"})
        r = c.getresponse()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read().decode()
    finally:
        c.close()


class SearchContract(unittest.TestCase):
    def test_sitemap(self):
        status, _, data = get("/sitemap.xml")
        self.assertEqual(status, 200)
        root = ET.fromstring(data)
        self.assertEqual(root.tag, NS + "urlset")
        urls = []
        for node in root:
            self.assertEqual(node.tag, NS + "url")
            loc = node.findall(NS + "loc")
            self.assertEqual(len(loc), 1)
            urls.append(loc[0].text)
        self.assertCountEqual(urls, [HOST + path for path in PATHS])
        status, _, robots = get("/robots.txt")
        self.assertEqual(status, 200)
        self.assertEqual(re.findall(r"(?im)^sitemap:\s*(\S+)", robots), [HOST + "/sitemap.xml"])
        self.assertNotRegex(robots, r"(?im)^disallow:[ \t]*/")

    def test_canonicals(self):
        for path in PATHS:
            for query in ("", "?utm_source=review&ref=test"):
                with self.subTest(request=path + query):
                    status, headers, raw = get(path + query)
                    self.assertEqual(status, 200)
                    page = Page(raw)
                    # Next serializes a bare origin for the root. No other
                    # slash, query, host, or path normalization is allowed.
                    expected = HOST + path
                    if path == "/" and page.canonicals == [(True, HOST)]:
                        expected = HOST
                    self.assertEqual(page.canonicals, [(True, expected)])
                    self.assertNotIn("canonical", headers.get("link", "").lower())
                    self.assertEqual(page.og, [expected])
                    self.assertFalse(page.directives(headers) & {"noindex", "none"})
                    if path == "/":
                        links = {urlsplit(x).path for x in page.links}
                        # Next initially shows three cards behind Show All.
                        self.assertTrue(set(PATHS[1:5]) <= links)
                        areas = {x for x in links if x.startswith("/service-areas/")}
                        self.assertFalse(areas - set(PATHS))

    def test_invalid(self):
        for path in INVALID:
            with self.subTest(request=path):
                status, headers, raw = get(path)
                self.assertEqual(status, 404)
                page = Page(raw)
                self.assertIn("noindex", page.directives(headers))
                self.assertNotIn("index", page.directives(headers))
                self.assertFalse(page.canonicals)
                self.assertNotIn("canonical", headers.get("link", "").lower())
                self.assertFalse(page.schema)

    def test_structured_data(self):
        for path in PATHS:
            with self.subTest(request=path):
                status, _, raw = get(path)
                self.assertEqual(status, 200)
                page = Page(raw)
                for obj in page.schema:
                    self.assertEqual(obj["@context"], "https://schema.org")
                by_type = {obj["@type"]: obj for obj in page.schema}
                self.assertEqual(len(by_type), len(page.schema))
                city = CITIES.get(path.split("/")[-1])
                expected = {"LocalBusiness"}
                if city:
                    expected.add("Service")
                if path == "/":
                    expected.add("FAQPage")
                self.assertEqual(set(by_type), expected)
                business = by_type["LocalBusiness"]
                self.assertEqual(business["@id"], HOST + "/#business")
                self.assertEqual(business["url"], HOST + "/")
                self.assertEqual(business["name"], "Higgs Hauling")
                self.assertEqual(re.sub(r"\D", "", business["telephone"]), "15802844717")
                self.assertEqual(business["address"]["addressRegion"], "OK")
                self.assertCountEqual([c["name"] for c in business["areaServed"]], CITIES.values())
                self.assertNotIn("aggregateRating", business)
                if city:
                    service = by_type["Service"]
                    self.assertEqual(service["url"], HOST + path)
                    self.assertEqual(service["@id"], HOST + path + "#service")
                    self.assertEqual(service["provider"]["@id"], business["@id"])
                    self.assertEqual(service["areaServed"]["name"], city)
                    self.assertIn(service["areaServed"], business["areaServed"])
                if path == "/":
                    questions = by_type["FAQPage"]["mainEntity"]
                    self.assertGreater(len(questions), 0)
                    for q in questions:
                        self.assertEqual(q["@type"], "Question")
                        self.assertTrue(q["name"].strip())
                        self.assertEqual(q["acceptedAnswer"]["@type"], "Answer")
                        self.assertTrue(q["acceptedAnswer"]["text"].strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=3091)
    PORT = parser.parse_args().port
    unittest.main(argv=["check_seo"], verbosity=2)
