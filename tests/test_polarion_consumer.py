import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from polarion_evidence import inspect_polarion_package


class PolarionConsumerTests(unittest.TestCase):
    def package(self,root):
        root.mkdir()
        record={'projectId':'sandbox','objectId':'R-1','title':'Controlled source record',
                'links':[{'targetArtifact':'restricted/R-2','relatedArtifactAccess':{'status':'access_denied','httpStatus':403}}],
                'approvals':[{'approver':'reader','state':'approved','approvalChangeTime':None}],
                'signatureEvidence':{'signatureValidation':{'status':'unknown','signingTime':None}}}
        payload={'format':'srac-polarion-consolidated-evidence','formatVersion':'0.3',
                 'evidenceRecord':record,'coverageReport':{'coverage':{'relationships':'partial'}},'provenance':{},'restResponses':[]}
        canonical=json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
        bundle={'payload':payload,'integrity':{'algorithm':'SHA-256','scope':'payload','sha256':hashlib.sha256(canonical).hexdigest()}}
        files={'evidence-record.json':record,'coverage-report.json':payload['coverageReport'],
               'provenance-report.json':{},'raw-responses.json':[],'consolidated-evidence.json':bundle}
        manifest={}
        for name,data in files.items():
            raw=json.dumps(data).encode()
            (root/name).write_bytes(raw)
            manifest[name]=hashlib.sha256(raw).hexdigest()
        raw_manifest=json.dumps(manifest).encode()
        (root/'sha256-manifest.json').write_bytes(raw_manifest)
        (root/'EXPORT_STATUS.json').write_text(json.dumps({'status':'complete','completionProtocol':'1','manifestSha256':hashlib.sha256(raw_manifest).hexdigest()}))

    def test_source_record_is_not_promoted_to_mission_assertion(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'package'
            self.package(root)
            result=inspect_polarion_package(root)
            self.assertEqual(result['source']['objectId'],'R-1')
            self.assertEqual(result['signatureValidation']['status'],'unknown')
            self.assertIsNone(result['approvalActionTime'])
            self.assertEqual(result['links'][0]['relatedArtifactAccess']['status'],'access_denied')
            self.assertEqual(result['missionAssertionAssociation'],'not_inferred')
            self.assertEqual(result['safetyRelevanceDetermination'],'not_inferred')

    def test_missing_completion_marker_and_staging_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'package.incomplete'
            self.package(root)
            with self.assertRaises(ValueError):
                inspect_polarion_package(root)
            final=root.rename(Path(temp)/'package')
            (final/'EXPORT_STATUS.json').unlink()
            with self.assertRaises(OSError):
                inspect_polarion_package(final)

    def test_tampered_source_file_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'package'
            self.package(root)
            (root/'evidence-record.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'digest mismatch'):
                inspect_polarion_package(root)

    def test_actual_cli_runs_outside_checkout_without_exporter_imports(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'package'
            self.package(root)
            result=subprocess.run([sys.executable,'-E','-s',str(ROOT/'impact-analysis.py'),'--polarion-evidence',str(root)],
                                  cwd=temp,capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout)['packageCompletion'],'verified')
            combined=subprocess.run([sys.executable,str(ROOT/'impact-analysis.py'),'OpenSSL','--polarion-evidence',str(root)],
                                    cwd=temp,capture_output=True,text=True,timeout=10)
            self.assertEqual(combined.returncode,2)


if __name__=='__main__':
    unittest.main()
