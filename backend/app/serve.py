"""Arranque de Uvicorn según APP_ENV."""
import json
import logging
import os
from copy import deepcopy
from datetime import datetime, timezone

import uvicorn
from uvicorn.config import LOGGING_CONFIG

from .config import settings


class ProductionFormatter(logging.Formatter):
    def format(self, record):
        fields = {
            'timestamp': datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            'level': record.levelname,
            'logger': record.name,
        }
        if record.name == 'uvicorn.access':
            _, method, path, _, status = record.args
            fields.update(method=method, path=path.partition('?')[0], status=status)
        else:
            fields['message'] = record.getMessage()
            for key in ('event', 'correlation_id', 'audit_actions', 'error_type'):
                if hasattr(record, key):
                    fields[key] = getattr(record, key)
            if record.exc_info:
                fields['error_type'] = record.exc_info[0].__name__
        return json.dumps(fields, ensure_ascii=False)


def main():
    host = os.environ.get('API_HOST', '127.0.0.1')
    port = int(os.environ.get('API_PORT', '8000'))
    if settings.app_env == 'development':
        uvicorn.run('app.main:app', host=host, port=port, reload=True, reload_dirs=['app'], log_level='debug')
        return

    log_config = deepcopy(LOGGING_CONFIG)
    for name in ('default', 'access'):
        log_config['formatters'][name] = {'()': 'app.serve.ProductionFormatter'}
    log_config['root'] = {'handlers': ['default'], 'level': 'INFO'}
    uvicorn.run('app.main:app', host=host, port=port, workers=2, reload=False,
                backlog=256, limit_concurrency=64, timeout_keep_alive=5,
                log_config=log_config, server_header=False)


if __name__ == '__main__':
    main()
