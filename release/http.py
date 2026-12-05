import argparse
import json
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from binding.http import handle_collect
from edition.bootstrap import initialize_workspace
from edition.http import handle_publish, handle_read_jobs, handle_read_revision, handle_save_revision
from edition.jobs import JobConflict
from paper.device import LandingReplyLost, PaperControls
from paper.http import handle_recover, handle_scan
from press.http import handle_print
from press.orders import RequestConflict
from press.pulp_http import handle_pulp
from release.issue import issue_book
from release.lookup import read_book


MAX_BODY_BYTES = 1_048_576


def handle_issue(workspace, payload):
    result = issue_book(workspace, payload.get('job_id'))
    return (409 if result['status'] == 'incomplete' else 200), result


def handle_read(workspace, query):
    return 200, read_book(workspace, query.get('book_no'))


def make_server(directory, port=0, controls=None):
    workspace = initialize_workspace(directory)
    if controls is None:
        controls = PaperControls()
    post = {
        '/revisions': partial(handle_save_revision, workspace),
        '/publish': partial(handle_publish, workspace),
        '/print': partial(handle_print, workspace, controls),
        '/recover': partial(handle_recover, workspace, controls),
        '/collect': partial(handle_collect, workspace),
        '/pulp': partial(handle_pulp, workspace),
        '/issue': partial(handle_issue, workspace),
    }
    get = {
        '/revisions': partial(handle_read_revision, workspace),
        '/jobs': partial(handle_read_jobs, workspace),
        '/tray': partial(handle_scan, workspace),
        '/read': partial(handle_read, workspace),
    }

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.dispatch(get, self.read_query)

        def do_POST(self):
            self.dispatch(post, self.read_object)

        def read_query(self, target):
            pairs = parse_qs(target.query, keep_blank_values=True, max_num_fields=20)
            if any(len(values) != 1 for values in pairs.values()):
                raise ValueError('repeated_query_parameter')
            return {key: values[0] for key, values in pairs.items()}

        def read_object(self, target):
            length = self.headers.get('Content-Length')
            if length is None or not length.isascii() or not length.isdecimal():
                raise ValueError('invalid_content_length')
            size = int(length)
            if size > MAX_BODY_BYTES:
                raise ValueError('request_too_large')
            data = self.rfile.read(size)
            if len(data) != size:
                raise ValueError('incomplete_body')
            try:
                value = json.loads(data.decode('utf-8'))
            except (UnicodeError, ValueError, RecursionError) as error:
                raise ValueError('invalid_json') from error
            if not isinstance(value, dict):
                raise ValueError('body_must_be_an_object')
            return value

        def dispatch(self, routes, read_input):
            try:
                target = urlsplit(self.path)
                route = routes.get(target.path)
                if route is None:
                    raise KeyError('unknown_endpoint')
                status, payload = route(read_input(target))
            except LandingReplyLost:
                self.close_connection = True
                return
            except (JobConflict, RequestConflict) as error:
                status, payload = 409, {'status': 'rejected', 'reason': str(error)}
            except KeyError as error:
                status, payload = 404, {'status': 'rejected', 'reason': error.args[0]}
            except ValueError as error:
                status, payload = 400, {'status': 'rejected', 'reason': str(error)}
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            return

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def main():
    parser = argparse.ArgumentParser(description='青禾社区大字读本印房')
    parser.add_argument('--workdir', default='work')
    parser.add_argument('--port', type=int, default=8765)
    options = parser.parse_args()
    with make_server(options.workdir, options.port) as server:
        host, port = server.server_address
        print(f'http://{host}:{port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
