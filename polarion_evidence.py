"""Read-only evidence inspection for SRAC-SPARTA; never creates determinations."""
from pathlib import Path
import hashlib
import json

REQUIRED={'evidence-record.json','coverage-report.json','provenance-report.json',
          'raw-responses.json','consolidated-evidence.json'}


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def inspect_polarion_package(directory):
    directory=Path(directory)
    if directory.name.endswith('.incomplete'):
        raise ValueError('Unpublished staging directory is not a complete evidence package')
    marker=load_json(directory/'EXPORT_STATUS.json')
    if marker.get('status')!='complete' or marker.get('completionProtocol')!='1':
        raise ValueError('A completed export package is required')
    raw_manifest=(directory/'sha256-manifest.json').read_bytes()
    if hashlib.sha256(raw_manifest).hexdigest()!=marker.get('manifestSha256'):
        raise ValueError('Completion/manifest digest mismatch')
    manifest=json.loads(raw_manifest)
    if set(manifest)!=REQUIRED:
        raise ValueError('Required evidence artifacts are missing or unexpected')
    for filename,digest in manifest.items():
        if hashlib.sha256((directory/filename).read_bytes()).hexdigest()!=digest:
            raise ValueError('Evidence artifact digest mismatch: '+filename)
    bundle=load_json(directory/'consolidated-evidence.json')
    payload=bundle['payload']
    if payload.get('format')!='srac-polarion-consolidated-evidence' or payload.get('formatVersion')!='0.3':
        raise ValueError('Only the Polarion evidence adapter format 0.3 is supported')
    integrity=bundle.get('integrity',{})
    if integrity.get('algorithm')!='SHA-256' or integrity.get('scope')!='payload':
        raise ValueError('Unsupported evidence integrity declaration')
    raw=json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
    if hashlib.sha256(raw).hexdigest()!=integrity.get('sha256'):
        raise ValueError('Payload digest mismatch')
    for field,filename in [('evidenceRecord','evidence-record.json'),('coverageReport','coverage-report.json'),
                           ('provenance','provenance-report.json'),('restResponses','raw-responses.json')]:
        if payload[field]!=load_json(directory/filename):
            raise ValueError('Source views do not match the consolidated evidence')
    record=payload['evidenceRecord']
    if not record.get('projectId') or not record.get('objectId'):
        raise ValueError('Source work item identity is required')
    signature=record.get('signatureEvidence',{}).get('signatureValidation',{})
    return {'consumer':'SRAC-SPARTA Polarion evidence inspection',
            'consumerOperation':'source_artifact_inspection_only',
            'sourceFormatVersion':'0.3','packageCompletion':'verified',
            'source':{'system':'Polarion','instance':record.get('sourceInstance'),
                      'projectId':record['projectId'],'objectId':record['objectId'],
                      'resolvedRevision':record.get('resolvedRevision'),'title':record.get('title')},
            'ordinaryApprovals':record.get('approvals',[]),
            'links':record.get('links',[]),
            'coverage':payload['coverageReport'],
            'signatureValidation':signature,
            'approvalActionTime':None,
            'missionAssertionAssociation':'not_inferred',
            'safetyRelevanceDetermination':'not_inferred',
            'externalSRACSchemaConformance':'not_validated',
            'meaning':'Consumes engineering evidence as a source artifact. Does not import it as an authorized mission/safety determination or validate signatures.'}
