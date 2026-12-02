import json
import logging
from uuid import uuid4

from sqlalchemy.orm import Session

from .models import Audit


logger = logging.getLogger('taller.audit')


class AuditedSession(Session):
    def _track_audit(self):
        if 'audit_actions' not in self.info:
            self.info['audit_actions'] = set()
        self.info['audit_actions'].update(item.action for item in self.new if isinstance(item, Audit))

    def _log_audit_failure(self, error):
        actions = self.info.get('audit_actions')
        if not actions or self.info.get('audit_failure_logged'):
            return
        self.info['audit_failure_logged'] = True
        correlation_id = self.info.setdefault('correlation_id', uuid4().hex)
        fields = {
            'event': 'audit_write_failed', 'correlation_id': correlation_id,
            'audit_actions': sorted(actions), 'error_type': type(error).__name__,
        }
        logger.error(json.dumps(fields), extra=fields)

    def flush(self, objects=None):
        self._track_audit()
        try:
            return super().flush(objects)
        except Exception as error:
            self._log_audit_failure(error)
            raise

    def _clear_audit_state(self):
        self.info.pop('audit_actions', None)
        self.info.pop('audit_failure_logged', None)

    def commit(self):
        self._track_audit()
        try:
            super().commit()
        except Exception as error:
            self._log_audit_failure(error)
            raise
        else:
            self._clear_audit_state()

    def rollback(self):
        try:
            super().rollback()
        finally:
            self._clear_audit_state()
