"""Pagination window, arrow navigation and page-size menu for dashboard lists."""

import http.client
import json
import re
import threading
import unittest

from sofa import dashboard


def _start_server(snapshot):
    server = dashboard.make_server(snapshot, None)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _stop_server(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def _get(port, path):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        return response.status, response.headers, response.read()
    finally:
        conn.close()


def _items(count):
    return [{"id": f"sofa-{index}", "title": f"Item {index}", "status": "open",
             "type": "defect", "priority": "2", "queue": "ready", "step": "implement",
             "waiting": False} for index in range(1, count + 1)]


def _snapshot(items):
    return {"project": "sofa", "issues": len(items), "queues": {"ready": len(items)},
            "steps": {"implement": len(items)}, "controller": "controller stopped",
            "items": items}


class PaginationTests(unittest.TestCase):
    def test_pager_window_has_at_most_ten_numbers_centered_on_current(self):
        self.assertEqual(dashboard._pager_window(20, 25), (15, 24))
        self.assertEqual(dashboard._pager_window(1, 25), (1, 10))
        self.assertEqual(dashboard._pager_window(6, 25), (1, 10))
        self.assertEqual(dashboard._pager_window(50, 50), (41, 50))
        self.assertEqual(dashboard._pager_window(3, 5), (1, 5))

    def test_html_pager_uses_arrows_and_ten_page_numbers(self):
        server, thread = _start_server(_snapshot(_items(250)))
        try:
            port = server.server_address[1]
            status, _headers, body = _get(port, "/inputs?page=20&page_size=10")
            self.assertEqual(status, 200)
            text = body.decode("utf-8")
            self.assertIn("Showing 10 of 250 item(s); page 20 of 25.", text)
            nav = re.search(r'<nav class="pager" aria-label="Pagination">.*?</nav>',
                            text, flags=re.S)
            self.assertIsNotNone(nav)
            nav = nav.group(0)
            self.assertNotIn(">Previous<", nav)
            self.assertNotIn(">Next<", nav)
            self.assertIn('aria-label="Previous page"', nav)
            self.assertIn('aria-label="Next page"', nav)
            self.assertIn("page=19", nav)
            self.assertIn("page=21", nav)
            self.assertIn('<span class="pager-page current" aria-current="page">20</span>', nav)
            for number in range(15, 25):
                if number != 20:
                    self.assertIn(f'aria-label="Page {number}">{number}</a>', nav)
            self.assertNotIn(">14<", nav)
            self.assertNotIn(">25<", nav)
            self.assertEqual(nav.count('class="pager-page'), 10)

            _status, _headers, body = _get(port, "/inputs?page=1&page_size=10")
            first = body.decode("utf-8")
            first_nav = re.search(r'<nav class="pager" aria-label="Pagination">.*?</nav>',
                                  first, flags=re.S).group(0)
            self.assertIn('class="pager-arrow disabled" aria-disabled="true" '
                          'aria-label="Previous page"', first_nav)
            self.assertIn('aria-label="Next page"', first_nav)
            self.assertIn('href="/inputs?order=asc&amp;page=2&amp;page_size=10&amp;sort=priority"', first_nav)
            self.assertEqual(first_nav.count('class="pager-page'), 10)
            self.assertIn('<span class="pager-page current" aria-current="page">1</span>', first_nav)

            _status, _headers, body = _get(port, "/inputs?page=25&page_size=10")
            last = body.decode("utf-8")
            last_nav = re.search(r'<nav class="pager" aria-label="Pagination">.*?</nav>',
                                 last, flags=re.S).group(0)
            self.assertIn('aria-label="Previous page"', last_nav)
            self.assertIn('class="pager-arrow disabled" aria-disabled="true" '
                          'aria-label="Next page"', last_nav)
            self.assertEqual(last_nav.count('class="pager-page'), 10)
            self.assertIn('<span class="pager-page current" aria-current="page">25</span>', last_nav)
            self.assertNotIn(">15<", last_nav)
        finally:
            _stop_server(server, thread)

    def test_page_size_menu_offers_ten_twentyfive_fifty_hundred_and_preserves_state(self):
        server, thread = _start_server(_snapshot(_items(250)))
        try:
            port = server.server_address[1]
            status, _headers, body = _get(port, "/inputs")
            self.assertEqual(status, 200)
            text = body.decode("utf-8")
            form = re.search(r'<form class="page-size-form".*?</form>', text, flags=re.S)
            self.assertIsNotNone(form)
            form = form.group(0)
            self.assertIn("Show <select name=\"page_size\" aria-label=\"Items per page\">", form)
            self.assertIn('<option value="10" selected>10</option>', form)
            self.assertIn('<option value="25">25</option>', form)
            self.assertIn('<option value="50">50</option>', form)
            self.assertIn('<option value="100">100</option>', form)
            self.assertIn("</select> items per page</label>", form)
            self.assertIn("page 1 of 25.", text)

            _status, _headers, body = _get(
                port, "/inputs?queue=ready&sort=title&order=desc&page_size=50&page=2")
            stateful = body.decode("utf-8")
            form = re.search(r'<form class="page-size-form".*?</form>', stateful,
                             flags=re.S).group(0)
            self.assertIn('<option value="50" selected>50</option>', form)
            self.assertIn('<input type="hidden" name="queue" value="ready">', form)
            self.assertIn('<input type="hidden" name="sort" value="title">', form)
            self.assertIn('<input type="hidden" name="order" value="desc">', form)
            self.assertNotIn('name="page"', form)
            self.assertNotIn('<input type="hidden" name="page_size"', form)

            _status, _headers, body = _get(port, "/api/items")
            payload = json.loads(body.decode("utf-8"))
            self.assertEqual(payload["page_size"], 10)
        finally:
            _stop_server(server, thread)

    def test_completed_list_also_renders_the_new_pager(self):
        items = [dict(row, status="closed", closed_at="2026-12-20T00:00:00Z",
                      closing_reason="done") for row in _items(15)]
        server, thread = _start_server(_snapshot(items))
        try:
            port = server.server_address[1]
            status, _headers, body = _get(port, "/completed?page=2&page_size=10")
            self.assertEqual(status, 200)
            text = body.decode("utf-8")
            self.assertIn('aria-label="Pagination"', text)
            self.assertIn('<span class="pager-page current" aria-current="page">2</span>', text)
            self.assertIn('class="page-size-form"', text)
        finally:
            _stop_server(server, thread)


if __name__ == "__main__":
    unittest.main()
