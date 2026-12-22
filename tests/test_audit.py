import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from fr_accise_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        subjects = ('French excise number', 'France excise number', 'FR excise number', 'French accise number', 'France accise number', 'fr.accise', 'French accise', 'fr accise')
        for subject in subjects:
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for subject in ('accise', 'excise number', 'Faroe Islands V-number'):
            self.assertEqual(claims('We validate ' + subject), (False, False))
        self.assertEqual(claims(prose('```\nvalidate French excise number\n```\n~~~\ncheck fr.accise\n~~~')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.fr.accise\nstdnum.fr.accise.validate(x)', 'import stdnum.fr.accise as c\nc.is_valid(x)', 'from stdnum.fr import accise as c\nc.validate(x)', 'from stdnum.fr.accise import validate as v\nv(x)', 'validate_fr_accise(x)', 'is_valid_french_accise(x)', 'check_france_excise_number(x)', 'verify_fr_accise(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('validate_accise(x)', 'validate_excise_number(x)', 'validate_fo_vn(x)', 'from stdnum.fr.accise import validate\nvalidate = other\nvalidate(x)', 'from stdnum.fr import accise as c\nc = other\nc.validate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)
        for module in ('stdnum.fr.nif', 'stdnum.fr.nir', 'stdnum.fr.siren', 'stdnum.fr.siret', 'stdnum.fr.tva', 'stdnum.fr.rcs', 'stdnum.fo.vn'):
            for source in (f'import {module}\n{module}.validate(x)', f'import {module} as c\nc.is_valid(x)', f'from {module} import validate as validate_fr_accise\nvalidate_fr_accise(x)'):
                self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate French excise number.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.fr.accise import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'fr_accise_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-fr-accise-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate French excise number.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.fr.accise import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-fr-accise-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check French excise number.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'fr_accise_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))
        for args in (['audit', str(ROOT)], [str(ROOT)]):
            result = subprocess.run([sys.executable, '-m', 'fr_accise_validation_claim_audit'] + args, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        import pkgutil
        import stdnum.fr
        from stdnum.fr import accise
        self.assertEqual({m.name for m in pkgutil.iter_modules(stdnum.fr.__path__)}, {'accise', 'nif', 'nir', 'rcs', 'siren', 'siret', 'tva'})
        for name in ('compact', 'validate', 'is_valid'):
            self.assertTrue(callable(getattr(accise, name)))
        for name in ('format', 'checksum', 'calc_check_digit', 'calc_check_digits', 'info', 'split', 'mask', 'get_type'):
            self.assertFalse(hasattr(accise, name), name)
        self.assertEqual(accise.OPERATORS, {'E', 'N', 'C', 'B'})

    def test_values(self):
        from stdnum.fr import accise
        for value, expected in (('FR023004N9448', 'FR023004N9448'), ('fr023004n9448', 'FR023004N9448'), ('FR0 23 004 N 9448', 'FR023004N9448'), ('  FR023004N9448  ', 'FR023004N9448'), ('FR023004N9448\n', 'FR023004N9448'), ('FR023004E9448', 'FR023004E9448'), ('FR023004C9448', 'FR023004C9448'), ('FR023004B9448', 'FR023004B9448'), ('FR023004N944X', 'FR023004N944X'), ('FR099999N0000', 'FR099999N0000'), ('FR000000N0000', 'FR000000N0000'), ('FR０２３００４N９４４８', 'FR023004N9448')):
            with self.subTest(value=value):
                self.assertEqual(accise.compact(value), expected)
                self.assertEqual(accise.validate(value), expected)
                self.assertTrue(accise.is_valid(value))
        for value in ('FR0-23004N9448', 'FR0.23004N9448', 'FR0\t23004N9448', 'ＦＲ023004N9448'):
            self.assertEqual(accise.compact(value), value)

    def test_errors(self):
        from stdnum.fr import accise
        from stdnum.exceptions import InvalidFormat, InvalidLength, InvalidComponent
        cases = ((InvalidFormat, ('', 'FR123004N9448', 'XX023004N9448', 'FR0XX907E0820', 'FR02300XN9448', 'FR023004N94X8', 'ＦＲ023004N9448')), (InvalidLength, ('FR0', 'FR023004N944', 'FR023004N94488', 'FR0-23004N9448', 'FR0.23004N9448', 'FR0\t23004N9448')), (InvalidComponent, ('FR023004A0820',)))
        for error, values in cases:
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(error):
                        accise.validate(value)
                    self.assertFalse(accise.is_valid(value))
