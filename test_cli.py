import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = [os.environ["AUDIT_CLI"]] if "AUDIT_CLI" in os.environ else [sys.executable, "idlexaudit.py"]
BASE = b"k,v\nSECRET,0003\n"


class CLIReview(unittest.TestCase):
    def test_repeated_key_rejected(self):
        before = b"region,id,sku\nSECRET-west,01,001\n"
        after = b"region,id,sku\nSECRET-east,01,001\n"
        for extra in [("--key", "id"), ("--key=region",)]:
            with self.subTest(extra=extra):
                self.invoke(before, after, 2, "--key", "region", "--protect", "sku", *extra)

    def test_large_bounds(self):
        for flag in ["--max-bytes", "--max-records"]:
            self.bounded(BASE, BASE, 0, flag, "9" * 100)

    def test_growth_after_open(self):
        from idlexaudit import Invalid, open_csv
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "growing.csv"
            path.write_bytes(BASE)
            with open_csv(path, len(BASE), "after") as stream:
                with path.open("ab") as writer:
                    writer.write(b"SECRET,0003\n")
                with self.assertRaisesRegex(Invalid, "^after: byte limit exceeded$"):
                    stream.read()

    def test_invalid_utf8_both_inputs(self):
        bad = BASE + b"SENSITIVE,\xff\n"
        for pair in [(bad, BASE), (BASE, bad)]:
            self.bounded(*pair, 2, "--max-bytes", str(len(bad)), "--max-records", "2")

    def test_byte_overrun_without_size_hint(self):
        import io
        from idlexaudit import Invalid, LimitedInput
        with LimitedInput(io.BytesIO(BASE), len(BASE)-1, "after") as stream:
            with self.assertRaisesRegex(Invalid, "after: byte limit exceeded"):
                stream.read()

    def bounded(self, a, b, status, *flags):
        return self.invoke(a, b, status, "--key", "k", "--protect", "v", *flags)

    def test_unicode_exact_limits(self):
        data = 'k,v\r\nSECRET,"東京\r\n0003"\r\n'.encode("utf-8-sig")
        self.bounded(data, data, 0, "--max-records", "1", "--max-bytes", str(len(data)))
        for pair in [(BASE, data), (data, BASE)]:
            err = self.bounded(*pair, 2, "--max-bytes", str(len(data)-1))
            self.assertIn("byte limit", err)
            self.assertNotIn("東京", err)

    def test_record_boundary(self):
        data = BASE + b"".join(f"{i},SENSITIVE\n".encode() for i in range(9999))
        self.bounded(data, data, 0, "--max-records", "10000")
        for pair in [(BASE, data), (data, BASE)]:
            err = self.bounded(*pair, 2, "--max-records", "9999")
            self.assertIn("record limit", err)

    def test_invalid_bounds(self):
        for flag in ["--max-bytes", "--max-records"]:
            for value in ["0", "-1", "SECRET", "1.5"]:
                self.bounded(BASE, BASE, 2, flag, value)

    def test_bounded_validation(self):
        for data in [BASE+b"SECRET,x\n", BASE+b'"SECRET', BASE+b"\xff"]:
            self.bounded(BASE, data, 2, "--max-bytes", "128", "--max-records", "2")
        self.bounded(BASE, BASE.replace(b"0003", b"3"), 1, "--max-bytes", "128")

    def invoke(self, before, after, code, *fields):
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder)/("PRIVATE"+str(i)) for i in range(2)]
            for p, data in zip(paths, [before, after]):
                if data is not None:
                    p.write_bytes(data)
            args = list(fields) or ["--key", "k", "--protect", "v"]
            run = subprocess.run([*CLI, *paths, *args], capture_output=True, text=True)
            self.assertEqual(run.returncode, code, run.stderr)
            for secret in ["PRIVATE", "SECRET", "0003", "SENSITIVE", "Traceback"]:
                self.assertNotIn(secret, run.stderr+run.stdout)
            if code == 2:
                self.assertEqual(run.stdout, "")
                return run.stderr
            self.assertEqual(run.stderr, "")
            return json.loads(run.stdout)

    def test_demo(self):
        r = self.invoke(Path("before.csv").read_bytes(), Path("after.csv").read_bytes(),
                        1, "--key","ref","--protect","sku","--protect","serial")
        self.assertEqual(r["counts"], dict(leading_zeros_removed=1,long_digit_suffix_changed=1,
                                           scientific_form=1,shortened_prefix=1))
        self.assertEqual(r["examples"][1]["field"], 2)

    def test_reordered(self):
        self.invoke(b"k,v,x\nA,1,w\nB,2,x",b"\xef\xbb\xbfv,k\r\n2,B\r\n1,A",0)

    def test_quotes(self):
        self.invoke(b'k,v\nx,"a,\nb"',b'k,v\nx,"a,\nb"',0)

    def test_membership(self):
        r=self.invoke(BASE,b"k,v\nOTHER,0003",1)
        self.assertEqual(r["counts"],dict(missing_key=1,added_key=1))

    def test_identical(self):
        self.invoke(BASE,BASE,0)

    def test_patterns(self):
        for a,b,kind in [('000','00','leading_zeros_removed'),('a','','cleared'),
                         ('','a','filled'),('1','1.0','changed'),('a','A','changed'),
                         (' 1','1','changed'),('1','1e-8','scientific_form'),
                         ('12E3','12000','changed'),('é','é','changed')]:
            with self.subTest(a=a,b=b):
                r=self.invoke(('k,v\nx,'+a).encode(),('k,v\nx,'+b).encode(),1)
                self.assertEqual(r["counts"],{kind:1})

    def test_duplicate(self):
        for a,b in [(BASE*2,BASE),(BASE,BASE*2)]:
            self.assertIn("duplicate key",self.invoke(a,b,2))

    def test_invalid(self):
        for bad in [None,b'',b'k,x\n',b'k,k,v',b'k,v,',b'k,v\n ,x',BASE+b'x',
                    BASE+b'x,y,z',BASE+b'x,"SENSITIVE',BASE+b'\xff',BASE+b'x,'+b'z'*131073]:
            with self.subTest(size=len(bad or b'')):
                self.invoke(BASE,bad,2)

    def test_bad_arguments(self):
        for args in [('--key','k','--protect','k'),('--key','k','--protect','v','--protect','v'),
                     ('--SENSITIVE',)]:
            self.invoke(BASE,BASE,2,*args)

    def test_cap(self):
        data=b'k,v\n'+b''.join(f'{n},SECRET\n'.encode() for n in range(23))
        r=self.invoke(data,b'k,v\n',1)
        self.assertEqual(len(r["examples"]),20)
        self.assertEqual(r["counts"]["missing_key"],23)

    def test_bom_on_both_inputs(self):
        bom = b"\xef\xbb\xbf"
        self.invoke(bom + BASE, bom + BASE, 0)
        result = self.invoke(BASE, bom + BASE.replace(b"0003", b"3"), 1)
        self.assertEqual(result["counts"], {"leading_zeros_removed": 1})

    def test_whitespace_distinguishes_keys(self):
        data = BASE + b" SECRET,0003\nSECRET ,0003\n"
        self.invoke(data, data, 0)
        result = self.invoke(BASE, b"k,v\n SECRET,0003", 1)
        self.assertEqual(result["counts"], {"missing_key": 1, "added_key": 1})

    def test_leading_zero_keys(self):
        self.invoke(b"k,v\n01,A\n1,B", b"k,v\n1,B\n01,A", 0)

    def test_blank_keys_both_sides(self):
        for key in ["", "\t ", "\u00a0"]:
            invalid = BASE + (key + ",SENSITIVE\n").encode()
            for pair in [(invalid, BASE), (BASE, invalid)]:
                self.assertIn("blank key", self.invoke(*pair, 2))

    def test_duplicate_after_multiline(self):
        invalid = b'k,v\nSECRET,"a\nb"\nSECRET,SENSITIVE'
        for pair in [(invalid, BASE), (BASE, invalid)]:
            self.assertIn("records 2 and 3", self.invoke(*pair, 2))

    def test_absent_key_header(self):
        invalid = b"SENSITIVE,v\nSECRET,0003"
        for pair in [(invalid, BASE), (BASE, invalid)]:
            self.assertIn("required column absent", self.invoke(*pair, 2))

    def test_malformed_key_no_partial_output(self):
        malformed = b'k,v\nSECRET,changed\n"SENSITIVE,0003'
        self.assertIn("cannot read", self.invoke(BASE, malformed, 2))

    def test_sensitive_header_and_value(self):
        args = ("--key", "k", "--protect", "SENSITIVE")
        r = self.invoke(b"k,SENSITIVE\nSECRET,0003", b"k,SENSITIVE\nSECRET,SENSITIVE", 1, *args)
        self.assertEqual(r["counts"], {"changed": 1})

    def test_catalog_duplicate_at_end(self):
        # Reordered catalog rows include quoted multiline descriptions.
        header = b"k,v,description\r\n"
        rows = [
            f'item-{i},0003,"SECRET,\r\nSENSITIVE"\r\n'.encode()
            for i in range(1000)
        ]
        original = header + b"".join(rows)
        exported = header + b"".join(reversed(rows))
        self.assertLess(len(exported) + len(rows[0]), 65536)
        self.invoke(original, exported, 0)
        error = self.invoke(original, exported + rows[0], 2)
        self.assertEqual(error.strip(), "after: duplicate key at records 1001 and 1002")
