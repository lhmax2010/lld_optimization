import os
import lit.formats

config.name = 'ehabi-icf-corrected-targeted'
config.test_format = lit.formats.ShTest(True)
config.suffixes = ['.s']
config.test_source_root = os.path.dirname(__file__)
config.test_exec_root = os.path.join(os.path.dirname(__file__), 'Output')
config.available_features.update(['arm', 'x86'])
tools = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'raw', 'corrected'))
build = '/home/linhao/lss/LLD_Optimization/experiments/ehabi_icf_fix/build/bin'
config.environment['PATH'] = tools + os.pathsep + build + os.pathsep + os.environ.get('PATH', '')
