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
