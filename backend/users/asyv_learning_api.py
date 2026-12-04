"""Superuser-only review API for Phase 21 aliases."""
from rest_framework.views import APIView
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from django.utils.cache import add_never_cache_headers
from . import asyv_learning as learning
import os

class LearningSuperuser(BasePermission):
    def has_permission(self, request, view):
        u=request.user
        return bool(u.is_authenticated and u.is_active and u.is_superuser)

# Phase 21.5 version controls
from . import asyv_versions as versions
import logging
logger = logging.getLogger(__name__)

def model_status():
    try:
        active = versions.read(versions.ACTIVE) if versions.ACTIVE.exists() else None
        rows = versions.versions()
        evaluation = None
        valid = False
        evaluation_ready = False
        if active:
            try:
                versions.validate(active)
                valid = True
                evaluation_ready = active['review'] == versions.training.approved()
            except (ValueError, KeyError, TypeError):
                pass
            if valid:
                path = versions.STORE / 'evaluations' / (active['version'] + '.json')
                if path.exists():
                    report = versions.read(path)
                    if report.get('training_version') == active['version']:
                        evaluation = {'test_count': report['test_count'], 'metrics': {k: {m: v[m] for m in ('accuracy','macro_f1')} for k,v in report['metrics'].items()}}
        return {'active': active['version'] if active else None, 'valid': valid, 'evaluation_ready': evaluation_ready, 'versions': rows, 'evaluation': evaluation}
    except (OSError, ValueError, TypeError, KeyError):
        logger.exception('Learning version status unavailable')
        return {'error': 'Version history unavailable. Check the server logs.'}

def version_action(body):
    action = body.get('action')
    if action == 'train':
        versions.train()
    elif action == 'evaluate':
        versions.evaluate()
    elif action == 'rollback':
        version = body.get('version')
        if not isinstance(version, str): raise ValueError('Invalid version')
        versions.rollback(version)
    else:
        raise ValueError('Unknown model operation')

def snapshot():
    data=learning.load()
    return {'entries':[{'question':q, **r} for q,r in sorted(data.items())], 'intents':sorted(learning.KEYS), 'limit':2000, 'model':model_status()}

def change(data, body):
    if not isinstance(body,dict): raise ValueError('Invalid request.')
    action=body.get('action'); q=learning.phrase(body.get('question'))
    if action=='propose':
        intent=body.get('intent')
        if not isinstance(intent,str) or intent not in learning.KEYS: raise ValueError('Unknown intent.')
        if q in data: raise ValueError('Question already exists.')
        if len(data)>=2000: raise ValueError('Review queue full.')
        data[q]={'intent':intent,'state':'pending'}
    elif action in ('approve','reject','remove'):
        if q not in data: raise ValueError('Question not found.')
        if body.get('expected_state')!=data[q]['state'] or body.get('expected_intent')!=data[q]['intent']: raise ValueError('Entry changed. Refresh the queue.')
        if action=='remove': del data[q]
        else: data[q]['state']='approved' if action=='approve' else 'rejected'
    else: raise ValueError('Unknown action.')
    return data

class LearningReviewView(APIView):
    permission_classes=[LearningSuperuser]
    def finalize_response(self,request,response,*args,**kwargs):
        response=super().finalize_response(request,response,*args,**kwargs)
        add_never_cache_headers(response)
        return response
    def get(self,request):
        try: return Response(snapshot())
        except (OSError,ValueError,TypeError): return Response({'detail':'Learning store unavailable. Contact administrator.'},status=503)
    def post(self,request):
        lock=learning.STORE/'web-review.lock'
        try:
            learning.STORE.mkdir(parents=True,exist_ok=True)
            fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        except FileExistsError: return Response({'detail':'Another review is in progress. Refresh and retry.'},status=409)
        except OSError: return Response({'detail':'Learning store unavailable.'},status=503)
        try:
            os.close(fd)
            if isinstance(request.data,dict) and request.data.get('action') in ('train','evaluate','rollback'):
                try:
                    version_action(request.data)
                    return Response(snapshot())
                except (OSError, ValueError, KeyError, TypeError):
                    logger.exception('Learning version operation refused')
                    return Response({'detail':'Model operation refused. Refresh history and check server logs. Evaluation requires current approvals to match the active version.'},status=400)
            try: data=learning.load()
            except (OSError,ValueError,TypeError): return Response({'detail':'Learning store unavailable.'},status=503)
            try: change(data,request.data)
            except (ValueError,TypeError): return Response({'detail':'Invalid proposal or changed entry. Check generic wording, intent and refresh.'},status=400)
            learning.save(data)
            return Response(snapshot())
        except (OSError,ValueError,TypeError): return Response({'detail':'Learning store unavailable.'},status=503)
        finally: lock.unlink(missing_ok=True)
