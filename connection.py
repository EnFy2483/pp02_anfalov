from pathlib import Path
import sys,importlib
sys.path.append(r'D:\ПП02\Рабочие тетради\Модуль 3\Среда практики')
import psycopg
DB_NAME='pp02_anfalov_m3_20261201'
SCHEMA='m4_anfalov_20261204'
def connect():
    folder=Path(r'D:\UP11\up11_practice\up11-project-anfalov')
    config={}
    if (folder/'database.py').is_file():
        sys.path.append(str(folder))
        config.update(importlib.import_module('database').DB_CONFIG)
    config.update(dbname=DB_NAME, autocommit=True, connect_timeout=7, options='-c search_path='+SCHEMA)
    return psycopg.connect(**config)
