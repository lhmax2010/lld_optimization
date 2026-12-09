"""Run system GBS unchanged; constrain config discovery and temporary defaults in memory."""
import os,runpy,sys
from pathlib import Path
A=Path(__file__).resolve().parents[1];W=A.parents[2]
from gitbuildsys.conf import ConfigMgr
# Explicit supplied file only. No alternate config is created or searched.
ConfigMgr._lookfor_confs=lambda self:[str(A/'gbs-matched.conf')]
ConfigMgr.DEFAULTS['general']['tmpdir']=str(A/'var-tmp')
os.environ['TMPDIR']=str(A/'tmp')
os.environ['PYTHONDONTWRITEBYTECODE']='1'
os.environ.pop('MAKEFLAGS',None);os.environ.pop('MFLAGS',None)
sys.argv=['/usr/bin/gbs',*sys.argv[1:]]
runpy.run_path('/usr/bin/gbs',run_name='__main__')
