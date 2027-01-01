"""Tests for error_families.py."""
import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, 'error_families.py')


def write_jsonl(path, records):
    with open(path, 'w') as fh:
        for rec in records:
            fh.write(json.dumps(rec) + '\n')


class TestErrorFamilies(unittest.TestCase):
    def test_mining_and_normalisation(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = os.path.join(tmp, 'projects', 'demo')
            home = os.path.join(tmp, 'home')
            out = os.path.join(tmp, 'out.csv')
            os.makedirs(proj)
            os.makedirs(home)

            write_jsonl(os.path.join(proj, 'a.jsonl'), [
                {
                    'type': 'assistant',
                    'timestamp': '2026-12-01T10:00:00Z',
                    'message': {'role': 'assistant', 'content': [
                        {'type': 'tool_use', 'id': 'u1', 'name': 'Bash'},
                        {'type': 'tool_use', 'id': 'u2', 'name': 'Read'},
                    ]},
                },
                {
                    'type': 'user',
                    'timestamp': '2026-12-01T10:00:05Z',
                    'message': {'role': 'user', 'content': [
                        {
                            'type': 'tool_result',
                            'tool_use_id': 'u1',
                            'is_error': True,
                            'content': '<tool_use_error>Failed at /tmp/work/foo.py commit deadbeef42 exit 127\nsecond line</tool_use_error>',
                        },
                        {
                            'type': 'tool_result',
                            'tool_use_id': 'u2',
                            'is_error': False,
                            'content': 'ok output',
                        },
                    ]},
                },
            ])

            write_jsonl(os.path.join(proj, 'b.jsonl'), [
                {
                    'type': 'assistant',
                    'timestamp': '2026-12-01T11:00:00Z',
                    'message': {'role': 'assistant', 'content': [
                        {'type': 'tool_use', 'id': 'u3', 'name': 'Bash'},
                    ]},
                },
                {
                    'type': 'user',
                    'timestamp': '2026-12-01T11:00:02Z',
                    'message': {'role': 'user', 'content': [
                        {
                            'type': 'tool_result',
                            'tool_use_id': 'u3',
                            'is_error': True,
                            'content': [{'type': 'text', 'text': '\nFailed at /home/u/bar.py commit 5f9983a9-fcff-4168-a225-f04004051e45 exit 2'}],
                        },
                    ]},
                },
            ])
            # b exists only compressed: read. a exists both ways: counted once.
            subprocess.run(['zstd', '-q', '--rm', os.path.join(proj, 'b.jsonl')], check=True)
            subprocess.run(['zstd', '-q', os.path.join(proj, 'a.jsonl')], check=True)
            with open(os.path.join(proj, 'notes.zst'), 'wb') as fh:
                fh.write(b'not a transcript')

            env = dict(os.environ, CLAUDE_PROJECTS=os.path.join(tmp, 'projects'), HOME=home, TOKEN_USAGE_SRC=tmp)  # no token_cache there: the uncached path, same rows
            res = subprocess.run([sys.executable, SCRIPT, out], env=env, capture_output=True, text=True, check=True)
            self.assertEqual(res.stdout.strip(), f'1 rows, 2 errors, 2 files -> {out}')
            self.assertNotIn('Failed at', res.stdout)

            with open(out) as fh:
                rows = list(csv.reader(fh))
            self.assertEqual(rows, [
                ['date', 'tool', 'family', 'count'],
                ['2026-12-01', 'Bash', 'Failed at <path> commit <id> exit <n>', '2'],
            ])


    def test_non_regular_transcript_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = os.path.join(tmp, 'projects', 'demo')
            home = os.path.join(tmp, 'home')
            out = os.path.join(tmp, 'out.csv')
            os.makedirs(proj)
            os.makedirs(home)
            os.mkfifo(os.path.join(proj, 'pipe.jsonl'))
            write_jsonl(os.path.join(proj, 'a.jsonl'), [{
                'type': 'user',
                'timestamp': '2026-12-01T10:00:00Z',
                'message': {'role': 'user', 'content': [
                    {'type': 'tool_result', 'tool_use_id': 'u1', 'is_error': True, 'content': 'boom'},
                ]},
            }])
            env = dict(os.environ, CLAUDE_PROJECTS=os.path.join(tmp, 'projects'), HOME=home, TOKEN_USAGE_SRC=tmp)
            res = subprocess.run([sys.executable, SCRIPT, out], env=env, capture_output=True, text=True, check=True, timeout=10)
            self.assertEqual(res.stdout.strip(), f'1 rows, 1 errors, 1 files -> {out}')

    def test_urls_are_one_family(self):
        sys.path.insert(0, HERE)
        from error_families import normalise
        a = normalise("GET https://api.example.com/v1/items/abc123?token=xyz failed")
        b = normalise("GET https://api.example.com/v1/items/def456?token=xyz failed")
        self.assertEqual(a, 'GET <url> failed')
        self.assertEqual(a, b)

    def test_bare_exit_code_keeps_next_line(self):
        sys.path.insert(0, HERE)
        from error_families import normalise
        self.assertEqual(normalise('Exit code 128\nfatal: bad object 0000abc1234 in /home/u/r'), 'Exit code <n> | fatal: bad object <id> in <path>')
        self.assertEqual(normalise('Exit code 1'), 'Exit code <n>')
        self.assertEqual(normalise('defaced at deadbeef42'), 'defaced at <id>')

    def test_text_block_with_non_string_text_is_skipped(self):
        sys.path.insert(0, HERE)
        from error_families import normalise
        self.assertEqual(normalise([{'type': 'text', 'text': None}, {'type': 'text', 'text': 'boom'}]), 'boom')
        self.assertEqual(normalise([{'type': 'text', 'text': None}]), '')

    def test_odd_json_lines_are_skipped(self):
        sys.path.insert(0, HERE)
        from error_families import parse
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, 'x.jsonl')
            with open(p, 'w') as fh:
                fh.write('{"message":"tool_use"}\n["is_error"]\n{"timestamp":5,"message":{"content":[{"type":"tool_result","is_error":true,"content":"boom"}]}}\n')
            self.assertEqual(dict(parse(p)), {('5', 'unknown', 'boom'): 1})

    def test_compressed_trailing_bytes_do_not_abort_scan(self):
        sys.path.insert(0, HERE)
        from error_families import parse
        with tempfile.TemporaryDirectory() as tmp:
            proj = os.path.join(tmp, 'projects', 'demo')
            os.makedirs(proj)
            p = os.path.join(proj, 'session.jsonl.zst')
            rec = {
                'type': 'user', 'timestamp': '2026-12-01T10:00:00Z',
                'message': {'role': 'user', 'content': [
                    {'type': 'tool_result', 'tool_use_id': 'u1', 'is_error': True,
                     'content': '<tool_use_error>boom at /tmp/x.py exit 1</tool_use_error>'},
                ]},
            }
            payload = subprocess.run(['zstd', '-q'], input=(json.dumps(rec) + '\n').encode(),
                                     capture_output=True).stdout
            with open(p, 'wb') as fh:
                fh.write(payload)
                fh.write(b'TRAILING GARBAGE')  # valid stream + trailing bytes must not abort the scan
            self.assertEqual(dict(parse(p)), {('2026-12-01', 'unknown', 'boom at <path> exit <n>'): 1})

    def test_zstd_frames_with_junk_between_raise_instead_of_scanning_short(self):
        sys.path.insert(0, HERE)
        from transcript_lines import lines
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, 'session.jsonl.zst')
            rec = {'type': 'user', 'timestamp': '2026-12-01T10:00:00Z',
                   'message': {'role': 'user', 'content': [
                       {'type': 'tool_result', 'tool_use_id': 'u1', 'is_error': True,
                        'content': 'boom at /tmp/x.py exit 1'}]}}
            frame = lambda suffix: subprocess.run(
                ['zstd', '-q', '--no-check'], input=(json.dumps(dict(rec, timestamp=f'2026-12-01T10:00:{suffix}Z')) + '\n').encode(),
                capture_output=True, check=True).stdout
            for junk in (b'JU', b'JUNK BETWEEN FRAMES'):
                with open(p, 'wb') as fh:
                    fh.write(frame('0001') + junk + frame('0002'))
                with self.assertRaises(RuntimeError) as cm:
                    list(lines(p))
                self.assertIn('zstd failed', str(cm.exception))

    def test_truncated_zstd_stream_raises_instead_of_scanning_short(self):
        sys.path.insert(0, HERE)
        from transcript_lines import lines
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, 'session.jsonl.zst')
            rec = {'type': 'user', 'timestamp': '2026-12-01T10:00:00Z',
                   'message': {'role': 'user', 'content': [
                       {'type': 'tool_result', 'tool_use_id': 'u1', 'is_error': True,
                        'content': 'boom at /tmp/x.py exit 1'}]}}
            payload = subprocess.run(['zstd', '-q', '--no-check'],
                                     input=(''.join(json.dumps(dict(rec, timestamp=f'2026-12-01T10:00:{i:04d}Z')) + '\n'
                                                    for i in range(2000))).encode(),
                                     capture_output=True).stdout
            with open(p, 'wb') as fh:
                fh.write(payload[:len(payload) // 2])  # frame cut mid-stream
            with self.assertRaises(RuntimeError) as cm:
                list(lines(p))
            self.assertIn('zstd failed', str(cm.exception))


if __name__ == '__main__':
    unittest.main()
